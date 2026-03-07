from app.agents.base import Agent
from app.core.schemas import StableState, HistorySummary, ActionPlan, Action

class OpenClawFLockAdapter(Agent):
    """
    TODO:
    - Integrate OpenClaw framework
    - Call FLock API for open-source model
    - Output ActionPlan(JSON)
    """
    async def plan(self, stable: StableState, history: HistorySummary) -> ActionPlan:
        actions = []
        # Placeholder: FLock path to be wired
        actions.append(Action(
            type="notify", channel="web", audience="self",
            message=f"(FLock placeholder) state={stable.state} generated SDG-friendly suggestion.",
            priority="normal",
        ))
        return ActionPlan(
            actions=actions,
            explanation="(Placeholder) OpenClaw+FLock will output explainable suggestions aligned with SDG3 wellbeing.",
            confidence=0.6
        )