"""Đặc trưng môi không phụ thuộc vị trí, khoảng cách và độ nghiêng đầu."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from ..features.geometry import Points
from ..features.mouth import mouth_aspect_ratio

# Viền ngoài rồi viền trong của môi trong lưới 478 điểm của MediaPipe.
LIP_POINTS = [
    *(61, 146, 91, 181, 84, 17, 314, 405, 321, 375),
    *(291, 409, 270, 269, 267, 0, 37, 39, 40, 185),
    *(78, 95, 88, 178, 87, 14, 317, 402, 318, 324),
    *(308, 415, 310, 311, 312, 13, 82, 81, 80, 191),
]
EYE_CORNERS = [33, 263]
LipVector = NDArray[np.float32]


@dataclass(frozen=True)
class LipFrame:
    """Đặc trưng môi tại một thời điểm."""

    time: float
    vector: LipVector


def lip_vector(points: Points, shapes: Sequence[float]) -> LipVector | None:
    """40 điểm môi đã chuẩn hóa, các blendshape vùng miệng và MAR."""
    if not shapes:
        return None
    mar = mouth_aspect_ratio(points)
    if mar is None or not np.isfinite(points[LIP_POINTS, :2]).all():
        return None
    left, right = points[EYE_CORNERS, :2]
    axis = right - left
    span = float(np.linalg.norm(axis))
    if not np.isfinite(span) or span == 0:
        return None
    cos, sin = axis / span
    lips = points[LIP_POINTS, :2]
    # Nhân với ma trận xoay ngược góc nghiêng của đường nối hai mắt.
    upright = (lips - lips.mean(axis=0)) @ np.array([[cos, -sin], [sin, cos]]) / span
    return np.concatenate((upright.ravel(), shapes, [mar])).astype(np.float32)


def motion(frames: Sequence[LipFrame], window_s: float) -> float:
    """Tốc độ trung bình của các điểm môi, lần khoảng cách hai mắt mỗi giây."""
    now = frames[-1]
    for old in reversed(frames):
        if now.time - old.time >= window_s:
            count = len(LIP_POINTS) * 2
            delta = (now.vector[:count] - old.vector[:count]).reshape(-1, 2)
            mean = float(np.linalg.norm(delta, axis=1).mean())
            return mean / (now.time - old.time)
    return 0.0


def resample(frames: Sequence[LipFrame], count: int) -> NDArray[np.float32]:
    """Nội suy theo thời gian về đúng count khung để FPS không ảnh hưởng."""
    times = np.array([f.time for f in frames])
    values = np.stack([f.vector for f in frames])
    at = np.linspace(times[0], times[-1], count)
    columns = [np.interp(at, times, column) for column in values.T]
    return np.stack(columns, axis=1).astype(np.float32)
