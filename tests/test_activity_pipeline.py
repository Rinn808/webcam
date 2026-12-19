"""Ghép Phase 3 và 4.1, kiểm tra biểu quyết, màu và điểm."""

from dataclasses import replace

import numpy as np
import pytest
from conftest import FakeClock
from PIL import ImageColor

from focuscam.activity.monitor import ActivityMonitor
from focuscam.activity.recognizer import ActivityRecognizer
from focuscam.activity.states import Activity as A
from focuscam.behavior.classifier import RuleBasedClassifier
from focuscam.behavior.monitor import BehaviorMonitor
from focuscam.behavior.states import BehaviorState as S
from focuscam.calibration.session import Baseline
from focuscam.detectors.observations import ObjectBox, Pose, Scene
from focuscam.features.extractor import FrameFeatures
from focuscam.scoring.focus_scorer import FocusScorer
from focuscam.settings import Settings
from focuscam.ui.focus import focus_strip


@pytest.fixture
def tracker(config: Settings, clock: FakeClock) -> BehaviorMonitor:
    """Tạo phiên đầy đủ trên đồng hồ giả."""
    model = ActivityRecognizer(
        config.activity, config.behavior, config.sensors.food_classes
    )
    activity = ActivityMonitor(config.activity, model, config.behavior.timeline_s)
    return BehaviorMonitor(
        config.behavior,
        lambda b: RuleBasedClassifier(config.behavior, b),
        FocusScorer(config.scoring, clock),
        activity,
    )


def test_reading_overrides_away_color_and_charge(
    tracker: BehaviorMonitor,
    neutral: FrameFeatures,
    baseline: Baseline,
    clock: FakeClock,
) -> None:
    """Sách và đầu cúi vẫn cho điểm xanh kể cả khi luật cũ báo quay đi."""
    reading = replace(neutral, pitch=neutral.pitch + 25)
    scene = Scene(objects=(ObjectBox("book", 0.93, (0.2, 0.6, 0.8, 0.9)),))
    for _ in range(51):
        result = tracker.update(reading, clock.now(), True, baseline, scene)
        clock.advance(0.1)
    assert result.result.state == S.LOOKING_AWAY
    assert result.activity.result.activity == A.READING
    assert tracker.scorer.raw_score == pytest.approx(80)
    color = ImageColor.getrgb(result.activity.result.color)[::-1]
    panel = focus_strip(1152, result)
    assert np.all(panel[:48] == color, axis=2).any()
    assert np.all(panel[55:80] == color, axis=2).any()


def test_activity_vote_and_pause(
    tracker: BehaviorMonitor,
    neutral: FrameFeatures,
    baseline: Baseline,
    clock: FakeClock,
) -> None:
    """Không nhảy nhãn khi vừa thấy điện thoại. Không nối qua lần tạm dừng."""
    face = Scene(face_box=(0.2, 0.15, 0.55, 0.5))
    phone = replace(
        face, objects=(ObjectBox("cell phone", 0.92, (0.4, 0.2, 0.65, 0.6)),)
    )
    for _ in range(15):
        tracker.update(neutral, clock.advance(0.1), True, baseline, face)
    for i in range(20):
        result = tracker.update(neutral, clock.advance(0.1), True, baseline, phone)
        if i == 3:
            assert result.activity.result.activity == A.WORKING_SCREEN
    assert result.activity.result.activity == A.USING_PHONE
    panel = focus_strip(1152, result)
    assert tuple(panel[84, 32]) == ImageColor.getrgb(result.activity.result.color)[::-1]
    assert tracker.scorer.raw_score < 70
    old = tracker.scorer.raw_score
    tracker.interrupt()
    result = tracker.update(neutral, clock.advance(61), True, baseline, face)
    assert result.activity.result.activity == A.WORKING_SCREEN
    assert not result.activity.history and tracker.scorer.raw_score == old


def test_pose_prevents_absent_penalty(
    tracker: BehaviorMonitor, baseline: Baseline, clock: FakeClock
) -> None:
    """Khi còn người, Phase 3 không thấy mặt cũng không trừ điểm vắng mặt."""
    scene = Scene(
        pose=Pose((0.5, 0.2), ((0.4, 0.5), (0.6, 0.5)), (None, None), (None, None))
    )
    for _ in range(60):
        result = tracker.update(None, clock.advance(0.1), False, baseline, scene)
    assert result.result.state == S.ABSENT
    assert result.activity.result.activity == A.UNKNOWN
    assert tracker.scorer.raw_score == 70


def test_no_penalty_when_looking_back_before_grace(
    tracker: BehaviorMonitor,
    neutral: FrameFeatures,
    baseline: Baseline,
    clock: FakeClock,
) -> None:
    """Hai lần biểu quyết không được kéo dài thời gian tính phạt."""
    away = replace(neutral, yaw=neutral.yaw + 32)
    for _ in range(59):
        result = tracker.update(away, clock.now(), True, baseline)
        clock.advance(0.05)
    assert result.activity.result.activity == A.LOOKING_AWAY
    for _ in range(21):
        tracker.update(neutral, clock.now(), True, baseline)
        assert tracker.scorer.raw_score >= 70
        clock.advance(0.05)


def test_vote_without_face_and_person_recovery(
    tracker: BehaviorMonitor, baseline: Baseline, clock: FakeClock
) -> None:
    """Làm mượt khi mất dấu mặt nhưng vẫn thấy người, kết thúc vắng ngay khi trở lại."""
    pose = Pose((0.5, 0.7), ((0.3, 0.5), (0.7, 0.5)), (None, None), (None, None))
    down = Scene(pose=pose)
    seated = Scene(pose=replace(pose, nose=(0.5, 0.2)))

    def observe(scene: Scene, dt: float) -> A:
        """Xử lý một khung không thấy mặt."""
        result = tracker.update(None, clock.advance(dt), False, baseline, scene)
        return result.activity.result.activity

    for _ in range(30):
        state = observe(down, 0.05)
    assert state == A.SLEEPING
    assert observe(seated, 0.05) == A.SLEEPING
    assert observe(seated, 0.5) == A.UNKNOWN
    assert observe(Scene(), 0.1) == A.UNKNOWN
    assert observe(Scene(), 3.1) == A.ABSENT
    assert observe(seated, 0.05) == A.UNKNOWN
