"""Ràng buộc cho các ngưỡng và trọng số trong YAML."""

from dataclasses import dataclass, fields
from math import isfinite

from .states import BehaviorState as State

MAX_SCORE = 100.0


def _number(name: str, value: float) -> None:
    if type(value) not in (float, int) or not isfinite(value):
        raise ValueError(f"{name} phải là số hữu hạn")


@dataclass(frozen=True)
class BehaviorSettings:
    """Thời lượng tính theo giây, góc tính theo độ."""

    priority: list[str]
    absent_s: float
    away_s: float
    yaw_enter_deg: float
    yaw_exit_deg: float
    pitch_enter_deg: float
    pitch_exit_deg: float
    ear_close_ratio: float
    ear_open_ratio: float
    drowsy_s: float
    eye_window_s: float
    perclos_min_valid_s: float
    perclos_enter: float
    perclos_exit: float
    blink_min_s: float
    blink_max_s: float
    yawn_enter_delta: float
    yawn_exit_delta: float
    yawn_s: float
    talk_window_s: float
    talk_std_enter: float
    talk_std_exit: float
    talk_swing_delta: float
    talk_swings: int
    smile_max: float
    vote_window_s: float
    timeline_s: float
    confidence_floor: float
    confidence_ceiling: float

    def __post_init__(self) -> None:
        expected = set(State) - {State.UNKNOWN}
        if len(self.priority) != len(expected) or set(self.priority) != expected:
            raise ValueError("priority cần mỗi luật đúng một lần, ngoại trừ UNKNOWN")
        for item in fields(self):
            if item.name == "priority":
                continue
            value = getattr(self, item.name)
            _number(item.name, value)
            if value <= 0:
                raise ValueError(f"{item.name} phải dương")
        for key in (
            "ear_open_ratio",
            "perclos_enter",
            "smile_max",
            "confidence_ceiling",
        ):
            if getattr(self, key) > 1:
                raise ValueError(f"{key} vượt quá 1")
        if self.perclos_min_valid_s > self.eye_window_s:
            raise ValueError("perclos_min_valid_s vượt eye_window_s")
        self._check_pairs()

    def _check_pairs(self) -> None:
        for smaller, larger in (
            ("yaw_exit_deg", "yaw_enter_deg"),
            ("pitch_exit_deg", "pitch_enter_deg"),
            ("ear_close_ratio", "ear_open_ratio"),
            ("blink_min_s", "blink_max_s"),
            ("blink_max_s", "drowsy_s"),
            ("perclos_exit", "perclos_enter"),
            ("yawn_exit_delta", "yawn_enter_delta"),
            ("talk_std_exit", "talk_std_enter"),
            ("confidence_floor", "confidence_ceiling"),
        ):
            if getattr(self, smaller) >= getattr(self, larger):
                raise ValueError(f"{smaller} phải nhỏ hơn {larger}")


@dataclass(frozen=True)
class ScoreSettings:
    """Điểm ban đầu, mức thay đổi mỗi giây và hệ số EMA một giây."""

    initial: float
    grace_s: float
    ema_alpha: float
    rates: dict[str, float]

    def __post_init__(self) -> None:
        for key in ("initial", "grace_s", "ema_alpha"):
            _number(key, getattr(self, key))
        if not 0 <= self.initial <= MAX_SCORE:
            raise ValueError(f"initial ngoài [0, {MAX_SCORE:.0f}]")
        if not 0 < self.ema_alpha <= 1:
            raise ValueError("ema_alpha phải thuộc (0, 1]")
        if self.grace_s < 0:
            raise ValueError("grace_s không được âm")
        if not isinstance(self.rates, dict) or set(self.rates) != set(State):
            raise ValueError("rates cần đủ bảy trạng thái")
        for state, rate in self.rates.items():
            _number(f"rates.{state}", rate)
