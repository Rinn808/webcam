"""Ánh xạ màu và thứ tự luật trong YAML."""

from pathlib import Path

import pytest
import yaml

from focuscam.activity.states import Activity as A
from focuscam.activity.states import AttentionLevel as L
from focuscam.settings import DEFAULT_PATH, Settings, SettingsError, load_settings


@pytest.mark.parametrize(
    ("level", "names"),
    [
        (L.FOCUSED, "WORKING_SCREEN READING WRITING"),
        (
            L.DISTRACTED,
            "TALKING USING_PHONE DRINKING EATING HAND_ON_FACE LOOKING_AWAY STRETCHING",
        ),
        (L.DROWSY, "DROWSY SLEEPING YAWNING"),
        (L.ABSENT, "ABSENT UNKNOWN"),
    ],
)
def test_palette(config: Settings, level: L, names: str) -> None:
    """Mọi hành động có nhãn, lý do và màu từ mức chú ý."""
    cfg = config.activity
    assert len(A) == len(cfg.priority) == 15
    for name in names.split():
        result = cfg.result(A(name), 0.83)
        assert result.attention == level
        assert result.label and result.reasons and result.confidence == 0.83
        assert result.color == cfg.colors[level]


def test_config_remap(tmp_path: Path) -> None:
    """Thay YAML là đủ để đổi mức, màu và tên."""
    data = yaml.safe_load(DEFAULT_PATH.read_text())
    data["activity"]["colors"]["DISTRACTED"] = "#123456"
    data["activity"]["entries"]["READING"]["level"] = "DISTRACTED"
    data["activity"]["entries"]["READING"]["label"] = "Sách"
    path = tmp_path / "demo.yaml"
    path.write_text(yaml.safe_dump(data))
    new = load_settings(path).activity.result(A.READING, 0.75)
    assert new.attention == L.DISTRACTED and new.color == "#123456"
    assert new.label == "Sách"


@pytest.mark.parametrize(
    ("section", "key", "value"),
    [
        ("sensors", "pose_every_n", 0),
        ("sensors", "object_interval_s", 0.8),
        ("sensors", "object_device", "mps"),
        ("sensors", "input_width", 333),
        ("activity", "priority", ["READING"]),
        ("activity", "colors", {}),
        ("activity", "entries", {}),
        ("activity", "sleep_s", -1),
        ("activity", "slump_shoulder_y", 35),
    ],
)
def test_bad_activity_settings(
    section: str, key: str, value: object, tmp_path: Path
) -> None:
    """Báo lỗi trước khi cấp tài nguyên cho model."""
    data = yaml.safe_load(DEFAULT_PATH.read_text())
    data[section][key] = value
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(SettingsError, match=key):
        load_settings(path)
