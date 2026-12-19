"""Tích phân điểm thô và EMA theo giây, độc lập tần số khung hình."""

from math import expm1, log1p

from ..behavior.config import MAX_SCORE, ScoreSettings
from ..behavior.states import BehaviorState
from ..clock import Clock


def _clamp(value: float) -> float:
    return max(0.0, min(MAX_SCORE, value))


class FocusScorer:
    """Mỗi khoảng thời gian được tính cho trạng thái ở đầu khoảng."""

    def __init__(self, config: ScoreSettings, clock: Clock) -> None:
        self.config = config
        self.clock = clock
        self.raw_score = float(config.initial)
        self.display_score = self.raw_score
        self.interrupt()

    def interrupt(self) -> None:
        """Ngắt tính giờ, giữ điểm khi tạm dừng hoặc hiệu chuẩn lại."""
        self._last: float | None = None
        self._state: BehaviorState | None = None
        self._rate: float | None = None
        self._grace_until = 0.0

    def _step(self, seconds: float, rate: float) -> None:
        if seconds <= 0:
            return
        start = self.raw_score
        self.raw_score = _clamp(start + rate * seconds)
        if self.config.ema_alpha == 1:
            self.display_score = self.raw_score
            return
        # Nghiệm EMA liên tục khi điểm đích thay đổi tuyến tính.
        k = -log1p(-self.config.ema_alpha)
        weight = -expm1(-k * seconds)
        lag = self.display_score - start
        self.display_score = _clamp(
            start + lag * (1 - weight) + rate * (seconds - weight / k)
        )

    def _advance(self, start: float, end: float, state: BehaviorState) -> None:
        free = (
            max(0.0, min(end, self._grace_until) - start)
            if state == BehaviorState.LOOKING_AWAY
            else 0.0
        )
        self._step(free, 0.0)
        duration = end - start - free
        rate = self.config.rates[state] if self._rate is None else self._rate
        # Đoạn sau khi điểm chạm biên có đích EMA đứng yên.
        target = MAX_SCORE if rate > 0 else 0.0
        moving = min(duration, (target - self.raw_score) / rate) if rate else 0.0
        self._step(moving, rate)
        self._step(duration - moving, 0.0)

    def update(
        self,
        state: BehaviorState,
        now: float | None = None,
        *,
        away_since: float | None = None,
        rate: float | None = None,
    ) -> float:
        """Chốt đoạn trước và bắt đầu tính trạng thái mới tại mốc hiện tại."""
        now = self.clock.now() if now is None else now
        if self._last is not None and self._state is not None:
            if now < self._last:
                raise ValueError("Đồng hồ phải tăng đơn điệu")
            self._advance(self._last, now, self._state)
        if state == BehaviorState.LOOKING_AWAY and state != self._state:
            onset = now if away_since is None else min(away_since, now)
            self._grace_until = onset + self.config.grace_s
        self._state = state
        self._rate = rate
        self._last = now
        return self.display_score
