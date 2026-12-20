"""Dò nhiều tay trên video, trước bước đo chuyển động."""

from ..activity.config import SensorSettings
from ..model import HAND_SHA256
from .base import Frame
from .landmarker import VideoLandmarker
from .observations import Hand


class HandDetector(VideoLandmarker):
    """MediaPipe Hand Landmarker dùng tọa độ chuẩn hóa."""

    def __init__(self, config: SensorSettings, count: int = 2) -> None:
        super().__init__(config, config.hand_path, HAND_SHA256, "hand", count)

    def detect(self, frame: Frame, timestamp_ms: int) -> tuple[Hand, ...]:
        """Lấy các mốc lòng bàn tay và ngón tay trên ảnh."""
        groups = self._run(frame, timestamp_ms).hand_landmarks
        return tuple(Hand(tuple((p.x, p.y) for p in group)) for group in groups)
