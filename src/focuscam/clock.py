"""Nguồn thời gian duy nhất cho vòng lặp và điều khiển."""

import time
from typing import Protocol


class Clock(Protocol):
    """Cung cấp thời gian đơn điệu theo giây."""

    def now(self) -> float:
        """Lấy mốc hiện tại."""
        ...


class MonotonicClock:
    """Đồng hồ không bị thay đổi khi chỉnh giờ hệ thống."""

    def now(self) -> float:
        """Đọc thời gian từ đồng hồ đơn điệu của Python."""
        # time.monotonic của Python 3.11 trên Windows chỉ mịn đến 15 ms.
        return time.perf_counter()
