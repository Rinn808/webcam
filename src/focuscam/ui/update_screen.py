"""Hỏi trước khi cập nhật, lúc người dùng đã đóng phiên học."""

import logging
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory

from .. import __version__
from ..errors import PROBLEMS
from ..update import Updater
from .window import PreviewWindow

logger = logging.getLogger(__name__)
TITLE = "Cập nhật FocusCam"


class UpdateScreen:
    """Không bao giờ tự cài: chưa bấm Cập nhật thì chưa tải gì."""

    def __init__(
        self,
        window: PreviewWindow,
        updater: Updater,
        install: Callable[[Path], None],
    ) -> None:
        self._window = window
        self._updater = updater
        self._install = install

    def offer(self) -> None:
        """Không làm gì khi không có bản mới."""
        release = self._updater.wait()
        if release is None:
            return
        lines = [
            f"Có bản {release.version}. Bạn đang dùng bản {__version__}.",
            f"Dung lượng tải: {release.size / 1024**2:.0f} MB.",
            "",
            "Bản mới được kiểm tra chữ ký trước khi cài. Nếu bản mới không chạy được,",
            "FocusCam tự quay lại bản đang dùng. Dữ liệu của bạn giữ nguyên.",
            "",
            "Muốn tắt việc hỏi bản mới: bấm T trong ứng dụng, chọn Cập nhật.",
        ]
        if not self._window.confirm(TITLE, lines, "Cập nhật", "Để sau"):
            return
        try:
            with TemporaryDirectory(prefix="focuscam-") as folder:
                package = Path(folder) / release.name
                self._updater.download(release, package, self._progress)
                self._window.notice(TITLE, ["Đang cài và chạy thử bản mới..."])
                self._install(package)
        except Exception as exc:  # Lỗi nào cũng phải nói rõ bản cũ vẫn còn
            logger.error("[UPD-02] %s", exc)
            problem = PROBLEMS["UPD-02"]
            lines = [problem.cause, problem.fix, "", f"Chi tiết: {exc}"]
            title = f"UPD-02: {problem.title}"
            self._window.menu(title, lines, (("0", "Đóng"),))
            return
        lines = [f"Lần mở tới bạn sẽ dùng bản {release.version}."]
        self._window.menu(TITLE, lines, (("0", "Đóng"),))

    def _progress(self, part: float) -> None:
        self._window.notice(TITLE, [f"Đang tải: {part:.0%}"])
