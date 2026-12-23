"""Phòng tối, ngược sáng và khẩu trang: không đoán bừa, không phạt người dùng."""

import json
from dataclasses import replace
from unittest.mock import Mock

import numpy as np
import pytest

from focuscam.activity.states import Activity as A
from focuscam.analysis import AnalysisResult, FaceAnalysis
from focuscam.calibration.session import Calibrator
from focuscam.conditions import CLEAR, DARK, ConditionMonitor, Conditions
from focuscam.detectors.observations import Hand, ObjectBox, Scene
from focuscam.fps import FPSCounter
from focuscam.settings import SettingsError, load_settings
from focuscam.storage.labels import TrueLabel
from focuscam.storage.recording import Recorder, read_recording
from focuscam.ui.conditions import notice, setup_text
from main import build_monitor

SKIN, MASK, LIP = (120, 150, 200), (210, 170, 120), (110, 110, 205)
BOX = (100, 60, 220, 220)  # Hộp mặt, pixel


def _points() -> np.ndarray:
    """478 mốc: trán ở trên, miệng và cằm ở dưới, đủ cho phép so màu."""
    x1, y1, x2, y2 = BOX
    points = np.full((478, 2), (160.0, 140.0))
    points[0:2] = (x1, y1), (x2, y2)
    points[[9, 151, 107, 336, 108, 337, 66, 296]] = (160, 80)
    points[[164, 18, 200, 205, 425]] = (160, 200)
    points[[0, 17, 37, 267, 84, 314]] = (160, 180)
    return points


def _frame(background: int = 110, skin=SKIN, lower=SKIN, lip=LIP) -> np.ndarray:
    image = np.full((240, 320, 3), background, np.uint8)
    x1, y1, x2, y2 = BOX
    image[y1:y2, x1:x2] = skin
    image[150:y2, x1:x2] = lower
    image[172:188, 140:180] = lip
    return image


@pytest.fixture
def eye(config) -> ConditionMonitor:
    """Bộ đo với ngưỡng thật của ứng dụng."""
    return ConditionMonitor(config.conditions)


def _hold(eye: ConditionMonitor, frame: np.ndarray, points, start=0.0) -> Conditions:
    seen = CLEAR
    for i in range(60):
        seen = eye.update(frame, points, start + i / 10)
    return seen


def test_dark_needs_time_and_ends_when_light_returns(eye) -> None:
    """Đèn chớp một cái không tính là tối; sáng lại thì chấm tiếp ngay."""
    dark = np.full((240, 320, 3), 6, np.uint8)
    assert not eye.update(dark, None, 0).dark
    assert _hold(eye, dark, None).dark
    assert not eye.update(_frame(), _points(), 7).dark


def test_a_lit_face_in_a_dark_room_is_fine(eye) -> None:
    """Màn hình soi sáng mặt thì vẫn đo được."""
    assert not _hold(eye, _frame(background=4), _points()).dark


def test_dark_face_against_a_window(eye) -> None:
    """Nền sáng không che được việc mặt quá tối."""
    black = (8, 8, 8)
    seen = _hold(eye, _frame(230, black, black, black), _points())
    assert seen.dark and seen.backlit
    grey = (45, 50, 60)
    assert _hold(eye, _frame(230, grey, grey, grey), _points(), 10) == Conditions(
        backlit=True
    )


def test_mask_is_seen_and_key_overrides(eye) -> None:
    """Nửa dưới mặt khác màu và mất màu môi là khẩu trang; phím K sửa khi sai."""
    masked = _frame(lower=MASK, lip=MASK)
    assert not _hold(eye, _frame(), _points()).masked
    assert _hold(eye, masked, _points(), 10).masked
    eye.toggle_mask()
    assert not eye.update(masked, _points(), 20).masked
    eye.toggle_mask()
    assert eye.update(_frame(), _points(), 21).masked


def _run(config, clock, features, baseline, state: Conditions, scene=None, seconds=20):
    monitor = build_monitor(config, clock)
    statuses = []
    for i in range(seconds * 10):
        clock.seconds = i / 10
        row = features(i) if callable(features) else features
        statuses.append(
            monitor.update(
                row, i / 10, row is not None, baseline, scene, conditions=state
            )
        )
    return statuses


def test_dark_means_unknown_and_no_score_loss(config, clock, neutral, baseline) -> None:
    """Quay đi trong phòng tối: không kết luận, không trừ điểm."""
    away = replace(neutral, yaw=baseline.yaw + 60)
    lit = _run(config, clock, away, baseline, CLEAR)
    dark = _run(config, clock, away, baseline, Conditions(dark=True))
    assert lit[-1].score < config.scoring.initial
    assert dark[-1].score == config.scoring.initial
    assert {s.activity.result.activity for s in dark} == {A.UNKNOWN}
    assert dark[-1].activity.result.reasons == [DARK]
    gone = _run(config, clock, None, baseline, Conditions(dark=True))
    assert gone[-1].activity.result.activity == A.UNKNOWN
    assert gone[-1].score == config.scoring.initial


