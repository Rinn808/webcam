"""Hiệu chuẩn theo thời gian nhìn thấy mặt, độc lập với I/O."""

from dataclasses import dataclass
from math import isfinite
from statistics import median

from ..features.extractor import FrameFeatures
from ..settings import CalibrationSettings


@dataclass(frozen=True)
class Baseline:
    """Bốn trung vị mô tả trạng thái nhìn thẳng của người dùng."""

    yaw: float
    pitch: float
    ear: float
    mar: float


class Calibrator:
    """Chỉ cộng thời gian giữa các lần đo hợp lệ liên tiếp."""

    def __init__(self, config: CalibrationSettings) -> None:
        self.config = config
        self.restart()

    def restart(self) -> None:
        """Xóa mẫu tạm, bắt đầu lấy mốc cá nhân mới."""
        self.baseline: Baseline | None = None
        self._samples: list[tuple[float, float, float, float]] = []
        self._elapsed = 0.0
        self._last: float | None = None
        self.facing = True

    def interrupt(self) -> None:
        """Bỏ qua thời gian tạm nghỉ hoặc mất mặt."""
        self._last = None

    @property
    def progress(self) -> float:
        """Phần thời gian hiệu chuẩn đã quan sát được."""
        if self.baseline is not None:
            return 1.0
        return min(1.0, self._elapsed / self.config.duration_s)

    def update(self, features: FrameFeatures | None, now: float) -> Baseline | None:
        """Chỉ trả baseline một lần tại thời điểm hoàn tất để tránh ghi lặp."""
        if self.baseline is not None:
            return None
        if features is None:
            self.interrupt()
            return None
        row = (features.yaw, features.pitch, features.ear, features.mar)
        if not all(map(isfinite, row)):
            self.interrupt()
            return None
        # Lấy mốc lúc đang cúi thì sau đó nhìn thẳng lại bị coi là nhìn chỗ khác.
        self.facing = (
            abs(features.yaw) <= self.config.max_yaw_deg
            and abs(features.pitch) <= self.config.max_pitch_deg
        )
        if not self.facing:
            self.interrupt()
            return None
        if self._last is not None:
            if now <= self._last:
                return None
            if now - self._last <= self.config.max_gap_s:
                self._elapsed += now - self._last
        self._last = now
        self._samples.append(row)
        if self.progress < 1:
            return None
        columns = zip(*self._samples, strict=True)
        self.baseline = Baseline(*(median(col) for col in columns))
        self._samples.clear()
        return self.baseline
