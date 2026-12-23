"""Gỡ ứng dụng phải hỏi về dữ liệu; các cờ dòng lệnh cho bộ cài."""

import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from test_mydata import NOW, _files, _session, cfg  # noqa: F401

from focuscam.storage.mydata import MyData
from focuscam.ui.data_screen import DataScreen
from focuscam.ui.overlay import menu_page, window_size

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("answers", "closing", "removed", "left"),
    [
        (["6", "1"], True, 1, 0),
        (["6", "2"], True, 1, 4),
        (["6", "0", "0"], False, 0, 4),
        (["6", "", "0"], False, 0, 4),
    ],
)
def test_uninstall_asks_about_data(
    cfg,  # noqa: F811
    clock,
    tmp_path,
    answers,
    closing,
    removed,
    left,
) -> None:
    """Gỡ và xóa, gỡ và giữ, hoặc thôi."""
    _session(cfg, clock, NOW)
    window, uninstall = Mock(), Mock()
    window.menu.side_effect = [*answers, "0"]
    screen = DataScreen(
        window, MyData(cfg, tmp_path), tmp_path, 30, uninstall=uninstall
    )
    assert screen.open(None) is closing
    if closing:
        screen.finish()
    assert uninstall.call_count == removed and len(_files(cfg)) == left


def test_uninstall_is_hidden_outside_the_app(cfg, tmp_path) -> None:  # noqa: F811
    """Chạy từ mã nguồn thì không có nút gỡ."""
    window = Mock()
    window.menu.return_value = "0"
    DataScreen(window, MyData(cfg, tmp_path), tmp_path, 30).open(None)
    assert "6" not in [k for k, _ in window.menu.call_args.args[2]]


def test_every_button_stays_on_screen(config) -> None:
    """Nhiều nút thì xuống hàng, không tràn ra ngoài và không đè nhau."""
    options = [(str(i), "Một nút khá dài") for i in range(8)]
    page, spots = menu_page(config.preview, "A", ["b"], options)
    height, width = page.shape[:2]
    boxes = list(spots.values())
    assert len(boxes) == 8
    for x1, y1, x2, y2 in boxes:
        assert 0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height
    for i, a in enumerate(boxes):
        for b in boxes[i + 1 :]:
            assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]
    assert window_size(config.preview)[0] > 0


def _main(monkeypatch, *args: str) -> int:
    monkeypatch.syspath_prepend(str(ROOT))
    import main

    monkeypatch.setattr(main, "build_window", Mock(side_effect=AssertionError))
    monkeypatch.setattr(sys, "argv", ["main.py", *args])
    return main.main()


def test_delete_data_flag_opens_no_window(monkeypatch, cfg, clock) -> None:  # noqa: F811
    """Bộ gỡ của Windows gọi lệnh này."""
    _session(cfg, clock, NOW)
    monkeypatch.syspath_prepend(str(ROOT))
    import main

    monkeypatch.setattr(main, "load_settings", lambda **_: cfg)
    monkeypatch.setattr(main, "ROOT", cfg.data_dir.parent)  # Không phải dự án thật
    with pytest.raises(SystemExit):  # Chạy từ mã nguồn thì từ chối
        _main(monkeypatch, "--delete-data")
    assert cfg.data_dir.exists()
    monkeypatch.setattr(main, "app_folder", lambda: cfg.data_dir.parent)
    assert _main(monkeypatch, "--delete-data") == 0
    assert not cfg.data_dir.exists()


def test_speak_flag_runs_the_windows_voice(monkeypatch) -> None:
    """Bản đóng gói không có lệnh python -c nên tự gọi lại chính nó."""
    engine = Mock()
    engine.getProperty.return_value = []
    monkeypatch.setitem(sys.modules, "pyttsx3", Mock(init=Mock(return_value=engine)))
    assert _main(monkeypatch, "--speak", "Giọng", "Xin chào") == 0
    engine.say.assert_called_once_with("Xin chào")


def test_frozen_voice_command(monkeypatch) -> None:
    """Từ mã nguồn chạy speak.py, từ bản đóng gói gọi thẳng chính nó."""
    from focuscam.platform.windows import Sapi5Voice

    assert Sapi5Voice("An").command("Chào")[1].endswith("speak.py")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert Sapi5Voice("An").command("Chào")[1:] == ["--speak", "An", "Chào"]


def test_bundle_location(monkeypatch) -> None:
    """Biết thư mục của chính mình khi đã đóng gói."""
    from focuscam.platform.paths import app_folder

    assert app_folder() is None
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    path = "/Applications/FocusCam.app/Contents/MacOS/FocusCam"
    monkeypatch.setattr(sys, "executable", path)
    assert app_folder() == Path("/Applications/FocusCam.app")
    monkeypatch.setattr(sys, "executable", "/opt/FocusCam/FocusCam")
    assert app_folder() == Path("/opt/FocusCam")
