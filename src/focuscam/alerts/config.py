"""Đọc luật cảnh báo từ config/alerts.yaml và kiểm tra trước khi chạy."""

from dataclasses import dataclass
from datetime import datetime
from datetime import time as Time
from pathlib import Path

import yaml

from ..activity.states import Activity, ActivityResult, AttentionLevel
from ..platform.config import VOICES
from ..settings import ROOT, SettingsError
from ..voice.lines import in_span, parse_span

ALERTS_PATH = ROOT / "config" / "alerts.yaml"
CHANNELS = frozenset({"overlay", "notify", "sound", "voice"})
MODES = ("continuous", "total", "missing")
STATUS = ("snoozed", "dnd_on", "dnd_off")


@dataclass(frozen=True)
class AlertRule:
    """Một điều kiện, thời lượng và các kênh theo từng lần báo."""

    name: str
    label: str
    when: Activity | AttentionLevel
    mode: str
    after_s: float
    cooldown_s: float
    max_repeats: int
    levels: tuple[tuple[str, ...], ...]
    pause: bool = False
    urgent: bool = False  # Giọng đọc được ngắt câu đang nói

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"{self.name}: mode phải là một trong {MODES}")
        if self.after_s <= 0 or self.cooldown_s <= 0 or self.max_repeats < 1:
            raise ValueError(f"{self.name}: thời gian và số lần phải dương")
        if not self.levels or not all(self.levels):
            raise ValueError(f"{self.name}: cần ít nhất một kênh mỗi mức")
        unknown = {c for level in self.levels for c in level} - CHANNELS
        if unknown:
            raise ValueError(f"{self.name}: kênh lạ {sorted(unknown)}")
        if not self.label:
            raise ValueError(f"{self.name}: thiếu label")

    def matches(self, result: ActivityResult) -> bool:
        """So đúng trường: DROWSY của mức tập trung khác DROWSY của hành động."""
        if isinstance(self.when, AttentionLevel):
            return result.attention == self.when
        return result.activity == self.when


@dataclass(frozen=True)
class AlertSettings:
    """Thiết lập chung và danh sách luật."""

    title: str
    voices: dict[str, str]  # Tên giọng theo từng bộ đọc của hệ điều hành
    sound: Path
    banner_s: float
    snooze_s: float
    max_per_hour: int
    quiet_hours: tuple[tuple[Time, Time], ...]
    status: dict[str, str]
    rules: tuple[AlertRule, ...]

    def __post_init__(self) -> None:
        if self.banner_s <= 0 or self.snooze_s <= 0 or self.max_per_hour < 1:
            raise ValueError("banner_s, snooze_s và max_per_hour phải dương")
        if sorted(self.status) != sorted(STATUS) or not all(self.status.values()):
            raise ValueError(f"status cần đủ {STATUS}")
        if sorted(self.voices) != sorted(VOICES[1:]):
            raise ValueError(f"voices cần đủ {VOICES[1:]}")

    def quiet(self, now: datetime) -> bool:
        """Khung giờ như 22:00-07:00 được phép vắt qua nửa đêm."""
        return any(in_span(span, now) for span in self.quiet_hours)


def _when(data: dict[str, str]) -> Activity | AttentionLevel:
    if len(data) != 1:
        raise ValueError("when cần đúng một khóa attention hoặc activity")
    ((key, value),) = data.items()
    if key == "attention":
        return AttentionLevel[value]
    if key == "activity":
        return Activity[value]
    raise ValueError(f"when không nhận khóa {key}")


def _rule(name: str, data: dict) -> AlertRule:
    return AlertRule(
        name=name,
        label=data["label"],
        when=_when(data["when"]),
        mode=data["mode"],
        after_s=float(data["after_s"]),
        cooldown_s=float(data["cooldown_s"]),
        max_repeats=int(data["max_repeats"]),
        levels=tuple(tuple(level) for level in data["levels"]),
        pause=data.get("action") == "pause",
        urgent=bool(data.get("urgent", False)),
    )


def load_alerts(path: Path = ALERTS_PATH) -> AlertSettings:
    """Báo tên tệp khi YAML thiếu khóa, sai kiểu hoặc sai giá trị."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return AlertSettings(
            title=data["title"],
            voices=dict(data["voices"]),
            sound=ROOT / data["sound"],
            banner_s=float(data["banner_s"]),
            snooze_s=float(data["snooze_s"]),
            max_per_hour=int(data["max_per_hour"]),
            quiet_hours=tuple(parse_span(s) for s in data["quiet_hours"]),
            status=dict(data["status"]),
            rules=tuple(_rule(k, v) for k, v in data["rules"].items()),
        )
    except (OSError, yaml.YAMLError, TypeError, KeyError, ValueError) as exc:
        raise SettingsError(f"Kiểm tra cấu hình {path}: {exc}") from exc
