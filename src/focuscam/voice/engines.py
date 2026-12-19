"""Các engine TTS neural, chỉ dùng khi tạo voice pack chứ không dùng khi chạy."""

from abc import ABC, abstractmethod
from io import BytesIO

import numpy as np
from numpy.typing import NDArray

from ..settings import ROOT
from .config import CloneSettings, VoiceChoice, VoiceSettings

ENV_FILE = ROOT / ".env"
Audio = NDArray[np.float32]
KORVA_REPO = "dogenthq/KorvaTTS"
KORVA_REVISION = "e5c8c218e93c1d8daa53bfe0e62b8fbc5a5e991d"


class EngineError(Exception):
    """Engine không dùng được, dừng cả lượt và chuyển sang engine dự phòng."""


class ClipError(EngineError):
    """Chỉ hỏng một câu, các câu khác vẫn làm tiếp."""


class BaseTTSEngine(ABC):
    """Đổi một câu thành tiếng nói."""

    license: str

    @abstractmethod
    def synthesize(self, text: str, style: str = "") -> tuple[Audio, int]:
        """Mẫu âm thanh một kênh và tần số lấy mẫu; engine không có style thì bỏ qua."""


class VieNeuEngine(BaseTTSEngine):
    """VieNeu-TTS v3 Turbo, chạy trên máy."""

    license = "Apache-2.0, github.com/pnnbao97/VieNeu-TTS"

    def __init__(self, choice: VoiceChoice, clone: CloneSettings) -> None:
        if choice.speed != 1:
            raise ValueError("VieNeu-TTS không chỉnh được tốc độ, đặt speed: 1.0")
        from vieneu import Vieneu

        self._model = Vieneu(backend="onnx")
        self._options: dict[str, str] = (
            {"ref_audio": str(clone.sample)}
            if clone.sample is not None
            else {"voice": choice.voice}
        )

    def synthesize(self, text: str, style: str = "") -> tuple[Audio, int]:
        """Giọng có sẵn, hoặc giọng nhân bản khi có mẫu."""
        samples = self._model.infer(text, **self._options)
        return np.asarray(samples, np.float32), self._model.sample_rate


class KorvaEngine(BaseTTSEngine):
    """KorvaTTS, chạy trên máy."""

    license = "Apache-2.0, huggingface.co/dogenthq/KorvaTTS"

    def __init__(self, choice: VoiceChoice) -> None:
        from huggingface_hub import snapshot_download
        from korvatts import TTS

        self._choice = choice
        self._model = TTS(
            device="cpu",  # CoreML chậm hơn nhiều với câu có độ dài thay đổi
            assets_dir=snapshot_download(
                KORVA_REPO,
                revision=KORVA_REVISION,
                allow_patterns=["onnx/*", "voice_styles/*"],
            ),
        )

    def synthesize(self, text: str, style: str = "") -> tuple[Audio, int]:
        """seed cố định để cùng một câu luôn ra cùng một tệp."""
        samples, _ = self._model.synthesize(
            text, voice=self._choice.voice, speed=self._choice.speed, seed=0
        )
        return np.asarray(samples, np.float32), self._model.sample_rate


class EdgeTTSEngine(BaseTTSEngine):
    """Giọng của Microsoft Edge. Câu nhắc được gửi qua mạng khi tạo gói."""

    license = (
        "edge-tts LGPL-3.0; giọng thuộc Microsoft, xem điều khoản trước khi chia sẻ"
    )

    def __init__(self, choice: VoiceChoice) -> None:
        self._voice = choice.voice
        self._rate = f"{round((choice.speed - 1) * 100):+d}%"

    def synthesize(self, text: str, style: str = "") -> tuple[Audio, int]:
        """Tải MP3 về bộ nhớ rồi giải mã."""
        import edge_tts
        import soundfile

        stream = edge_tts.Communicate(text, self._voice, rate=self._rate).stream_sync()
        payload = b"".join(part["data"] for part in stream if part["type"] == "audio")
        return soundfile.read(BytesIO(payload), dtype="float32")


def load_engine(choice: VoiceChoice, config: VoiceSettings) -> BaseTTSEngine:
    """Nạp engine đã chọn; thiếu thư viện thì ném ImportError."""
    if choice.engine == "vieneu":
        return VieNeuEngine(choice, config.clone)
    if config.clone.sample is not None:
        raise ValueError("clone chỉ dùng được với engine vieneu")
    if choice.engine == "gemini":
        from .gemini import GeminiTTSEngine, read_key

        return GeminiTTSEngine(choice, config.gemini, read_key(ENV_FILE))
    return KorvaEngine(choice) if choice.engine == "korva" else EdgeTTSEngine(choice)
