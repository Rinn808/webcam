"""Đo xác suất có giọng người trên luồng mic, chỉ giữ lại con số."""

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

import numpy as np

from ..model import VAD_SHA256, verify_model
from .microphone import RATE, STALE_S, Audio, Microphone

logger = logging.getLogger(__name__)
CHUNK = 512  # Silero chỉ nhận đúng 512 mẫu (32 ms) ở 16 kHz
CONTEXT = 64  # và cần 64 mẫu ngay trước đó


class VoiceModel(Protocol):
    """Nghe lần lượt từng đoạn CHUNK mẫu."""

    def probability(self, chunk: Audio) -> float:
        """Xác suất có giọng người trong đoạn, 0 đến 1."""

    def reset(self) -> None:
        """Quên phần đã nghe trước đó."""


class SileroVad:
    """Silero VAD chạy trên CPU, khoảng 0,1 ms mỗi đoạn."""

    def __init__(self, path: Path) -> None:
        import onnxruntime as ort

        ort.disable_telemetry_events()  # Bản Windows bật sẵn
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        self._session = ort.InferenceSession(
            verify_model(path, VAD_SHA256),
            options,
            providers=["CPUExecutionProvider"],
        )
        self.reset()

    def reset(self) -> None:
        """Quên phần đã nghe trước đó."""
        self._state = np.zeros((2, 1, 128), np.float32)
        self._context = np.zeros(CONTEXT, np.float32)

    def probability(self, chunk: Audio) -> float:
        """Xác suất có giọng người trong đoạn, 0 đến 1."""
        audio = np.concatenate((self._context, chunk))
        output, self._state = self._session.run(
            None,
            {
                "input": audio[None],
                "state": self._state,
                "sr": np.array(RATE, np.int64),
            },
        )
        self._context = audio[-CONTEXT:]
        return float(output[0, 0])


class VoiceMeter:
    """Nghe phần âm thanh mới của mỗi khung; mic tắt thì không có giá trị."""

    def __init__(self, mic: Microphone, load: Callable[[], VoiceModel]) -> None:
        self._mic = mic
        self._load: Callable[[], VoiceModel] | None = load
        self._model: VoiceModel | None = None
        self._position = 0
        self._heard_at = 0.0
        self.value: float | None = None

    @property
    def failed(self) -> bool:
        """Đã thử nạp model và không được."""
        return self._model is None and self._load is None

    def reset(self) -> None:
        """Gọi khi bật hoặc tắt mic, vì bộ đệm đếm lại từ đầu."""
        self._position = 0
        self.value = None
        if self._model is not None:
            self._model.reset()

    def update(self, now: float) -> None:
        """Lấy xác suất cao nhất trong phần mới; chưa có mẫu mới thì giữ giá trị cũ."""
        if not self._mic.on:
            self.value = None
            return
        if self._model is None and self._load is not None:
            load, self._load = self._load, None  # Hỏng thì không thử lại mỗi khung
            try:
                self._model = load()
            except Exception as exc:  # Phần phụ: hỏng kiểu gì cũng không dừng app
                logger.error("[MDL-03] Không đo được giọng người. %s", exc)
        if self._model is None:
            return
        audio, start = self._mic.since(self._position)
        size = len(audio) // CHUNK * CHUNK
        self._position = start + size
        if size:
            chunks = audio[:size].reshape(-1, CHUNK)
            try:
                self.value = max(self._model.probability(c) for c in chunks)
            except Exception as exc:
                logger.error("[MDL-03] Không đo được giọng người. %s", exc)
                self._model = self.value = None
            self._heard_at = now
        elif now - self._heard_at > STALE_S:
            self.value = None  # Thiết bị ngừng gửi mẫu
