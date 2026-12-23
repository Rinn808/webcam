"""Xác thực các gói MediaPipe, YOLO và Silero trước khi sử dụng."""

from hashlib import sha256
from pathlib import Path

from .files import atomic_write

MODEL_SHA256 = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"
POSE_SHA256 = "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a"
HAND_SHA256 = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
YOLO_SHA256 = "b1a053916c9d667d05a53bfb43764a0aabb11dee20795af75b8ce408760685d3"
VAD_SHA256 = "59892301a48e373121ff29ef512598b4e5ff7ebba1a461e05d490fb3c21b354b"
HELP = "Cài lại FocusCam. Chạy từ mã nguồn thì chạy: python3 tasks.py install"


class ModelError(RuntimeError):
    """Thiếu model hoặc model sai phiên bản."""

    code = "MDL-01"


def _check(payload: bytes, digest: str) -> None:
    if sha256(payload).hexdigest() != digest:
        raise ModelError(f"SHA-256 của model không khớp. {HELP}")


def verify_model(path: Path, digest: str = MODEL_SHA256) -> bytes:
    """Trả nội dung đã xác thực để MediaPipe không phải mở đường dẫn có dấu."""
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise ModelError(f"Không đọc được model {path}. {HELP}") from exc
    _check(payload, digest)
    return payload


def install_model(path: Path, payload: bytes, digest: str = MODEL_SHA256) -> None:
    """Kiểm tra nội dung tải về trước khi thay thế model."""
    _check(payload, digest)
    atomic_write(path, payload)
