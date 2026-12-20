"""Các chuỗi đo có nhịp lấy mẫu khác nhau, không dùng webcam."""

from dataclasses import replace

import pytest
from conftest import FakeClock

from focuscam.behavior.classifier import RuleBasedClassifier
from focuscam.behavior.states import BehaviorState as S
from focuscam.calibration.session import Baseline
from focuscam.features.extractor import FrameFeatures
from focuscam.settings import Settings


def test_jitter_on_one_mouth_opening_is_not_speech(
    rules: RuleBasedClassifier, neutral: FrameFeatures, clock: FakeClock
) -> None:
    """Mở miệng một lần với nhiễu mốc nhỏ không đủ để kết luận nói."""
    for i, mar in enumerate([0.08, 0.081, 0.079, 0.08, 0.35, 0.351, 0.349, 0.35, 0.35]):
        clock.seconds = i * 0.25
        result = rules.predict(replace(neutral, mar=mar), clock.now())
    assert result.state != S.TALKING


@pytest.fixture
def rules(config: Settings, baseline: Baseline) -> RuleBasedClassifier:
    """Mỗi ca có các bộ đếm riêng."""
    return RuleBasedClassifier(config.behavior, baseline)


def test_focused_uses_personal_baseline(
    rules: RuleBasedClassifier, neutral: FrameFeatures, clock: FakeClock
) -> None:
    """Yaw tuyệt đối 30 độ nhưng chỉ lệch 18 độ so với mốc cá nhân."""
    for t in [0.0, 1.1, 3.5]:
        out = rules.predict(replace(neutral, yaw=30), clock.advance(t))
        assert out.state == S.FOCUSED and 0 < out.confidence <= 1 and out.reasons


@pytest.mark.parametrize(
    ("field", "offset", "seconds", "expected"),
    [
        ("yaw", 32.0, 2.0, S.LOOKING_AWAY),
        ("pitch", -23.0, 2.0, S.LOOKING_AWAY),
        ("ear", -0.24, 1.5, S.DROWSY),
        ("mar", 0.5, 1.0, S.YAWNING),
    ],
)
@pytest.mark.parametrize("fps", [5, 30])
def test_sustained_rules(
    rules: RuleBasedClassifier,
    neutral: FrameFeatures,
    field: str,
    offset: float,
    seconds: float,
    expected: S,
    fps: int,
    clock: FakeClock,
) -> None:
    """Giữ cùng thời lượng ở hai tốc độ khung hình."""
    sample = replace(neutral, **{field: getattr(neutral, field) + offset})
    for i in range(int(seconds * fps) + 1):
        clock.seconds = i / fps
        assert rules.predict(sample, clock.now()).state != expected
    clock.seconds = seconds
    out = rules.predict(sample, clock.advance(0.01))
    assert out.state == expected and out.reasons and 0 < out.confidence <= 1


def test_missing_and_invalid_differ(
    rules: RuleBasedClassifier, clock: FakeClock, neutral: FrameFeatures
) -> None:
    """Khuôn mặt không đo được phải ngắt bộ đếm vắng mặt."""
    assert rules.predict(None, clock.now()).state == S.UNKNOWN
    assert rules.predict(None, clock.advance(3)).state == S.UNKNOWN
    assert rules.predict(None, clock.advance(0.1)).state == S.ABSENT
    assert rules.unavailable(clock.advance(0.1)).state == S.UNKNOWN
    assert rules.predict(None, clock.advance(4)).state == S.UNKNOWN
    assert rules.predict(neutral, clock.advance(0.2)).state == S.FOCUSED


def test_away_hysteresis(
    rules: RuleBasedClassifier, clock: FakeClock, neutral: FrameFeatures
) -> None:
    """Đã vào ở trên 25 độ thì 18–25 độ không làm trạng thái nhảy."""
    for delta in [26, 27, 24.5, 25.1, 19, 18, 17.9]:
        f = replace(neutral, yaw=neutral.yaw + delta)
        result = rules.predict(f, clock.advance(2.1))
        if delta == 26:
            assert result.state == S.UNKNOWN
        else:
            assert result.state == (S.LOOKING_AWAY if delta >= 18 else S.FOCUSED)


def test_perclos_alone(
    rules: RuleBasedClassifier, clock: FakeClock, neutral: FrameFeatures
) -> None:
    """20 lần nhắm 1 giây, cách nhau 2 giây, không lần nào quá 1,5s."""
    closed = replace(neutral, ear=0.06)
    for t in range(61):
        clock.seconds = t
        f = closed if t % 3 == 0 and t < 60 else neutral
        out = rules.predict(f, clock.now())
        if t < 60:
            assert out.state != S.DROWSY
    assert out.state == S.DROWSY and "PERCLOS" in out.reasons[0]
    assert rules.perclos == pytest.approx(1 / 3)
    assert rules.predict(neutral, clock.advance(20)).state == S.FOCUSED


