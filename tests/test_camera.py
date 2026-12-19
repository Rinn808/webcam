"""Kiểm tra CameraStream bằng thiết bị giả, không truy cập webcam."""

from dataclasses import replace
from unittest.mock import Mock

import cv2
import numpy as np
import pytest
from conftest import FakePermissions

from focuscam.camera.stream import CameraError, CameraStream
from focuscam.platform.base import CameraBackend
from focuscam.settings import load_settings


@pytest.fixture
def capture(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Thay bộ mở camera của OpenCV trước khi tạo luồng."""
    device = Mock(spec=cv2.VideoCapture)
    device.isOpened.return_value = True
    device.set.return_value = True
    monkeypatch.setattr(cv2, "VideoCapture", Mock(return_value=device))
    return device


def stream_for(permissions=None, mirror: bool = True) -> CameraStream:
    config = replace(load_settings().camera, mirror=mirror)
    backend = CameraBackend(cv2.CAP_AVFOUNDATION)
    return CameraStream(config, backend, permissions or FakePermissions())


@pytest.mark.parametrize("mirror", [True, False])
def test_read_and_close(capture: Mock, mirror: bool) -> None:
    """Lật ngang theo cấu hình và chỉ giải phóng thiết bị một lần."""
    frame = np.arange(18, dtype=np.uint8).reshape(2, 3, 3)
    capture.read.return_value = (True, frame)
    stream = stream_for(mirror=mirror)
    stream.open()
    np.testing.assert_array_equal(stream.read(), frame[:, ::-1] if mirror else frame)
    stream.close()
    stream.close()
    capture.release.assert_called_once_with()
    with pytest.raises(CameraError):
        stream.read()
    capture.read.assert_called_once_with()


def test_camera_unavailable(capture: Mock) -> None:
    """Nhả thiết bị cả khi camera bận hoặc chưa được cấp quyền."""
    capture.isOpened.return_value = False
    stream = stream_for()
    with pytest.raises(CameraError):
        stream.open()
    capture.release.assert_called_once_with()
    capture.read.assert_not_called()


def test_denied_before_open(capture: Mock) -> None:
    """Không khởi tạo OpenCV khi macOS từ chối quyền."""
    denied = FakePermissions(PermissionError("Bị từ chối."))
    with pytest.raises(CameraError, match="Privacy"):
        stream_for(denied).open()
    cv2.VideoCapture.assert_not_called()


@pytest.mark.parametrize(
    "result",
    [(False, None), (True, None), (True, np.empty((0, 0, 3), dtype=np.uint8))],
)
def test_invalid_frame(capture: Mock, result: tuple[bool, object]) -> None:
    """Báo lỗi khi luồng bị ngắt hoặc trả ảnh rỗng."""
    capture.read.return_value = result
    stream = stream_for()
    stream.open()
    with pytest.raises(CameraError):
        stream.read()
    stream.close()
    capture.release.assert_called_once_with()


def test_opencv_open_error(capture: Mock) -> None:
    """Đổi ngoại lệ từ bộ mở thiết bị thành lỗi camera."""
    cv2.VideoCapture.side_effect = cv2.error("open failed")
    with pytest.raises(CameraError):
        stream_for().open()
    capture.read.assert_not_called()


def test_opencv_read_error(capture: Mock) -> None:
    """Không để ngoại lệ OpenCV lọt ra khi đọc ảnh."""
    capture.read.side_effect = cv2.error("read failed")
    stream = stream_for()
    stream.open()
    with pytest.raises(CameraError):
        stream.read()
    stream.close()
    capture.release.assert_called_once_with()


def test_backend_falls_back_when_first_api_gives_no_frame(monkeypatch) -> None:
    """MSMF mở được nhưng không trả ảnh thì nhả thiết bị rồi thử DSHOW."""
    silent, good = Mock(spec=cv2.VideoCapture), Mock(spec=cv2.VideoCapture)
    silent.read.return_value = (False, None)
    opened = Mock(side_effect=[silent, good])
    monkeypatch.setattr(cv2, "VideoCapture", opened)
    backend = CameraBackend(cv2.CAP_MSMF, cv2.CAP_DSHOW, fourcc="MJPG")
    assert backend.open(load_settings().camera) is good
    assert [c.args[1] for c in opened.call_args_list] == [cv2.CAP_MSMF, cv2.CAP_DSHOW]
    silent.release.assert_called_once()
    first = good.set.call_args_list[0].args
    assert first == (cv2.CAP_PROP_FOURCC, cv2.VideoWriter.fourcc(*"MJPG"))
