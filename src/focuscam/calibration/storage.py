"""Lưu bốn mốc cá nhân vào JSON cục bộ."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from ..files import atomic_write
from .session import Baseline


@dataclass(frozen=True)
class CalibrationStore:
    """Giữ bản cũ nếu lần hiệu chuẩn mới chưa hoàn tất."""

    path: Path

    def save(self, baseline: Baseline) -> None:
        """Ghi bốn số hữu hạn mà không lưu ảnh hoặc mốc khuôn mặt."""
        text = json.dumps(asdict(baseline), indent=2, allow_nan=False)
        atomic_write(self.path, (text + "\n").encode("utf-8"))
