"""Nhận diện thân trên bằng Pose Landmarker Lite."""

from typing import Any

from ..activity.config import SensorSettings
from ..model import POSE_SHA256
from .base import Frame
from .landmarker import VideoLandmarker
from .observations import Point, Pose


class PoseDetector(VideoLandmarker):
    """Giữ lại mũi, hai vai, khuỷu tay và cổ tay đủ rõ."""

    def __init__(self, config: SensorSettings, count: int = 1) -> None:
        super().__init__(config, config.pose_path, POSE_SHA256, "pose", count)
        self._min = config.min_visibility

    def detect(self, frame: Frame, timestamp_ms: int) -> tuple[Pose, ...]:
        """Không dùng mốc bị che khuất; bỏ dáng không còn mốc nào."""
        poses = (
            self._pose(group) for group in self._run(frame, timestamp_ms).pose_landmarks
        )
        return tuple(pose for pose in poses if pose is not None)

    def _pose(self, group: list[Any]) -> Pose | None:
        """Dáng của một người, hoặc None nếu không mốc nào đủ rõ."""

        def point(i: int) -> Point | None:
            """Chỉ lấy mốc có mặt trong ảnh và đủ độ tin cậy."""
            p = group[i]
            if min(p.visibility or 0.0, p.presence or 0.0) < self._min:
                return None
            return (p.x, p.y) if 0 <= p.x <= 1 and 0 <= p.y <= 1 else None

        pose = Pose(
            point(0),
            (point(11), point(12)),
            (point(13), point(14)),
            (point(15), point(16)),
        )
        if any((pose.nose, *pose.shoulders, *pose.elbows, *pose.wrists)):
            return pose
        return None