def test_mask_turns_off_mouth_labels_only(config, clock, neutral, baseline) -> None:
    """Đeo khẩu trang: hết nói, ngáp, ăn; điện thoại vẫn nhận."""

    def labels(features, state, scene=None) -> set[A]:
        found = _run(config, clock, features, baseline, state, scene)
        return {s.activity.result.activity for s in found}

    def talk(i):
        return replace(neutral, mar=baseline.mar + 0.2 * (i % 4 < 2))

    yawn = replace(neutral, mar=baseline.mar + 0.6)
    masked = Conditions(masked=True)
    assert A.TALKING in labels(talk, CLEAR) and A.YAWNING in labels(yawn, CLEAR)
    assert labels(talk, masked).isdisjoint({A.TALKING, A.YAWNING, A.EATING})
    assert labels(yawn, masked).isdisjoint({A.TALKING, A.YAWNING})
    box = (0.4, 0.5, 0.5, 0.6)
    scene = Scene(
        hands=(Hand(((0.45, 0.55),) * 21),),
        objects=(ObjectBox("cell phone", 0.9, box),),
        face_box=(0.3, 0.2, 0.6, 0.45),
        hands_at=0.0,
    )
    assert A.USING_PHONE in labels(neutral, masked, scene)


def test_no_alerts_in_the_dark(config, clock, neutral, baseline) -> None:
    """Bộ báo nhận None nên mọi đợt đang đếm bị cắt."""
    from focuscam.app import FocusCamApp

    status = _run(config, clock, neutral, baseline, Conditions(dark=True), seconds=1)[
        -1
    ]
    seen = []
    app = FocusCamApp(
        Mock(), Mock(), FPSCounter(3), clock, observers=[Mock(update=seen.append)]
    )
    app.observers = [Mock(update=lambda result, now: seen.append(result))]
    result = AnalysisResult(neutral, baseline, 1, False, True, False, focus=status)
    frame = np.zeros((4, 4, 3), np.uint8)
    app._record(frame, replace(result, conditions=Conditions(dark=True)), 1.0)
    app._record(frame, result, 2.0)
    assert seen[0] is None and seen[1] is not None


def test_calibration_waits_for_light(config, neutral) -> None:
    """Thiếu sáng thì chưa lấy mốc, đủ sáng thì lấy tiếp."""
    eye = Mock()
    detector, extractor = Mock(), Mock()
    extractor.extract.return_value = neutral
    analysis = FaceAnalysis(
        detector,
        extractor,
        Calibrator(config.calibration),
        None,
        False,
        conditions=eye,
    )
    frame = np.zeros((4, 4, 3), np.uint8)
    eye.update.return_value = Conditions(dark=True)
    for i in range(80):
        result = analysis.process(frame, i / 10)
    assert result.progress == 0 and result.baseline is None
    assert "tối" in setup_text(result)
    eye.update.return_value = CLEAR
    for i in range(80, 160):
        result = analysis.process(frame, i / 10)
    assert result.baseline is not None


def test_setup_text_names_the_problem(result) -> None:
    """Mỗi vấn đề trước khi lấy mốc có một câu riêng."""
    new = replace(result, baseline=None, progress=0.0)
    cases = [
        replace(new, face_present=False, features=None),
        replace(new, features=None),
        replace(new, facing=False),
        replace(new, conditions=Conditions(backlit=True)),
        replace(new, conditions=Conditions(masked=True)),
        new,
    ]
    texts = [setup_text(c) for c in cases]
    assert len(set(texts)) == len(texts)
    assert texts[-1] == "Nhìn thẳng vào màn hình"


def test_notice_tells_the_user(result) -> None:
    """Người dùng luôn biết app đang tắt phần nào."""
    assert notice(result) is None
    assert notice(replace(result, conditions=Conditions(dark=True))).startswith(DARK)
    assert "khẩu trang" in notice(replace(result, conditions=Conditions(masked=True)))
    lost = replace(result, features=None, face_present=False)
    assert "Không thấy rõ mặt" in notice(lost)
    assert notice(replace(lost, scene=Scene())) is None  # Không còn ai trong khung


def test_recording_keeps_conditions(tmp_path, result) -> None:
    """Chấm lại phải biết lúc nào tối; tệp cũ không có khóa này vẫn đọc được."""
    recorder = Recorder(tmp_path, 0.0)
    state = Conditions(dark=True)
    recorder.write(replace(result, conditions=state), 1.0, TrueLabel.OTHER)
    recorder.write(result, 2.0)
    recorder.close()
    first, second = read_recording(recorder.path).entries
    assert first.conditions == state and second.conditions == CLEAR
    lines = recorder.path.read_text(encoding="utf-8").splitlines()
    assert "conditions" not in json.loads(lines[2])


@pytest.mark.parametrize("value", [("dark_luma: 20", "dark_luma: 90")])
def test_thresholds_are_checked(tmp_path, value) -> None:
    """Ngưỡng vào phải thấp hơn ngưỡng thoát."""
    from focuscam.settings import DEFAULT_PATH

    text = DEFAULT_PATH.read_text(encoding="utf-8")
    assert value[0] in text
    path = tmp_path / "bad.yaml"
    path.write_text(text.replace(*value), encoding="utf-8")
    with pytest.raises(SettingsError, match="conditions"):
        load_settings(path)
