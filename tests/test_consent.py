"""Không đồng ý thì camera không mở."""

import sys
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import pytest

from focuscam.consent import ensure_consent
from focuscam.settings import load_settings
from focuscam.ui.overlay import window_size
from focuscam.ui.window import PreviewWindow

ROOT = Path(__file__).resolve().parents[1]


def test_asks_once_and_remembers(tmp_path) -> None:
    """Từ chối thì không ghi gì; đồng ý thì lần sau không hỏi."""
    path, window = tmp_path / "FocusCam" / "consent.json", Mock()
    window.confirm.return_value = False
    assert not ensure_consent(path, window, 30)
    assert not path.parent.exists()
    window.confirm.return_value = True
    assert ensure_consent(path, window, 30) and ensure_consent(path, window, 30)
    assert window.confirm.call_count == 2
    assert "30 ngày" in " ".join(window.confirm.call_args.args[1])


@pytest.mark.parametrize("text", ["", "[]", '{"version": 0}', '{"version": "x"}'])
def test_broken_or_old_answer_asks_again(tmp_path, text) -> None:
    """Tệp hỏng không được coi là đã đồng ý."""
    path = tmp_path / "consent.json"
    path.write_text(text)
    window = Mock()
    window.confirm.return_value = False
    assert not ensure_consent(path, window, 30)


@pytest.mark.parametrize("extra", [[], ["--check"]])
def test_no_camera_without_consent(monkeypatch, extra) -> None:
    """main dừng trước khi nạp model, mở camera hay tạo nhật ký."""
    monkeypatch.syspath_prepend(str(ROOT))
    import main

    build, window = Mock(), Mock()
    monkeypatch.setattr(main, "build_app", build)
    monkeypatch.setattr(main, "build_window", Mock(return_value=window))
    monkeypatch.setattr(main, "migrate", Mock())
    monkeypatch.setattr(main, "ensure_consent", Mock(return_value=False))
    monkeypatch.setattr(sys, "argv", ["main.py", *extra])
    assert main.main() == 0
    build.assert_not_called()
    window.close.assert_called_once()


def _press(code: int, visible: int = 1) -> str:
    window = PreviewWindow(load_settings().preview)
    with (
        patch.object(cv2, "imshow"),
        patch.object(cv2, "setMouseCallback"),
        patch.object(cv2, "waitKey", return_value=code),
        patch.object(cv2, "getWindowProperty", return_value=visible),
    ):
        return window.menu(
            "Tiêu đề", ["dòng " * 60] * 20, (("y", "Có"), ("n", "Không"))
        )


def test_menu_keys() -> None:
    """Phím ngoài danh sách bị bỏ qua, đóng cửa sổ hay Esc là không chọn gì."""
    assert _press(ord("Y")) == "y" and _press(ord("n")) == "n"
    assert _press(27) == "" and _press(-1, visible=0) == ""


def test_menu_buttons_take_clicks() -> None:
    """Bấm chuột vào nút cũng như bấm phím."""
    window = PreviewWindow(load_settings().preview)
    handlers = []
    y = window_size(load_settings().preview)[1] - 50
    waits = iter(range(3))

    def wait(_: int) -> int:
        next(waits)  # Bấm trượt thì báo lỗi thay vì chờ mãi
        for x in range(0, 700, 10):
            handlers[0](cv2.EVENT_LBUTTONUP, x, y, 0, None)
        return -1

    with (
        patch.object(cv2, "imshow"),
        patch.object(cv2, "setMouseCallback", lambda _, f: handlers.append(f)),
        patch.object(cv2, "waitKey", wait),
        patch.object(cv2, "getWindowProperty", return_value=1),
    ):
        assert window.menu("A", ["b"], (("1", "Xuất"), ("0", "Đóng"))) == "1"
