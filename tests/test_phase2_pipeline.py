"""Tích hợp vòng lặp, phím tắt và giao diện Phase 2 bằng thiết bị giả."""

import time
from unittest.mock import Mock

import numpy as np
import pytest

from focuscam.analysis import AnalysisResult, FaceAnalysis
from focuscam.app import FocusCamApp
from focuscam.calibration.session import Baseline
from focuscam.features.extractor import FrameFeatures
from focuscam.fps import FPSCounter
from focuscam.settings import load_settings
from focuscam.ui.metrics import SIDEBAR
from focuscam.ui.overlay import HEADER, Overlay
from focuscam.utils.profiler import PROFILER


def test_pipeline_hotkeys_and_pause() -> None:
    """Không chạy model khi tạm dừng, tắt model sau khi thoát."""
    camera, window, analysis = Mock(), Mock(), Mock(spec=FaceAnalysis)
    camera.read.return_value = np.zeros((10, 10, 3), dtype=np.uint8)
    window.show.side_effect = ["c", "l", "p", "", "p", "q"]
    analysis.process.return_value = AnalysisResult(None, None, 0, False, False, False)
    app = FocusCamApp(camera, window, FPSCounter(3), analysis=analysis)
    app.run()
    assert analysis.process.call_count == 4
    assert [c.args[0] for c in analysis.handle_key.call_args_list][:3] == [
        "c",
        "l",
        "p",
    ]
    analysis.close.assert_called_once()
    assert window.show.call_args_list[3].args[:2] == (None, None)


def test_result_is_drawn_on_its_own_frame() -> None:
    """Phân tích chậm hơn vẽ: ảnh hiện ra vẫn đi với kết quả của chính nó."""
    camera, analysis = Mock(), Mock(spec=FaceAnalysis)
    camera.read.side_effect = [np.full((4, 4, 3), i, np.uint8) for i in range(1, 9)]

    def process(frame, now) -> AnalysisResult:
        time.sleep(0.005)
        return AnalysisResult(None, None, frame[0, 0, 0], False, False, False)

    analysis.process.side_effect = process
    seen = []

    def show(frame, rate, result, **_) -> str:
        assert PROFILER.frame_ids is not None
        seen.append((frame[0, 0, 0], result.progress, *PROFILER.frame_ids))
        return "q" if len(seen) == 8 else ""

    FocusCamApp(camera, Mock(show=show), FPSCounter(3), analysis=analysis).run()
    assert all(len(set(ids)) == 1 for ids in seen)
    assert [ids[0] for ids in seen] == [1, 1, 2, 3, 4, 5, 6, 7]


def test_analysis_error_releases_everything() -> None:
    """Model lỗi vẫn đóng camera và UI."""
    camera, window, analysis = Mock(), Mock(), Mock(spec=FaceAnalysis)
    analysis.process.side_effect = RuntimeError
    with pytest.raises(RuntimeError):
        FocusCamApp(camera, window, FPSCounter(3), analysis=analysis).run()
    analysis.close.assert_called_once()
    camera.close.assert_called_once()
    window.close.assert_called_once()


def _measurements() -> FrameFeatures:
    return FrameFeatures(
        yaw=1,
        pitch=2,
        roll=3,
        ear=0.3,
        mar=0.1,
        ear_left=0.3,
        ear_right=0.3,
        gaze_ratio=0.45,
        eye_blink_left=0.1,
        eye_blink_right=0.1,
        jaw_open=0.4,
        error_ratio=0.05,
        axes=((500, 500), (600, 500), (500, 600), (480, 470)),
        markers=(),
    )


def test_axes_scale_and_hide() -> None:
    """Trục nằm trên mũi cả khi phải thu nhỏ và thêm viền đen."""
    config = load_settings().preview
    overlay = Overlay(config)
    frame = np.zeros((1000, 1000, 3), dtype=np.uint8)
    data = _measurements()
    baseline = Baseline(0.0, 0.0, 0.3, 0.1)
    off = overlay.render(
        frame, 25, AnalysisResult(data, baseline, 1, False, True, False)
    )
    on = overlay.render(frame, 25, AnalysisResult(data, baseline, 1, True, True, False))
    y = HEADER + config.height // 2
    x = (config.width - SIDEBAR) // 2
    assert not off[y, x : x + 40].any()
    assert on[y, x : x + 40].any()
    assert not frame.any()
    absent = overlay.render(
        frame, 25, AnalysisResult(None, None, 0.3, True, False, False)
    )
    assert not absent[y, x : x + 40].any()
    assert not np.array_equal(off[:, -SIDEBAR:], absent[:, -SIDEBAR:])
