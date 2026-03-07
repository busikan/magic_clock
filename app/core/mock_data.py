from datetime import datetime, timedelta, timezone
import random
from .schemas import Signal

def generate_mock_signal(now: datetime) -> Signal:
    # Simple mock: randomly switch between three modes
    mode = random.choice(["focus", "sleep", "commute", "relax", "workout"])

    if mode == "sleep":
        return Signal(timestamp=now, bpm=random.uniform(45, 60), steps_delta_10min=0, location_tag="Home")
    if mode == "focus":
        return Signal(timestamp=now, bpm=random.uniform(60, 85), steps_delta_10min=random.randint(0, 10), location_tag="Home")
    if mode == "workout":
        return Signal(timestamp=now, bpm=random.uniform(120, 165), steps_delta_10min=random.randint(120, 300), location_tag="Home")
    if mode == "commute":
        return Signal(timestamp=now, bpm=random.uniform(75, 110), steps_delta_10min=random.randint(30, 120), location_tag="Commuting")
    return Signal(timestamp=now, bpm=random.uniform(55, 90), steps_delta_10min=random.randint(0, 30), location_tag="Home")