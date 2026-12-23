"""Ràng buộc cho mục ai trong YAML."""

from dataclasses import dataclass
from pathlib import Path

from ..activity.config import check_numbers

PROVIDERS = ("off", "local")


@dataclass(frozen=True)
class AiSettings:
    """Chọn model, lúc nào gọi và lúc nào tin."""

    provider: str
    local_repo: str
    local_revision: str
    local_path: Path
    share_transcript: bool
    image_side: int
    interval_s: float
    min_gap_s: float
    max_per_hour: int
    conflict_s: float
    unknown_s: float
    low_confidence: float
    trust_confidence: float
    ttl_s: float
    load_timeout_s: float
    timeout_s: float
    max_failures: int

    def __post_init__(self) -> None:
        check_numbers(
            self,
            {
                "provider",
                "local_repo",
                "local_revision",
                "local_path",
                "share_transcript",
            },
        )
        if self.provider not in PROVIDERS:
            raise ValueError(f"ai.provider phải là một trong {PROVIDERS}")
        # "false" trong dấu nháy vẫn là đúng với Python và sẽ đưa lời nói cho AI.
        if type(self.share_transcript) is not bool:
            raise ValueError("ai.share_transcript phải là true hoặc false")
