"""Mở, đọc và trả camera về cho hệ điều hành."""

import logging

import cv2
import numpy as np
from numpy.typing import NDArray

from ..platform.base import CameraBackend, Permissions
from ..settings import CameraSettings

logger = logging.getLogger(__name__)
CAMERA_HELP = (
    "Đóng ứng dụng khác đang dùng camera. Máy có nhiều camera thì đổi camera.index "
    "trong cấu hình. "
)


class CameraError(RuntimeError):
    """Camera không khả dụng hoặc ngừng cung cấp hình ảnh."""

    def __init__(self, message: str = "", code: str = "CAM-02") -> None:
        super().__init__(message)
        self.code = code


class CameraStream:
    """Đọc ảnh BGR từ một webcam cục bộ, không ghi ảnh ra đĩa."""

    def __init__(
        self, config: CameraSettings, backend: CameraBackend, permissions: Permissions
    ) -> None:
        self._config = config
        self._backend = backend
        self._permissions = permissions
        self._help = CAMERA_HELP + permissions.help("camera")
        self._capture: cv2.VideoCapture | None = None

    def open(self) -> None:
        """Mở camera một lần và trả thiết bị ngay nếu khởi tạo thất bại."""
        if self._capture is not None:
            return
        index = self._config.index
        try:
            self._permissions.ensure("camera", self._config.permission_timeout_s)
            logger.info("Đang mở camera %d.", index)
            self._capture = self._backend.open(self._config)
        except PermissionError as exc:
            raise CameraError(f"{exc} {self._help}", "CAM-01") from exc
        except (cv2.error, OverflowError) as exc:
            raise CameraError(f"Không mở được camera {index}. {self._help}") from exc
        if self._capture is None:
            raise CameraError(f"Không mở được camera {index}. {self._help}")
        logger.info(
            "Camera đang bật. P tạm dừng, C hiệu chuẩn, L bật/tắt trục, Q thoát."
        )

    def read(self) -> NDArray[np.uint8]:
        """Đọc một khung hợp lệ, tùy chọn lật ảnh như gương."""
        if self._capture is None:
            raise CameraError("Camera đang tắt.")
        try:
            ok, frame = self._capture.read()
            if not ok or frame is None or frame.size == 0:
                raise CameraError(
                    f"Camera không trả về hình ảnh. {self._help}", "CAM-03"
                )
            image = cv2.flip(frame, 1) if self._config.mirror else frame
            return np.asarray(image, np.uint8)
        except cv2.error as exc:
            raise CameraError(f"Lỗi đọc camera. {self._help}", "CAM-03") from exc

    def close(self) -> None:
        """Giải phóng camera, cho phép gọi nhiều lần an toàn."""
        if self._capture is not None:
            capture, self._capture = self._capture, None
            capture.release()
            logger.info("Đã giải phóng camera.")
