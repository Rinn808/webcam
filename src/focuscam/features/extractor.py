"""Gom các phép đo cùng khung hình, không suy đoán hành vi."""

from __future__ import annotations

from dataclasses import dataclass
from math import dist
from typing import TYPE_CHECKING

from ..settings import PoseSettings
from .eye import measure_eyes
from .geometry import Pixel, Rect, rolled_rect
from .head_pose import INDICES, estimate_head_pose
from .mouth import mouth_aspect_ratio

if TYPE_CHECKING:
    from ..detectors.face import FaceDetection

FACE_LINE = [10, 1, 152]  # Đỉnh trán, chóp mũi, cằm


@dataclass(frozen=True)
class FrameFeatures:
    """Đặc trưng hợp lệ của một khung hình, không chứa ảnh."""

    yaw: float
    pitch: float
    roll: float
    ear: float
    mar: float
    ear_left: float
    ear_right: float
    gaze_ratio: float | None
    eye_blink_left: float | None
    eye_blink_right: float | None
    jaw_open: float | None
    error_ratio: float
    axes: tuple[Pixel, ...]
    markers: tuple[Pixel, ...]
    mouth_smile: float | None = None
    cube: tuple[Pixel, ...] = ()  # Mặt trước rồi mặt sau, mỗi mặt đi một vòng
    rolled: Rect | None = None  # Hộp quanh mặt, nghiêng theo roll
    # Số thô để đo cử động hàm; ghi vào tệp nên làm tròn cho gọn.
    mouth_shapes: tuple[float, ...] = ()  # Các hệ số jaw*, mouth* theo thứ tự chữ cái
    face_line: tuple[tuple[float, float], ...] = ()  # Đỉnh trán, mũi, cằm, pixel

    @property
    def jaw_drop(self) -> float | None:
        """Mũi đến cằm chia chiều cao mặt; thấy hàm cử động cả khi môi khép."""
        if not self.face_line:
            return None  # Bản ghi cũ
        top, nose, chin = self.face_line
        height = dist(top, chin)
        return dist(nose, chin) / height if height else None


@dataclass(frozen=True)
class FeatureExtractor:
    """Tính các chỉ số từ một khuôn mặt đã quy đổi sang pixel."""

    config: PoseSettings

    def extract(
        self, face: FaceDetection | None, width: int, height: int
    ) -> FrameFeatures | None:
        """Loại khung thiếu mặt, thiếu mốc hoặc không khớp tư thế."""
        if face is None:
            return None
        xy = face.points
        eyes = measure_eyes(xy)
        mar = mouth_aspect_ratio(xy)
        pose = estimate_head_pose(xy, width, height, self.config)
        if eyes is None or mar is None or pose is None:
            return None
        markers = tuple((round(x), round(y)) for x, y in xy[INDICES])
        return FrameFeatures(
            yaw=pose.yaw,
            pitch=pose.pitch,
            roll=pose.roll,
            ear=eyes.average,
            mar=mar,
            ear_left=eyes.left,
            ear_right=eyes.right,
            gaze_ratio=eyes.gaze_ratio,
            eye_blink_left=face.eye_blink_left,
            eye_blink_right=face.eye_blink_right,
            jaw_open=face.jaw_open,
            error_ratio=pose.error_ratio,
            axes=pose.axes,
            markers=markers,
            mouth_smile=face.mouth_smile,
            cube=pose.cube,
            rolled=rolled_rect(xy, pose.roll),
            mouth_shapes=tuple(round(v, 4) for v in face.mouth_shapes),
            face_line=tuple(
                (round(float(x), 2), round(float(y), 2)) for x, y in xy[FACE_LINE]
            ),
        )
