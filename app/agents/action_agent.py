from app.core.schemas import ActionPlan


def build_action_plan(member_name: str, stable_state: str, coordination: dict) -> ActionPlan:
    policy = coordination.get("policy", "normal_mode")
    situation = coordination.get("situation", "")
    disturbance_level = coordination.get("disturbance_level", "medium")

    if policy == "quiet_mode":
        msg = f"{member_name} is in {stable_state}; please keep quiet and avoid disturbance."
    elif policy == "delay_contact":
        msg = f"{member_name} is in {stable_state}; consider contacting later."
    elif policy == "ok_to_contact":
        msg = f"{member_name} is in {stable_state}; okay to contact."
    else:
        msg = f"{member_name} is in {stable_state}; use your judgment for contact."

    return ActionPlan(
        actions=[
            {
                "type": "notify",
                "channel": "telegram",
                "audience": "roommate",
                "message": msg,
                "priority": "normal" if disturbance_level != "high" else "high",
                "window": None,
                "reason": policy
            }
        ],
        explanation=situation or f"Policy={policy}",
        confidence=0.8
    )