"""Cập nhật: chữ ký, hỏi trước, quay lại bản cũ, và chỉ gửi số phiên bản."""

import base64
import hashlib
import json
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import Mock

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from focuscam import __version__
from focuscam.platform import macos
from focuscam.settings import load_settings
from focuscam.ui.update_screen import UpdateScreen
from focuscam.update import UpdateError, Updater

PACKAGE = b"goi cai dat" * 1000


class Server:
    """Máy chủ cập nhật giả trên 127.0.0.1, nhớ mọi thứ máy khách gửi."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.requests: list[tuple[str, str, dict[str, str], bytes]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                size = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(size)
                outer.requests.append(
                    (self.command, self.path, dict(self.headers), body)
                )
                data = outer.files.get(self.path.lstrip("/"))
                self.send_response(200 if data is not None else 404)
                self.end_headers()
                self.wfile.write(data or b"")

            do_POST = do_PUT = do_GET

            def log_message(self, *args) -> None:
                pass

        self._http = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._http.server_port}/update.json"
        threading.Thread(target=self._http.serve_forever, daemon=True).start()

    def close(self) -> None:
        self._http.shutdown()
        self._http.server_close()


@pytest.fixture
def server():
    made = Server()
    yield made
    made.close()


@pytest.fixture
def key() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.generate()


def _publish(server, key, version="99.0.0", package=PACKAGE, **changes) -> None:
    entry = {
        "name": "goi.zip",
        "size": len(package),
        "sha256": hashlib.sha256(package).hexdigest(),
    } | changes
    manifest = json.dumps({"version": version, "files": {"may-thu": entry}}).encode()
    server.files = {
        "update.json": manifest,
        "update.json.sig": base64.b64encode(key.sign(manifest)),
        "goi.zip": PACKAGE,
    }


def _updater(server, key, folder: Path, **changes) -> Updater:
    public = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    config = replace(
        load_settings().update,
        enabled=True,
        url=server.url,
        public_key=base64.b64encode(public).decode(),
    )
    return Updater(replace(config, **changes), "may-thu", folder / "update.json")


def test_only_the_version_is_sent(server, key, tmp_path) -> None:
    """Không có thân yêu cầu, cookie hay thông tin máy."""
    _publish(server, key)
    updater = _updater(server, key, tmp_path)
    release = updater.check()
    assert release is not None and release.version == "99.0.0"
    updater.download(release, tmp_path / "goi.zip", lambda _: None)
    assert (tmp_path / "goi.zip").read_bytes() == PACKAGE
    assert len(server.requests) == 3
    for method, path, headers, body in server.requests:
        assert method == "GET" and "?" not in path and body == b""
        assert headers.pop("User-Agent") == f"FocusCam/{__version__}"
        assert set(headers) <= {"Host", "Connection", "Accept-Encoding"}


def test_forged_manifest_is_refused(server, key, tmp_path) -> None:
    """Khóa khác ký, hoặc nội dung bị sửa sau khi ký."""
    _publish(server, Ed25519PrivateKey.generate())
    with pytest.raises(UpdateError, match="Chữ ký"):
        _updater(server, key, tmp_path).check()
    _publish(server, key)
    server.files["update.json"] = server.files["update.json"].replace(b"99", b"98")
    with pytest.raises(UpdateError, match="Chữ ký"):
        _updater(server, key, tmp_path).check()


@pytest.mark.parametrize("change", [{"sha256": "0" * 64}, {"size": 5}, {"size": 10**6}])
def test_tampered_package_is_deleted(server, key, tmp_path, change) -> None:
    """Gói khác với bản kê đã ký thì không còn tệp nào để cài."""
    _publish(server, key, **change)
    updater = _updater(server, key, tmp_path)
    with pytest.raises(UpdateError):
        updater.download(updater.check(), tmp_path / "goi.zip", lambda _: None)
    assert not (tmp_path / "goi.zip").exists()


@pytest.mark.parametrize("name", ["../x.zip", "https://ke-xau/x.zip", "a/b.zip", ""])
def test_package_name_cannot_leave_the_release(server, key, tmp_path, name) -> None:
    """Gói luôn nằm cạnh bản kê."""
    _publish(server, key, name=name)
    with pytest.raises(UpdateError):
        _updater(server, key, tmp_path).check()


@pytest.mark.parametrize("version", [__version__, "0.0.1"])
def test_same_or_older_version_is_ignored(server, key, tmp_path, version) -> None:
    """Bản kê cũ có chữ ký thật cũng không kéo máy lùi phiên bản."""
    _publish(server, key, version)
    assert _updater(server, key, tmp_path).check() is None


def test_plain_http_is_refused(server, key, tmp_path) -> None:
    """Ngoài 127.0.0.1 thì phải là https."""
    updater = _updater(server, key, tmp_path, url="http://example.com/update.json")
    with pytest.raises(UpdateError, match="https"):
        updater.check()


def test_can_be_turned_off(server, key, tmp_path) -> None:
    """Người dùng tắt được và app nhớ; IT tắt thì người dùng không bật lại được."""
    _publish(server, key)
    updater = _updater(server, key, tmp_path)
    assert updater.enabled
    updater.toggle()
    assert not updater.enabled
    updater.start()
    assert updater.wait() is None and server.requests == []
    again = _updater(server, key, tmp_path)
    assert not again.enabled
    again.toggle()
    assert again.enabled
    assert not _updater(server, key, tmp_path, enabled=False).available
    assert not _updater(server, key, tmp_path, public_key="").available


def test_background_check_never_raises(server, key, tmp_path) -> None:
    """Mất mạng thì app vẫn chạy bình thường."""
    updater = _updater(server, key, tmp_path)
    updater.start()
    assert updater.wait() is None


def test_nothing_installs_without_a_yes(server, key, tmp_path) -> None:
    """Từ chối thì chưa tải gì."""
    _publish(server, key)
    updater = _updater(server, key, tmp_path)
    updater.start()
    window, install = Mock(), Mock()
    window.confirm.return_value = False
    UpdateScreen(window, updater, install).offer()
    install.assert_not_called()
    assert not [r for r in server.requests if r[1] == "/goi.zip"]
    window.confirm.return_value = True
    install.side_effect = lambda path: path.read_bytes() == PACKAGE or 1 / 0
    UpdateScreen(window, updater, install).offer()
    install.assert_called_once()
    assert not install.call_args.args[0].exists()  # Dọn gói sau khi cài


def test_failed_install_is_explained(server, key, tmp_path) -> None:
    """Người dùng biết bản cũ vẫn còn."""
    _publish(server, key)
    updater = _updater(server, key, tmp_path)
    updater.start()
    window = Mock()
    UpdateScreen(window, updater, Mock(side_effect=OSError("hỏng"))).offer()
    shown = str(window.menu.call_args)
    assert "UPD-02" in shown and "hỏng" in shown


def _app(path: Path, version: str) -> Path:
    path.mkdir(parents=True)
    (path / "phien_ban").write_text(version)
    return path


def _fake_run(bad_at: int | None = None):
    """Giả ditto và lần tự kiểm tra; bad_at là lần tự kiểm tra bị hỏng."""
    tests = []

    def run(command, **_) -> None:
        if command[0] == "ditto":
            _app(Path(command[-1]) / "FocusCam.app", "mới")
            return
        tests.append(command)
        if len(tests) == bad_at:
            raise macos.subprocess.CalledProcessError(1, command)

    return run


def test_mac_update_replaces_the_app(tmp_path) -> None:
    """Xong thì chỉ còn bản mới, không sót thư mục tạm."""
    app = _app(tmp_path / "Apps" / "FocusCam.app", "cũ")
    macos.install_update(tmp_path / "goi.zip", app, 5, _fake_run())
    assert (app / "phien_ban").read_text() == "mới"
    assert [p.name for p in app.parent.iterdir()] == ["FocusCam.app"]


@pytest.mark.parametrize("bad_at", [1, 2])
def test_mac_update_rolls_back(tmp_path, bad_at) -> None:
    """Bản mới không tự chạy được, trước hoặc sau khi đổi chỗ, thì về bản cũ."""
    app = _app(tmp_path / "Apps" / "FocusCam.app", "cũ")
    with pytest.raises(OSError):
        macos.install_update(tmp_path / "goi.zip", app, 5, _fake_run(bad_at))
    assert (app / "phien_ban").read_text() == "cũ"
    assert [p.name for p in app.parent.iterdir()] == ["FocusCam.app"]


def test_mac_update_needs_a_real_folder(tmp_path) -> None:
    """App mở thẳng từ .dmg nằm ở chỗ chỉ đọc, phải kéo vào Applications trước."""
    app = _app(tmp_path / "AppTranslocation" / "d" / "FocusCam.app", "cũ")
    run = Mock()
    with pytest.raises(OSError, match="Applications"):
        macos.install_update(tmp_path / "goi.zip", app, 5, run)
    run.assert_not_called()


def test_windows_update_starts_the_silent_installer(tmp_path) -> None:
    """Bộ cài lo sao lưu, tự kiểm tra và quay lại; app chỉ mở nó rồi thoát."""
    from focuscam.platform import windows

    popen = Mock()
    package = tmp_path / "goi.exe"
    package.write_bytes(b"x")
    windows.install_update(package, tmp_path / "FocusCam", 5, popen)
    command = popen.call_args.args[0]
    assert "/VERYSILENT" in command and Path(command[0]).read_bytes() == b"x"
    assert Path(command[0]) != package  # Bản gốc bị dọn khi app thoát


def test_signing_script_round_trip(server, tmp_path, monkeypatch, capsys) -> None:
    """Khóa và bản kê do script tạo ra được app chấp nhận."""
    import sys

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from scripts import sign_update

    secret = tmp_path / "bi_mat.key"
    assert sign_update.main(["keygen", str(secret)]) == 0
    public = capsys.readouterr().out.strip().splitlines()[-1]
    assert secret.read_text().strip() not in public
    with pytest.raises(SystemExit):
        sign_update.main(["keygen", str(secret)])  # Không đè khóa đang dùng
    monkeypatch.setenv("FOCUSCAM_UPDATE_KEY", secret.read_text())
    package = tmp_path / "FocusCam-99.1.0-may-thu.zip"
    package.write_bytes(PACKAGE)
    assert sign_update.main(["sign", "99.1.0", str(tmp_path), str(package)]) == 0
    server.files = {p.name: p.read_bytes() for p in tmp_path.glob("*") if p.is_file()}
    config = replace(load_settings().update, url=server.url, public_key=public)
    updater = Updater(config, "may-thu", tmp_path / "x" / "update.json")
    release = updater.check()
    assert release is not None
    updater.download(release, tmp_path / "ra.zip", lambda _: None)
    assert "cryptography" in sys.modules
