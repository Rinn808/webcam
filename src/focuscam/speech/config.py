"""Ràng buộc cho mục speech trong YAML."""

from dataclasses import dataclass
from pathlib import Path

from ..activity.config import check_numbers

ENGINES = ("mlx", "faster")
TRIGGERS = ("vad", "talking", "both")


@dataclass(frozen=True)
class VadSettings:
    """Phát hiện có giọng người, chỉ chạy khi mic bật."""

    model_path: Path
    threshold: float

    def __post_init__(self) -> None:
        if not 0 < self.threshold < 1:
            raise ValueError("speech.vad.threshold phải nằm giữa 0 và 1")


@dataclass(frozen=True)
class SpeechModel:
    """Model Whisper cho một bộ nhận dạng; mỗi bộ cần định dạng tệp riêng."""

    engine: str
    repo: str
    revision: str
    path: Path

    def __post_init__(self) -> None:
        if self.engine not in ENGINES:
            raise ValueError(f"speech.models: engine phải là một trong {ENGINES}")


@dataclass(frozen=True)
class SpeechSettings:
    """Micro, cắt câu và bộ nhận dạng giọng nói."""

    captions: bool  # Cần cài thêm: tasks.py install-captions
    mic_on_start: bool
    trigger: str
    talking_bonus: float
    device: int | str | None
    quiet_dbfs: float
    level_s: float
    pre_roll_s: float
    hold_s: float
    min_s: float
    max_s: float
    engine: str
    models: tuple[SpeechModel, ...]
    language: str
    min_confidence: float
    caption_s: float
    save_transcripts: bool
    vad: VadSettings

    def __post_init__(self) -> None:
        check_numbers(
            self,
            {
                "captions",
                "mic_on_start",
                "trigger",
                "device",
                "quiet_dbfs",
                "engine",
                "models",
                "language",
                "save_transcripts",
                "vad",
            },
        )
        for key in ("captions", "mic_on_start", "save_transcripts"):
            if not isinstance(getattr(self, key), bool):
                raise ValueError(f"speech.{key} phải là true hoặc false")
        if not self.quiet_dbfs < 0:
            raise ValueError("speech.quiet_dbfs phải nhỏ hơn 0")
        if self.trigger not in TRIGGERS:
            raise ValueError(f"speech.trigger phải là một trong {TRIGGERS}")
        if self.engine not in ("auto", *ENGINES):
            raise ValueError(f"speech.engine phải là auto hoặc một trong {ENGINES}")
        if sorted(m.engine for m in self.models) != sorted(ENGINES):
            raise ValueError(f"speech.models cần đủ {ENGINES}")

    def models_for(self, engines: tuple[str, ...]) -> tuple[SpeechModel, ...]:
        """Xếp theo ưu tiên của hệ điều hành; engine khác auto được dùng một mình."""
        names = engines if self.engine == "auto" else (self.engine,)
        return tuple(m for name in names for m in self.models if m.engine == name)
