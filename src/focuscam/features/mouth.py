"""Độ mở tương đối của miệng."""

import numpy as np

from .geometry import Points, distance

LIPS = [13, 14]  # Giữa môi trên và giữa môi dưới
MOUTH = [*LIPS, 78, 308]


def mouth_aspect_ratio(points: Points) -> float | None:
    """MAR bằng khoảng cách giữa hai môi chia cho chiều rộng miệng."""
    if len(points) <= max(MOUTH) or not np.isfinite(points[MOUTH, :2]).all():
        return None
    top, bottom, left, right = points[MOUTH, :2]
    width = distance(left, right)
    return distance(top, bottom) / width if width else None
