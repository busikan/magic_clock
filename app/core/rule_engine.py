from datetime import datetime
from .schemas import Signal, Candidate, State

# 优先级：梦乡 > 挥汗如雨 > 归途中 > 专注中 > 在家放松
PRIORITY = {
    "梦乡": 5,
    "挥汗如雨": 4,
    "归途中": 3,
    "专注中": 2,
    "在家放松": 1,
}

def infer_candidate(signal: Signal) -> Candidate:
    bpm = signal.bpm if signal.bpm is not None else -1
    steps = signal.steps_delta_10min if signal.steps_delta_10min is not None else -1
    loc = signal.location_tag

    hits: list[tuple[State, list[str]]] = []

    # 规则（你们后续可以替换为更严谨的阈值/时间段逻辑）
    if loc == "Commuting":
        hits.append(("归途中", ["COMMUTING"]))
    if bpm >= 120 or steps >= 120:
        hits.append(("挥汗如雨", ["HIGH_BPM_OR_STEPS"]))
    if bpm != -1 and bpm <= 60 and steps != -1 and steps <= 5:
        hits.append(("梦乡", ["LOW_BPM_LOW_STEPS"]))
    if loc == "Home" and steps != -1 and steps <= 10 and (60 <= bpm <= 90):
        hits.append(("专注中", ["HOME_LOW_MOTION_MID_BPM"]))
    if loc == "Home":
        hits.append(("在家放松", ["HOME_DEFAULT"]))

    # 冲突：取优先级最高
    best_state, best_reason = max(hits, key=lambda x: PRIORITY[x[0]])
    return Candidate(candidate_state=best_state, reason_codes=best_reason)