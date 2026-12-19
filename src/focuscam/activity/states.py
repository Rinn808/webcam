"""Tách hành động cụ thể khỏi mức tập trung."""

from dataclasses import dataclass
from enum import StrEnum, auto


class _NameEnum(StrEnum):
    @staticmethod
    def _generate_next_value_(
        name: str, start: int, count: int, last_values: list[str]
    ) -> str:
        return name


class AttentionLevel(_NameEnum):
    """Bốn nhóm quyết định màu."""

    FOCUSED = auto()
    DISTRACTED = auto()
    DROWSY = auto()
    ABSENT = auto()


class Activity(_NameEnum):
    """Các hành động có thể quan sát trong bước 4.1."""

    WORKING_SCREEN = auto()
    READING = auto()
    WRITING = auto()
    TALKING = auto()
    USING_PHONE = auto()
    DRINKING = auto()
    EATING = auto()
    HAND_ON_FACE = auto()
    LOOKING_AWAY = auto()
    STRETCHING = auto()
    YAWNING = auto()
    DROWSY = auto()
    SLEEPING = auto()
    ABSENT = auto()
    UNKNOWN = auto()


@dataclass(frozen=True)
class ActivityResult:
    """Dự đoán kèm lý do và cách hiển thị đã tra từ YAML."""

    activity: Activity
    attention: AttentionLevel
    confidence: float
    reasons: list[str]
    label: str
    color: str

    @property
    def state(self) -> Activity:
        """Khóa dùng chung cho bộ biểu quyết Phase 3."""
        return self.activity
