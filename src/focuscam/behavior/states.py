"""Kiểu kết quả chung cho bộ luật và mô hình dự đoán."""

from dataclasses import dataclass
from enum import StrEnum


class BehaviorState(StrEnum):
    """Bảy trạng thái có thể hiển thị trong Phase 3."""

    FOCUSED = "FOCUSED"
    LOOKING_AWAY = "LOOKING_AWAY"
    DROWSY = "DROWSY"
    YAWNING = "YAWNING"
    TALKING = "TALKING"
    ABSENT = "ABSENT"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class BehaviorResult:
    """Trạng thái, mức tin cậy theo luật và lời giải thích ngắn."""

    state: BehaviorState
    confidence: float
    reasons: list[str]

    def __post_init__(self) -> None:
        if not 0 <= self.confidence <= 1:
            raise ValueError("confidence phải thuộc [0, 1]")
        if not self.reasons:
            raise ValueError("Cần ít nhất một lý do cho mỗi dự đoán")


def unknown(reason: str) -> BehaviorResult:
    """Đánh dấu thiếu dữ kiện thay vì tự suy diễn."""
    return BehaviorResult(BehaviorState.UNKNOWN, 0.0, [reason])
