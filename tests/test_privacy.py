"""Ứng dụng không gửi hình, tiếng hay số đo ra mạng."""

import ast
import importlib.util
import socket
import sys
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
NETWORK = {
    *("socket", "ssl", "http", "urllib", "ftplib", "smtplib", "telnetlib", "xmlrpc"),
    *("requests", "httpx", "aiohttp", "urllib3", "websockets", "webbrowser"),
    *("google", "huggingface_hub", "asyncio", "socketserver"),
}
# Chỉ chạy khi lập trình viên tạo giọng đọc, không nằm trong đường chạy của app.
# update.py chỉ gửi số phiên bản, xem test_update.py.
ALLOWED = {"voice/gemini.py", "update.py"}


def _imports(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_no_network_code_in_the_app() -> None:
    """Thêm thư viện mạng vào app thì bài này phải được xem lại có chủ ý."""
    source = ROOT / "src" / "focuscam"
    found = {
        path.relative_to(source).as_posix(): bad
        for path in source.rglob("*.py")
        if (bad := _imports(path) & NETWORK)
    }
    assert set(found) <= ALLOWED, found
    assert not _imports(ROOT / "main.py") & NETWORK


def test_mediapipe_has_no_reporting_code() -> None:
    """Từ 0.10.35 MediaPipe tự gửi số liệu sử dụng tới địa chỉ này."""
    spec = importlib.util.find_spec("mediapipe")
    assert spec is not None and spec.origin is not None
    folder = Path(spec.origin).parent
    libraries = [
        p for p in folder.rglob("*") if p.suffix in (".dylib", ".so", ".dll", ".pyd")
    ]
    assert libraries
    for path in libraries:
        assert b"play.googleapis.com" not in path.read_bytes(), path.name


def test_whole_session_without_network(monkeypatch, tmp_path, clock, result) -> None:
    """Chạy vòng lặp thật với báo động, nhật ký, bản ghi, xuất dữ liệu; cấm mạng."""
    monkeypatch.syspath_prepend(str(ROOT))
    import main

    tried = []

    def refuse(*args, **kwargs):
        tried.append(args)
        raise OSError("mạng bị cấm trong bài kiểm thử")

    for name in ("connect", "connect_ex", "sendto"):
        monkeypatch.setattr(socket.socket, name, refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)

    text = (ROOT / "config" / "default.yaml").read_text(encoding="utf-8")
    path = tmp_path / "c.yaml"
    path.write_text(
        text.replace("data_dir: null", f"data_dir: {tmp_path / 'd'}"), encoding="utf-8"
    )
    config = main.load_settings(path)
    monitor = main.build_monitor(config, clock)
    monkeypatch.setattr(main, "ROOT", tmp_path)
    monkeypatch.setattr(main, "user_downloads_path", lambda: tmp_path / "ra")
    analysis = Mock()

    def process(frame, now):
        from dataclasses import replace

        focus = monitor.update(result.features, now, True, result.baseline)
        return replace(result, focus=focus)

    analysis.process.side_effect = process
    analysis.scene_detector = None
    monkeypatch.setattr(main, "_analysis", lambda *_: analysis)
    services = Mock()
    services.permissions.help.return_value = ""
    services.player.return_value = services.notifier.return_value = Mock()
    services.desktop.return_value.answer.return_value = None
    services.desktop.return_value.front_app.return_value = None
    monkeypatch.setattr(main, "get_platform_services", lambda _: services)
    window = Mock()
    keys = iter(["r", *[""] * 100, "r", "t", "p", "", "q"])
    window.show.side_effect = lambda *a, **k: (clock.advance(1), next(keys))[1]
    window.menu.side_effect = ["1", "0"]
    app = main.build_app(config, False, clock, window=window)
    app.camera = Mock()
    app.camera.read.return_value = np.zeros((4, 4, 3), np.uint8)
    app.run()
    assert list((tmp_path / "ra").glob("*.zip"))
    assert list((tmp_path / "d" / "recordings").glob("*.jsonl"))
    assert tried == []


def test_optional_voice_builder_is_not_loaded() -> None:
    """Mở app không nạp thư viện gọi mạng nào của Google hay Hugging Face."""
    import subprocess

    code = (
        "import sys, main\n"
        "bad = [m for m in sys.modules if m.split('.')[0] in"
        " ('huggingface_hub', 'requests', 'httpx') or m.startswith('google.genai')]\n"
        "sys.exit(str(bad) if bad else 0)"
    )
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True)
    assert done.returncode == 0, done.stderr.decode()


@pytest.mark.parametrize("name", ["alerts", "report", "manager", "email"])
def test_no_manager_features(name) -> None:
    """Không có chế độ quản lý, gửi báo cáo hay chạy ẩn trong tham số dòng lệnh."""
    text = (ROOT / "main.py").read_text(encoding="utf-8")
    assert f'"--{name}"' not in text and '"--hidden"' not in text


def test_every_onnx_session_turns_reporting_off() -> None:
    """ONNX Runtime trên Windows bật sẵn việc báo số liệu, nên chỗ nào cũng phải tắt."""
    for path in (ROOT / "src").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "ort.InferenceSession(" in text:
            assert "ort.disable_telemetry_events()" in text, path.name


def test_help_for_users_does_not_need_the_source() -> None:
    """Người dùng bộ cài không có tệp YAML hay script của dự án."""
    from focuscam.camera.stream import CAMERA_HELP
    from focuscam.model import HELP

    assert "default.yaml" not in CAMERA_HELP
    assert HELP.startswith("Cài lại FocusCam")
