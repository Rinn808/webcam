"""Hỏi ý người dùng trước khi mở camera lần đầu."""

import json
import time
from pathlib import Path
from typing import Protocol

from .files import atomic_write

VERSION = 1  # Tăng khi app bắt đầu lưu hoặc làm thêm điều gì, để hỏi lại
TITLE = "Trước khi bật camera"
LINES = [
    "FocusCam giúp bạn tự theo dõi mình khi học. Không ai khác xem được.",
    "",
    "Ứng dụng xem hình từ camera để đoán bạn đang làm gì và tính điểm tập trung.",
    "Hình ảnh xử lý ngay trên máy rồi bỏ đi. Không lưu video, không gửi đi đâu.",
    "Micro tắt cho tới khi bạn bấm M. Âm thanh không được lưu.",
    "",
    "Có lưu trên máy này: loại hành động, điểm, giờ giấc, cảnh báo, lỗi kỹ thuật,",
    "và tên ứng dụng bạn đang mở (để nhắc việc đang làm dở).",
    "Dữ liệu cũ hơn {days} ngày tự xóa. Bấm T bất cứ lúc nào để xem, xuất hoặc xóa.",
    "",
    "Ứng dụng có thể đoán sai. Đừng dùng kết quả để đánh giá người khác.",
]


class Asker(Protocol):
    """Phần cửa sổ mà việc hỏi ý cần tới."""

    def confirm(self, title: str, lines: list[str], yes: str, no: str) -> bool:
        """True khi người dùng đồng ý."""
        ...


def _agreed(path: Path) -> bool:
    try:
        return int(json.loads(path.read_text(encoding="utf-8"))["version"]) >= VERSION
    except (OSError, ValueError, KeyError, TypeError):
        return False  # Tệp hỏng thì hỏi lại


def ensure_consent(path: Path, window: Asker, keep_days: int) -> bool:
    """Hỏi một lần cho mỗi phiên bản nội dung; False thì không được mở camera."""
    if _agreed(path):
        return True
    lines = [line.format(days=keep_days) for line in LINES]
    if not window.confirm(TITLE, lines, "Đồng ý", "Thoát"):
        return False
    data = {"version": VERSION, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    atomic_write(path, json.dumps(data).encode("utf-8"))
    return True
