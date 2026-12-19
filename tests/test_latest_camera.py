"""Luồng camera chỉ giữ khung mới nhất, chuyển lỗi và dừng sạch."""

from threading import Event
from unittest.mock import Mock

import pytest

from focuscam.camera.latest import LatestCamera
from focuscam.camera.stream import CameraError, CameraStream


def test_old_frames_are_dropped() -> None:
    """Đọc chậm vẫn nhận khung cuối, rồi nhận lỗi của thiết bị."""
    produced, resume = Event(), Event()
    frames = iter([1, 2, 3])

    def read() -> int:
        frame = next(frames, None)
        if frame is None:
            produced.set()
            resume.wait(2)
            raise CameraError("mất camera")
        return frame

    stream = Mock(spec=CameraStream)
    stream.read.side_effect = read
    camera = LatestCamera(stream)
    camera.open()
    assert produced.wait(2)
    assert camera.read() == 3
    resume.set()
    with pytest.raises(CameraError, match="mất camera"):
        camera.read()
    camera.close()
    camera.close()
    with pytest.raises(CameraError, match="đang tắt"):
        camera.read()


def test_close_joins_before_release_and_can_reopen() -> None:
    """Không nhả thiết bị khi luồng còn đọc; tạm dừng rồi bật lại được."""
    stream = Mock(spec=CameraStream)
    stream.read.return_value = 7
    camera = LatestCamera(stream)
    for _ in range(2):
        camera.open()
        assert camera.read() == 7
        camera.close()
        count = stream.read.call_count
        assert not Event().wait(0.02) and stream.read.call_count == count
    assert stream.open.call_count == stream.close.call_count == 2


def test_open_failure_starts_no_thread() -> None:
    stream = Mock(spec=CameraStream)
    stream.open.side_effect = CameraError
    camera = LatestCamera(stream)
    with pytest.raises(CameraError):
        camera.open()
    stream.read.assert_not_called()
