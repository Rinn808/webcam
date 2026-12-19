"""Ràng buộc cho mục speech trong YAML."""

from dataclasses import dataclass
from pathlib import Path

from ..activity.config import check_numbers
from ..platform.accelerator import TORCH_DEVICES

ENGINES = ("mlx", "faster")


@dataclass(frozen=True)
class LipSettings:
    """Tách từ theo chuyển động môi và điều kiện chấp nhận kết quả."""

    reader: str
    device: str
    data_dir: Path
    model_path: Path
    frames: int
    motion_window_s: float
    motion_speed: float
    pad_s: float
    hold_s: float
    min_s: float
    max_s: float
    neighbors: int
    band: int
    tolerance: float
    min_confidence: float

    def __post_init__(self) -> None:
        check_numbers(self, {"reader", "device", "data_dir", "model_path"})
        if self.reader not in ("template", "neural"):
            raise ValueError("speech.lips.reader phải là template hoặc neural")
        if self.device not in TORCH_DEVICES:
            raise ValueError(f"speech.lips.device phải là một trong {TORCH_DEVICES}")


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
    """Micro, cắt câu, chọn chế độ và bộ nhận dạng giọng nói."""

    mic_on_start: bool
    device: int | str | None
    quiet_dbfs: float
    noisy_dbfs: float
    level_s: float
    ambient_s: float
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
    lips: LipSettings

    def __post_init__(self) -> None:
        check_numbers(
            self,
            {
                "mic_on_start",
                "device",
                "quiet_dbfs",
                "noisy_dbfs",
                "engine",
                "models",
                "language",
                "save_transcripts",
                "vad",
                "lips",
            },
        )
        for key in ("mic_on_start", "save_transcripts"):
            if not isinstance(getattr(self, key), bool):
                raise ValueError(f"speech.{key} phải là true hoặc false")
        if not self.quiet_dbfs < self.noisy_dbfs < 0:
            raise ValueError("speech cần quiet_dbfs < noisy_dbfs < 0")
        if self.engine not in ("auto", *ENGINES):
            raise ValueError(f"speech.engine phải là auto hoặc một trong {ENGINES}")
        if sorted(m.engine for m in self.models) != sorted(ENGINES):
            raise ValueError(f"speech.models cần đủ {ENGINES}")

    def models_for(self, engines: tuple[str, ...]) -> tuple[SpeechModel, ...]:
        """Xếp theo ưu tiên của hệ điều hành; engine khác auto được dùng một mình."""
        names = engines if self.engine == "auto" else (self.engine,)
        return tuple(m for name in names for m in self.models if m.engine == name)
