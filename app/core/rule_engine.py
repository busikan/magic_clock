from datetime import datetime
from .schemas import Signal, Candidate, State

# Priority: Sleeping > Exercising > Commuting > Focused > Relaxing
PRIORITY = {
    "Sleeping": 5,
    "Exercising": 4,
    "Commuting": 3,
    "Focused": 2,
    "Relaxing": 1,
    "Busy": 2,
}

def infer_candidate(signal: Signal) -> Candidate:
    bpm = signal.bpm if signal.bpm is not None else -1
    steps = signal.steps_delta_10min if signal.steps_delta_10min is not None else -1
    loc = signal.location_tag

    hits: list[tuple[State, list[str]]] = []

    # Rules (can be replaced with stricter thresholds / time windows)
    if loc == "Commuting":
        hits.append(("Commuting", ["COMMUTING"]))
    if bpm >= 120 or steps >= 120:
        hits.append(("Exercising", ["HIGH_BPM_OR_STEPS"]))
    if bpm != -1 and bpm <= 60 and steps != -1 and steps <= 5:
        hits.append(("Sleeping", ["LOW_BPM_LOW_STEPS"]))
    if loc == "Home" and steps != -1 and steps <= 10 and (60 <= bpm <= 90):
        hits.append(("Focused", ["HOME_LOW_MOTION_MID_BPM"]))
    if loc == "Home":
        hits.append(("Relaxing", ["HOME_DEFAULT"]))

    # On conflict: take highest priority
    best_state, best_reason = max(hits, key=lambda x: PRIORITY[x[0]])
    return Candidate(candidate_state=best_state, reason_codes=best_reason)