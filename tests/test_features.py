"""Kiểm tra tỉ lệ trên tọa độ pixel giả, không cần MediaPipe."""

import numpy as np
import pytest
from numpy.typing import NDArray

from focuscam.features.eye import eye_aspect_ratio, measure_eyes
from focuscam.features.mouth import mouth_aspect_ratio


def make_eyes() -> NDArray[np.float64]:
    """Hai mắt rộng 20 pixel, độ mở lần lượt là 6 và 4 pixel."""
    xy = np.zeros((478, 2))
    xy[[33, 160, 158, 133, 153, 144]] = [
        (0, 0),
        (5, -2),
        (15, -4),
        (20, 0),
        (15, 4),
        (5, 2),
    ]
    xy[[362, 385, 387, 263, 373, 380]] = [
        (40, 0),
        (45, -2),
        (55, -2),
        (60, 0),
        (55, 2),
        (45, 2),
    ]
    xy[468:473] = (5, 0)
    xy[473:478] = (45, 0)
    return xy


def test_ear_and_gaze() -> None:
    """Giữ đúng thứ tự mắt và hướng nhìn ngay cả khi xoay ảnh."""
    points = make_eyes()
    for xy in [points, points @ np.array([[0, -2], [2, 0]]) + 80]:
        eyes = measure_eyes(xy)
        assert eyes is not None
        assert eyes.left == pytest.approx(0.3)
        assert eyes.right == pytest.approx(0.2)
        assert eyes.average == pytest.approx(0.25)
        assert eyes.gaze_ratio == pytest.approx(0.25)


def test_missing_iris_and_degenerate_eye() -> None:
    """Thiếu mống mắt không làm mất EAR, bề rộng bằng 0 thì bỏ phép đo."""
    eyes = measure_eyes(make_eyes()[:468])
    assert eyes is not None and eyes.gaze_ratio is None
    assert eye_aspect_ratio(np.zeros((6, 2))) is None
    assert measure_eyes(np.zeros((478, 2))) is None


def test_mar() -> None:
    """Miệng rộng 50, mở 10, khép lại rồi mất mốc."""
    points = np.zeros((478, 2))
    points[[13, 14, 78, 308]] = [(25, 1), (25, 11), (0, 5), (50, 5)]
    assert mouth_aspect_ratio(points) == pytest.approx(0.2)
    points[14] = points[13]
    assert mouth_aspect_ratio(points) == 0.0
    points[308] = points[78]
    assert mouth_aspect_ratio(points) is None
