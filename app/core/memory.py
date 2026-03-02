from collections import deque, Counter
from datetime import datetime, timedelta
from .schemas import StableState, HistorySummary, State

class Memory:
    def __init__(self, window_minutes: int = 60, max_events: int = 2000):
        self.window = timedelta(minutes=window_minutes)
        self.events: deque[tuple[datetime, State]] = deque(maxlen=max_events)

    def add(self, st: StableState):
        self.events.append((st.updated_at, st.state))
        self._trim(st.updated_at)

    def _trim(self, now: datetime):
        while self.events and (now - self.events[0][0]) > self.window:
            self.events.popleft()

    def summarize(self, now: datetime) -> HistorySummary:
        self._trim(now)
        counts = Counter([s for _, s in self.events])
        last_states = [s for _, s in list(self.events)[-10:]]
        return HistorySummary(counts=dict(counts), last_states=last_states)