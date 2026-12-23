"""Nạp ngưỡng thiết bị, bảng màu và các luật hoạt động."""

import re
from dataclasses import dataclass, fields
from math import isfinite
from pathlib import Path
from typing import Any

from ..behavior.states import BehaviorState
from ..platform.accelerator import ONNX_DEVICES
from .states import Activity, ActivityResult, AttentionLevel


def check_numbers(instance: Any, skip: set[str]) -> None:
    """Mọi trường số phải dương và hữu hạn, dùng chung cho các nhóm cấu hình."""
    for field in fields(instance):
        key = field.name
        if key in skip:
            continue
        value = getattr(instance, key)
        if type(value) not in (float, int) or not isfinite(value) or value <= 0:
            raise ValueError(f"{key} phải là số dương hữu hạn")
        if field.type is int and type(value) is not int:
            raise ValueError(f"{key} phải là số nguyên")
        if (
            "confidence" in key
            or key in ("min_visibility", "nms_iou", "low_hand_y", "slump_shoulder_y")
        ) and value > 1:
            raise ValueError(f"{key} phải thuộc (0, 1]")


@dataclass(frozen=True)
class SensorSettings:
    """Model và tần suất suy luận của ba detector mới."""

    pose_path: Path
    hand_path: Path
    object_path: Path
    landmark_width: int
    landmark_confidence: float
    min_visibility: float
    pose_every_n: int
    hand_every_n: int
    hand_idle_every_n: int
    object_interval_s: float
    object_ttl_s: float
    object_device: str
    input_width: int
    input_height: int
    object_confidence: float
    nms_iou: float
    threads: int
    food_classes: list[str]

    def __post_init__(self) -> None:
        check_numbers(
            self,
            {"pose_path", "hand_path", "object_path", "food_classes", "object_device"},
        )
        if self.object_device not in ONNX_DEVICES:
            raise ValueError(f"object_device phải là một trong {ONNX_DEVICES}")
        if self.object_ttl_s <= self.object_interval_s:
            raise ValueError("object_ttl_s phải lớn hơn object_interval_s")
        for key in ("input_width", "input_height"):
            if getattr(self, key) % 32:
                raise ValueError(f"{key} phải chia hết cho stride 32 của YOLO")
        if not isinstance(self.food_classes, list) or not all(
            isinstance(x, str) for x in self.food_classes
        ):
            raise ValueError("food_classes cần danh sách tên lớp COCO")


@dataclass(frozen=True)
class Entry:
    """Một dòng trong bảng hành động."""

    level: AttentionLevel
    label: str
    reason: str
    score: str | float

    def __post_init__(self) -> None:
        if not self.label or not self.reason:
            raise ValueError("entries thiếu nhãn hoặc lý do")
        if isinstance(self.score, str):
            BehaviorState(self.score)
        elif type(self.score) not in (int, float) or not isfinite(self.score):
            raise ValueError("entries có điểm không hợp lệ")


@dataclass(frozen=True)
class ActivitySettings:
    """Thông số theo giây, độ và tọa độ chuẩn hóa trên khung hình."""

    priority: list[Activity]
    colors: dict[AttentionLevel, str]
    level_labels: dict[AttentionLevel, str]
    entries: dict[Activity, Entry]
    eyes_closed_reason: str
    beside_reason: str
    min_confidence: float
    motion_confidence: float
    sleep_s: float
    slump_s: float
    slump_margin: float
    slump_shoulder_y: float
    stretch_s: float
    wrist_margin: float
    read_pitch_min: float
    read_pitch_max: float
    write_pitch_min: float
    low_hand_y: float
    writing_min_speed: float
    writing_max_speed: float
    writing_max_cv: float
    writing_window_s: float
    motion_gap_s: float
    screen_max_speed: float
    object_hand_distance: float
    phone_face_distance: float
    mouth_distance: float
    face_touch_padding: float
    open_finger_ratio: float
    open_palm_ratio: float
    open_palm_size: float
    near_palm_size: float
    touch_s: float
    contact_s: float
    chew_delta: float
    chew_release_delta: float
    chew_min_cycle_s: float
    chew_window_s: float
    chew_cycles: int
    mouth_visits: int
    eating_memory_s: float
    drink_memory_s: float
    visit_gap_s: float
    vote_window_s: float

    def __post_init__(self) -> None:
        check_numbers(
            self,
            {
                "priority",
                "colors",
                "level_labels",
                "entries",
                "eyes_closed_reason",
                "beside_reason",
            },
        )
        if not isinstance(self.beside_reason, str) or not self.beside_reason:
            raise ValueError("beside_reason phải là chuỗi không rỗng")
        if set(self.level_labels) != set(AttentionLevel) or not all(
            isinstance(v, str) and v for v in self.level_labels.values()
        ):
            raise ValueError("level_labels cần tên cho bốn mức tập trung")
        if set(self.priority) != set(Activity) or len(self.priority) != len(Activity):
            raise ValueError("priority cần mỗi hành động đúng một lần")
        if set(self.entries) != set(Activity):
            raise ValueError("entries thiếu hành động")
        if set(self.colors) != set(AttentionLevel) or not all(
            re.fullmatch("#[0-9a-fA-F]{6}", v) for v in self.colors.values()
        ):
            raise ValueError("colors cần bốn màu dạng #RRGGBB")
        if (
            self.read_pitch_min >= self.read_pitch_max
            or self.writing_min_speed >= self.writing_max_speed
        ):
            raise ValueError("Khoảng góc đọc sách hoặc tốc độ viết không hợp lệ")
        if self.chew_release_delta >= self.chew_delta:
            raise ValueError("chew_release_delta phải nhỏ hơn chew_delta")
        self.eyes_closed_reason.format(seconds=0.0)

    def result(
        self, activity: Activity, confidence: float, reason: str | None = None
    ) -> ActivityResult:
        """Lấy nhãn và màu từ cùng một nguồn cấu hình."""
        entry = self.entries[activity]
        return ActivityResult(
            activity,
            entry.level,
            min(1.0, max(0.0, confidence)),
            [reason or entry.reason],
            entry.label,
            self.colors[entry.level],
        )


def activity_settings(data: dict) -> ActivitySettings:
    """Chuyển chuỗi trong YAML sang Enum trước khi phân tích ảnh."""
    entries = {}
    for key, row in data["entries"].items():
        entries[Activity(key)] = Entry(**{**row, "level": AttentionLevel(row["level"])})
    colors = {AttentionLevel(key): value for key, value in data["colors"].items()}
    levels = {AttentionLevel(k): v for k, v in data["level_labels"].items()}
    priority = [Activity(name) for name in data["priority"]]
    return ActivitySettings(
        **{
            **data,
            "entries": entries,
            "colors": colors,
            "level_labels": levels,
            "priority": priority,
        }
    )
