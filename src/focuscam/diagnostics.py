"""Nội dung gói chẩn đoán: phiên bản, cấu hình, lỗi. Không ảnh, tiếng, lời nói."""

import re
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import yaml

from . import __version__
from .errors import log_files
from .platform.factory import system_name
from .settings import SupportSettings

KEEP_LINES = 200  # Đủ cho nhiều lỗi liên tiếp mà người dùng vẫn đọc hết được
LIBRARIES = ("numpy", "opencv-contrib-python", "mediapipe", "onnxruntime", "Pillow")
# Mã người thu mẫu và phần chỉ dùng khi phát triển.
SKIPPED = ("evaluation",)
SECRET = re.compile(
    r"AIza[\w-]{20,}|sk-[\w-]{16,}|gh[pousr]_\w{20,}|(?i:bearer\s+)\S+"
    r"|(?i:(?:api[_-]?key|token|password|secret)\s*[=:]\s*)\S+"
)
NOTE = (
    "Gói này không có ảnh, âm thanh, lời nói, điểm số hay khóa. "
    "FocusCam không tự gửi nó đi đâu."
)


def redact(text: str) -> str:
    """Bỏ thư mục nhà (có tên người dùng) và mọi thứ giống khóa."""
    home = str(Path.home())
    for form in (home.replace("\\", "\\\\"), home):
        text = text.replace(form, "~")
    return SECRET.sub("[đã ẩn]", text)


def _library(name: str) -> str:
    try:
        return f"{name} {version(name)}"
    except PackageNotFoundError:
        return f"{name} (không rõ)"


def describe(raw: dict[str, Any], support: SupportSettings) -> str:
    """Toàn bộ gói dưới dạng chữ, để màn hình xem trước đúng bằng tệp sẽ lưu."""
    config = {k: v for k, v in raw.items() if k not in SKIPPED}
    speech = config.get("speech")
    if isinstance(speech, dict) and speech.get("device") is not None:
        # Tên tai nghe thường có tên chủ của nó.
        config["speech"] = {**speech, "device": "(đã chọn riêng)"}
    lines: list[str] = []
    for path in log_files(support.logs_dir):
        lines += path.read_text(encoding="utf-8", errors="replace").splitlines()
    sections = [
        NOTE,
        "",
        "== PHIÊN BẢN",
        f"FocusCam {__version__}",
        system_name(),
        f"Python {sys.version.split()[0]}",
        *map(_library, LIBRARIES),
        "",
        "== CẤU HÌNH",
        *(
            f"{name}: "
            + yaml.safe_dump(
                value, default_flow_style=True, allow_unicode=True, width=10**6
            )
            .removesuffix("...\n")
            .strip()
            for name, value in config.items()
        ),
        "",
        f"== LỖI (tối đa {KEEP_LINES} dòng cuối)",
        *(lines[-KEEP_LINES:] or ["Chưa có lỗi nào."]),
    ]
    return redact("\n".join(sections))
