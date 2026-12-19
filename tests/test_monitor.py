"""Ghép chuỗi số đo, bộ phân loại, biểu quyết và điểm phiên."""

from dataclasses import replace
from unittest.mock import Mock

import numpy as np
import pytest
from conftest import FakeClock

from focuscam.analysis import FaceAnalysis
from focuscam.behavior.classifier import BaseClassifier, RuleBasedClassifier
from focuscam.behavior.monitor import BehaviorMonitor
from focuscam.behavior.states import BehaviorResult
from focuscam.behavior.states import BehaviorState as S
from focuscam.calibration.session import Baseline, Calibrator
from focuscam.features.extractor import FrameFeatures
from focuscam.scoring.focus_scorer import FocusScorer
from focuscam.settings import Settings


def test_reappearing_during_calibration_resets_absence(
    monitor: BehaviorMonitor, neutral: FrameFeatures, clock: FakeClock
) -> None:
    """Hai lần rời khung trước khi đủ mốc phải được đo độc lập."""
    monitor.update(None, clock.now(), False, None)
    monitor.update(neutral, clock.advance(2.5), True, None)
    out = monitor.update(None, clock.advance(1), False, None)
    assert out.result.state == S.UNKNOWN


@pytest.fixture
def monitor(config: Settings, clock: FakeClock) -> BehaviorMonitor:
    """Luồng mặc định với đồng hồ điều khiển được."""
    return BehaviorMonitor(
        config.behavior,
        lambda b: RuleBasedClassifier(config.behavior, b),
        FocusScorer(config.scoring, clock),
    )


def test_no_calibration_no_score(
    monitor: BehaviorMonitor,
    clock: FakeClock,
    neutral: FrameFeatures,
    baseline: Baseline,
) -> None:
    """Không cộng điểm trước khi đủ mốc, không phạt khi camera tắt."""
    for _ in range(4):
        out = monitor.update(neutral, clock.advance(1), True, None)
        assert out.result.state == S.UNKNOWN and out.score == 70
    monitor.update(neutral, clock.now(), True, baseline)
    monitor.update(neutral, clock.advance(2), True, baseline)
    assert monitor.scorer.raw_score == 74
    monitor.interrupt()
    out = monitor.update(neutral, clock.advance(90), True, baseline)
    assert monitor.scorer.raw_score == 74 and not out.history
    assert out.result.state == S.FOCUSED


def test_missing_vs_unmeasurable(
    monitor: BehaviorMonitor, clock: FakeClock, baseline: Baseline
) -> None:
    """Có mặt nhưng không đo được không được tính vắng mặt."""
    for _ in range(5):
        result = monitor.update(None, clock.advance(1), True, baseline)
        assert result.result.state == S.UNKNOWN
    monitor.update(None, clock.advance(1), False, baseline)
    out = monitor.update(None, clock.advance(3.1), False, baseline)
    assert out.result.state == S.ABSENT
    assert monitor.scorer.raw_score == 70


@pytest.mark.parametrize("seconds", [2.9, 4.0])
def test_grace_despite_vote_lag(
    monitor: BehaviorMonitor,
    clock: FakeClock,
    neutral: FrameFeatures,
    baseline: Baseline,
    seconds: float,
) -> None:
    """Không trừ điểm do bộ lọc còn giữ trạng thái sau khi đầu đã quay lại."""
    away = replace(neutral, yaw=neutral.yaw + 32)
    for i in range(int(seconds * 10)):
        clock.seconds = i / 10
        monitor.update(away, clock.now(), True, baseline)
    clock.seconds = seconds
    monitor.update(neutral, clock.now(), True, baseline)
    monitor.update(neutral, clock.advance(0.6), True, baseline)
    assert monitor.scorer.raw_score == pytest.approx(70 - 3 * max(seconds - 3, 0))


def test_timeline_bounded(
    monitor: BehaviorMonitor,
    neutral: FrameFeatures,
    clock: FakeClock,
    baseline: Baseline,
) -> None:
    """Giữ đúng 60 giây gần nhất và gộp các đoạn cùng màu."""
    for _ in range(85):
        out = monitor.update(neutral, clock.advance(1), True, baseline)
    assert len(out.history) == 1 and out.history[0].duration == 60


def test_replace_classifier(
    config: Settings, clock: FakeClock, neutral: FrameFeatures
) -> None:
    """Thay luật bằng lớp chỉ triển khai predict, không cần sửa app."""

    class Dummy(BaseClassifier):
        """Mô phỏng đầu ra mô hình ML."""

        def predict(self, features: FrameFeatures | None, now: float) -> BehaviorResult:
            """Trả một nhãn cố định."""
            return BehaviorResult(S.TALKING, 0.86, ["Mô hình thử nghiệm"])

    monitor = BehaviorMonitor(
        config.behavior, lambda b: Dummy(), FocusScorer(config.scoring, clock)
    )
    extractor = Mock()
    extractor.extract.return_value = neutral
    analysis = FaceAnalysis(
        Mock(**{"detect.return_value.mouth_shapes": ()}),
        extractor,
        Calibrator(config.calibration),
        None,
        True,
        monitor=monitor,
    )
    frame = np.zeros((10, 10, 3), dtype=np.uint8)
    for i in range(65):
        clock.seconds = i / 10
        out = analysis.process(frame, clock.now())
    assert out.focus is not None and out.focus.result.state == S.TALKING
    before = monitor.scorer.raw_score
    analysis.handle_key("c")
    out = analysis.process(frame, clock.advance(1))
    assert out.focus.result.state == S.UNKNOWN and monitor.scorer.raw_score == before


def test_calibration_seconds_only(config: Settings, neutral: FrameFeatures) -> None:
    """Thời lượng hiệu chuẩn giữ nguyên dù thay đổi nhịp lấy mẫu."""
    for fps in [3, 30]:
        session = Calibrator(config.calibration)
        for i in range(5 * fps):
            assert session.update(neutral, i / fps) is None
        assert session.update(neutral, 5) is not None
