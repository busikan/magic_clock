import json
from typing import Any, Dict

import httpx

from app.config import settings
from app.agents.base import Agent
from app.core.schemas import StableState, ActionPlan


SYSTEM_PROMPT = """You are an assistant that outputs ONLY valid JSON.
Return schema:
{
  "actions":[
    {
      "type":"notify",
      "channel":"telegram",
      "audience":"roommate",
      "message":"...",
      "priority":"normal",
      "window":null,
      "reason":null
    }
  ],
  "explanation":"...",
  "confidence":0.0
}
No extra text. No markdown. JSON only.
"""


def _fallback_plan(stable: StableState, reason: str) -> Dict[str, Any]:
    msg = stable.suggestion or f"Current state: {stable.state}."
    return {
        "actions": [{
            "type": "notify",
            "channel": "telegram",
            "audience": "roommate",
            "message": msg,
            "priority": "normal",
            "window": None,
            "reason": reason
        }],
        "explanation": f"(fallback) {reason}",
        "confidence": 0.35
    }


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


async def plan_with_zai(stable: StableState, history: str) -> Dict[str, Any]:
    """
    Calls Z.AI (GLM) to produce an ActionPlan-like JSON dict.
    history: your Memory.summarize(...) output, can be empty.
    """
    if not settings.zai_api_key:
        return _fallback_plan(stable, "missing ZAI_API_KEY")

    url = f"{settings.zai_base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.zai_api_key}",
        "Content-Type": "application/json",
    }

    user_prompt = f"""Context:
- state: {stable.state}
- suggestion(draft): {stable.suggestion or ""}
- history: {history}

Task:
Generate an action plan JSON following the schema.
"""

    payload = {
        "model": settings.zai_model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
    }

    try:
        async with httpx.AsyncClient(timeout=25) as client:
            print("Calling Z.AI...")
            print("URL:", url)
            print("MODEL:", settings.zai_model)

            resp = await client.post(url, headers=headers, json=payload)
            print("ZAI STATUS:", resp.status_code)
            print("ZAI RESP HEAD:", resp.text[:200])

            resp.raise_for_status()
            data = resp.json()

        content = data["choices"][0]["message"]["content"]
        plan = _extract_json(content)

        plan.setdefault("actions", [])
        plan.setdefault("explanation", "")
        plan.setdefault("confidence", 0.5)
        return plan

    except Exception as e:
        return _fallback_plan(stable, f"zai_call_failed: {repr(e)}")


class ZAIAdapter(Agent):
    """
    AgentRouter returns this adapter when mode != flock.
    """
    async def plan(self, stable: StableState, history: str) -> ActionPlan:
        d = await plan_with_zai(stable, history)
        return ActionPlan.model_validate(d)