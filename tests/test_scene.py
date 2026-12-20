"""Nhịp chạy model, hủy kết quả cũ và hình học khuôn mặt."""

from concurrent.futures import Future
from dataclasses import replace
from unittest.mock import Mock, patch

import numpy as np
import pytest

from focuscam.detectors.observations import ObjectBox, Pose, Scene, Sighting
from focuscam.detectors.scene import SceneDetector, build_scene, with_face
from focuscam.settings import Settings


def test_sampling_and_expiry(config: Settings) -> None:
    """Tôn trọng N, không chồng việc và không tái sử dụng dự đoán quá hạn."""
    pose, hand, objects = Mock(), Mock(), Mock()
    pose.detect.return_value = ()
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
    pose.detect.return_value = (body,)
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


def test_crowd_models_only_when_needed(config: Settings) -> None:
    """Cờ tắt: bộ đông người nằm im; bật: chỉ nó chạy, nhịp không đổi."""
    cfg = replace(config.sensors, pose_every_n=3, hand_every_n=3, hand_idle_every_n=6)
    solo = Mock(), Mock()
    crowd = Mock(), Mock()
    for engine in (*solo, *crowd):
        engine.detect.return_value = ()
    sensor = SceneDetector(cfg, *solo, Mock(), Mock(), crowd=crowd)
    frame = np.zeros((4, 4, 3), dtype=np.uint8)

    def run(crowded: bool, start: int) -> tuple[int, int]:
        """Số lần gọi tích lũy của bộ cũ và bộ đông người."""
        sensor.crowded = crowded
        for i in range(start, start + 24):
            sensor.detect(frame, i * 33)
        return tuple(sum(m.detect.call_count for m in pair) for pair in (solo, crowd))

    assert run(False, 0) == (8 + 4, 0)
    assert run(True, 24) == (8 + 4, 8 + 4)
    assert run(False, 48) == (8 + 4 + 8 + 4, 8 + 4)
    sensor.close()
    for engine in (*solo, *crowd):
        engine.close.assert_called_once()


def test_crowded_without_second_pair_changes_nothing(config: Settings) -> None:
    """Không có bộ thứ hai thì cờ không có tác dụng."""
    pose, hand = Mock(), Mock()
    pose.detect.return_value = hand.detect.return_value = ()
    sensor = SceneDetector(config.sensors, pose, hand, Mock(), Mock())
    sensor.crowded = True
    sensor.detect(np.zeros((4, 4, 3), dtype=np.uint8), 0)
    assert pose.detect.call_count == 1


def test_close_reaches_every_model(config: Settings) -> None:
    """Một model lỗi khi đóng thì các model còn lại vẫn được đóng."""
    models = [Mock() for _ in range(5)]
    models[0].close.side_effect = RuntimeError("hỏng")
    sensor = SceneDetector(
        config.sensors, models[0], models[1], models[2], Mock(), (models[3], models[4])
    )
    with pytest.raises(RuntimeError):
        sensor.close()
    for model in models:
        model.close.assert_called_once()


def test_build_scene_closes_opened_models_on_failure(config: Settings) -> None:
    """Model thứ tư lỗi thì ba model đã mở được đóng."""
    opened = []

    def make(*_: object) -> Mock:
        if len(opened) == 3:
            raise RuntimeError("thiếu model")
        opened.append(Mock())
        return opened[-1]

    with (
        patch("focuscam.detectors.pose.PoseDetector", side_effect=make),
        patch("focuscam.detectors.hand.HandDetector", side_effect=make),
        patch("focuscam.detectors.object.ObjectDetector", side_effect=make),
        pytest.raises(RuntimeError),
    ):
        build_scene(config.sensors, config.primary_person)
    assert len(opened) == 3
    for model in opened:
        model.close.assert_called_once()
