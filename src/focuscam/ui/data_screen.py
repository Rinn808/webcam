"""Màn hình "Dữ liệu của tôi": xem, xuất và xóa. Camera đã tắt khi màn hình này mở."""

import logging
import sqlite3
import time
from collections.abc import Callable
from pathlib import Path

from ..errors import code_of
from ..storage.mydata import MyData, Session
from ..update import Updater
from .support_screen import SupportScreen
from .window import PreviewWindow

logger = logging.getLogger(__name__)
TITLE = "Dữ liệu của tôi"
BACK = ("0", "Quay lại")
PER_PAGE = 7


def _size(count: float) -> str:
    return f"{count / 1024:.0f} KB" if count < 1024**2 else f"{count / 1024**2:.1f} MB"


def _when(session: Session) -> str:
    start = time.strftime("%d/%m/%Y %H:%M", time.localtime(session.start))
    minutes = max(1, round((session.end - session.start) / 60))
    return f"{start}, {minutes} phút"


class DataScreen:
    """Chỉ mở khi người dùng bấm T; không gửi gì ra ngoài máy."""

    def __init__(
        self,
        window: PreviewWindow,
        data: MyData,
        exports: Path,
        keep_days: int,
        support: SupportScreen | None = None,
        updater: Updater | None = None,
        uninstall: Callable[[], None] | None = None,
    ) -> None:
        self._window = window
        self._data = data
        self._exports = exports
        self._keep_days = keep_days
        self._support = support
        self._updater = updater
        self._uninstall = uninstall
        self._erasing = self._removing = False

    def _summary(self) -> list[str]:
        places = self._data.places()
        lines = [
            f"{p.name}: {len(p.files)} tệp, {_size(p.size)}. Ở {p.path}" for p in places
        ] or ["Chưa có dữ liệu nào."]
        return [
            *lines,
            "",
            "Tất cả chỉ nằm trên máy này. Không lưu video hay âm thanh.",
            f"Dữ liệu cũ hơn {self._keep_days} ngày tự xóa khi mở ứng dụng.",
        ]

    def _options(self) -> list[tuple[str, str]]:
        options = [("1", "Xuất"), ("2", "Xóa từng phiên"), ("3", "Xóa tất cả")]
        if self._support is not None:
            options.append(("4", "Gói chẩn đoán"))
        if self._updater is not None and self._updater.available:
            state = "bật" if self._updater.enabled else "tắt"
            options.append(("5", f"Cập nhật: đang {state}"))
        if self._uninstall is not None:
            options.append(("6", "Gỡ ứng dụng"))
        return [*options, BACK]

    def open(self, current: int | None) -> bool:
        """Trả True khi ứng dụng cần đóng để finish() xóa hoặc gỡ."""
        note = ""
        while True:
            lines, options = self._summary(), self._options()
            key = self._window.menu(
                TITLE, [note, "", *lines] if note else lines, options
            )
            note = ""
            try:
                if key == "1":
                    note = f"Đã xuất: {self._data.export(self._exports)}"
                elif key == "2":
                    note = self._pick(current)
                elif key == "3":
                    self._erasing = self._sure("Xóa tất cả dữ liệu?", lines[:-3])
                elif key == "4" and self._support is not None:
                    note = self._support.export()
                elif key == "5" and self._updater is not None:
                    self._updater.toggle()
                elif key == "6":
                    self._ask_uninstall()
                else:
                    return False
            except (sqlite3.Error, OSError) as exc:
                logger.error("[%s] Dữ liệu của tôi: %s", code_of(exc), exc)
                note = f"Chưa làm được: {exc}. Hãy đóng cửa sổ FocusCam khác rồi thử."
            if self._erasing or self._removing:
                return True

    def _ask_uninstall(self) -> None:
        lines = [
            "FocusCam sẽ đóng và chuyển vào Thùng rác.",
            "",
            "Bạn muốn làm gì với dữ liệu đã lưu trên máy này?",
            "Dữ liệu đã xóa thì không lấy lại được.",
        ]
        options = (("1", "Gỡ và xóa dữ liệu"), ("2", "Gỡ, giữ dữ liệu"), BACK)
        key = self._window.menu("Gỡ FocusCam?", lines, options)
        self._removing = key in ("1", "2")
        self._erasing = key == "1"

    def finish(self) -> None:
        """Gọi sau khi open() trả True và mọi tệp đã đóng."""
        lines = []
        try:
            if self._erasing:
                lines.append(f"Đã xóa {self._data.delete_all()} tệp dữ liệu.")
            if self._removing and self._uninstall is not None:
                self._uninstall()
                lines.append("Đã chuyển FocusCam vào Thùng rác.")
        except OSError as exc:
            logger.error("[%s] Chưa làm xong: %s", code_of(exc), exc)
            lines.append(f"Chưa làm xong: {exc}. Hãy mở lại FocusCam và thử lần nữa.")
        self._window.menu(TITLE, lines, (("0", "Đóng"),))

    def _sure(self, title: str, lines: list[str]) -> bool:
        lines = [*lines, "", "Không lấy lại được sau khi xóa."]
        return self._window.confirm(title, lines, "Xóa", "Không xóa")

    def _pick(self, current: int | None) -> str:
        page = 0
        while True:
            sessions = [s for s in self._data.sessions() if s.id != current]
            if not sessions:
                return "Không có phiên cũ nào."
            pages = -(-len(sessions) // PER_PAGE)
            page %= pages
            shown = sessions[page * PER_PAGE : (page + 1) * PER_PAGE]
            options = [(str(i + 1), f"#{s.id}") for i, s in enumerate(shown)]
            if pages > 1:
                options.append(("8", "Trang sau"))
            lines = [
                f"{i + 1}.  Phiên #{s.id}: {_when(s)}" for i, s in enumerate(shown)
            ]
            title = f"Chọn phiên để xóa (trang {page + 1}/{pages})"
            key = self._window.menu(title, lines, (*options, BACK))
            if key == "8":
                page += 1
            elif key in {k for k, _ in options}:
                chosen = shown[int(key) - 1]
                detail = "Gồm nhật ký, báo cáo, bản ghi số đo và ảnh của phiên này."
                if self._sure(f"Xóa phiên #{chosen.id}?", [_when(chosen), detail]):
                    self._data.delete_session(chosen.id)
                    return f"Đã xóa phiên #{chosen.id}."
            else:
                return ""
