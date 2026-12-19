"""Nhịp hàm: đều và chậm khi nhai, rối khi nói, như nhau ở 15 và 30 FPS."""

from dataclasses import replace

import numpy as np
import pytest
from mediapipe.tasks.python.vision.face_landmarker import Blendshapes

from focuscam.activity.states import Activity
from focuscam.evaluation import Second, describe_evaluation
from focuscam.features.mouth_motion import SHAPES, SPOKEN, MouthMotion, MouthWindow
from focuscam.storage.labels import TrueLabel

REST = 0.08


def face(neutral, jaw=0.0, mar=REST, shapes=None):
    """Mặt cao 300 px; jaw là phần chiều cao mà cằm hạ xuống."""
    line = ((640, 200), (640, 340), (640, 500 + 300 * jaw))
    values = shapes if shapes is not None else np.zeros(len(SHAPES))
    return replace(neutral, face_line=line, mar=mar, mouth_shapes=tuple(values))


def measure(config, neutral, fps, jaw, mar=lambda t: REST, shapes=lambda t: None):
    """Đưa tín hiệu qua cửa sổ trong 6 giây, trả số đo cuối."""
    window = MouthWindow(config.mouth)
    found = None
    for t in np.arange(0, 6, 1 / fps):
        found = window.update(face(neutral, jaw(t), mar(t), shapes(t)), REST, float(t))
    assert found is not None
    return found


def test_shape_names_match_mediapipe() -> None:
    """Thứ tự phải khớp cách FaceDetector sắp xếp, lệch một chỗ là sai hết."""
    parts = [b.name.lower().split("_") for b in Blendshapes]
    names = sorted(p[0] + "".join(w.title() for w in p[1:]) for p in parts)
    assert tuple(n for n in names if n.startswith(("jaw", "mouth"))) == SHAPES
    assert len(SPOKEN) == 8


def test_jaw_drop(neutral) -> None:
    """Không đổi khi mặt gần xa; tăng khi cằm hạ; tệp cũ không có."""
    shut, down = face(neutral), face(neutral, 0.1)
    assert shut.jaw_drop == pytest.approx(160 / 300)
    assert down.jaw_drop == pytest.approx(190 / 330)
    near = tuple((2 * x, 2 * y) for x, y in shut.face_line)
    assert replace(shut, face_line=near).jaw_drop == pytest.approx(shut.jaw_drop)
    assert neutral.jaw_drop is None


@pytest.mark.parametrize("fps", [15, 30])
@pytest.mark.parametrize("hz", [1.0, 1.7, 2.5])
def test_steady_chewing_with_closed_lips(config, neutral, fps, hz) -> None:
    """Hình sin có nhiễu: tìm đúng nhịp dù môi khép và đầu gật chậm."""
    rng = np.random.default_rng(1)

    def jaw(t):
        return 0.03 * np.sin(2 * np.pi * hz * t) + 0.01 * t + rng.normal(0, 0.003)

    found = measure(config, neutral, fps, jaw)
    assert found.rhythm_hz == pytest.approx(hz, rel=0.1)
    assert found.regularity > 0.85
    assert found.lips_closed_ratio == 1


@pytest.mark.parametrize("fps", [15, 30])
def test_random_jaw_has_no_rhythm(config, neutral, fps) -> None:
    """Trên 30 chuỗi ngẫu nhiên, độ đều luôn thấp hơn hẳn nhịp nhai."""
    rng = np.random.default_rng(2)
    scores = []
    for _ in range(30):
        # Mỗi âm tiết dài 0,1–0,3 giây, độ mở ngẫu nhiên.
        times = np.cumsum(np.concatenate(([0], rng.uniform(0.1, 0.3, 60))))
        opens = rng.uniform(0, 0.08, 61)
        found = measure(
            config, neutral, fps, lambda t, x=times, y=opens: np.interp(t, x, y)
        )
        scores.append(found.regularity)
    assert np.percentile(scores, 90) < 0.75
    assert np.median(scores) < 0.55


def test_still_jaw_is_not_chewing(config, neutral) -> None:
    """Chỉ có nhiễu của mốc mặt thì không báo nhịp hay môi khép khi nhai."""
    rng = np.random.default_rng(3)
    found = measure(config, neutral, 30, lambda t: rng.normal(0, 0.002))
    assert (found.lips_closed_ratio, found.rhythm_hz, found.regularity) == (0, 0, 0)


def test_lips_and_shapes(config, neutral) -> None:
    """Nói đổi khẩu hình và mở môi; nhai lệch trái phải."""

    def shapes(t, names):
        values = np.zeros(len(SHAPES))
        for i, name in enumerate(names):
            values[SHAPES.index(name)] = 0.3 + 0.3 * np.sin(5 * t + i * np.pi)
        return values

    def jaw(t):
        return 0.04 * np.sin(8 * t)

    spoken = ("mouthPucker", "mouthFunnel", "mouthStretchLeft", "mouthStretchRight")
    talk = measure(
        config, neutral, 30, jaw, lambda t: REST + 0.1, lambda t: shapes(t, spoken)
    )
    chew = measure(
        config,
        neutral,
        30,
        jaw,
        shapes=lambda t: shapes(t, ("mouthLeft", "mouthRight")),
    )
    assert talk.lips_closed_ratio == 0 and chew.lips_closed_ratio == 1
    assert talk.shape_variety > 0.1 and chew.shape_variety == 0
    assert chew.sway > 0.3 and talk.sway == 0


def test_window_needs_continuous_data(config, neutral) -> None:
    """Chưa đủ 3 giây, mất mặt, hụt quá lâu hoặc tệp cũ thì không có số."""
    window = MouthWindow(config.mouth)

    def feed(start, seconds, features=None):
        times = start + np.arange(round(seconds * 30) + 1) / 30
        return [window.update(features or face(neutral), REST, float(t)) for t in times]

    assert feed(0, 2.9)[-1] is None
    assert feed(3, 0.2)[-1] is not None
    assert feed(3.2 + config.mouth.gap_s + 0.1, 1)[-1] is None
    assert feed(5, 4)[-1] is not None
    assert window.update(None, REST, 9.1) is None
    assert feed(9.2, 1)[-1] is None
    assert feed(20, 4, neutral)[-1] is None
    assert feed(30, 4, replace(face(neutral), mouth_shapes=()))[-1] is None


def test_report_shows_mouth_numbers(config) -> None:
    """Trung vị và khoảng theo từng nhãn thật."""
    seconds = [
        Second(
            "a", TrueLabel.EATING, Activity.EATING, None, MouthMotion(1, hz, 1, 1, 0, 0)
        )
        for hz in (1.0, 1.5, 2.0)
    ]
    assert "| Ăn | 3 | 1 (1–1) | 1.5 (1.1–1.9) |" in describe_evaluation(
        seconds, config, "Mốc"
    )


@pytest.mark.parametrize(
    "change", [{"window_s": 1.0}, {"rate_hz": 15}, {"rhythm_min_hz": 7}, {"gap_s": 0}]
)
def test_bad_settings_are_refused(config, change) -> None:
    with pytest.raises(ValueError, match="mouth"):
        replace(config.mouth, **change)
