"""Cửa sổ theo thời gian, chớp mắt, PERCLOS và biểu quyết."""

from dataclasses import replace

import pytest
from conftest import FakeClock

from focuscam.behavior.smoothing import Hysteresis, MajorityVote
from focuscam.behavior.states import BehaviorResult
from focuscam.behavior.states import BehaviorState as S
from focuscam.features.blink import BlinkTracker
from focuscam.intervals import TimeWindow
from focuscam.settings import Settings


def test_exact_window_boundaries(clock: FakeClock) -> None:
    """Cắt đúng đoạn bắt đầu trước cửa sổ và bỏ thời gian không quan sát."""
    window = TimeWindow[str](5.0)
    window.push(clock.now(), "a")
    window.push(clock.advance(3), "b")
    window.push(clock.advance(2), None)
    window.push(clock.advance(1), "c")
    assert [(s.value, s.duration) for s in window.spans(clock.now())] == [
        ("a", 2),
        ("b", 2),
    ]
    assert [(s.value, s.duration) for s in window.spans(clock.advance(6))] == [("c", 5)]


def test_hysteresis_needs_uninterrupted_entry(clock: FakeClock) -> None:
    """Ở giữa hai ngưỡng chỉ giữ trạng thái đã thực sự kích hoạt."""
    gate = Hysteresis(2.0)
    assert not gate.update(True, False, clock.now())
    assert not gate.update(False, False, clock.advance(1.9))
    assert not gate.update(True, False, clock.advance(0.2))
    assert gate.update(True, False, clock.advance(2.1))
    assert gate.update(False, False, clock.advance(0.5))
    assert not gate.update(False, True, clock.advance(0.1))


def test_majority_uses_seconds_not_frame_count(clock: FakeClock) -> None:
    """Một loạt mẫu dồn sát nhau không lấn át khoảng giữ lâu hơn."""
    vote = MajorityVote(1.0)
    focused = BehaviorResult(S.FOCUSED, 0.8, ["bình thường"])
    talking = BehaviorResult(S.TALKING, 0.7, ["dao động MAR"])
    vote.update(focused, clock.now())
    vote.update(talking, clock.advance(0.8))
    for _ in range(100):
        assert vote.update(talking, clock.advance(0.002)).state == S.FOCUSED
    assert vote.update(talking, clock.advance(0.31)) == talking


def test_blinks_exclude_noise_long_closures_and_gaps(
    config: Settings, clock: FakeClock
) -> None:
    """Chỉ tính một lần cho mỗi lần nhắm ngắn rồi mở mắt."""
    tracker = BlinkTracker(config.behavior)
    for t, ratio in [
        (0.0, 1.0),
        (1.0, 0.3),
        (1.05, 0.46),
        (1.2, 0.9),
        (2.0, 0.3),
        (2.02, 1.0),
        (3.0, 0.2),
        (5.0, 1.0),
        (6.0, 0.2),
        (6.1, None),
        (6.2, 1.0),
    ]:
        clock.seconds = t
        tracker.update(ratio, clock.now())
    assert tracker.blink_rate == 1
    tracker.update(1.0, clock.advance(56))
    assert tracker.blink_rate == 0


def test_long_closure_counts_only_drowsy_s(config: Settings, clock: FakeClock) -> None:
    """Nhắm 20 giây chỉ góp drowsy_s vào PERCLOS, ở cả nhịp cập nhật thưa."""
    tracker = BlinkTracker(config.behavior)
    tracker.update(0.2, clock.now())
    tracker.update(1.0, clock.advance(20))
    tracker.update(1.0, clock.advance(40))
    assert tracker.perclos == pytest.approx(config.behavior.drowsy_s / 60)


def test_perclos_uses_observed_seconds(config: Settings, clock: FakeClock) -> None:
    """Vắng 10 giây nên 20 giây nhắm trên 50 giây quan sát bằng 40%."""
    # Nới giới hạn mỗi lần nhắm để chỉ kiểm tra cách chia cho số giây quan sát.
    tracker = BlinkTracker(replace(config.behavior, drowsy_s=60))
    tracker.update(0.2, clock.now())
    tracker.update(1.0, clock.advance(20))
    tracker.update(None, clock.advance(10))
    tracker.update(1.0, clock.advance(10))
    assert tracker.perclos is None
    tracker.update(1.0, clock.advance(20))
    assert tracker.perclos == pytest.approx(0.4)
    tracker.update(1.0, clock.advance(10))
    assert tracker.perclos == pytest.approx(0.2)
    tracker.update(None, clock.now())
    tracker.update(1.0, clock.advance(30))
    assert tracker.perclos is None
