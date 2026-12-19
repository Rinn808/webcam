"""Giao diện chung mà mỗi hệ điều hành cài đặt theo cách riêng."""

from abc import ABC, abstractmethod
from concurrent.futures import Future
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import cv2

if TYPE_CHECKING:
    from ..settings import CameraSettings

Device = Literal["camera", "micro"]


class PlatformError(RuntimeError):
    """Hệ điều hành chưa được hỗ trợ."""


class Permissions(ABC):
    """Quyền dùng camera và micro."""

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
