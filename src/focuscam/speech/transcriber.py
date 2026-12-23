"""Nhận dạng giọng nói bằng Whisper trên máy."""

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from math import exp
from pathlib import Path
from typing import Any

import numpy as np

from ..model import ModelError
from ..platform.accelerator import whisper_device
from .config import SpeechModel
from .microphone import RATE, Audio

HELP = "Chạy: python3 tasks.py install-captions"
NO_SPEECH = 0.6  # Đo được: lời nói dưới 0,4 và tiếng ồn trên 0,85


@dataclass(frozen=True)
class Transcript:
    """Văn bản và xác suất trung bình của các từ."""

    text: str
    confidence: float


def _join(segments: list[tuple[str, float, float]]) -> Transcript:
    # Whisper bịa ra câu trôi chảy từ tiếng ồn, chỉ no_speech_prob lộ ra điều đó.
    parts = [(text, p) for text, p, silent in segments if silent < NO_SPEECH]
    text = " ".join(" ".join(text for text, _ in parts).split())
    if not text:
        return Transcript("", 0.0)
    return Transcript(text, exp(sum(p for _, p in parts) / len(parts)))


class BaseTranscriber(ABC):
    """Đổi một câu 16 kHz mono thành văn bản."""

    @abstractmethod
    def __init__(self, path: Path, language: str) -> None: ...

    @abstractmethod
    def transcribe(self, audio: Audio) -> Transcript:
        """Trả văn bản rỗng khi không nghe thấy lời nói."""


class MlxTranscriber(BaseTranscriber):
    """Whisper trên GPU của Apple Silicon."""

    def __init__(self, path: Path, language: str) -> None:
        import mlx_whisper

        self._run: Any = mlx_whisper.transcribe
        self._path = str(path)
        self._language = language
        self.transcribe(np.zeros(RATE, np.float32))  # Nạp model trước câu đầu tiên

    def transcribe(self, audio: Audio) -> Transcript:
        """Không dùng câu trước làm gợi ý để lỗi không lặp dây chuyền."""
        result = self._run(
            audio,
            path_or_hf_repo=self._path,
            language=self._language,
            condition_on_previous_text=False,
            temperature=0.0,
        )
        return _join(
            [
                (s["text"], s["avg_logprob"], s["no_speech_prob"])
                for s in result["segments"]
            ]
        )


class FasterTranscriber(BaseTranscriber):
    """Whisper qua CTranslate2: GPU NVIDIA nếu có, còn lại dùng CPU."""

    def __init__(self, path: Path, language: str) -> None:
        from faster_whisper import WhisperModel

        device, kind = whisper_device()
        self._model: Any = WhisperModel(
            str(path), device=device, compute_type=kind, local_files_only=True
        )
        self._language = language

    def transcribe(self, audio: Audio) -> Transcript:
        """Cùng thiết lập với bản MLX."""
        segments, _ = self._model.transcribe(
            audio,
            language=self._language,
            condition_on_previous_text=False,
            temperature=0.0,
        )
        return _join([(s.text, s.avg_logprob, s.no_speech_prob) for s in segments])


ENGINES: dict[str, type[BaseTranscriber]] = {
    "mlx": MlxTranscriber,
    "faster": FasterTranscriber,
}


def load_transcriber(
    models: tuple[SpeechModel, ...], language: str
) -> Callable[[Audio], Transcript]:
    """Dùng bộ đầu tiên đã cài thư viện, gọi trong tiến trình con của Worker."""
    missing: ImportError | None = None
    for model in models:
        try:
            if not (model.path / "config.json").is_file():
                raise ModelError(f"Chưa có model giọng nói tại {model.path}. {HELP}")
            return ENGINES[model.engine](model.path, language).transcribe
        except ImportError as exc:
            missing = exc
    raise ModelError(f"Chưa cài thư viện nhận dạng giọng nói ({missing}). {HELP}")
