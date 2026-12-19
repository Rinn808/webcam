"""Thu từng câu vào bộ nhớ, dùng cho script thu giọng người thật."""

from typing import Any

import numpy as np

from ..platform.common import PORTAUDIO
from .polish import Audio

MAX_S = 20.0  # Quên bấm dừng cũng không đầy bộ nhớ


class Take:
    """Một lần thu từ micro mặc định hoặc micro đã chọn."""

    def __init__(self, rate: int, device: int | str | None) -> None:
        import sounddevice

        self._blocks: list[Audio] = []
        self._left = round(MAX_S * rate)
        with PORTAUDIO:
            self._stream = sounddevice.InputStream(
                samplerate=rate,
                channels=1,
                dtype="float32",
                device=device,
                callback=self._receive,
            )
            self._stream.start()

    def _receive(self, data: Audio, frames: int, when: object, status: Any) -> None:
        if self._left > 0:
            self._blocks.append(data[: self._left, 0].copy())
            self._left -= frames

    @property
    def full(self) -> bool:
        """Đã chạm giới hạn MAX_S."""
        return self._left <= 0

    def finish(self) -> Audio:
        """Tắt micro và trả mẫu đã thu."""
        with PORTAUDIO:
            self._stream.close()
        if not self._blocks:
            return np.empty(0, np.float32)
        return np.concatenate(self._blocks)
