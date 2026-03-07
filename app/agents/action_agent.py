from app.core.schemas import ActionPlan


def build_action_plan(member_name: str, stable_state: str, coordination: dict) -> ActionPlan:
    policy = coordination.get("policy", "normal_mode")
    situation = coordination.get("situation", "")
    disturbance_level = coordination.get("disturbance_level", "medium")

    if policy == "quiet_mode":
        msg = f"{member_name} 当前处于{stable_state}状态，建议保持安静，减少打扰。"
    elif policy == "delay_contact":
        msg = f"{member_name} 当前处于{stable_state}状态，建议稍后再联系。"
    elif policy == "ok_to_contact":
        msg = f"{member_name} 当前处于{stable_state}状态，可正常沟通。"
    else:
        msg = f"{member_name} 当前处于{stable_state}状态，请根据情况沟通。"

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