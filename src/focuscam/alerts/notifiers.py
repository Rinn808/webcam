"""Các kênh báo. Lệnh hệ thống nhận danh sách tham số, không bao giờ qua shell."""

import logging
import subprocess
from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path

from ..clock import Clock
from ..platform.base import AudioPlayer
from ..voice.lines import Line

logger = logging.getLogger(__name__)

Popen = Callable[..., subprocess.Popen[bytes]]


class BaseNotifier(ABC):
    """Một kênh nhận câu nhắc đã viết sẵn trong config."""

    @abstractmethod
    def send(self, message: str) -> None:
        """Phát câu nhắc mà không chặn vòng lặp video."""

    def send_line(self, line: Line) -> None:
        """Kênh chữ chỉ cần nội dung; kênh giọng nói ghi đè để dùng voice pack."""
        self.send(line.text)

    def cancel(self) -> None:  # noqa: B027 - mặc định không thu hồi là chủ ý
        """Thu hồi khi người dùng đã quay lại; kênh nào không thu được thì bỏ qua."""


class CommandNotifier(BaseNotifier):
    """Chạy một tiến trình nền, dừng tiến trình cũ để tiếng không chồng nhau."""

    def __init__(self, popen: Popen = subprocess.Popen) -> None:
        self._popen = popen
        self._process: subprocess.Popen[bytes] | None = None

    @abstractmethod
    def command(self, message: str) -> list[str]:
        """Danh sách tham số, phần tử đầu là chương trình."""

    def send(self, message: str) -> None:
        """Dừng lệnh cũ rồi chạy lệnh mới mà không chờ kết thúc."""
        self.cancel()
        args = self.command(message)
        try:
            self._process = self._popen(
                args,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                # Bản cài trên Windows không có console nên mỗi lệnh sẽ chớp cửa sổ đen.
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:
            logger.warning("Không chạy được %s: %s", args[0], exc)

    def cancel(self) -> None:
        """Dừng lệnh đang phát, nếu có."""
        if self._process is not None and self._process.poll() is None:
            self._process.terminate()
        self._process = None

    def wait(self) -> None:
        """Chờ lệnh đang chạy kết thúc."""
        if (process := self._process) is not None:
            process.wait()


class SoundNotifier(BaseNotifier):
    """Phát cùng một tệp âm thanh cho mọi câu nhắc."""

    def __init__(self, player: AudioPlayer, path: Path) -> None:
        self._player = player
        self._path = path

    def send(self, message: str) -> None:
        """Phát từ đầu, thay tiếng đang kêu."""
        self._player.play(self._path)

    def cancel(self) -> None:
        """Dừng tiếng đang kêu."""
        self._player.stop()


class OverlayNotifier(BaseNotifier):
    """Giữ banner cho cửa sổ app, tự ẩn sau banner_s giây."""

    def __init__(self, clock: Clock, banner_s: float) -> None:
        self._clock = clock
        self._banner_s = banner_s
        self._message: str | None = None
        self._until = 0.0

    def send(self, message: str) -> None:
        """Thay banner cũ và tính lại thời gian ẩn."""
        self._message = message
        self._until = self._clock.now() + self._banner_s

    def cancel(self) -> None:
        """Ẩn banner ngay."""
        self._message = None

    def text(self, now: float) -> str | None:
        """Câu đang hiện, hoặc None khi đã hết giờ."""
        return self._message if now < self._until else None
