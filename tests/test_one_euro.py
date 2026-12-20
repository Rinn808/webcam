"""One Euro Filter: bám nhanh khi nhảy, êm khi đứng yên, tham số từ config."""

from pathlib import Path

import numpy as np
import pytest

from focuscam.settings import DEFAULT_PATH, SettingsError, load_settings
from focuscam.utils.one_euro import OneEuroFilter, OneEuroSettings


def run(config: OneEuroSettings, values, fps: float = 30) -> np.ndarray:
    smooth = OneEuroFilter(config)
    return np.array([smooth.update(float(v), i / fps) for i, v in enumerate(values)])


@pytest.mark.parametrize("fps", [15, 30, 60])
def test_step_is_followed_within_three_frames(config, fps) -> None:
    """Đầu nhảy 20% bề ngang ảnh: sau 3 khung còn lệch dưới 2% quãng đường."""
    out = run(config.overlay.box_filter.position, [0.4] * 10 + [0.6] * 3, fps)
    assert out[9] == pytest.approx(0.4) and abs(out[-1] - 0.6) < 0.004
    assert out.max() <= 0.6  # Không vọt quá


@pytest.mark.parametrize("part", ["position", "size"])
def test_still_signal_shakes_much_less(config, part) -> None:
    """Nhiễu 0,25 px trên video 896 px: khung rung chưa tới một nửa."""
    noise = np.random.default_rng(0).normal(0, 0.25 / 896, 600)
    out = run(getattr(config.overlay.box_filter, part), 0.5 + noise)
    assert np.abs(np.diff(out)).mean() < 0.5 * np.abs(np.diff(noise)).mean()


def test_beta_trades_smoothness_for_speed() -> None:
    ramp = np.linspace(0, 1, 30)
    slow, quick = (run(OneEuroSettings(1, beta, 5), ramp) for beta in (0, 50))
    assert 1 - slow[-1] > 5 * (1 - quick[-1])


def test_time_not_frame_count_decides() -> None:
    """beta = 0 là lọc thông thấp thường: 15 hay 60 FPS cho kết quả gần như nhau."""
    settings = OneEuroSettings(0.5, 0, 1)
    ends = [run(settings, [0] + [1] * (fps // 2), fps)[-1] for fps in (15, 60)]
    assert ends[0] == pytest.approx(ends[1], abs=0.05)
    smooth = OneEuroFilter(settings)
    smooth.update(0.0, 1.0)
    assert smooth.update(9.0, 1.0) == 0.0  # Cùng mốc thời gian thì không chia cho 0


def rewritten(tmp_path: Path, old: str, new: str) -> Path:
    text = DEFAULT_PATH.read_text(encoding="utf-8")
    # primary_person.filter chép cùng giá trị nên chỉ đổi mục overlay đứng trước
    assert old in text
    path = tmp_path / "default.yaml"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return path


def test_parameters_come_from_config(tmp_path) -> None:
    path = rewritten(tmp_path, "beta: 100.0, d_cutoff: 5.0", "beta: 7, d_cutoff: 3")
    found = load_settings(path).overlay.box_filter
    assert found.position == OneEuroSettings(1.0, 7, 3) and found.size.beta == 20


@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        ("beta: 100.0", "beta: -1", "beta"),
        ("size: {min_cutoff: 1.0", "size: {min_cutoff: 0", "min_cutoff"),
        ("box_style: rect ", "box_style: tron ", "box_style"),
        ("box_corners: true ", "box_corners: 1 ", "box_corners"),
        ("cube_min_cm: [-8.0", "cube_min_cm: [9.0", "cube_min_cm"),
    ],
)
def test_bad_values_are_explained(tmp_path, old, new, error) -> None:
    with pytest.raises(SettingsError, match=error):
        load_settings(rewritten(tmp_path, old, new))
