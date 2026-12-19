"""Đo tốc độ bằng mốc thời gian giả lập."""

import pytest

from focuscam.fps import FPSCounter


def test_window_counts_intervals() -> None:
    """Ba khung hình chỉ có hai khoảng thời gian."""
    counter = FPSCounter(3)
    assert counter.tick(1.0) is None
    assert counter.tick(1.10) == pytest.approx(10)
    assert counter.tick(1.15) == pytest.approx(2 / 0.15)
    assert counter.tick(1.20) == pytest.approx(20)


def test_duplicate_time_and_pause() -> None:
    """Bỏ mốc trùng và không tính thời gian nghỉ."""
    counter = FPSCounter(3)
    counter.tick(2.0)
    assert counter.tick(2.0) is None
    assert counter.tick(2.04) == pytest.approx(25)
    counter.reset()
    assert counter.tick(90.0) is None
    assert counter.tick(90.05) == pytest.approx(20)
