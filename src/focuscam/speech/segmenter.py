"""Gom các khung đang nói thành đoạn."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Segment:
    """Một đoạn đã chốt; cut là một phần của đoạn dài hơn max_s."""

    start: float
    end: float
    cut: bool


class Segmenter:
    """Mở khi có tín hiệu, chốt sau hold_s giây im hoặc khi dài quá max_s."""

    def __init__(
        self, pre_roll_s: float, hold_s: float, min_s: float, max_s: float
    ) -> None:
        self._pre_roll = pre_roll_s
        self._hold = hold_s
        self._min = min_s
        self._max = max_s
        self.reset()

    def reset(self) -> None:
        """Bỏ đoạn đang mở khi tạm dừng hoặc mất tín hiệu."""
        self._start: float | None = None
        self._last = 0.0
        self._cut = False
        self._floor = float("-inf")  # Phần đệm không lấn sang đoạn trước

    @property
    def active(self) -> bool:
        """Đang có đoạn mở."""
        return self._start is not None

    def skip_before(self, now: float) -> None:
        """Phần đệm của đoạn kế tiếp không lùi quá thời điểm này."""
        self._floor = now

    def update(self, active: bool, now: float, stop: bool = False) -> Segment | None:
        """Trả đoạn vừa chốt, hoặc None; stop chốt ngay, không chờ hold_s."""
        if active:
            if self._start is None:
                self._start = now
            self._last = now
        if self._start is None:
            return None
        full = now - self._start >= self._max
        if not (full or stop) and now - self._last <= self._hold:
            return None
        start, self._start = self._start, None
        cut, self._cut = self._cut or full, full
        begin = max(start - self._pre_roll, self._floor)
        self._floor = self._last
        # Phần cuối của đoạn dài được giữ dù ngắn để không mất chữ.
        if self._last - start < self._min and not cut:
            return None
        return Segment(begin, self._last, cut)
