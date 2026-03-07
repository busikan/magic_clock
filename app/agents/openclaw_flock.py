from app.agents.base import Agent
from app.agents.coordination_agent import coordinate_with_flock
from app.agents.action_agent import build_action_plan
from app.config import settings
from app.core.schemas import StableState, HistorySummary, ActionPlan, Action


class OpenClawFLockAdapter(Agent):
    """
    OpenClaw + FLock: uses FLock API for coordination, then builds ActionPlan
    via the same action-agent template (3-stage: coordination -> action).
    """

    async def plan(self, stable: StableState, history: HistorySummary) -> ActionPlan:
        if not settings.flock_api_key:
            fallback = Action(
                type="notify",
                channel="web",
                audience="self",
                message=f"Current state: {stable.state}. No FLock API key configured.",
                priority="normal",
            )
            return ActionPlan(
                actions=[fallback],
                explanation="Fallback: FLOCK_API_KEY not set",
                confidence=0.3,
            )

        reasoning = {
            "member_name": "A member",
            "member_state": stable.state,
            "history_summary": str(history),
            "current_suggestion": stable.suggestion or "",
            "environment": "shared_living_space",
            "stability": "high",
        }
        coordination = await coordinate_with_flock(reasoning)
        return build_action_plan(
            member_name="A member",
            stable_state=stable.state,
            coordination=coordination,
        )
