from pydantic import BaseModel, Field
from typing import Literal, Optional, List, Dict
from datetime import datetime

LocationTag = Literal["Home", "Commuting", "Unknown"]

State = Literal["Sleeping", "Focused", "Exercising", "Commuting", "Relaxing", "Busy"]

class Signal(BaseModel):
    timestamp: datetime
    bpm: Optional[float] = None
    steps_delta_10min: Optional[int] = None
    location_tag: LocationTag = "Unknown"

class Candidate(BaseModel):
    candidate_state: State
    reason_codes: List[str] = Field(default_factory=list)

class StableState(BaseModel):
    state: State
    updated_at: datetime
    suggestion: str = ""
    stale: bool = False

class HistorySummary(BaseModel):
    # Simplified: state counts over recent window
    counts: Dict[State, int] = Field(default_factory=dict)
    last_states: List[State] = Field(default_factory=list)

# ---- Agent Action Plan ----
Audience = Literal["roommate", "family", "self"]
Channel = Literal["telegram", "web", "whatsapp"]

class Action(BaseModel):
    type: Literal["notify", "suggest_time_window"]
    channel: Optional[Channel] = None
    audience: Optional[Audience] = None
    message: Optional[str] = None
    priority: Optional[Literal["low", "normal", "high"]] = "normal"
    window: Optional[Dict[str, str]] = None  # {"start":"19:00","end":"19:30"}
    reason: Optional[str] = None

class ActionPlan(BaseModel):
    actions: List[Action] = Field(default_factory=list)
    explanation: str = ""
    confidence: float = 0.0