def test_looking_down_is_not_closed_eyes(
    rules: RuleBasedClassifier, clock: FakeClock, neutral: FrameFeatures
) -> None:
    """Liếc xuống bàn phím 2 trong mỗi 4 giây, mi còn 55% mốc: không buồn ngủ."""
    down = replace(neutral, ear=0.55 * neutral.ear)
    for i in range(900):
        out = rules.predict(down if i % 40 < 20 else neutral, clock.advance(0.1))
        assert out.state == S.FOCUSED
    assert rules.perclos == 0


def test_reopened_eyes_end_drowsy(
    rules: RuleBasedClassifier, clock: FakeClock, neutral: FrameFeatures
) -> None:
    """Nhắm 20 giây rồi mở: hết Buồn ngủ ngay, không chờ PERCLOS gần một phút."""
    for ear, seconds in ((neutral.ear, 70), (0.06, 20)):
        for _ in range(seconds * 10):
            out = rules.predict(replace(neutral, ear=ear), clock.advance(0.1))
    assert out.state == S.DROWSY
    assert rules.predict(neutral, clock.advance(0.1)).state == S.FOCUSED
    assert rules.perclos is not None and rules.perclos < 0.05


def test_smile_is_not_talking(
    rules: RuleBasedClassifier, clock: FakeClock, neutral: FrameFeatures
) -> None:
    """Cùng nhịp mở khép miệng: cười thì không phải nói, cũng không phải ngáp."""
    smile = replace(neutral, mouth_smile=0.8)
    for t in range(15):
        mar = 0.32 if t % 2 else neutral.mar
        out = rules.predict(replace(smile, mar=mar), clock.advance(0.2))
        assert out.state == S.FOCUSED
    for _ in range(8):
        out = rules.predict(replace(smile, mar=0.6), clock.advance(0.2))
    assert out.state == S.FOCUSED
    for t in range(15):
        mar = 0.32 if t % 2 else neutral.mar
        talk = replace(neutral, mar=mar, mouth_smile=0.1)
        out = rules.predict(talk, clock.advance(0.2))
    assert out.state == S.TALKING


@pytest.mark.parametrize(("smile", "cycles"), [(0.0, 1), (0.3, 8)])
def test_light_or_toothy_smile_is_not_talking(
    rules: RuleBasedClassifier,
    clock: FakeClock,
    neutral: FrameFeatures,
    smile: float,
    cycles: int,
) -> None:
    """Há rồi khép đúng một lần, hoặc cười nhẹ kèm miệng động, đều không phải nói."""
    closed = replace(neutral, mouth_smile=smile)
    opened = replace(closed, mar=0.32)
    for face in [closed] * 11 + [*[opened] * 4, *[closed] * 4] * cycles + [closed] * 8:
        out = rules.predict(face, clock.advance(0.2))
        assert out.state != S.TALKING


def test_talking_vs_single_open(
    rules: RuleBasedClassifier, clock: FakeClock, neutral: FrameFeatures
) -> None:
    """Miệng mở một lần chưa đủ bằng chứng cho nói chuyện."""
    opened = replace(neutral, mar=0.32)
    rules.predict(neutral, clock.now())
    rules.predict(opened, clock.advance(1))
    assert rules.predict(opened, clock.advance(1)).state != S.TALKING
    for t in range(11):
        out = rules.predict(opened if t % 2 else neutral, clock.advance(0.2))
    assert out.state == S.TALKING
    assert rules.predict(neutral, clock.advance(2.1)).state == S.FOCUSED


def test_priority_can_change(
    config: Settings, baseline: Baseline, neutral: FrameFeatures, clock: FakeClock
) -> None:
    """Ba dấu hiệu cùng lúc, đổi thứ tự YAML sẽ đổi luật thắng."""
    order = list(config.behavior.priority)
    order[1], order[3] = order[3], order[1]
    other = replace(config.behavior, priority=order)
    both = replace(neutral, ear=0.06, mar=0.6, pitch=30)
    for cfg, expected in [(config.behavior, S.DROWSY), (other, S.LOOKING_AWAY)]:
        rules = RuleBasedClassifier(cfg, baseline)
        rules.predict(both, clock.now())
        assert rules.predict(both, clock.advance(3)).state == expected


def test_unknown_on_bad_input(
    config: Settings, baseline: Baseline, clock: FakeClock, neutral: FrameFeatures
) -> None:
    """Thiếu mốc, EAR gốc bằng 0 hay số không hữu hạn đều không được đoán."""
    for base in [None, replace(baseline, ear=0)]:
        out = RuleBasedClassifier(config.behavior, base).predict(neutral, clock.now())
        assert out.state == S.UNKNOWN and out.confidence == 0
    invalid = replace(neutral, yaw=float("nan"))
    assert (
        RuleBasedClassifier(config.behavior, baseline).predict(invalid, 0).state
        == S.UNKNOWN
    )
