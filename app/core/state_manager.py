<<<<<<< HEAD
from datetime import datetime
from app.core.schemas import Signal, StableState, ActionPlan
from app.core.rule_engine import infer_candidate
from app.core.debounce import Debouncer, DebounceConfig
from app.core.memory import Memory
from app.core.publisher import WebSocketHub, TelegramPublisher
=======
from datetime import datetime, timezone

from app.agents.router import AgentRouter
from app.agents.state_inference import infer_state_with_llm
from app.config import settings
from app.core.debounce import DebounceConfig, Debouncer
from app.core.memory import Memory
from app.core.publisher import TelegramPublisher, WebSocketHub
from app.core.rule_engine import infer_candidate
from app.core.schemas import ActionPlan, Signal, StableState
>>>>>>> 0c56f49703f3bf31286549417354d67d58135356

from app.agents.coordination_agent import coordinate_with_zai
from app.agents.action_agent import build_action_plan


class StateManager:
    def __init__(self, mode: str, ws_hub: WebSocketHub, tg_pub: TelegramPublisher):
        # 你如果后面想让状态更稳，可以把 require_consecutive 调大
        self.debouncer = Debouncer(
            DebounceConfig(require_consecutive=1, min_hold_seconds=0)
        )

        self.memory = Memory()
        self.ws_hub = ws_hub
        self.tg_pub = tg_pub
        self.current: StableState | None = None
        self.mode = mode

<<<<<<< HEAD
        # ===== LLM 调用冷却 =====
        # 3 分钟内最多调用一次 Coordination Agent（GLM）
=======
        # ===== LLM 调用冷却时间 =====
>>>>>>> 0c56f49703f3bf31286549417354d67d58135356
        self.last_plan_at: datetime | None = None
        self.plan_cooldown_seconds = 180

    # =========================
    # Cooldown
    # =========================
    def _should_call_agent(self, now: datetime) -> bool:
        if self.last_plan_at is None:
            return True

        delta = (now - self.last_plan_at).total_seconds()
        return delta >= self.plan_cooldown_seconds

    # =========================
    # Reasoning Layer
    # =========================
    def _build_reasoning_context(
            self,
            stable: StableState,
            now: datetime,
            member_name: str | None = None,
            group_code: str | None = None,
    ) -> dict:
        history = self.memory.summarize(now)
        history_text = str(history)

        return {
            "member_name": member_name or "unknown",
            "group_code": group_code,
            "member_state": stable.state,
            "stability": "high",
            "history_summary": history_text,
            "current_suggestion": stable.suggestion or "",
            "environment": "shared_living_space",
        }

    # =========================
    # Fallback Action Agent
    # =========================
    def _fallback_plan(
        self,
        stable: StableState,
        member_name: str | None = None
    ) -> ActionPlan:
        """
        在 cooldown 期间不重复调用 Z.AI，直接走规则模板。
        """
        coordination = {
            "situation": f"{member_name or 'A member'} is currently in state: {stable.state}.",
            "disturbance_level": "medium",
            "coordination_goal": "reduce interruption",
            "policy": self._basic_policy_for_state(stable.state),
        }

        return build_action_plan(
            member_name=member_name or "A member",
            stable_state=stable.state,
            coordination=coordination,
        )

    def _basic_policy_for_state(self, state: str) -> str:
        mapping = {
            "梦乡": "quiet_mode",
            "专注中": "quiet_mode",
            "挥汗如雨": "delay_contact",
            "归途中": "delay_contact",
            "在家放松": "ok_to_contact",
            "忙碌中": "delay_contact",
        }
        return mapping.get(state, "normal_mode")

    # =========================
    # Chain Builder
    # =========================
    async def _build_chain_plan(
        self,
        stable: StableState,
        now: datetime,
        member_name: str | None = None,
        group_code: str | None = None,
    ) -> ActionPlan:
        """
        轻量级三段式：
        1. Reasoning Layer（规则 + memory）
        2. Coordination Agent（GLM）
        3. Action Agent（模板化）
        """
        if not self._should_call_agent(now):
            return self._fallback_plan(stable, member_name)

        reasoning = self._build_reasoning_context(
            stable=stable,
            now=now,
            member_name=member_name,
            group_code=group_code,
        )

        coordination = await coordinate_with_zai(reasoning)

        plan = build_action_plan(
            member_name=member_name or "A member",
            stable_state=stable.state,
            coordination=coordination,
        )

        self.last_plan_at = now
        return plan

    # =========================
    # Suggestion
    # =========================
    def _pick_suggestion(self, plan: ActionPlan) -> str:
        for a in plan.actions:
            if a.type == "notify" and a.message:
                return a.message
        return plan.explanation[:80] if plan.explanation else ""

    # =========================
    # Execute
    # =========================
    async def _execute(self, plan: ActionPlan):
        for a in plan.actions:
            if a.type == "notify" and a.channel == "telegram" and a.message:
                await self.tg_pub.maybe_send(a.message)

<<<<<<< HEAD
    # =========================
    # Single-user mode
    # =========================
    async def handle_signal(self, sig: Signal):
=======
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
>>>>>>> 0c56f49703f3bf31286549417354d67d58135356
        now = sig.timestamp
        if settings.use_llm_state_inference:
            cand = await infer_state_with_llm(sig, raw_context)
        else:
            cand = infer_candidate(sig)
        stable, changed = self.debouncer.update(cand.candidate_state, now)

        if changed:
            self.current = stable
            self.memory.add(stable)

            plan = await self._build_chain_plan(
                stable=stable,
                now=now,
                member_name=None,
                group_code=None,
            )

            stable.suggestion = self._pick_suggestion(plan)

            if self.ws_hub is not None:
                await self.ws_hub.broadcast_json({
                    "type": "state_update",
                    "state": stable.state,
                    "suggestion": stable.suggestion,
                    "updated_at": stable.updated_at.isoformat(),
                    "plan": plan.model_dump(),
                })

            await self._execute(plan)

    # =========================
    # Group mode
    # =========================
    async def handle_signal_for_group(self, sig, group_code: str, member_name: str):
        now = sig.timestamp
        cand = infer_candidate(sig)
        stable, changed = self.debouncer.update(cand.candidate_state, now)

        if changed:
            self.current = stable
            self.memory.add(stable)

            plan = await self._build_chain_plan(
                stable=stable,
                now=now,
                member_name=member_name,
                group_code=group_code,
            )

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