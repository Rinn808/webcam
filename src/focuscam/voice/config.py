"""config/voice.yaml: gói giọng dùng khi chạy và cách tạo gói."""

from dataclasses import dataclass
from pathlib import Path

ENGINES = ("gemini", "vieneu", "korva", "edge")


@dataclass(frozen=True)
class VoiceChoice:
    """Một engine và một giọng để tạo gói hoặc để nghe so sánh."""

    engine: str
    voice: str
    speed: float = 1.0

    def __post_init__(self) -> None:
        if self.engine not in ENGINES:
            raise ValueError(f"engine phải là một trong {ENGINES}")
        if not 0.5 <= self.speed <= 2:
            raise ValueError("speed phải từ 0.5 đến 2")


@dataclass(frozen=True)
class CloneSettings:
    """Mẫu giọng để nhân bản; chỉ dùng khi chủ giọng đã đồng ý."""

    sample: Path | None
    consent: bool

    def __post_init__(self) -> None:
        if self.sample is not None and self.consent is not True:
            raise ValueError(
                "clone: chỉ dùng giọng của bạn hoặc người đã đồng ý, "
                "sau đó đặt consent: true"
            )


@dataclass(frozen=True)
class GeminiSettings:
    """Model, phong cách đọc và cách chờ khi bị giới hạn tốc độ."""

    model: str
    styles: dict[str, str]
    preview: tuple[str, ...]
    timeout_s: float
    attempts: int
    wait_s: float
    max_wait_s: float

    def __post_init__(self) -> None:
        if not self.model or not self.preview:
            raise ValueError("gemini cần model và ít nhất một giọng trong preview")
        if not self.styles.get("default"):
            raise ValueError("gemini.styles cần mục default")
        if type(self.attempts) is not int or self.attempts < 1:
            raise ValueError("gemini.attempts phải là số nguyên từ 1")
        if self.timeout_s <= 0 or not 0 < self.wait_s <= self.max_wait_s:
            raise ValueError("gemini cần timeout_s > 0 và 0 < wait_s <= max_wait_s")

    def style(self, clip_id: str) -> str:
        """Theo tên luật, rồi mức leo thang, rồi mặc định."""
        keys = [*clip_id.split(".")[:2], "default"]
        return next(self.styles[k] for k in keys if self.styles.get(k))


@dataclass(frozen=True)
class VoiceSettings:
    """Thứ tự ưu tiên khi phát và thông số khi tạo gói."""

    root: Path
    packs: tuple[str, ...]
    pause_s: float
    level_dbfs: float
    record_rate: int
    engine: str
    fallback: str | None
    builds: dict[str, tuple[str, VoiceChoice]]  # engine → tên gói, giọng
    gemini: GeminiSettings
    preview_dir: Path
    clone: CloneSettings
    compare: tuple[VoiceChoice, ...]

    def __post_init__(self) -> None:
        names = (*self.packs, *(pack for pack, _ in self.builds.values()))
        if not all(p and Path(p).name == p for p in names):
            raise ValueError("packs phải là tên thư mục trong root")
        for engine in (self.engine, self.fallback):
            if engine is not None and engine not in self.builds:
                raise ValueError(f"engine và fallback phải có trong {[*self.builds]}")
        if not 0 <= self.pause_s <= 5:
            raise ValueError("pause_s phải từ 0 đến 5")
        if not -40 <= self.level_dbfs <= -10:
            raise ValueError("level_dbfs phải từ -40 đến -10")
        if self.record_rate < 16000:
            raise ValueError("record_rate phải từ 16000 trở lên")
