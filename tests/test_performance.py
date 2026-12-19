"""Profile hiệu năng, gợi ý lần chạy đầu và tỉ lệ màn hình."""

import json
from dataclasses import replace
from unittest.mock import Mock

import numpy as np
import pytest

from focuscam.platform.windows import display_scale
from focuscam.settings import DEFAULT_PATH, SettingsError, load_settings
from focuscam.ui.overlay import Overlay, window_size
from focuscam.utils.advisor import ProfileAdvisor


def profile(tmp_path, name: str):
    path = tmp_path / "default.yaml"
    text = DEFAULT_PATH.read_text(encoding="utf-8")
    assert "profile: balanced " in text
    path.write_text(text.replace("profile: balanced ", f"profile: {name} "), "utf-8")
    return load_settings(path)


def test_profiles_go_from_light_to_heavy(tmp_path) -> None:
    """Mọi profile hợp lệ và càng nặng thì chạy detector càng dày."""
    found = [profile(tmp_path, name) for name in ("low", "balanced", "high")]
    assert found[0].performance.names == ("low", "balanced", "high")
    for key in ("pose_every_n", "hand_every_n", "object_interval_s"):
        values = [getattr(c.sensors, key) for c in found]
        assert values == sorted(set(values), reverse=True), key
    assert found[1].sensors.pose_path.is_absolute()
    with pytest.raises(SettingsError, match="balanced"):
        profile(tmp_path, "turbo")


def test_low_profile_still_sees_hand_motion(tmp_path) -> None:
    """Hai lần dò tay cách quá motion_gap_s thì mất cử động gõ và viết."""
    low = profile(tmp_path, "low")
    frames = low.sensors.hand_every_n * max(low.quality.scales)
    assert frames / low.quality.target_fps <= low.activity.motion_gap_s


@pytest.mark.parametrize(
    ("name", "processing", "reduced", "suggested"),
    [
        ("balanced", 98, False, "high"),
        ("balanced", 45, False, "balanced"),
        ("balanced", 25, True, "low"),
        ("low", 20, True, "low"),
        ("high", 25, True, "balanced"),
        ("high", 98, False, "high"),
    ],
)
def test_suggests_once(tmp_path, config, name, processing, reduced, suggested) -> None:
    cfg = replace(config.performance, profile=name, path=tmp_path / "kq" / "p.json")
    notify = Mock()
    advisor = ProfileAdvisor(cfg, notify)
    for now in range(0, 30):
        advisor.update(30, processing, reduced, now)
    assert not cfg.path.exists()
    for now in (30, 31, 90):
        advisor.update(30, processing, reduced, now)
    assert json.loads(cfg.path.read_text(encoding="utf-8"))["suggested"] == suggested
    assert notify.call_count == (suggested != name)
    again = ProfileAdvisor(cfg, notify)  # Lần mở sau không đo lại
    again.update(30, processing, reduced, 0)
    again.update(30, processing, reduced, 90)
    assert notify.call_count == (suggested != name)


def test_pause_restarts_measurement(tmp_path, config) -> None:
    cfg = replace(config.performance, path=tmp_path / "p.json")
    advisor = ProfileAdvisor(cfg, Mock())
    advisor.update(30, 98, False, 0)
    advisor.reset()
    advisor.update(30, 98, False, 40)
    assert not cfg.path.exists()


@pytest.mark.parametrize(
    ("dpi", "room", "expected"),
    [
        (96, (1920, 1017), 1.0),
        (120, (1920, 1005), 1.25),
        (144, (2560, 1300), 1.5),
        (144, (1920, 963), 963 / 732),  # 1080p ở 150%: thu lại cho đủ chỗ
        (96, (1366, 705), 705 / 732),
    ],
)
def test_windows_scale_fits_the_screen(config, dpi, room, expected) -> None:
    system = Mock()
    user32 = system.windll.user32
    user32.GetDpiForSystem.return_value = dpi
    user32.GetSystemMetrics.side_effect = lambda i: room[i - 16]
    size = window_size(config.preview)
    assert display_scale(*size, system) == pytest.approx(expected)
    system.windll.shcore.SetProcessDpiAwareness.assert_called_once_with(1)


@pytest.mark.parametrize("scale", [0.96, 1.25, 1.3155, 1.5, 1.75])
def test_window_is_sharp_at_every_scale(config, scale) -> None:
    """Cửa sổ đúng kích thước thật nên không phần nào bị kéo giãn."""
    try:
        overlay = Overlay(replace(config.preview, scale=scale), config.overlay)
        view = overlay.render(np.zeros((720, 1280, 3), np.uint8), 30.0)
    finally:
        Overlay(config.preview, config.overlay)  # Trả tỉ lệ chung về 100%
    width, height = window_size(config.preview)
    assert view.shape[:2] == (round(height * scale), round(width * scale))
