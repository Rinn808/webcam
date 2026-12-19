"""Đo mức dao động của độ mở miệng trên một cửa sổ đầy đủ."""

from collections.abc import Iterable
from math import isclose, sqrt

from ..intervals import TimeWindow
from .config import BehaviorSettings
from .smoothing import Hysteresis


def _swings_both_ways(values: Iterable[float], delta: float) -> bool:
    low, high = float("inf"), float("-inf")
    rising = falling = False
    for value in values:
        low, high = min(low, value), max(high, value)
        rising = rising or value - low >= delta
        falling = falling or high - value >= delta
        if rising and falling:
            return True
    return False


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
        swings = _swings_both_ways(
            (s.value for s in spans), self._config.talk_swing_delta
        )
        return self._gate.update(
            swings and self.deviation > self._config.talk_std_enter,
            self.deviation < self._config.talk_std_exit,
            now,
        )
