"""Kịch bản nhiều người qua cả luồng phân tích và bộ luật thật."""

from pathlib import Path

import pytest
from conftest import FakeClock
from world import FPS, Desk, body_box, body_pose

from focuscam.analysis import AnalysisResult
from focuscam.detectors.observations import Box
from focuscam.features.extractor import FrameFeatures
from focuscam.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
ME: Box = (0.40, 0.30, 0.60, 0.70)
BIG: Box = (0.65, 0.10, 1.00, 0.80)
FAR: Box = (0.05, 0.30, 0.25, 0.70)


@pytest.fixture
def desk(
    config: Settings,
    neutral: FrameFeatures,
    clock: FakeClock,
    monkeypatch: pytest.MonkeyPatch,
) -> Desk:
    """Người dùng ngồi một mình và đã lấy mốc xong."""
    monkeypatch.syspath_prepend(str(ROOT))
    from main import build_monitor

    desk = Desk(config, neutral, build_monitor(config, clock))
    desk.world.enter("me", ME)
    assert desk.run(6)[-1].baseline is not None
    return desk


def labels(results: list[AnalysisResult]) -> list[str]:
    """Nhãn hiển thị của từng khung."""
    return [r.focus.activity.result.activity.value for r in results]


def leave_stranger_behind(desk: Desk) -> list[str]:
    """BIG vào, người dùng rời ghế; nhãn của 30 giây sau đó."""
    desk.world.enter("big", BIG)
    assert labels(desk.run(2))[-1] == "WORKING_SCREEN"
    desk.world.leave("me")
    return labels(desk.run(30))


def test_absent_while_stranger_stays(desk: Desk) -> None:
    seen = leave_stranger_behind(desk)
    first = seen.index("ABSENT")
    assert 3 <= first / FPS <= 4.5
    assert set(seen[first:]) == {"ABSENT"}


def test_back_without_recalibration(desk: Desk) -> None:
    baseline = desk.analysis.calibration.baseline
    assert leave_stranger_behind(desk)[-1] == "ABSENT"
    desk.world.enter("me", ME)
    back = desk.run(3)
    assert "ABSENT" not in labels(back[FPS:])
    assert labels(back)[-1] == "WORKING_SCREEN"
    assert desk.analysis.calibration.baseline is baseline


def test_turned_away_is_not_absent(desk: Desk) -> None:
    desk.world.enter("big", BIG)
    desk.run(1)
    del desk.world.people["me"]
    turned = desk.run(10)
    assert "ABSENT" not in labels(turned)
    scene = turned[-1].scene
    assert not turned[-1].face_present and scene.pose == body_pose(ME)
    assert [o.box for o in scene.objects] == [body_box(ME)]


def test_visitor_comes_while_turned_away(desk: Desk) -> None:
    """Cờ chỉ lên sau khi đã mất mặt nên chỗ ngồi phải được nhớ từ trước."""
    del desk.world.people["me"]
    desk.run(1)
    desk.world.enter("far", FAR)
    assert "ABSENT" not in labels(desk.run(10))
    assert desk.tracker.accompanied
    desk.world.leave("me")
    assert set(labels(desk.run(10))[5 * FPS :]) == {"ABSENT"}


def test_recalibrate_with_two_people(desk: Desk) -> None:
    for key in ("c", "p"):
        # Để app đang bám FAR trước, nếu không thì bấm phím chẳng chứng minh gì
        for name in list(desk.world.bodies):
            desk.world.leave(name)
        desk.run(4)
        desk.world.enter("far", FAR)
        desk.run(1)
        desk.world.enter("me", ME)
        desk.run(1)
        assert desk.tracker.anchor == pytest.approx(FAR)
        desk.analysis.handle_key(key)
        assert desk.run(1)[-1].face_present
        assert desk.tracker.anchor == pytest.approx(ME)


def test_without_tracker_nothing_is_filtered(desk: Desk) -> None:
    desk.analysis.tracker = None
    desk.world.enter("big", BIG)
    scene = desk.run(1)[-1].scene
    assert scene.pose == body_pose(ME)
    assert [o.box for o in scene.objects] == [body_box(ME), body_box(BIG)]
