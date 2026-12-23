"""Khi nào được hỏi AI."""

from collections import deque

from .config import AiSettings

HOUR = 3600.0
AUTO = 0.8  # Phần lượt cho app tự hỏi; còn lại dành cho phím A
BURST = 0.1  # Phần lượt tự hỏi được dùng dồn khi luật phân vân liên tục


class Schedule:
    """Nhịp đều, một lượt ngay cho mỗi lần luật phân vân, và trần mỗi giờ."""

    def __init__(self, config: AiSettings) -> None:
        self._cfg = config
        self._rate = AUTO * config.max_per_hour / HOUR
        self._step = max(config.interval_s, 1 / self._rate)
        self._burst = max(1.0, BURST * config.max_per_hour)
        self._credit = self._burst  # Đầy dần theo giờ để không im cả đoạn cuối giờ
        self._credit_at: float | None = None
        self._calls: deque[float] = deque()
        self._next = 0.0
        self._doubt: float | None = None
        self._answered: float | None = None

    def due(self, now: float, unsure_since: float | None) -> bool:
        """Đến lượt tự hỏi thì True và tính luôn vào giới hạn."""
        if self._credit_at is None:
            self._credit_at, self._next = now, now + self._step
        earned = (now - self._credit_at) * self._rate
        self._credit = min(self._burst, self._credit + earned)
        self._credit_at = now
        self._doubt = unsure_since
        rested = not self._calls or now - self._calls[-1] >= self._cfg.min_gap_s
        asking = unsure_since is not None and unsure_since != self._answered
        if not (now >= self._next or (asking and rested)):
            return False
        if self._credit < 1 - 1e-6 or not self.take(now):
            return False
        self._credit -= 1
        return True

    def take(self, now: float) -> bool:
        """Dùng một lượt; False khi giờ này đã hết lượt."""
        while self._calls and now - self._calls[0] >= HOUR:
            self._calls.popleft()
        if len(self._calls) >= self._cfg.max_per_hour:
            return False
        self._calls.append(now)
        self._next = now + self._step
        self._answered = self._doubt
        return True
