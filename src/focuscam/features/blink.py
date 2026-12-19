"""Đếm chu kỳ nhắm–mở và đo phần thời gian nhắm mắt."""

from collections import deque
from math import inf

from ..behavior.config import BehaviorSettings
from ..intervals import TimeWindow

SECONDS_PER_MINUTE = 60.0


class BlinkTracker:
    """Theo dõi EAR tương đối trên các khoảng có dữ liệu mắt."""

    def __init__(self, config: BehaviorSettings) -> None:
        self.config = config
        # Giá trị là mốc bắt đầu nhắm, inf khi đang mở, None khi thiếu dữ liệu.
        self._states = TimeWindow[float](config.eye_window_s)
        self._blinks: deque[float] = deque()
        self._closed_at: float | None = None
        self._started: float | None = None
        self.perclos: float | None = None

    @property
    def blink_rate(self) -> float:
        """Số lần chớp trong cửa sổ trượt, quy đổi về một phút."""
        return len(self._blinks) * SECONDS_PER_MINUTE / self.config.eye_window_s

    def update(self, ratio: float | None, now: float) -> None:
        """Bỏ các lần nhắm quá lâu, quá ngắn hoặc bị gián đoạn."""
        cfg = self.config
        if self._started is None:
            self._started = now
        if ratio is None:
            self._closed_at = None
        elif self._closed_at is None:
            if ratio < cfg.ear_close_ratio:
                self._closed_at = now
        elif ratio > cfg.ear_open_ratio:
            duration = now - self._closed_at
            if cfg.blink_min_s <= duration <= cfg.blink_max_s:
                self._blinks.append(now)
            self._closed_at = None
        while self._blinks and self._blinks[0] <= now - cfg.eye_window_s:
            self._blinks.popleft()
        closed = inf if self._closed_at is None else self._closed_at
        self._states.push(now, None if ratio is None else closed)
        if now - self._started >= cfg.eye_window_s:
            self.perclos = self._perclos(now)

    def _perclos(self, now: float) -> float | None:
        spans = self._states.spans(now)
        observed = sum(s.duration for s in spans)
        if observed < self.config.perclos_min_valid_s:
            return None
        # Mỗi lần nhắm chỉ tính tối đa drowsy_s: nhắm lâu đã có luật riêng,
        # nếu cộng cả thì nhãn Buồn ngủ còn kéo dài gần một phút sau khi mở mắt.
        cap = self.config.drowsy_s
        closed = sum(
            max(0.0, min(s.end, s.value + cap) - max(s.start, s.value)) for s in spans
        )
        return closed / observed
