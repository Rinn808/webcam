"""Giao diện dùng chung cho các bộ phát hiện."""

from typing import Protocol, TypeVar

import numpy as np
from numpy.typing import NDArray

Frame = NDArray[np.uint8]
T = TypeVar("T", covariant=True)


class Detector(Protocol[T]):
    """Bộ phát hiện đồng bộ, không giữ lại khung hình của người dùng."""

    def detect(self, frame: Frame, timestamp_ms: int) -> T | None:
        """Trả kết quả khi có đủ dữ kiện."""
        ...

    def close(self) -> None:
        """Giải phóng tài nguyên suy luận."""
        ...
