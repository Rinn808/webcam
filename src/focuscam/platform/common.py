"""Bản cài đặt chạy được trên cả hai hệ điều hành."""

import logging
from collections.abc import Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from threading import Lock, Thread
from typing import Any

from ..alerts.notifiers import BaseNotifier
from .base import AudioPlayer

logger = logging.getLogger(__name__)
# PortAudio không an toàn khi hai luồng cùng mở hoặc đóng thiết bị.
PORTAUDIO = Lock()


class SoundDevicePlayer(AudioPlayer):
    """Mở loa ở luồng riêng vì lần mở đầu có thể mất hàng trăm mili giây.

    shortcut: PortAudio nhớ loa mặc định từ lúc khởi động, cắm tai nghe giữa phiên
    phải mở lại ứng dụng. Nạp lại PortAudio sẽ ngắt micro đang thu.
    """

    def __init__(self) -> None:
        self._worker = ThreadPoolExecutor(1, thread_name_prefix="focuscam-audio")
        self._stream: Any = None

    def play(self, *paths: Path) -> Future[None]:
        """Xếp lệnh phát rồi trả về ngay."""
        done: Future[None] = Future()
        self._worker.submit(self._start, paths, done)
        return done

    def stop(self) -> None:
        """Đi cùng hàng đợi nên luôn dừng đúng tiếng vừa được yêu cầu."""
        self._worker.submit(self._close)

    def _close(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            with PORTAUDIO:
                stream.abort()  # close thẳng thì không báo là đã dừng
                stream.close()

    def _start(self, paths: Sequence[Path], done: Future[None]) -> None:
        try:
            self._close()
            import sounddevice

            data, rate = _join(paths)
            position = 0

            def fill(out: Any, frames: int, when: object, status: object) -> None:
                nonlocal position
                chunk = data[position : position + frames]
                out[: len(chunk)] = chunk
                out[len(chunk) :] = 0
                position += frames
                if position >= len(data):
                    raise sounddevice.CallbackStop

            def finish() -> None:
                if not done.done():
                    done.set_result(None)

            with PORTAUDIO:
                self._stream = sounddevice.OutputStream(
                    samplerate=rate,
                    channels=data.shape[1],
                    dtype="float32",
                    latency="high",  # Đệm dài để máy bận không làm rè tiếng
                    callback=fill,
                    finished_callback=finish,
                )
                self._stream.start()
        except Exception as exc:  # Luồng nền: lỗi loa không được mất dấu
            logger.warning("Không phát được %s: %s", [p.name for p in paths], exc)
            if not done.done():
                done.set_exception(exc)


def _join(paths: Sequence[Path]) -> tuple[Any, int]:
    import numpy as np
    import soundfile

    parts = [soundfile.read(p, dtype="float32", always_2d=True) for p in paths]
    (rate,) = {rate for _, rate in parts}  # Các đoạn của một gói cùng tần số
    return np.concatenate([data for data, _ in parts]), rate


class PlyerNotifier(BaseNotifier):
    """Thông báo dự phòng khi thiếu công cụ riêng của hệ điều hành."""

    def __init__(self, title: str) -> None:
        self.title = title

    def send(self, message: str) -> None:
        """Gọi ở luồng nền vì plyer chờ hệ điều hành trả lời."""
        Thread(target=self._notify, args=(message,), daemon=True).start()

    def _notify(self, message: str) -> None:
        try:
            from plyer import notification

            notification.notify(title=self.title, message=message, app_name=self.title)
        except Exception as exc:  # plyer ném nhiều kiểu lỗi tùy hệ điều hành
            logger.warning("Không hiện được thông báo: %s", exc)
