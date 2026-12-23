"""Trang báo lỗi và trang xem trước gói chẩn đoán."""

import logging
import time
from collections.abc import Callable
from pathlib import Path
from textwrap import wrap

from ..errors import PROBLEMS
from ..files import atomic_write
from .window import PreviewWindow

logger = logging.getLogger(__name__)
PER_PAGE = 17
COLUMNS = 100  # Vừa bề ngang trang ở cỡ chữ của menu


class SupportScreen:
    """Chỉ lưu tệp sau khi người dùng đã xem và bấm Lưu; không gửi đi đâu."""

    def __init__(
        self, window: PreviewWindow, describe: Callable[[], str], exports: Path
    ) -> None:
        self._window = window
        self._describe = describe
        self._exports = exports

    def export(self) -> str:
        """Cho xem từng trang rồi hỏi lưu; trả câu kết quả, rỗng nếu không lưu."""
        text = self._describe()
        rows = [
            row
            for line in text.splitlines()
            for row in (wrap(line, COLUMNS, drop_whitespace=False) or [""])
        ]
        pages = [rows[i : i + PER_PAGE] for i in range(0, len(rows), PER_PAGE)]
        page = 0
        while True:
            options = [("1", "Lưu"), ("0", "Không lưu")]
            if len(pages) > 1:
                options.append(("8", "Trang sau"))
            title = f"Xem trước gói chẩn đoán ({page + 1}/{len(pages)})"
            key = self._window.menu(title, pages[page], options)
            if key == "8":
                page = (page + 1) % len(pages)
                continue
            if key != "1":
                return ""
            path = self._exports / time.strftime("FocusCam_chan_doan_%Y%m%d_%H%M%S.txt")
            try:
                atomic_write(path, text.encode("utf-8"))
            except OSError as exc:
                logger.error("[DAT-02] %s", exc)
                return f"Chưa lưu được: {exc}"
            return f"Đã lưu: {path}"

    def problem(self, code: str, detail: str) -> None:
        """Bản cài không có Terminal nên lỗi dừng ứng dụng phải hiện ở đây."""
        problem, note = PROBLEMS[code], ""
        while True:
            lines = [
                f"Nguyên nhân: {problem.cause}",
                f"Cách sửa: {problem.fix}",
                "",
                f"Chi tiết: {detail}",
                "",
                note,
            ]
            options = (("1", "Xuất gói chẩn đoán"), ("0", "Đóng"))
            if self._window.menu(f"{code}: {problem.title}", lines, options) != "1":
                return
            note = self.export()
