"""Bảo đảm đồng hồ và cấu hình hành vi có thể thay thế."""

from pathlib import Path

import pytest
import yaml
from conftest import FakeClock

from focuscam.behavior.states import BehaviorResult, BehaviorState
from focuscam.clock import Clock
from focuscam.settings import DEFAULT_PATH, Settings, SettingsError, load_settings
from focuscam.ui.window import PreviewWindow


def test_shared_clock(config: Settings, clock: FakeClock) -> None:
    """Cửa sổ cũng nhận Clock như vòng lặp chính."""
    injected: Clock = clock
    window = PreviewWindow(config.preview, injected)
    assert not window._ignore_repeat(False)
    clock.advance(0.2)
    assert window._ignore_repeat(True)
    clock.advance(1)
    assert not window._ignore_repeat(True)


@pytest.mark.parametrize("value", [-0.1, 1.01, float("nan")])
def test_confidence_bounds(value: float) -> None:
    """Không hiển thị độ tin cậy ngoài miền."""
    with pytest.raises(ValueError):
        BehaviorResult(BehaviorState.FOCUSED, value, ["test"])


@pytest.mark.parametrize(
    ("section", "key", "bad"),
    [
        ("behavior", "priority", ["ABSENT", "FOCUSED"]),
        ("behavior", "yaw_exit_deg", 26),
        ("behavior", "perclos_enter", 1.2),
        ("behavior", "talk_window_s", 0),
        ("behavior", "vote_window_s", False),
        ("scoring", "ema_alpha", 0),
        ("scoring", "rates", {"UNKNOWN": 0}),
        ("scoring", "initial", 101),
    ],
)
def test_invalid_logic_settings(
    tmp_path: Path, section: str, key: str, bad: object
) -> None:
    """Ngăn cấu hình sai trước khi mở webcam."""
    data = yaml.safe_load(DEFAULT_PATH.read_text())
    data[section][key] = bad
    path = tmp_path / "bad.yaml"
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(SettingsError, match=key):
        load_settings(path)
