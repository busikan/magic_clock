"""
LLM-based state inference from fitness/Signal data.
Falls back to rule engine when API is unavailable.
"""

import json
from typing import Any

import httpx

from app.config import settings
from app.core.rule_engine import infer_candidate
from typing import cast

from app.core.schemas import Candidate, Signal, State

VALID_STATES = ["Sleeping", "Focused", "Exercising", "Commuting", "Relaxing", "Busy"]

STATE_INFERENCE_SYSTEM = """You are an assistant that infers a person's current state from wearable health and fitness data (Fitbit/Apple Watch style).
Use all provided fields to infer state. Output ONLY valid JSON. No extra text. No markdown.

Schema:
{
  "state": "Sleeping|Focused|Exercising|Commuting|Relaxing|Busy",
  "reason": "brief explanation"
}

States:
- Sleeping: sleeping (low heart_rate, sleep_phase set, low/zero steps, low stress)
- Focused: focused (home, low motion, mid heart_rate, low steps_delta)
- Exercising: exercising (high heart_rate, high steps, activity_type running/cycling, high calories)
- Commuting: commuting (location_tag Commuting, moving, moderate-high speed)
- Relaxing: relaxing at home (home, low-moderate activity, default home state)
- Busy: busy / occupied (generic high-engagement state)

Wearable fields you may see: heart_rate, heart_rate_zone (rest/fat_burn/cardio/peak), steps_delta_1min, steps_delta_10min, distance_km, activity_type (sleep/standing/walking/running/cycling), calories_burned_delta, sleep_phase (light/deep/rem or null), location_tag (Home/Commuting), speed_m_s, floors, stress_level (1-10), hrv_ms.
"""


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    l = text.find("{")
    r = text.rfind("}")
    if l != -1 and r != -1 and r > l:
        return json.loads(text[l : r + 1])
    raise ValueError("No valid JSON found in model output.")


def _llm_client_params():
    """Return (url, headers, model) for state inference: FLock when mode=flock and key set, else Z.AI."""
    if settings.mode == "flock" and settings.flock_api_key:
        return (
            f"{settings.flock_base_url.rstrip('/')}/chat/completions",
            {"x-litellm-api-key": settings.flock_api_key, "Content-Type": "application/json"},
            settings.flock_model,
        )
    if settings.zai_api_key:
        return (
            f"{settings.zai_base_url.rstrip('/')}/chat/completions",
            {"Authorization": f"Bearer {settings.zai_api_key}", "Content-Type": "application/json"},
            settings.zai_model,
        )
    return None, None, None


async def infer_state_with_llm(
    signal: Signal,
    raw_context: dict | None = None,
) -> Candidate:
    """
    Infer state from Signal using LLM (FLock when mode=flock, else Z.AI). Falls back to rule engine on failure.
    """
    url, headers, model = _llm_client_params()
    if not url or not headers or not model:
        return infer_candidate(signal)

    context_str = f"- bpm: {signal.bpm}\n- steps_delta_10min: {signal.steps_delta_10min}\n- location_tag: {signal.location_tag}"
    if raw_context:
        context_str += "\n\nWearable health/fitness data (full suite):\n"
        for k, v in raw_context.items():
            if v is not None:
                context_str += f"- {k}: {v}\n"

    user_prompt = f"""Fitness data:
{context_str}

Infer the person's current state using the data above. Return JSON with "state" and "reason"."""

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": STATE_INFERENCE_SYSTEM},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.1,
    }

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        content = data["choices"][0]["message"]["content"]
        result = _extract_json(content)
        state = result.get("state", "")
        reason = result.get("reason", "llm_inferred")
        if state not in VALID_STATES:
            return infer_candidate(signal)
        return Candidate(candidate_state=cast(State, state), reason_codes=[reason])
    except Exception:
        return infer_candidate(signal)
