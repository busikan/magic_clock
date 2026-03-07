from datetime import datetime, timezone

from app.agents.router import AgentRouter
from app.agents.state_inference import infer_state_with_llm
from app.config import settings
from app.core.debounce import DebounceConfig, Debouncer
from app.core.memory import Memory
from app.core.publisher import TelegramPublisher, WebSocketHub
from app.core.rule_engine import infer_candidate
from app.core.schemas import ActionPlan, Signal, StableState


class StateManager:
    def __init__(self, mode: str, ws_hub: WebSocketHub, tg_pub: TelegramPublisher):
        # 你现在如果不想频繁变，就可以把 debounce 稍微调稳一点
        self.debouncer = Debouncer(DebounceConfig(require_consecutive=1, min_hold_seconds=0))

        self.memory = Memory()
        self.router = AgentRouter(mode)
        self.ws_hub = ws_hub
        self.tg_pub = tg_pub
        self.current: StableState | None = None

        # ===== LLM 调用冷却时间 =====
        self.last_plan_at: datetime | None = None
        self.plan_cooldown_seconds = 180  # 3分钟

    def _should_call_agent(self, now: datetime) -> bool:
        if self.last_plan_at is None:
            return True

        delta = (now - self.last_plan_at).total_seconds()
        return delta >= self.plan_cooldown_seconds

    def _fallback_plan(self, stable: StableState) -> ActionPlan:
        """
        当 3 分钟内不想再次调用 LLM 时，用规则型 fallback。
        """
        message = self._basic_suggestion_for_state(stable.state)

        return ActionPlan(
            actions=[
                {
                    "type": "notify",
                    "channel": "telegram",
                    "audience": "roommate",
                    "message": message,
                    "priority": "normal",
                    "window": None,
                    "reason": "cooldown"
                }
            ],
            explanation=f"(fallback) 处于冷却期，未重新调用大模型。当前状态：{stable.state}",
            confidence=0.5
        )

    def _basic_suggestion_for_state(self, state: str) -> str:
        mapping = {
            "梦乡": "建议勿打扰（睡眠中）",
            "专注中": "建议勿打扰（专注中）",
            "挥汗如雨": "建议稍后沟通（运动中）",
            "归途中": "可在稍后 30 分钟沟通",
            "在家放松": "可正常沟通",
        }
        return mapping.get(state, "当前可稍后沟通")

    def _pick_suggestion(self, plan: ActionPlan) -> str:
        for a in plan.actions:
            if a.type == "notify" and a.message:
                return a.message
        return plan.explanation[:80] if plan.explanation else ""

    async def _execute(self, plan: ActionPlan):
        for a in plan.actions:
            if a.type == "notify" and a.channel == "telegram" and a.message:
                await self.tg_pub.maybe_send(a.message)

    async def _build_plan(self, stable: StableState, now: datetime) -> ActionPlan:
        """
        统一的 plan 生成逻辑：
        - 3分钟外：调用 Z.AI
        - 3分钟内：走 fallback
        """
        if self._should_call_agent(now):
            history = self.memory.summarize(now)
            agent = self.router.get()
            plan = await agent.plan(stable, history)
            self.last_plan_at = now
            return plan
        else:
            return self._fallback_plan(stable)

    async def handle_signal(self, sig: Signal, raw_context: dict | None = None):
        now = sig.timestamp
        if settings.use_llm_state_inference:
            cand = await infer_state_with_llm(sig, raw_context)
        else:
            cand = infer_candidate(sig)
        stable, changed = self.debouncer.update(cand.candidate_state, now)

        if changed:
            self.current = stable
            self.memory.add(stable)

            plan = await self._build_plan(stable, now)

            stable.suggestion = self._pick_suggestion(plan)

            await self.ws_hub.broadcast_json({
                "type": "state_update",
                "state": stable.state,
                "suggestion": stable.suggestion,
                "updated_at": stable.updated_at.isoformat(),
                "plan": plan.model_dump(),
            })

            await self._execute(plan)

    async def handle_signal_for_group(self, sig, group_code: str, member_name: str):
        now = sig.timestamp
        cand = infer_candidate(sig)
        stable, changed = self.debouncer.update(cand.candidate_state, now)

        if changed:
            self.current = stable
            self.memory.add(stable)

            plan = await self._build_plan(stable, now)

            stable.suggestion = self._pick_suggestion(plan)

            payload = {
                "type": "member_state_update",
                "group_code": group_code,
                "member_name": member_name,
                "state": stable.state,
                "suggestion": stable.suggestion,
                "updated_at": stable.updated_at.isoformat(),
                "plan": plan.model_dump(),
            }

            await self._execute(plan)
            return payload

        return None