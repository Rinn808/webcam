"""Đo hiệu năng từ thời gian thực tế giữa các khung hình."""

from collections import deque


class FPSCounter:
    """Tính FPS trung bình trong một cửa sổ trượt."""

    def __init__(self, window: int) -> None:
        self._times: deque[float] = deque(maxlen=window)

    def tick(self, now: float) -> float | None:
        """Nhận thời gian đơn điệu theo giây, chờ đủ hai mốc để trả FPS."""
        if not self._times or now > self._times[-1]:
            self._times.append(now)
        if len(self._times) < 2:
            return None
        elapsed = self._times[-1] - self._times[0]
        return (len(self._times) - 1) / elapsed

    def reset(self) -> None:
        """Bắt đầu đo lại sau thời gian tạm dừng."""
        self._times.clear()
