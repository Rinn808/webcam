"""Cửa sổ trượt cho tín hiệu được giữ tới lần đo kế tiếp."""

from collections import deque
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class Span(Generic[T]):
    """Một giá trị trong khoảng [start, end), đơn vị giây."""

    start: float
    end: float
    value: T

    @property
    def duration(self) -> float:
        """Độ dài khoảng thời gian."""
        return self.end - self.start


class TimeWindow(Generic[T]):
    """Chỉ lưu những lúc tín hiệu thay đổi và cắt biên theo giây."""

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds
        self._changes: deque[tuple[float, T | None]] = deque()

    def clear(self) -> None:
        """Bỏ lịch sử khi bắt đầu chuỗi đo mới."""
        self._changes.clear()

    def _trim(self, now: float) -> None:
        while len(self._changes) > 1 and self._changes[1][0] <= now - self.seconds:
            self._changes.popleft()

    def push(self, now: float, value: T | None) -> None:
        """Ghi chuyển tiếp. None tạo khoảng trống trong dữ liệu."""
        self._trim(now)
        if self._changes and self._changes[-1][0] == now:
            self._changes.pop()
        if not self._changes or self._changes[-1][1] != value:
            self._changes.append((now, value))

    def spans(self, now: float) -> tuple[Span[T], ...]:
        """Lấy các khoảng có dữ liệu, từ cũ đến mới."""
        self._trim(now)
        end = now
        history = []
        for timestamp, value in reversed(self._changes):
            start = max(now - self.seconds, timestamp)
            if value is not None and start < end:
                history.append(Span(start, end, value))
            end = start
        return tuple(reversed(history))
