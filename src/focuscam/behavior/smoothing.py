"""Tách ngưỡng vào và thoát, biểu quyết theo thời lượng."""

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Generic, TypeVar

from ..activity.states import Activity, ActivityResult
from ..intervals import TimeWindow
from .states import BehaviorResult, BehaviorState

Result = TypeVar("Result", BehaviorResult, ActivityResult)
Key = BehaviorState | Activity


@dataclass
class Hysteresis:
    """Chờ đủ lâu để vào, chỉ nhả khi đi qua ngưỡng thoát."""

    hold_s: float
    since: float | None = field(default=None, init=False)
    active: bool = field(default=False, init=False)

    def reset(self) -> None:
        """Ngắt cả trạng thái đang đợi lẫn đã kích hoạt."""
        self.since = None
        self.active = False

    def elapsed(self, now: float) -> float:
        """Thời gian liên tục của tín hiệu hiện tại."""
        return 0.0 if self.since is None else now - self.since

    def update(self, enter: bool, leave: bool, now: float) -> bool:
        """Trả trạng thái sau khi áp dụng hai ngưỡng."""
        if leave or (not self.active and not enter):
            self.reset()
        elif not self.active:
            if self.since is None:
                self.since = now
            self.active = self.hold_s == 0 or self.elapsed(now) > self.hold_s
        return self.active


class MajorityVote(Generic[Result]):
    """Đổi trạng thái khi nó chiếm hơn nửa thời gian quan sát gần nhất."""

    def __init__(self, seconds: float) -> None:
        self._history = TimeWindow[Key](seconds)
        self._latest: dict[Key, Result] = {}
        self._winner: Key | None = None

    def reset(self) -> None:
        """Ngắt biểu quyết khi mất dữ liệu hoặc tạm nghỉ."""
        self._history.clear()
        self._latest.clear()
        self._winner = None

    def update(self, result: Result, now: float) -> Result:
        """Dùng lý do và mức tin cậy của chính trạng thái thắng."""
        self._latest[result.state] = result
        self._history.push(now, result.state)
        weights: dict[Key, float] = defaultdict(float)
        for span in self._history.spans(now):
            weights[span.value] += span.duration
        if not weights:
            self._winner = result.state
        else:
            leader = max(weights, key=weights.__getitem__)
            if (
                self._winner not in weights
                or weights[leader] > sum(weights.values()) / 2
            ):
                self._winner = leader
        return self._latest[self._winner]
