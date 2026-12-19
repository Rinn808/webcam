"""Các đường thoát và vòng đời camera, không truy cập thiết bị thật."""

from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from focuscam.app import FocusCamApp
from focuscam.camera.stream import CameraError, CameraStream
from focuscam.fps import FPSCounter
from focuscam.ui.window import PreviewWindow


@pytest.fixture
def devices() -> tuple[Mock, Mock]:
    """Thiết bị giả cung cấp một ảnh hợp lệ cho mỗi lần đọc."""
    camera = Mock(spec=CameraStream)
    camera.read.return_value = np.zeros((20, 30, 3), dtype=np.uint8)
    return camera, Mock(spec=PreviewWindow)


def test_pause_releases_camera_and_resets_fps(devices: tuple[Mock, Mock]) -> None:
    """Tạm dừng phải nhả camera trước khi vẽ, tiếp tục tính FPS từ đầu."""
    camera, window = devices
    clock = Mock()
    clock.now.side_effect = [0.0, 0.04, 30.0, 31.0, 32.0]
    keys = iter(["", "p", "", "p", "q"])

    def show(frame: object, fps: float | None) -> str:
        """Kiểm tra camera đã đóng khi cửa sổ hiển thị trạng thái nghỉ."""
        if frame is None:
            assert camera.close.call_count == 1
        return next(keys)

    window.show.side_effect = show
    FocusCamApp(camera, window, FPSCounter(3), clock).run()
    calls = window.show.call_args_list
    assert [c.args[1] for c in calls] == [None, 25.0, None, None, None]
    assert [c.args[0] is None for c in calls] == [False, False, True, True, False]
    assert camera.open.call_count == camera.close.call_count == 2
    assert camera.read.call_count == 3
    window.close.assert_called_once()


@pytest.mark.parametrize(
    ("action", "error"),
    [("open", CameraError), ("read", KeyboardInterrupt), ("show", cv2.error)],
)
def test_cleanup_on_failure(
    devices: tuple[Mock, Mock], action: str, error: type[BaseException]
) -> None:
    """Mọi đường thoát đều nhả thiết bị và đóng cửa sổ."""
    camera, window = devices
    getattr(window if action == "show" else camera, action).side_effect = error
    with pytest.raises(error):
        FocusCamApp(camera, window, FPSCounter(3)).run()
    window.close.assert_called_once()
    camera.close.assert_called_once()


def test_quit_during_pause(devices: tuple[Mock, Mock]) -> None:
    """Thoát từ màn hình nghỉ không mở camera lại."""
    camera, window = devices
    window.show.side_effect = ["p", "q"]
    FocusCamApp(camera, window, FPSCounter(3)).run()
    camera.open.assert_called_once()
    camera.read.assert_called_once()
    window.close.assert_called_once()


def test_timed_check(
    devices: tuple[Mock, Mock], caplog: pytest.LogCaptureFixture
) -> None:
    """Kiểm tra nhanh phải tự dừng và báo FPS đo được."""
    camera, window = devices
    clock = Mock()
    clock.now.side_effect = [0, 0.5, 1, 1.5, 2, 2.5]
    window.show.return_value = ""
    with caplog.at_level("INFO"):
        FocusCamApp(camera, window, FPSCounter(3), clock).run(check_seconds=2)
    assert "2.0 FPS" in caplog.text
    camera.close.assert_called_once()
    window.close.assert_called_once()
