"""Kiểu dữ liệu và khoảng cách trong mặt phẳng ảnh."""

import numpy as np
from numpy.typing import NDArray

Points = NDArray[np.float64]
Pixel = tuple[int, int]
Rect = tuple[float, float, float, float]  # Tâm x, tâm y, rộng, cao


def distance(a: Points, b: Points) -> float:
    """Khoảng cách Euclid hai chiều."""
    return float(np.linalg.norm(a[:2] - b[:2]))


def rolled_rect(points: Points, roll: float) -> Rect | None:
    """Hộp sát nhất quanh các mốc khi nghiêng roll độ quanh tâm của chính nó."""
    if not np.isfinite(points).all():
        return None
    angle = np.radians(roll)
    axes = np.array([[np.cos(angle), np.sin(angle)], [-np.sin(angle), np.cos(angle)]])
    turned = points @ axes.T
    low, high = turned.min(axis=0), turned.max(axis=0)
    x, y = (low + high) / 2 @ axes
    width, height = high - low
    return float(x), float(y), float(width), float(height)
