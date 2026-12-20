"""Hiệu chuẩn phải dùng trung vị của những khung hợp lệ."""

import json
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest
from world import Desk

from focuscam.analysis import FaceAnalysis
from focuscam.calibration.session import Baseline, Calibrator
from focuscam.calibration.storage import CalibrationStore
from focuscam.features.extractor import FrameFeatures
from focuscam.settings import load_settings


def sample(value: float) -> FrameFeatures:
    """Tạo tín hiệu có cùng biến thiên để so sánh cả bốn trung vị."""
    return FrameFeatures(
        yaw=value,
        pitch=-value,
        roll=8.0,
        ear=value / 10,
        mar=value / 20,
        ear_left=0.3,
        ear_right=0.3,
        gaze_ratio=None,
        eye_blink_left=None,
        eye_blink_right=None,
        jaw_open=None,
        error_ratio=0.01,
        axes=(),
        markers=(),
    )


def test_median_freezes_and_restart() -> None:
    """Kết quả không bị kéo lệch bởi ngoại lệ ở mẫu cuối."""
    config = replace(load_settings().calibration, max_gap_s=4)
    session = Calibrator(config)
    for t, v in [(0, 1.0), (1, 2.0), (4.9, 3.0)]:
        assert session.update(sample(v), t) is None
    assert session.update(sample(20), 5) == Baseline(2.5, -2.5, 0.25, 0.125)
    assert session.update(sample(20), 6) is None
    assert session.progress == 1
    session.restart()
    assert session.baseline is None and session.progress == 0


def test_absence_and_pause_do_not_advance_time() -> None:
    """Vắng mặt và tạm dừng không làm hoàn tất sớm."""
    session = Calibrator(replace(load_settings().calibration, max_gap_s=5))
    session.update(sample(1), 0)
    session.update(None, 1)
    session.update(sample(2), 100)
    assert session.progress == 0
    session.update(sample(3), 102)
    session.interrupt()
    assert session.update(sample(4), 200) is None
    assert session.progress == pytest.approx(0.4)
    assert session.update(sample(5), 203) is not None


def test_looking_down_is_not_a_baseline() -> None:
    """Cúi 35,6° lúc mở app từng thành mốc, rồi nhìn thẳng bị báo nhìn chỗ khác."""
    session = Calibrator(load_settings().calibration)
    down, straight = replace(sample(2), pitch=35.6), replace(sample(2), pitch=10.0)
    for t in range(20):
        assert session.update(down, t) is None
    assert session.progress == 0 and not session.facing
    found = [session.update(straight, t) for t in range(20, 26)][-1]
    assert session.facing and found is not None and found.pitch == 10
    session.restart()
    assert session.update(replace(sample(2), yaw=-50), 30) is None
    assert not session.facing


def test_stalled_or_non_finite_samples() -> None:
    """Không tạo file từ hai lần đo cách quá xa hoặc dữ liệu không hữu hạn."""
    session = Calibrator(load_settings().calibration)
    assert session.update(sample(1), 0) is None
    assert session.update(sample(1), 6) is None
    assert session.update(sample(float("nan")), 7) is None
    assert session.baseline is None


def test_session_saves_only_baseline_and_hotkeys(tmp_path: Path) -> None:
    """Ghi đúng bốn số, không đè lên tệp tốt khi hiệu chuẩn lại dang dở."""
    config = replace(load_settings().calibration, max_gap_s=5)
    path = tmp_path / "data/calibration.json"
    extractor = Mock()
    extractor.extract.return_value = sample(2)
    analysis = FaceAnalysis(
        Mock(**{"detect.return_value.mouth_shapes": ()}),
        extractor,
        Calibrator(config),
        CalibrationStore(path),
        True,
    )
    frame = np.zeros((8, 8, 3), dtype=np.uint8)
    analysis.process(frame, 0)
    assert not path.exists()
    result = analysis.process(frame, 5)
    assert result.baseline is not None
    expected = asdict(Baseline(2, -2, 0.2, 0.1))
    assert json.loads(path.read_text()) == expected
    analysis.handle_key("l")
    analysis.handle_key("c")
    result = analysis.process(frame, 10)
    assert result.baseline is None and not result.show_axes
    assert json.loads(path.read_text()) == expected


def test_storage_failure_does_not_stop_preview() -> None:
    """Mất quyền ghi vẫn giữ kết quả tạm trong RAM và báo lỗi."""
    store = Mock()
    store.save.side_effect = OSError("disk")
    extractor = Mock()
    extractor.extract.return_value = sample(1)
    session = Calibrator(replace(load_settings().calibration, max_gap_s=5))
    face = Mock(**{"detect.return_value.mouth_shapes": ()})
    analysis = FaceAnalysis(face, extractor, session, store, False)
    frame = np.zeros((10, 10, 3), dtype=np.uint8)
    for t in [0, 5, 6]:
        result = analysis.process(frame, t)
    assert result.save_failed and result.baseline is not None
    store.save.assert_called_once()


def test_lost_during_calibration() -> None:
    """Người đang lấy mốc bỏ đi: quá absent_s thì lấy mốc lại với người còn lại."""
    me, big = (0.40, 0.30, 0.60, 0.70), (0.65, 0.10, 1.00, 0.80)
    desk = Desk(load_settings(), sample(2))
    desk.world.enter("me", me)
    desk.run(1)
    desk.world.enter("big", big)
    assert desk.run(1)[-1].progress == pytest.approx(0.4, abs=0.01)
    desk.world.leave("me")
    waiting = desk.run(2.9)
    assert waiting[-1].progress == pytest.approx(0.4, abs=0.01)
    assert desk.tracker.anchor == pytest.approx(me)
    assert min(r.progress for r in desk.run(0.2)) == 0
    desk.run(0.2)
    assert desk.tracker.anchor == pytest.approx(big)
