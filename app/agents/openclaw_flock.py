from app.agents.base import Agent
from app.core.schemas import StableState, HistorySummary, ActionPlan, Action

class OpenClawFLockAdapter(Agent):
    """
    TODO:
    - 接 OpenClaw 框架
    - 用 FLock API 调 open-source model
    - 输出 ActionPlan(JSON)
    """
    async def plan(self, stable: StableState, history: HistorySummary) -> ActionPlan:
        actions = []
        # 占位：FLock 版本也先跑通链路
        actions.append(Action(
            type="notify", channel="web", audience="self",
            message=f"(FLock占位) state={stable.state} 已生成 SDG-friendly 建议。",
            priority="normal",
        ))
        return ActionPlan(
            actions=actions,
            explanation="(占位) OpenClaw+FLock 将输出可解释建议，并对齐 SDG3 wellbeing。",
            confidence=0.6
        )