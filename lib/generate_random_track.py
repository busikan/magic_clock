#!/usr/bin/env python3
"""
Generate random GPS track JSON files with human-realistic movement statistics.
Outputs directly to healthStats/ folder. No converter required.
"""

import argparse
import json
import math
import random
from datetime import datetime, timedelta
from pathlib import Path

# Default output folder (magic_clock/healthStats)
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent.parent / "healthStats"

# Human movement statistics (m/s)
ACTIVITY_SPEEDS = {
    "standing": (0.0, 0.2),
    "walking": (0.8, 1.5),
    "running": (2.2, 3.5),
    "cycling": (3.5, 6.0),
    "sleep": (0.0, 0.0),
}

# Heart rate (bpm) ranges per activity for wearable-style output
ACTIVITY_HEART_RATE = {
    "standing": (55, 70),
    "walking": (70, 95),
    "running": (120, 165),
    "cycling": (95, 135),
    "sleep": (45, 60),
}

# Heart rate zones (Fitbit/Apple Watch style)
def _hr_zone(bpm: float) -> str:
    if bpm < 60:
        return "rest"
    if bpm < 100:
        return "fat_burn"
    if bpm < 140:
        return "cardio"
    return "peak"

SLEEP_PHASES = ("light", "deep", "rem")

# Approximate meters per degree at mid-latitudes (Wuhan ~30°N)
M_PER_DEG_LAT = 111_000
M_PER_DEG_LON = 96_000  # cos(30°) * 111000


def generate_trackpoint(
    prev_lon: float,
    prev_lat: float,
    prev_ele: float,
    prev_course: float,
    timestamp: datetime,
    activity: str,
    rng: random.Random,
) -> dict:
    """Generate a single trackpoint with realistic human movement and wearable-style health fields."""
    speed_min, speed_max = ACTIVITY_SPEEDS[activity]
    speed = rng.uniform(speed_min, speed_max)
    # Slight course drift when moving
    course_delta = rng.gauss(0, 8) if speed > 0.2 else rng.gauss(0, 2)
    course = (prev_course + course_delta) % 360
    # Elevation change: small, smooth
    ele_delta = rng.gauss(0, 0.15)
    ele = max(0, prev_ele + ele_delta)
    # Distance in 1 second
    dist_m = speed * 1.0
    # Convert to lat/lon delta (course: 0=North, 90=East)
    rad = math.radians(course)
    dlat = (dist_m / M_PER_DEG_LAT) * math.cos(rad)
    dlon = (dist_m / M_PER_DEG_LON) * math.sin(rad)
    lon = prev_lon + dlon
    lat = prev_lat + dlat
    # GPS accuracy (meters)
    h_acc = rng.uniform(2.0, 12.0)
    v_acc = rng.uniform(0.5, 5.0)

    # Wearable-style health fields (correlated with activity)
    hr_min, hr_max = ACTIVITY_HEART_RATE[activity]
    heart_rate = round(rng.uniform(hr_min, hr_max), 1)
    heart_rate_zone = _hr_zone(heart_rate)
    # Steps: ~1 step per 0.75 m when walking; scale by activity
    steps_per_sec = (speed / 0.75) if speed > 0.1 else 0
    steps_delta_1min = int(steps_per_sec * 60)
    steps_delta_10min = int(steps_per_sec * 600)
    distance_km = round(dist_m / 1000, 6)
    # Active calories: rough formula (kcal per second) from HR and movement
    rest_hr = 60
    calories_burned_delta = round(0.001 * (heart_rate - rest_hr) + 0.002 * speed, 4)
    calories_burned_delta = max(0, calories_burned_delta)
    location_tag = "Commuting" if speed > 2.0 else "Home"
    sleep_phase = None if activity != "sleep" else rng.choice(SLEEP_PHASES)
    # Optional realism
    floors = 1 if ele_delta > 2.0 else 0
    stress_level = round(rng.uniform(1, 10), 1)  # lower when sleep/rest
    if activity == "sleep":
        stress_level = round(rng.uniform(1, 3), 1)
    hrv_ms = round(rng.uniform(20, 100), 1) if activity in ("standing", "sleep") else None

    return {
        "lon": round(lon, 6),
        "lat": round(lat, 6),
        "ele": round(ele, 6),
        "time": timestamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "speed": round(speed, 6),
        "course": round(course, 6),
        "hAcc": round(h_acc, 6),
        "vAcc": round(v_acc, 6),
        "speed_m_s": round(speed, 6),
        "heart_rate": heart_rate,
        "heart_rate_zone": heart_rate_zone,
        "steps_delta_1min": steps_delta_1min,
        "steps_delta_10min": steps_delta_10min,
        "distance_km": distance_km,
        "activity_type": activity,
        "calories_burned_delta": calories_burned_delta,
        "sleep_phase": sleep_phase,
        "location_tag": location_tag,
        "floors": floors,
        "stress_level": stress_level,
        "hrv_ms": hrv_ms,
    }


