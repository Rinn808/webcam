"""Thu âm vào bộ đệm vòng trong RAM, không bao giờ ghi ra đĩa."""

import logging
from dataclasses import dataclass
from enum import StrEnum
from threading import Lock, Thread
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ..clock import Clock
from ..errors import explain
from ..platform.base import Permissions
from ..platform.common import PORTAUDIO
from .config import SpeechSettings

logger = logging.getLogger(__name__)

RATE = 16_000  # Whisper chỉ nhận 16 kHz
SILENCE = -120.0  # dBFS khi không có mẫu nào
BLOCK = RATE // 20  # Đo độ lớn theo từng 50 ms
LOUD_PERCENTILE = 90
STALE_S = 1.0  # Thiết bị ngừng gửi mẫu lâu hơn mức này thì coi như im lặng
LOST_S = 3.0  # Tai nghe Bluetooth đổi chế độ có thể ngắt 1–2 giây
Audio = NDArray[np.float32]
NO_LIBRARY, NO_DEVICE = explain("MIC-02"), explain("MIC-03")
LOST, BUSY = explain("MIC-04"), explain("MIC-05")


class MicState(StrEnum):
    """Trạng thái luôn hiện trên thanh tiêu đề."""

    OFF = "Mic tắt"
    OPENING = "Đang mở mic"
    ON = "Mic đang bật"
    ERROR = "Mic lỗi"
    WAITING = "Mic sẽ bật khi chạy lại"  # Chỉ hiện lúc tạm dừng, thiết bị đang tắt


METER_BARS = 6


@dataclass(frozen=True)
class MicMeter:
    """Số vạch âm lượng đang sáng và có nghe thấy giọng người không."""

    bars: int
    voice: bool


class MicError(RuntimeError):
    """Lý do và cách sửa bằng tiếng Việt, hiện nguyên văn trên màn hình."""


def loudness(audio: Audio) -> float:
    """Độ lớn của những đoạn 50 ms to nhất, dBFS."""
    if len(audio) < BLOCK:
        return SILENCE
    blocks = audio[: len(audio) // BLOCK * BLOCK].reshape(-1, BLOCK)
    rms = np.sqrt(np.mean(blocks**2, axis=1))
    loud = float(np.percentile(rms, LOUD_PERCENTILE))
    return max(SILENCE, 20 * float(np.log10(max(loud, 1e-6))))


class Microphone:
    """Mở thiết bị ở luồng nền vì hộp thoại xin quyền có thể chờ rất lâu."""

    def __init__(
        self,
        config: SpeechSettings,
        clock: Clock,
        permissions: Permissions,
        permission_timeout_s: int,
    ) -> None:
        self._config = config
        self._clock = clock
        self._permissions = permissions
        self._timeout = permission_timeout_s
        seconds = config.pre_roll_s + config.max_s + config.hold_s + STALE_S
        self._ring = np.zeros(round(seconds * RATE), np.float32)
        self._total = 0
        self._last = 0.0
        self._lock = Lock()
        self._stream: Any = None
        self._request = 0  # Bỏ kết quả mở cũ khi người dùng đã bấm tắt
        self.state = MicState.OFF
        self.problem: str | None = None  # Chỉ có khi state là ERROR

    @property
    def on(self) -> bool:
        """Thiết bị đã mở và đang gửi mẫu."""
        return self.state is MicState.ON

    def open(self) -> None:
        """Bắt đầu mở và trả về ngay."""
        if self.state in (MicState.ON, MicState.OPENING):
            return
        self.problem = None
        self.state = MicState.OPENING
        self._request += 1
        Thread(
            target=self._open, args=(self._request,), name="focuscam-mic", daemon=True
        ).start()

    def _open(self, request: int) -> None:
        stream = problem = None
        try:
            stream = self._connect()
        except Exception as exc:  # Luồng nền: mọi lỗi phải hiện thành Mic lỗi
            problem = str(exc) if isinstance(exc, MicError) else BUSY
            logger.error("%s (%s)", problem, exc.__cause__ or exc)
        with self._lock:
            current = request == self._request
            if current:
                self._stream = stream
                self._last = self._clock.now()
                self.problem = problem
                self.state = MicState.ON if stream is not None else MicState.ERROR
        if not current and stream is not None:
            with PORTAUDIO:
                stream.close()

    def _connect(self) -> Any:
        try:
            self._permissions.ensure("micro", self._timeout)
        except PermissionError as exc:
            help_text = self._permissions.help("micro")
            raise MicError(f"MIC-01: {exc} {help_text}") from exc
        try:
            import sounddevice
        except (ImportError, OSError) as exc:  # OSError: thiếu tệp PortAudio
            raise MicError(NO_LIBRARY) from exc
        with PORTAUDIO:
            try:
                sounddevice.query_devices(self._config.device, "input")
            except Exception as exc:  # ValueError hoặc PortAudioError tùy cách tìm
                raise MicError(NO_DEVICE) from exc
            stream = sounddevice.InputStream(
                samplerate=RATE,
                channels=1,
                dtype="float32",
                device=self._config.device,
                callback=self._receive,
            )
            try:
                stream.start()
            except Exception:
                stream.close()
                raise
        return stream

    def _receive(self, data: Audio, frames: int, when: object, status: object) -> None:
        self.push(data[:, 0], self._clock.now())

    def push(self, samples: Audio, now: float) -> None:
        """Thêm mẫu vừa thu, now là lúc thu mẫu cuối."""
        with self._lock:
            size = len(self._ring)
            samples = samples[-size:]
            at = (self._total + np.arange(len(samples))) % size
            self._ring[at] = samples
            self._total += len(samples)
            self._last = now

    def read(self, start: float, end: float) -> Audio:
        """Sao chép đoạn [start, end]; phần đã bị ghi đè thì bỏ."""
        with self._lock:
            size = len(self._ring)
            first = self._total - round((self._last - start) * RATE)
            stop = min(self._total, self._total - round((self._last - end) * RATE))
            first = max(first, 0, self._total - size)
            return self._ring[np.arange(first, max(first, stop)) % size]

    def since(self, position: int) -> tuple[Audio, int]:
        """Các mẫu mới kể từ mẫu thứ position, kèm vị trí thật của mẫu đầu tiên."""
        with self._lock:
            size = len(self._ring)
            start = max(min(position, self._total), self._total - size)
            return self._ring[np.arange(start, self._total) % size], start

    def level(self, start: float, end: float) -> float:
        """Độ lớn của một đoạn, dBFS."""
        if end - self._last > STALE_S:
            return SILENCE
        return loudness(self.read(start, end))

    def check(self, now: float) -> None:
        """Chuyển sang Mic lỗi khi thiết bị ngừng gửi mẫu, ví dụ bị rút."""
        if self.on and now - self._last > LOST_S:
            self.close()
            self.problem, self.state = LOST, MicState.ERROR

    def close(self) -> None:
        """Nhả thiết bị và xóa âm thanh khỏi bộ nhớ."""
        with self._lock:
            self._request += 1
            stream, self._stream = self._stream, None
            self.problem = None
            self.state = MicState.OFF
        if stream is not None:
            with PORTAUDIO:  # Không giữ _lock vì close chờ _receive đang chạy
                stream.close()
        with self._lock:
            self._ring[:] = 0
            self._total = 0
