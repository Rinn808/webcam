"""Giao diện chung mà mỗi hệ điều hành cài đặt theo cách riêng."""

import logging
import os
import subprocess
from abc import ABC, abstractmethod
from collections.abc import Callable
from concurrent.futures import Future
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import cv2

if TYPE_CHECKING:
    from ..settings import CameraSettings

logger = logging.getLogger(__name__)

Device = Literal["camera", "micro"]


class PlatformError(RuntimeError):
    """Hệ điều hành chưa được hỗ trợ."""

    code = "SYS-02"


class Access(StrEnum):
    """Trạng thái quyền, giá trị là chữ hiện cho người dùng."""

    NOT_DETERMINED = "chưa hỏi"
    RESTRICTED = "bị máy khóa"
    DENIED = "đã từ chối"
    AUTHORIZED = "đã cho phép"
    UNKNOWN = "hệ điều hành không cho biết"


class Permissions(ABC):
    """Quyền dùng camera và micro."""

    @abstractmethod
    def status(self, device: Device) -> Access:
        """Quyền hiện tại, không hỏi người dùng."""

    @abstractmethod
    def ensure(self, device: Device, timeout: int) -> None:
        """Ném PermissionError khi hệ điều hành cho biết quyền bị từ chối."""

    @abstractmethod
    def help(self, device: Device) -> str:
        """Nơi bật quyền trong phần cài đặt của hệ điều hành."""


class AudioPlayer(ABC):
    """Phát tệp âm thanh mà không chặn luồng video."""

    @abstractmethod
    def play(self, *paths: Path) -> Future[None]:
        """Trả về ngay và thay tiếng đang phát; các tệp được ghép liền nhau.

        Future xong khi phát hết hoặc bị dừng, mang lỗi khi không phát được.
        """

    @abstractmethod
    def stop(self) -> None:
        """Dừng tệp đang phát, nếu có."""


class Desktop(ABC):
    """Hộp thoại một dòng và tên ứng dụng ở phía trước. Chỉ gọi từ luồng chính."""

    def __init__(
        self, popen: Callable[..., "subprocess.Popen[bytes]"] = subprocess.Popen
    ) -> None:
        self._popen = popen
        self.dialog: subprocess.Popen[bytes] | None = None

    @abstractmethod
    def command(self, question: str) -> list[str]:
        """Lệnh mở hộp thoại, in câu trả lời dạng UTF-8 ra stdout."""

    @abstractmethod
    def _front(self) -> tuple[int, str] | None:
        """Mã tiến trình và tên ứng dụng. Không đọc tiêu đề hay nội dung cửa sổ."""

    def ask(self, question: str) -> None:
        """Mở hộp thoại ở tiến trình riêng để video vẫn chạy."""
        try:
            self.dialog = self._popen(
                self.command(question),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            logger.warning("Không mở được hộp thoại: %s", exc)

    def answer(self) -> str | None:
        """Câu vừa gõ, trả đúng một lần; None khi còn chờ hoặc đã bỏ qua."""
        if self.dialog is None or self.dialog.poll() is None:
            return None
        text, _ = self.dialog.communicate()
        self.dialog = None
        return text.decode("utf-8", "replace").strip() or None

    def front_app(self) -> str | None:
        """None khi không đọc được, hoặc khi đó là FocusCam hay hộp thoại của nó."""
        found = self._front()
        if found is None:
            return None
        pid, name = found
        own = {os.getpid(), self.dialog.pid if self.dialog else None}
        return None if pid in own else name

    def close(self) -> None:
        """Đóng hộp thoại chưa được trả lời."""
        if self.dialog is not None:
            self.dialog.kill()
            self.dialog.communicate()
            self.dialog = None


class CameraBackend:
    """Thử lần lượt các API của OpenCV đến khi camera hoạt động."""

    def __init__(self, *apis: int, fourcc: str | None = None) -> None:
        self.apis = apis
        self.fourcc = fourcc

    def open(self, config: "CameraSettings") -> cv2.VideoCapture | None:
        """None khi không API nào mở được camera."""
        for api in self.apis:
            capture = cv2.VideoCapture(config.index, api)
            if capture.isOpened():
                self._configure(capture, config)
                # Có driver báo mở được nhưng không trả ảnh; API cuối để read() báo lỗi.
                if api == self.apis[-1] or capture.read()[0]:
                    return capture
            capture.release()
        return None

    def _configure(self, capture: cv2.VideoCapture, config: "CameraSettings") -> None:
        # Một số camera chỉ hỗ trợ một số chế độ. Vẫn đo FPS từ ảnh thực.
        if self.fourcc is not None:
            code = cv2.VideoWriter.fourcc(*self.fourcc)
            capture.set(cv2.CAP_PROP_FOURCC, code)
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, config.width)
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, config.height)
        capture.set(cv2.CAP_PROP_FPS, config.fps)
