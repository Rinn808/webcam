"""Điểm thô và điểm hiển thị được tính theo giây."""

from dataclasses import replace

import pytest
from conftest import FakeClock

from focuscam.behavior.states import BehaviorState as S
from focuscam.scoring.focus_scorer import FocusScorer
from focuscam.settings import Settings


@pytest.mark.parametrize(
    ("state", "rate"),
    [
        (S.FOCUSED, 2),
        (S.YAWNING, -1),
        (S.ABSENT, -4),
        (S.TALKING, -2),
        (S.DROWSY, -5),
        (S.UNKNOWN, 0),
    ],
)
def test_rate_per_second(
    config: Settings, clock: FakeClock, state: S, rate: int
) -> None:
    """Các trạng thái có mức tăng giảm độc lập."""
    scorer = FocusScorer(config.scoring, clock)
    assert scorer.update(state) == 70
    clock.advance(2.5)
    scorer.update(state)
    assert scorer.raw_score == pytest.approx(70 + rate * 2.5)


def test_away_grace_and_reset(config: Settings, clock: FakeClock) -> None:
    """Tính chính xác phần vượt mốc ba giây, không cộng dồn hai lần nhìn ngắn."""
    scorer = FocusScorer(config.scoring, clock)
    scorer.update(S.LOOKING_AWAY)
    clock.advance(2.9)
    scorer.update(S.UNKNOWN)
    clock.advance(1)
    scorer.update(S.LOOKING_AWAY)
    clock.advance(3)
    assert scorer.update(S.LOOKING_AWAY) == 70
    clock.advance(0.5)
    scorer.update(S.FOCUSED)
    assert scorer.raw_score == pytest.approx(68.5)
    clock.advance(0.5)
    scorer.update(S.FOCUSED)
    assert scorer.raw_score == pytest.approx(69.5)


def test_grace_includes_detection_time(config: Settings, clock: FakeClock) -> None:
    """Hai giây nhận diện nằm trong ba giây ân hạn."""
    scorer = FocusScorer(config.scoring, clock)
    scorer.update(S.UNKNOWN)
    clock.advance(2.5)
    scorer.update(S.LOOKING_AWAY, away_since=0)
    clock.advance(1.5)
    scorer.update(S.LOOKING_AWAY, away_since=0)
    assert scorer.raw_score == pytest.approx(67)


def test_limits_pause_and_alpha_one(config: Settings, clock: FakeClock) -> None:
    """Giữ nguyên khi nghỉ, giới hạn cứng điểm thô và điểm EMA."""
    scorer = FocusScorer(replace(config.scoring, ema_alpha=1.0), clock)
    scorer.update(S.FOCUSED)
    clock.advance(120)
    assert scorer.update(S.DROWSY) == scorer.raw_score == 100
    scorer.interrupt()
    clock.advance(500)
    assert scorer.update(S.DROWSY) == 100
    clock.advance(60)
    assert scorer.update(S.UNKNOWN) == scorer.raw_score == 0


def test_ema_independent_of_fps(config: Settings) -> None:
    """Một quãng liên tục và nhiều bước nhỏ phải cho cùng kết quả EMA."""
    samples = []
    for fps in [1, 7, 30]:
        clock = FakeClock()
        scorer = FocusScorer(config.scoring, clock)
        for i in range(fps * 10 + 1):
            clock.seconds = i / fps
            shown = scorer.update(S.FOCUSED)
        samples.append(shown)
        assert 70 < shown < scorer.raw_score
    assert samples == pytest.approx([samples[0]] * 3)
