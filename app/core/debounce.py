from dataclasses import dataclass
from datetime import datetime, timedelta
from .schemas import State, StableState

@dataclass
class DebounceConfig:
    require_consecutive: int = 3
    min_hold_seconds: int = 180  # 3 min

class Debouncer:
    def __init__(self, cfg: DebounceConfig):
        self.cfg = cfg
        self._stable: StableState | None = None
        self._buffer: list[State] = []
        self._last_change_at: datetime | None = None

    def update(self, candidate: State, now: datetime) -> tuple[StableState, bool]:
        """
        returns (stable_state, changed)
        """
        if self._stable is None:
            self._stable = StableState(state=candidate, updated_at=now)
            self._last_change_at = now
            self._buffer = [candidate]
            return self._stable, True

        # Record candidate
        self._buffer.append(candidate)
        if len(self._buffer) > self.cfg.require_consecutive:
            self._buffer.pop(0)

        # Not enough consecutive samples yet
        if len(self._buffer) < self.cfg.require_consecutive:
            return self._stable, False

        # Switch only when consecutive samples agree
        if all(s == self._buffer[0] for s in self._buffer):
            next_state = self._buffer[0]
        else:
            return self._stable, False

        # Already the current stable state
        if next_state == self._stable.state:
            return self._stable, False

        # Min hold period (Sleeping can interrupt; here Sleeping can break the hold)
        elapsed = (now - (self._last_change_at or now)).total_seconds()
        if elapsed < self.cfg.min_hold_seconds and next_state != "Sleeping":
            return self._stable, False

        self._stable = StableState(state=next_state, updated_at=now)
        self._last_change_at = now
        return self._stable, True