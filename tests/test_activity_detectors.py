"""Giả lập MediaPipe Tasks và YOLO, không cần file model hoặc camera."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

import mediapipe as mp
import numpy as np
import pytest

from focuscam.detectors.hand import HandDetector
from focuscam.detectors.object import ObjectDetector, decode, letterbox
from focuscam.detectors.pose import PoseDetector
from focuscam.settings import Settings


def _mark(i: int, visibility: float = 1.0) -> SimpleNamespace:
    return SimpleNamespace(
        x=i / 100, y=i / 50, visibility=visibility, presence=visibility
    )


@pytest.mark.parametrize("kind", ["pose", "hand"])
def test_mp_landmarkers(config: Settings, kind: str) -> None:
    """Đúng mốc, ngưỡng hiển thị và VIDEO với timestamp tăng."""
    pose = kind == "pose"
    api = mp.tasks.vision.PoseLandmarker if pose else mp.tasks.vision.HandLandmarker
    points = [_mark(i, 0.1 if i == 16 else 1.0) for i in range(33)]
    result = SimpleNamespace(pose_landmarks=[points], hand_landmarks=[points[:21]])
    with (
        patch("focuscam.detectors.landmarker.verify_model"),
        patch.object(api, "create_from_options") as create,
    ):
        create.return_value.detect_for_video.return_value = result
        detector = (PoseDetector if pose else HandDetector)(config.sensors)
        assert (
            create.call_args.args[0].running_mode == mp.tasks.vision.RunningMode.VIDEO
        )
        frame = np.zeros((50, 70, 3), dtype=np.uint8)
        detector.detect(frame, 10)
        data = detector.detect(frame, 10)
        assert create.return_value.detect_for_video.call_args.args[1] == 11
        if pose:
            (data,) = data
            assert data.nose == (0.0, 0.0) and data.shoulders[0] == (0.11, 0.22)
            assert data.elbows[1] == (0.14, 0.28) and data.wrists[1] is None
        else:
            assert len(data[0].points) == 21 and data[0].points[8] == (0.08, 0.16)
        detector.close()
        create.return_value.close.assert_called_once()


def test_yolo_geometry_and_nms(config: Settings) -> None:
    """Bỏ viền đệm YOLO, lọc lớp và khử box lặp theo từng lớp."""
    frame = np.zeros((360, 640, 3), dtype=np.uint8)
    tensor, transform = letterbox(frame, config.sensors)
    assert tensor.shape == (1, 3, 320, 512)
    preds = np.zeros((1, 84, 5), dtype=np.float32)
    preds[0, :4, :] = np.array([[256, 160, 128, 144]]).T
    for i, (category, confidence) in enumerate(
        [(67, 0.92), (67, 0.7), (41, 0.82), (1, 0.9), (67, 0.01)]
    ):
        preds[0, 4 + category, i] = confidence
    objects = decode(preds, transform, config.sensors, {67: "cell phone", 41: "cup"})
    assert {o.label for o in objects} == {"cell phone", "cup"}
    assert len(objects) == 2
    assert objects[0].box == pytest.approx((0.375, 0.25, 0.625, 0.75))


def test_object_detector_offline(config: Settings) -> None:
    """Phiên ONNX dùng model trên đĩa, không tự tải ảnh hoặc trọng số."""
    session = Mock()
    session.get_modelmeta.return_value.custom_metadata_map = {
        "names": "{0:'person', 73:'book'}"
    }
    session.run.return_value = [np.zeros((1, 84, 10), dtype=np.float32)]
    with (
        patch("focuscam.detectors.object.verify_model"),
        patch("onnxruntime.InferenceSession", return_value=session),
    ):
        detector = ObjectDetector(config.sensors)
        assert detector.detect(np.zeros((50, 70, 3), dtype=np.uint8), 0) == ()
        detector.close()


def test_two_poses(config: Settings) -> None:
    """Trả mọi dáng có mốc đủ rõ, bỏ dáng không còn mốc nào; xin 2 dáng, 4 tay."""
    seen = [_mark(i) for i in range(33)]
    faint = [_mark(i, 0.1) for i in range(33)]
    result = SimpleNamespace(
        pose_landmarks=[seen, faint, seen], hand_landmarks=[[_mark(0)] * 21] * 4
    )
    pose_api, hand_api = mp.tasks.vision.PoseLandmarker, mp.tasks.vision.HandLandmarker
    with (
        patch("focuscam.detectors.landmarker.verify_model"),
        patch.object(pose_api, "create_from_options") as pose_create,
        patch.object(hand_api, "create_from_options") as hand_create,
    ):
        pose_create.return_value.detect_for_video.return_value = result
        pose = PoseDetector(config.sensors, 2)
        assert pose_create.call_args.args[0].num_poses == 2
        assert len(pose.detect(np.zeros((50, 70, 3), dtype=np.uint8), 0)) == 2
        HandDetector(config.sensors, 4)
        assert hand_create.call_args.args[0].num_hands == 4
        PoseDetector(config.sensors)
        HandDetector(config.sensors)
        assert pose_create.call_args.args[0].num_poses == 1
        assert hand_create.call_args.args[0].num_hands == 2
