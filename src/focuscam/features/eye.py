"""Độ mở hai mắt và vị trí ngang tương đối của mống mắt."""

from dataclasses import dataclass

import numpy as np

from .geometry import Points, distance

LEFT = [33, 160, 158, 133, 153, 144]
RIGHT = [362, 385, 387, 263, 373, 380]
IRIS_END = 478


@dataclass(frozen=True)
class EyeMetrics:
    """Hai giá trị EAR theo thứ tự mốc trên ảnh và hướng nhìn tương đối."""

    left: float
    right: float
    gaze_ratio: float | None

    @property
    def average(self) -> float:
        """EAR trung bình hai mắt."""
        return (self.left + self.right) / 2


def eye_aspect_ratio(eye: Points) -> float | None:
    """Chia trung bình hai độ mở dọc cho khoảng cách hai khóe mắt."""
    if len(eye) != 6 or not np.isfinite(eye).all():
        return None
    a, b, c, d, e, f = eye
    width = distance(a, d)
    return (distance(b, f) + distance(c, e)) / (2 * width) if width else None


def _iris_position(eye: Points, iris: Points) -> float:
    # Tâm và 4 điểm biên cùng tham gia để giảm rung khi nhìn ngang.
    axis = eye[3] - eye[0]
    delta = iris.mean(axis=0) - eye[0]
    return float((delta @ axis) / (axis @ axis))


def measure_eyes(points: Points) -> EyeMetrics | None:
    """Chiếu tâm mống mắt lên trục hai khóe, bất kể độ nghiêng đầu."""
    if len(points) <= max(RIGHT):
        return None
    left, right = points[LEFT, :2], points[RIGHT, :2]
    a, b = eye_aspect_ratio(left), eye_aspect_ratio(right)
    if a is None or b is None:
        return None
    gaze = None
    if len(points) >= IRIS_END and np.isfinite(points[468:IRIS_END, :2]).all():
        x = _iris_position(left, points[468:473, :2])
        y = _iris_position(right, points[473:IRIS_END, :2])
        if 0 <= x <= 1 and 0 <= y <= 1:
            gaze = (x + y) / 2
    return EyeMetrics(a, b, gaze)
