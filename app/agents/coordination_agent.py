import json
import httpx
from typing import Any, Dict

from app.config import settings


SYSTEM_PROMPT = """You are a coordination agent for a shared living environment.
You must analyze the user's stable state and determine the social coordination implication.

Return ONLY valid JSON in this schema:
{
  "situation": "...",
  "disturbance_level": "low|medium|high",
  "coordination_goal": "...",
  "policy": "quiet_mode|normal_mode|delay_contact|ok_to_contact"
}
"""


def _extract_json(text: str) -> Dict[str, Any]:
    text = text.strip()
    try:
        return json.loads(text)
    except Exception:
        pass

    l = text.find("{")
    r = text.rfind("}")
    if l != -1 and r != -1 and r > l:
        return json.loads(text[l:r+1])

    raise ValueError("No valid JSON found in model output.")


async def coordinate_with_zai(reasoning: Dict[str, Any]) -> Dict[str, Any]:
    if not settings.zai_api_key:
        return {
            "situation": f"Member is currently {reasoning.get('member_state', 'unknown')}.",
            "disturbance_level": "medium",
            "coordination_goal": "reduce interruption",
            "policy": "quiet_mode"
        }

    url = f"{settings.zai_base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.zai_api_key}",
        "Content-Type": "application/json",
    }

    user_prompt = f"""Reasoning context:
{json.dumps(reasoning, ensure_ascii=False)}

Task:
Infer the social coordination implication for a shared room / family / dorm environment.
"""

    payload = {
        "model": settings.zai_model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
    }

    async with httpx.AsyncClient(timeout=25) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    content = data["choices"][0]["message"]["content"]
    result = _extract_json(content)

    result.setdefault("situation", "")
    result.setdefault("disturbance_level", "medium")
    result.setdefault("coordination_goal", "reduce interruption")
    result.setdefault("policy", "quiet_mode")
    return result


async def coordinate_with_flock(reasoning: Dict[str, Any]) -> Dict[str, Any]:
    if not settings.flock_api_key:
        return {
            "situation": f"Member is currently {reasoning.get('member_state', 'unknown')}.",
            "disturbance_level": "medium",
            "coordination_goal": "reduce interruption",
            "policy": "quiet_mode",
        }

    url = f"{settings.flock_base_url.rstrip('/')}/chat/completions"
    headers = {
        "x-litellm-api-key": settings.flock_api_key,
        "Content-Type": "application/json",
    }

    user_prompt = f"""Reasoning context:
{json.dumps(reasoning, ensure_ascii=False)}

Task:
Infer the social coordination implication for a shared room / family / dorm environment.
"""

    payload = {
        "model": settings.flock_model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
    }

    async with httpx.AsyncClient(timeout=25) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    content = data["choices"][0]["message"]["content"]
    result = _extract_json(content)

    result.setdefault("situation", "")
    result.setdefault("disturbance_level", "medium")
    result.setdefault("coordination_goal", "reduce interruption")
    result.setdefault("policy", "quiet_mode")
    return result


async def coordinate(reasoning: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch to FLock or Z.AI based on settings.mode."""
    if settings.mode == "flock":
        return await coordinate_with_flock(reasoning)
    return await coordinate_with_zai(reasoning)