def generate_track(
    duration_minutes: int,
    start_lon: float = 114.30,
    start_lat: float = 30.48,
    start_ele: float = 25.0,
    seed: int | None = None,
) -> dict:
    """Generate a full track with realistic activity segments."""
    rng = random.Random(seed)
    now = datetime.utcnow()
    start_time = now.replace(hour=now.hour, minute=now.minute, second=0, microsecond=0)
    # Activity mix: walking, standing, running, cycling, sleep (time-of-day: more sleep at night)
    hour = start_time.hour
    sleep_weight = 20 if 22 <= hour or hour < 6 else 5
    activity_weights = (
        ["walking"] * 50 + ["standing"] * 20 + ["running"] * 12 + ["cycling"] * 5 + ["sleep"] * sleep_weight
    )
    num_points = duration_minutes * 60  # 1 point per second
    trackpoints = []
    lon, lat, ele = start_lon, start_lat, start_ele
    course = rng.uniform(0, 360)
    current_activity = rng.choice(activity_weights)
    segment_remaining = rng.randint(30, 300)  # 30s to 5min per segment
    for i in range(num_points):
        ts = start_time + timedelta(seconds=i)
        segment_remaining -= 1
        if segment_remaining <= 0:
            current_activity = rng.choice(activity_weights)
            segment_remaining = rng.randint(30, 300)
        pt = generate_trackpoint(lon, lat, ele, course, ts, current_activity, rng)
        trackpoints.append(pt)
        lon, lat, ele = pt["lon"], pt["lat"], pt["ele"]
        course = pt["course"]
    return {
        "metadata": {
            "name": f"Generated track {start_time.strftime('%Y-%m-%d %H:%M')}",
            "time": start_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "duration_minutes": duration_minutes,
            "trackpoint_count": len(trackpoints),
        },
        "trackpoints": trackpoints,
    }


def generate_trackpoints_stream(
    duration_minutes: int = 60,
    interval_seconds: float = 1.0,
    start_lon: float = 114.30,
    start_lat: float = 30.48,
    start_ele: float = 25.0,
    seed: int | None = None,
):
    """
    Yield trackpoints one-by-one for real-time consumption by the app.
    Yields a dict per trackpoint at the given interval.
    """
    data = generate_track(duration_minutes, start_lon, start_lat, start_ele, seed)
    for pt in data["trackpoints"]:
        yield pt


def main():
    log_file = DEFAULT_OUTPUT_DIR / "generator_log.txt"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        log_file.write_text("", encoding="utf-8")
    except Exception:
        pass
    def log(msg: str):
        print(msg, flush=True)
        try:
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(msg + "\n")
        except Exception:
            pass
    log("Generating random GPS track JSON with human-realistic stats")
    parser = argparse.ArgumentParser(description="Generate random GPS track JSON with human-realistic stats")
    parser.add_argument("-d", "--duration", type=int, default=30, help="Duration in minutes (default: 30)")
    parser.add_argument("-o", "--output", type=str, default=None, help="Output file path (default: healthStats/random_track_<timestamp>.json)")
    parser.add_argument("--seed", type=int, default=None, help="Random seed for reproducibility")
    parser.add_argument("--output-dir", type=str, default=None, help="Output directory (default: healthStats)")
    args = parser.parse_args()
    output_dir = Path(args.output_dir) if args.output_dir else DEFAULT_OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)
    if args.output:
        out_path = Path(args.output)
    else:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_path = output_dir / f"random_track_{ts}.json"
    data = generate_track(args.duration, seed=args.seed)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    abs_path = out_path.resolve()
    log(f"Generated {len(data['trackpoints'])} trackpoints -> {abs_path}")


def _log(msg: str, log_path: Path | None = None) -> None:
    """Print and optionally append to a log file (so you can see output if terminal hides it)."""
    print(msg, flush=True)
    if log_path is not None:
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(msg + "\n")
        except Exception:
            pass


if __name__ == "__main__":
    import sys
    log_file = Path(__file__).resolve().parent.parent / "healthStats" / "generator_log.txt"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    _log(f"generate_random_track: starting (cwd={Path.cwd()})", log_file)
    try:
        sys.stdout.reconfigure(line_buffering=True)
        sys.stderr.reconfigure(line_buffering=True)
    except Exception:
        pass
    try:
        main()
        _log("generate_random_track: done", log_file)
    except Exception as e:
        _log(f"Error: {e}", log_file)
        print(f"Error: {e}", file=sys.stderr, flush=True)
        sys.exit(1)
