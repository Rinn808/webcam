"""Đọc camera ở luồng riêng và chỉ giữ khung mới nhất."""

from threading import Condition, Thread

from ..detectors.base import Frame
from ..utils.profiler import PROFILER
from .stream import CameraError, CameraStream


class LatestCamera:
    """Bọc CameraStream cùng giao diện open, read, close.

    OpenCV trên macOS không giữ khung đến giữa hai lần đọc. Vòng lặp chậm hơn
    33 ms một chút sẽ lỡ khung và tụt từ 30 xuống 15 FPS nếu đọc trực tiếp.
    """

    def __init__(self, stream: CameraStream) -> None:
        self._stream = stream
        self._ready = Condition()
        self._thread: Thread | None = None
        self._frame: Frame | None = None
        self._error: Exception | None = None
        self._stop = False

    def open(self) -> None:
        """Mở thiết bị trên luồng gọi vì macOS cần luồng chính để hỏi quyền."""
        if self._thread is not None:
            return
        self._stream.open()
        self._frame, self._error, self._stop = None, None, False
        self._thread = Thread(target=self._pump, name="focuscam-camera", daemon=True)
        self._thread.start()

    def _pump(self) -> None:
        while not self._stop:
            try:
                frame = self._stream.read()
            except Exception as exc:  # Ném lại ở luồng gọi read()
                with self._ready:
                    self._error = exc
                    self._ready.notify()
                return
            PROFILER.tick("camera")
            with self._ready:
                self._frame = frame
                self._ready.notify()

    def read(self) -> Frame:
        """Chờ khung chưa từng trả về; khung cũ hơn đã bị ghi đè."""
        if self._thread is None:
            raise CameraError("Camera đang tắt.")
        with self._ready:
            self._ready.wait_for(lambda: self._frame is not None or self._error)
            if self._error is not None:
                raise self._error
            frame, self._frame = self._frame, None
        assert frame is not None
        return frame

    def close(self) -> None:
        """Dừng luồng đọc trước khi nhả thiết bị, gọi nhiều lần vẫn an toàn."""
        if self._thread is not None:
            self._stop = True
            self._thread.join()
            self._thread = self._frame = None
        self._stream.close()
