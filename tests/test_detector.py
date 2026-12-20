"""Giả lập Tasks API, không cần webcam hay tải model."""

from collections.abc import Iterator
from types import SimpleNamespace
from unittest.mock import Mock, patch

import mediapipe as mp
import numpy as np
import pytest

from focuscam.detectors.face import FaceDetector
from focuscam.features.extractor import FeatureExtractor
from focuscam.settings import load_settings


@pytest.fixture
def engine() -> Iterator[Mock]:
    """Giả lập Face Landmarker ở ranh giới thư viện."""
    with (
        patch("focuscam.detectors.face.verify_model"),
        patch.object(mp.tasks.vision.FaceLandmarker, "create_from_options") as create,
    ):
        yield create


def test_video_timestamps_and_color(engine: Mock) -> None:
    """VIDEO phải nhận RGB, bật blendshape, timestamp luôn tăng."""
    detector = FaceDetector(load_settings().face)
    options = engine.call_args.args[0]
    assert options.running_mode == mp.tasks.vision.RunningMode.VIDEO
    assert options.output_face_blendshapes
    detect = engine.return_value.detect_for_video
    detect.return_value = SimpleNamespace(face_landmarks=[])
    image = np.full((480, 960, 3), [12, 34, 56], dtype=np.uint8)
    for t in [10, 10, 9, 20]:
        assert detector.detect(image, t) is None
    assert [c.args[1] for c in detect.call_args_list] == [10, 11, 12, 20]
    assert detect.call_args.args[0].numpy_view()[0, 0].tolist() == [56, 34, 12]
    assert FeatureExtractor(load_settings().pose).extract(None, 960, 480) is None
    detector.close()
    engine.return_value.close.assert_called_once()


def test_named_blendshapes_and_pixel_scale(engine: Mock) -> None:
    """Không phụ thuộc thứ tự blendshape, dùng kích cỡ trước khi thu nhỏ."""
    detector = FaceDetector(load_settings().face)
    scores = {
        "jawOpen": 0.5,
        "eyeBlinkRight": 0.8,
        "eyeBlinkLeft": 0.1,
        "mouthSmileLeft": 0.6,
        "mouthSmileRight": 0.8,
    }
    engine.return_value.detect_for_video.return_value = SimpleNamespace(
        face_landmarks=[[SimpleNamespace(x=0.25, y=0.5)] * 478],
        face_blendshapes=[
            [SimpleNamespace(category_name=k, score=v) for k, v in scores.items()]
        ],
    )
    face = detector.detect(np.zeros((720, 1280, 3), dtype=np.uint8), 1)
    assert face is not None
    assert face.points.shape == (478, 2)
    assert face.points[0].tolist() == [320, 360]
    assert (face.eye_blink_left, face.eye_blink_right, face.jaw_open) == (0.1, 0.8, 0.5)
    assert face.mouth_smile == pytest.approx(0.7)
    assert FeatureExtractor(load_settings().pose).extract(face, 1280, 720) is None
    detector.close()


def test_scanner_reads_every_face(engine: Mock) -> None:
    """Bộ quét xin nhiều mặt; detect_all trả hết, detect trả mặt đầu."""
    detector = FaceDetector(load_settings().face, 3)
    assert engine.call_args.args[0].num_faces == 3
    one = [SimpleNamespace(x=0.25, y=0.5)] * 478
    two = [SimpleNamespace(x=0.75, y=0.5)] * 478
    engine.return_value.detect_for_video.return_value = SimpleNamespace(
        face_landmarks=[one, two], face_blendshapes=[]
    )
    image = np.zeros((720, 1280, 3), dtype=np.uint8)
    faces = detector.detect_all(image, 1)
    assert [f.points[0].tolist() for f in faces] == [[320, 360], [960, 360]]
    first = detector.detect(image, 2)
    assert first is not None
    assert first.points[0].tolist() == [320, 360]
    detector.close()
