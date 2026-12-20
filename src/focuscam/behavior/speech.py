"""Đo mức dao động của độ mở miệng trên một cửa sổ đầy đủ."""

from collections.abc import Iterable
from math import isclose, sqrt

from ..intervals import TimeWindow
from .config import BehaviorSettings
from .smoothing import Hysteresis


def _swings(values: Iterable[float], delta: float) -> int:
    """Số lần đổi chiều ít nhất delta: há là 1, há rồi khép là 2, há lại là 3."""
    low, high = float("inf"), float("-inf")
    count = 0
    opening: bool | None = None
    for value in values:
        low, high = min(low, value), max(high, value)
        if opening is not True and value - low >= delta:
            opening, high, count = True, value, count + 1
        elif opening is not False and high - value >= delta:
            opening, low, count = False, value, count + 1
    return count


class SpeechMotion:
    """Phân biệt một lần mở miệng với chuyển động lên xuống."""

    def __init__(self, config: BehaviorSettings) -> None:
        self._config = config
        self._window = TimeWindow[float](config.talk_window_s)
        self._gate = Hysteresis(0)
        self.deviation = 0.0

    def reset(self) -> None:
        """Bỏ chuyển động khi ngáp hoặc mất mốc."""
        self._window.clear()
        self._gate.reset()
        self.deviation = 0.0

    def update(self, delta: float, now: float) -> bool:
        """Tính độ lệch chuẩn ΔMAR có trọng số theo số giây."""
        self._window.push(now, delta)
        spans = self._window.spans(now)
        duration = sum(s.duration for s in spans)
        if not isclose(duration, self._config.talk_window_s):
            return False
        mean = sum(s.value * s.duration for s in spans) / duration
        variance = sum((s.value - mean) ** 2 * s.duration for s in spans) / duration
        self.deviation = sqrt(variance)
        swings = _swings((s.value for s in spans), self._config.talk_swing_delta)
        return self._gate.update(
            swings >= self._config.talk_swings
            and self.deviation > self._config.talk_std_enter,
            self.deviation < self._config.talk_std_exit,
            now,
        )
