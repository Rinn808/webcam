"""Tìm và tải bản mới. Máy chủ chỉ thấy số phiên bản (và địa chỉ mạng của máy)."""

import base64
import binascii
import json
import logging
import re
import ssl
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from http.client import HTTPException, HTTPResponse
from pathlib import Path
from threading import Thread
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPSHandler, build_opener

from . import __version__
from .files import atomic_write
from .settings import UpdateSettings

logger = logging.getLogger(__name__)
CHUNK = 1 << 20
MANIFEST_LIMIT = 1 << 16
LOCAL = "127.0.0.1"
NAME = re.compile(r"[\w][\w.-]*")
VERSION = re.compile(r"\d+\.\d+\.\d+")


class UpdateError(RuntimeError):
    """Bản cập nhật không tải được hoặc không đáng tin."""

    code = "UPD-01"


@dataclass(frozen=True)
class Release:
    """Một bản mới đã kiểm tra chữ ký."""

    version: str
    url: str
    name: str
    sha256: str
    size: int


def _number(version: str) -> tuple[int, ...]:
    return tuple(map(int, version.split(".")))


class Updater:
    """Bản kê có chữ ký Ed25519; gói cài phải khớp SHA-256 ghi trong bản kê."""

    def __init__(self, config: UpdateSettings, package: str, choice: Path) -> None:
        self._cfg = config
        self._package = package  # Tên loại máy trong bản kê, ví dụ macos-arm64
        self._choice = choice
        self._thread: Thread | None = None
        self._found: Release | None = None

    @property
    def available(self) -> bool:
        """Bản phát hành này có nơi cập nhật và IT không tắt."""
        return self._cfg.enabled and bool(self._cfg.url and self._cfg.public_key)

    @property
    def enabled(self) -> bool:
        """Người dùng chưa tắt."""
        if not self.available:
            return False
        try:
            return bool(json.loads(self._choice.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return True

    def toggle(self) -> None:
        """Nhớ lựa chọn cho lần mở sau."""
        atomic_write(self._choice, json.dumps(not self.enabled).encode())

    def _open(self, url: str) -> HTTPResponse:
        import certifi  # Máy sạch không có bộ chứng chỉ mà OpenSSL của Python tìm

        parts = urlsplit(url)
        if parts.scheme != "https" and parts.hostname != LOCAL:
            raise UpdateError("Địa chỉ cập nhật phải là https.")
        context = ssl.create_default_context(cafile=certifi.where())
        opener = build_opener(HTTPSHandler(context=context))
        opener.addheaders = [("User-Agent", f"FocusCam/{__version__}")]
        response: HTTPResponse = opener.open(url, timeout=self._cfg.timeout_s)
        # GitHub chuyển hướng sang máy chủ tệp; đích cũng phải là https.
        if urlsplit(response.geturl()).scheme != parts.scheme:
            response.close()
            raise UpdateError("Địa chỉ cập nhật phải là https.")
        return response

    def _read(self, url: str) -> bytes:
        with self._open(url) as response:
            return response.read(MANIFEST_LIMIT)

    def _verify(self, manifest: bytes, signature: bytes) -> None:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        try:
            key = base64.b64decode(self._cfg.public_key, validate=True)
            raw = base64.b64decode(signature.strip(), validate=True)
            Ed25519PublicKey.from_public_bytes(key).verify(raw, manifest)
        except (InvalidSignature, binascii.Error, ValueError) as exc:
            raise UpdateError("Chữ ký của bản cập nhật không đúng.") from exc

    def check(self) -> Release | None:
        """Bản mới hơn cho loại máy này, None khi đang dùng bản mới nhất."""
        try:
            manifest = self._read(self._cfg.url)
            self._verify(manifest, self._read(f"{self._cfg.url}.sig"))
            data = json.loads(manifest)
            version, entry = data["version"], data["files"].get(self._package)
            if not VERSION.fullmatch(version):
                raise UpdateError(f"Số phiên bản lạ: {version}")
            if entry is None or _number(version) <= _number(__version__):
                return None
            name, digest, size = entry["name"], entry["sha256"], int(entry["size"])
        except (OSError, HTTPException) as exc:
            raise UpdateError(f"Không hỏi được bản mới: {exc}") from exc
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise UpdateError(f"Bản kê cập nhật sai định dạng: {exc}") from exc
        if not NAME.fullmatch(name) or not 0 < size <= self._cfg.max_mb << 20:
            raise UpdateError("Bản kê cập nhật có tên hoặc cỡ gói không hợp lệ.")
        return Release(version, urljoin(self._cfg.url, name), name, digest, size)

    def download(
        self, release: Release, path: Path, progress: Callable[[float], None]
    ) -> None:
        """Tải và so SHA-256; sai bất cứ điều gì thì không để lại tệp."""
        digest, count = sha256(), 0
        try:
            with self._open(release.url) as response, path.open("wb") as out:
                while chunk := response.read(CHUNK):
                    count += len(chunk)
                    if count > release.size:
                        break
                    digest.update(chunk)
                    out.write(chunk)
                    progress(count / release.size)
            if count != release.size or digest.hexdigest() != release.sha256:
                raise UpdateError("Gói tải về không khớp bản kê đã ký.")
        except (OSError, HTTPException) as exc:
            path.unlink(missing_ok=True)
            raise UpdateError(f"Không tải được bản mới: {exc}") from exc
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    def start(self) -> None:
        """Hỏi ở luồng nền để không làm chậm lúc mở ứng dụng."""
        if self.enabled and self._thread is None:
            self._thread = Thread(target=self._look, name="focuscam-update")
            self._thread.daemon = True
            self._thread.start()

    def _look(self) -> None:
        try:
            self._found = self.check()
        except Exception as exc:  # Luồng nền: không có bản mới cũng không sao
            logger.warning("[UPD-01] %s", exc)

    def wait(self) -> Release | None:
        """Kết quả lần hỏi; chờ không quá thời hạn mạng."""
        if self._thread is not None:
            self._thread.join(self._cfg.timeout_s)
        return self._found
