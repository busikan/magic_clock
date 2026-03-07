"""
Map trackpoint(s) from healthStats generator to Signal format.
"""

import random
from datetime import datetime
from typing import Literal

from app.core.schemas import Signal

LocationTag = Literal["Home", "Commuting", "Unknown"]

# BPM ranges by speed (m/s): sleep, standing, walking, running, cycling
SPEED_TO_BPM = [
    (0.0, 0.001, (45, 60)),   # sleep / no movement
    (0.0, 0.2, (55, 65)),     # standing
    (0.2, 2.0, (70, 95)),      # walking
    (2.0, 3.8, (120, 160)),    # running
    (3.8, 7.0, (95, 130)),    # cycling
]

# ~1 step per 0.75 m when walking; scale by speed
STEPS_PER_METER = 1.0 / 0.75


def _speed_to_bpm(speed: float) -> float:
    """Map speed (m/s) to approximate BPM."""
    for low, high, (bpm_min, bpm_max) in SPEED_TO_BPM:
        if low <= speed < high:
            return (bpm_min + bpm_max) / 2
    return 75.0


def _speed_to_bpm_with_variance(speed: float) -> float:
    """Map speed to BPM with slight variance for realism."""
    base = _speed_to_bpm(speed)
    return base + random.uniform(-5, 5)


def trackpoint_to_signal(pt: dict) -> Signal:
    """
    Convert a single trackpoint or health record to Signal.
    Uses heart_rate, steps_delta_10min, location_tag if present; else derives from speed.
    """
    speed = pt.get("speed", pt.get("speed_m_s", 0.0))
    time_str = pt.get("time", "")
    try:
        ts = datetime.fromisoformat(time_str.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        ts = datetime.now()
    bpm = pt.get("heart_rate")
    if bpm is None:
        bpm = round(_speed_to_bpm_with_variance(speed), 1)
    else:
        bpm = round(float(bpm), 1)
    steps_10min = pt.get("steps_delta_10min")
    if steps_10min is None:
        steps_10min = int(speed * 600 / 0.75) if speed > 0.1 else 0
    else:
        steps_10min = int(steps_10min)
    loc = pt.get("location_tag")
    if loc in ("Home", "Commuting", "Unknown"):
        location_tag = loc
    else:
        location_tag = "Commuting" if speed > 2.0 else "Home"
    return Signal(
        timestamp=ts,
        bpm=bpm,
        steps_delta_10min=steps_10min,
        location_tag=location_tag,
    )


def health_record_to_signal_and_context(record: dict) -> tuple[Signal, dict]:
    """
    Convert a health record (trackpoint with wearable fields) to Signal and raw_context for the LLM.
    Returns (Signal, raw_context) where raw_context is a subset of the record for inference.
    """
    sig = trackpoint_to_signal(record)
    # Build raw_context with wearable-style fields for the LLM (exclude raw GPS if desired)
    raw_context = {
        "heart_rate": record.get("heart_rate"),
        "heart_rate_zone": record.get("heart_rate_zone"),
        "steps_delta_1min": record.get("steps_delta_1min"),
        "steps_delta_10min": record.get("steps_delta_10min"),
        "distance_km": record.get("distance_km"),
        "activity_type": record.get("activity_type"),
        "calories_burned_delta": record.get("calories_burned_delta"),
        "sleep_phase": record.get("sleep_phase"),
        "location_tag": record.get("location_tag"),
        "speed_m_s": record.get("speed_m_s", record.get("speed")),
        "floors": record.get("floors"),
        "stress_level": record.get("stress_level"),
        "hrv_ms": record.get("hrv_ms"),
    }
    return sig, raw_context


def trackpoints_window_to_signal(pts: list[dict]) -> Signal:
    """
    Aggregate a window of trackpoints (e.g. last 10 min) into a Signal.
    Uses average speed, total distance for steps, and course variance for location.
    """
    if not pts:
        return Signal(timestamp=datetime.now(), location_tag="Unknown")
    if len(pts) == 1:
        return trackpoint_to_signal(pts[0])
    avg_speed = sum(p.get("speed", 0) for p in pts) / len(pts)
    total_dist = sum(p.get("speed", 0) for p in pts)  # 1 pt/sec, so dist ≈ sum(speed)
    courses = [p.get("course", 0) for p in pts]
    course_changes = sum(abs(courses[i] - courses[i - 1]) for i in range(1, len(courses)))
    time_str = pts[-1].get("time", "")
    try:
        ts = datetime.fromisoformat(time_str.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        ts = datetime.now()
    bpm = round(_speed_to_bpm_with_variance(avg_speed), 1)
    steps_10min = int(total_dist / 0.75)
    location_tag: LocationTag = (
        "Commuting" if avg_speed > 2.0 and course_changes > 30 else "Home"
    )
    return Signal(
        timestamp=ts,
        bpm=bpm,
        steps_delta_10min=steps_10min,
        location_tag=location_tag,
    )
