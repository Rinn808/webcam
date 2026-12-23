"""Engine TTS, chỉ dùng khi tạo voice pack chứ không dùng khi chạy."""

from abc import ABC, abstractmethod

import numpy as np
from numpy.typing import NDArray

from ..settings import ROOT
from .config import VoiceChoice, VoiceSettings

ENV_FILE = ROOT / ".env"
Audio = NDArray[np.float32]


class EngineError(Exception):
    """Engine không dùng được, dừng cả lượt."""


class ClipError(EngineError):
    """Chỉ hỏng một câu, các câu khác vẫn làm tiếp."""


class BaseTTSEngine(ABC):
    """Đổi một câu thành tiếng nói."""

    license: str

    @abstractmethod
    def synthesize(self, text: str, style: str = "") -> tuple[Audio, int]:
        """Mẫu âm thanh một kênh và tần số lấy mẫu; engine không có style thì bỏ qua."""


def load_engine(choice: VoiceChoice, config: VoiceSettings) -> BaseTTSEngine:
    """Nạp engine đã chọn; thiếu thư viện thì ném ImportError."""
    from .gemini import GeminiTTSEngine, read_key

    return GeminiTTSEngine(choice, config.gemini, read_key(ENV_FILE))
