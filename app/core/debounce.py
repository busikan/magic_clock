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

        # 记录候选
        self._buffer.append(candidate)
        if len(self._buffer) > self.cfg.require_consecutive:
            self._buffer.pop(0)

        # 还没凑够连续次数
        if len(self._buffer) < self.cfg.require_consecutive:
            return self._stable, False

        # 连续一致才考虑切换
        if all(s == self._buffer[0] for s in self._buffer):
            next_state = self._buffer[0]
        else:
            return self._stable, False

        # 已经是当前 stable
        if next_state == self._stable.state:
            return self._stable, False

        # 最小持留期（梦乡允许打断？这里示例：梦乡可打断持留期）
        elapsed = (now - (self._last_change_at or now)).total_seconds()
        if elapsed < self.cfg.min_hold_seconds and next_state != "梦乡":
            return self._stable, False

        self._stable = StableState(state=next_state, updated_at=now)
        self._last_change_at = now
        return self._stable, True