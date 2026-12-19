"""Kiểm tra hình hiển thị và bàn phím, không mở cửa sổ thật."""

from unittest.mock import Mock, patch

import cv2
import numpy as np
import pytest

from focuscam.settings import load_settings
from focuscam.ui.overlay import Overlay
from focuscam.ui.window import PreviewWindow


def test_pause_hides_video_and_resuming_fits_frame() -> None:
    """Ảnh dọc giữ tỉ lệ và không để lại điểm ảnh cũ khi tạm dừng."""
    config = load_settings().preview
    overlay = Overlay(config)
    blank = overlay.render(None, None).copy()
    camera = np.full((480, 320, 3), [255, 70, 120], dtype=np.uint8)
    live = overlay.render(camera, 29.5)
    assert live.shape == blank.shape
    assert live.shape[1] == config.width
    assert live.dtype == np.uint8
    row = live[live.shape[0] // 2]
    matched = np.all(row == camera[0, 0], axis=1)
    assert matched.sum() == round(config.height * 320 / 480)
    assert np.array_equal(overlay.render(None, None), blank)
    assert not np.any(np.all(blank == camera[0, 0], axis=2))


def test_fps_changes_header() -> None:
    """Tốc độ đo được hiện lên ngoài vùng camera."""
    overlay = Overlay(load_settings().preview)
    source = np.zeros((360, 640, 3), dtype=np.uint8)
    first = overlay.render(source, None).copy()
    second = overlay.render(source, 24.0)
    assert not np.array_equal(first, second)
    assert not source.any()


@pytest.mark.parametrize(
    ("key", "visibility", "expected"),
    [(ord("P"), 1, "p"), (ord("q"), 1, "q"), (-1, 1, ""), (-1, 0, "q")],
)
def test_window_actions(key: int, visibility: int, expected: str) -> None:
    """Phím hoa, phím thường và nút đóng cửa sổ đều được xử lý."""
    window = PreviewWindow(load_settings().preview)
    with (
        patch.object(cv2, "imshow"),
        patch.object(cv2, "waitKey", return_value=key),
        patch.object(cv2, "getWindowProperty", return_value=visibility),
    ):
        assert window.show(None, None) == expected


def test_window_gone_after_wait() -> None:
    """Cocoa có thể hủy cửa sổ trước lúc kiểm tra trạng thái."""
    window = PreviewWindow(load_settings().preview)
    with (
        patch.object(cv2, "imshow"),
        patch.object(cv2, "waitKey", return_value=-1),
        patch.object(cv2, "getWindowProperty", side_effect=cv2.error("closed")),
    ):
        assert window.show(None, None) == "q"


def test_held_pause_key_cannot_immediately_resume() -> None:
    """Chặn chuỗi phím lặp tự động khi đang tạm dừng."""
    clock = Mock()
    clock.now.side_effect = [1.0, 1.4, 1.8, 2.8, 2.9]
    window = PreviewWindow(load_settings().preview, clock)
    frame = np.zeros((360, 640, 3), dtype=np.uint8)
    with (
        patch.object(cv2, "imshow"),
        patch.object(cv2, "waitKey", return_value=ord("p")),
        patch.object(cv2, "getWindowProperty", return_value=1),
    ):
        assert window.show(frame, 30) == "p"
        assert window.show(None, None) == ""
        assert window.show(None, None) == ""
        assert window.show(None, None) == "p"
        assert window.show(frame, 30) == "p"
