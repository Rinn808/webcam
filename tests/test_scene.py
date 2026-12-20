"""Nhịp chạy model, hủy kết quả cũ và hình học khuôn mặt."""

from concurrent.futures import Future
from dataclasses import replace
from unittest.mock import Mock

import numpy as np
import pytest

from focuscam.detectors.observations import ObjectBox, Pose, Scene, Sighting
from focuscam.detectors.scene import SceneDetector, with_face
from focuscam.settings import Settings


def test_sampling_and_expiry(config: Settings) -> None:
    """Tôn trọng N, không chồng việc và không tái sử dụng dự đoán quá hạn."""
    pose, hand, objects = Mock(), Mock(), Mock()
    pose.detect.return_value = None
    hand.detect.return_value = ()
    cfg = replace(
        config.sensors,
        pose_every_n=2,
        hand_idle_every_n=4,
        object_interval_s=0.15,
        object_ttl_s=0.2,
    )
    pending = Future()
    worker = Mock()
    worker.submit.return_value = pending
    sensor = SceneDetector(cfg, pose, hand, objects, worker)
    frame = np.zeros((40, 40, 3), dtype=np.uint8)
    item = ObjectBox("book", 0.8, (0.0, 0.0, 1.0, 1.0))
    assert sensor.detect(frame, 0) == Sighting()
    pending.set_result((item,))
    seen = sensor.detect(frame, 30)
    assert seen.objects == (item,) and seen.objects_at == 0  # Mốc ảnh đã gửi đi
    assert worker.submit.call_count == 1
    future = Future()
    worker.submit.return_value = future
    expired = sensor.detect(frame, 201)
    assert expired.objects == () and expired.objects_at is None
    for i in range(3, 7):
        sensor.detect(frame, 200 + i * 20)
    assert worker.submit.call_count == 2
    assert pose.detect.call_count == 4 and hand.detect.call_count == 1
    sensor.reset()
    future.set_result((item,))
    assert sensor.detect(frame, 365).objects == ()
    sensor.close()
    for detector in (hand, pose, objects):
        detector.close.assert_called_once()


@pytest.mark.parametrize(
    ("wrist", "hands", "scale", "poses", "runs"),
    [
        (None, (), 1, 8, 4),  # Không thấy tay: dò thưa
        ((0.5, 0.9), (), 1, 8, 8),  # Cổ tay thấp vẫn cần cho WRITING
        (None, (Mock(),), 1, 8, 7),  # Pose bỏ sót cổ tay nhưng lần dò thấy tay
        ((0.5, 0.9), (), 2, 4, 4),  # Máy chậm: giãn gấp đôi
    ],
)
def test_hands_run_only_when_useful(
    config: Settings,
    wrist: tuple[float, float] | None,
    hands: tuple[Mock, ...],
    scale: int,
    poses: int,
    runs: int,
) -> None:
    """24 khung với nhịp 3 và 6."""
    cfg = replace(config.sensors, pose_every_n=3, hand_every_n=3, hand_idle_every_n=6)
    pose, hand = Mock(), Mock()
    body = Pose(None, (None, None), (None, None), (None, wrist))
    pose.detect.return_value = body
    hand.detect.return_value = hands
    sensor = SceneDetector(cfg, pose, hand, Mock(), Mock())
    sensor.scale = scale
    for i in range(24):
        seen = sensor.detect(np.zeros((4, 4, 3), dtype=np.uint8), i * 33)
    assert seen.poses == (body,) and seen.hands == hands
    assert (pose.detect.call_count, hand.detect.call_count) == (poses, runs)


def test_face_coordinates() -> None:
    """Khuôn mặt và tay dùng chung hệ tọa độ dù tỉ lệ ảnh khác nhau."""
    xy = np.full((478, 2), [300.0, 200.0])
    xy[13] = [320, 260]
    xy[14] = [320, 280]
    xy[1] = [400, 100]
    scene = with_face(Scene(), xy, 640, 400)
    assert scene.face_box == (300 / 640, 0.25, 400 / 640, 0.7)
    assert scene.mouth == (0.5, 0.675)
