"""Đổi một số từ đọc được thành phím tắt, mặc định tắt."""

from pathlib import Path

import yaml

from ..settings import ROOT, SettingsError
from .dataset import normalize

COMMANDS_PATH = ROOT / "config" / "lip_commands.yaml"
# Không có lệnh thoát hay bật camera: đọc nhầm không được làm mất phiên.
ACTIONS = {"pause": "p", "snooze": "s", "dnd": "d", "calibrate": "c", "mic": "m"}


class LipCommands:
    """Giữ khoảng cách giữa hai lệnh để một từ không kích hoạt hai lần."""

    def __init__(self, keys: dict[str, str], cooldown_s: float) -> None:
        self._keys = keys
        self._cooldown = cooldown_s
        self._last: float | None = None

    def key(self, word: str, now: float) -> str:
        """Phím của lệnh, hoặc chuỗi rỗng."""
        key = self._keys.get(word, "")
        if not key or (self._last is not None and now - self._last < self._cooldown):
            return ""
        self._last = now
        return key


def load_commands(path: Path = COMMANDS_PATH) -> LipCommands | None:
    """None khi enabled: false."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(data["enabled"], bool):
            raise ValueError("enabled phải là true hoặc false")
        keys = {normalize(w): ACTIONS[a] for w, a in data["commands"].items()}
        cooldown = float(data["cooldown_s"])
        if cooldown <= 0:
            raise ValueError("cooldown_s phải là số dương")
        return LipCommands(keys, cooldown) if data["enabled"] else None
    except (
        OSError,
        yaml.YAMLError,
        TypeError,
        KeyError,
        ValueError,
        AttributeError,
    ) as exc:
        raise SettingsError(f"Kiểm tra cấu hình {path}: {exc}") from exc
