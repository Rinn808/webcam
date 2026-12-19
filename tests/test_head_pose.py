"""Dùng camera ảo chiếu sáu điểm có góc quay biết trước."""

from unittest.mock import patch

import cv2
import numpy as np
import pytest
from numpy.typing import NDArray

from focuscam.detectors.face import FaceDetection
from focuscam.features.extractor import FACE_LINE, FeatureExtractor
from focuscam.features.head_pose import MODEL_POINTS, HeadPose, estimate_head_pose
from focuscam.settings import Settings, load_settings


def project(yaw: float, pitch: float, roll: float) -> NDArray[np.float64]:
    """Chiếu theo Rz · Ry · Rx và ma trận nội tại 1280 × 720."""
    rx, ry, rz = [
        cv2.Rodrigues(axis * np.deg2rad(angle))[0]
        for axis, angle in zip(np.eye(3), (pitch, yaw, roll), strict=True)
    ]
    k = np.array([[1280.0, 0, 640], [0, 1280.0, 360], [0, 0, 1.0]])
    image, _ = cv2.projectPoints(
        MODEL_POINTS, rz @ ry @ rx, np.array([2.0, 1.0, 55.0]), k, None
    )
    points = np.zeros((478, 2))
    points[[1, 152, 33, 263, 61, 291]] = image.reshape(-1, 2)
    return points


@pytest.mark.parametrize("angles", [(0, 0, 0), (25, -12, 8), (-19, 20, -15)])
def test_known_rotation(angles: tuple[int, int, int]) -> None:
    """Tìm lại ba góc và gốc trục tại mũi với hai độ phân giải."""
    for scale in [1, 2]:
        points = project(*angles) * scale
        pose = estimate_head_pose(
            points, 1280 * scale, 720 * scale, load_settings().pose
        )
        assert pose is not None
        assert (pose.yaw, pose.pitch, pose.roll) == pytest.approx(angles, abs=0.01)
        assert pose.axes[0] == pytest.approx(points[1], abs=0.51)
        assert pose.error_ratio < 1e-5


def test_reject_unusable_points() -> None:
    """Không báo góc từ hình bị suy biến hay quá sai so với mẫu."""
    config = load_settings().pose
    points = project(0, 0, 0)
    points[152] += [400, 0]
    assert estimate_head_pose(points, 1280, 720, config) is None
    points[1, 0] = np.nan
    assert estimate_head_pose(points, 1280, 720, config) is None
    assert estimate_head_pose(np.zeros((478, 2)), 1280, 720, config) is None


def test_raw_jaw_numbers_are_kept(config: Settings) -> None:
    """Trán, mũi, cằm và hình dạng miệng đi vào bản ghi, đã làm tròn."""
    points = np.random.default_rng(0).uniform(600, 601, (478, 2))
    points[[33, 263]] = [[560, 300], [720, 300]]
    points[FACE_LINE] = [[640, 200], [640.123, 360], [640, 500.456]]
    pose = HeadPose(0, 0, 0, 0, (), ())
    with patch("focuscam.features.extractor.estimate_head_pose", return_value=pose):
        face = FaceDetection(points, 0, 0, 0, mouth_shapes=(0.123456, 0.5))
        found = FeatureExtractor(config.pose).extract(face, 1280, 720)
    assert found is not None and found.mouth_shapes == (0.1235, 0.5)
    assert found.face_line == ((640, 200), (640.12, 360), (640, 500.46))
