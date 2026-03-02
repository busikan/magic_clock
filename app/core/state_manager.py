from datetime import datetime, timezone
from app.core.schemas import Signal, StableState, ActionPlan
from app.core.rule_engine import infer_candidate
from app.core.debounce import Debouncer, DebounceConfig
from app.core.memory import Memory
from app.agents.router import AgentRouter
from app.core.publisher import WebSocketHub, TelegramPublisher
from app.agents.zai_glm import plan_with_zai

class StateManager:
    def __init__(self, mode: str, ws_hub: WebSocketHub, tg_pub: TelegramPublisher):
        self.debouncer = Debouncer(DebounceConfig(require_consecutive=1, min_hold_seconds=0))
        self.memory = Memory()
        self.router = AgentRouter(mode)
        self.ws_hub = ws_hub
        self.tg_pub = tg_pub
        self.current: StableState | None = None

    async def handle_signal(self, sig: Signal):
        now = sig.timestamp
        cand = infer_candidate(sig)
        stable, changed = self.debouncer.update(cand.candidate_state, now)

        # 更新 suggestion 由 agent 决定（先空着）
        if changed:
            self.current = stable
            self.memory.add(stable)

            # agent 规划
            history = self.memory.summarize(now)
            agent = self.router.get()
            plan = await agent.plan(stable, history)

            # 将建议写回 stable（用于 UI 展示）
            stable.suggestion = self._pick_suggestion(plan)

            # 广播：状态 + plan（方便 demo）
            await self.ws_hub.broadcast_json({
                "type": "state_update",
                "state": stable.state,
                "suggestion": stable.suggestion,
                "updated_at": stable.updated_at.isoformat(),
                "plan": plan.model_dump(),
            })

            # 执行动作（先做最简单的 notify）
            await self._execute(plan)

        else:
            # 也可以选择不广播，减少噪声
            pass

    def _pick_suggestion(self, plan: ActionPlan) -> str:
        # 简单策略：找第一条 notify message
        for a in plan.actions:
            if a.type == "notify" and a.message:
                return a.message
        return plan.explanation[:80] if plan.explanation else ""

    async def _execute(self, plan: ActionPlan):
        for a in plan.actions:
            if a.type == "notify" and a.channel == "telegram" and a.message:
                await self.tg_pub.maybe_send(a.message)