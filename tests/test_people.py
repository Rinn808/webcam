"""Kịch bản nhiều người qua cả luồng phân tích và bộ luật thật."""

from pathlib import Path

import pytest
from conftest import FakeClock
from world import FPS, Desk, body_box, body_pose

from focuscam.analysis import AnalysisResult
from focuscam.detectors.observations import Box, ObjectBox
from focuscam.features.extractor import FrameFeatures
from focuscam.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
ME: Box = (0.40, 0.30, 0.60, 0.70)
BIG: Box = (0.65, 0.10, 1.00, 0.80)
FAR: Box = (0.05, 0.30, 0.25, 0.70)
ME_SMALL: Box = (0.36, 0.31, 0.48, 0.59)
VISITOR: Box = (0.04, 0.31, 0.16, 0.59)
HUGE: Box = (0.588, 0.07, 0.918, 0.83)
# Mặt to gấp 1,3 đến 1,6 lần ME_SMALL, hai vai sát nhau mà không chồng lên nhau
NEIGHBOURS = [
    (0.662, 0.27, 0.818, 0.63),
    (0.68, 0.24, 0.86, 0.66),
    (0.69, 0.23, 0.882, 0.67),
]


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


@pytest.fixture
def small_desk(desk: Desk) -> Desk:
    """Người dùng ngồi xa camera hơn, đủ chỗ cho người to hơn ngồi sát bên."""
    desk.world.leave("me")
    desk.run(4)
    desk.world.enter("me", ME_SMALL)
    desk.run(2)
    assert desk.tracker.anchor == pytest.approx(ME_SMALL)
    return desk


@pytest.mark.parametrize("before", [True, False])
@pytest.mark.parametrize("neighbour", NEIGHBOURS)
def test_absent_beside_hidden_face(
    small_desk: Desk, neighbour: Box, before: bool
) -> None:
    """Người ngồi sát, vai rộng hơn, cúi xem điện thoại trước hoặc sau khi tôi đi."""
    desk = small_desk
    desk.world.enter("near", neighbour)
    desk.run(2)
    if before:
        del desk.world.people["near"]
        assert labels(desk.run(2))[-1] == "WORKING_SCREEN"
    desk.world.leave("me")
    seen = labels(desk.run(5))
    if not before:
        del desk.world.people["near"]
    seen += labels(desk.run(20))
    first = seen.index("ABSENT")
    assert 3 <= first / FPS <= 4.5
    assert set(seen[first:]) == {"ABSENT"}


def test_overlapping_neighbour_is_not_adopted(small_desk: Desk) -> None:
    """Hộp người ngồi lấn trước camera che 81% hộp của tôi: vẫn là hai người."""
    desk = small_desk
    desk.world.enter("huge", HUGE)
    desk.run(2)
    del desk.world.people["huge"]
    assert labels(desk.run(2))[-1] == "WORKING_SCREEN"
    assert desk.tracker.accompanied
    desk.world.leave("me")
    seen = labels(desk.run(20))
    desk.world.people["huge"] = HUGE
    back = desk.run(10)
    assert not any(r.face_present for r in back)
    seen += labels(back)
    first = seen.index("ABSENT")
    assert 3 <= first / FPS <= 4.5
    assert set(seen[first:]) == {"ABSENT"}


def test_turned_away_and_shifted_before_visitor(small_desk: Desk) -> None:
    """Một mình quay đi, nhích dần 0,30 khung, rồi có người vào phía bên kia."""
    desk = small_desk
    del desk.world.people["me"]
    x1, y1, x2, y2 = ME_SMALL
    for i in range(1, 11):
        desk.world.bodies["me"] = (x1 + 0.03 * i, y1, x2 + 0.03 * i, y2)
        desk.run(1)
    desk.world.enter("visitor", VISITOR)
    seen = labels(desk.run(12))
    assert desk.tracker.accompanied
    assert "ABSENT" not in seen


@pytest.mark.parametrize("lean", [0.20, 0.25])
def test_lean_after_sitting_sideways(small_desk: Desk, lean: float) -> None:
    """Ngồi nghiêng cạnh khách làm vai hẹp lại, rồi quay lưng và nghiêng người."""
    desk = small_desk
    desk.world.enter("visitor", VISITOR)
    desk.run(2)
    desk.world.shoulders["me"] = 0.5
    desk.run(3)
    del desk.world.people["me"]
    desk.world.shoulders["me"] = 1.0
    x1, y1, x2, y2 = ME_SMALL
    desk.world.bodies["me"] = (x1 + lean, y1, x2 + lean, y2)
    seen = labels(desk.run(12))
    assert desk.tracker.accompanied
    assert "ABSENT" not in seen


def test_two_boxes_of_one_person_then_new_seat(small_desk: Desk) -> None:
    """YOLO có lượt chỉ thấy nửa người, rồi báo cả hai hộp; sau đó đổi chỗ."""
    desk = small_desk
    upper = ObjectBox("person", 0.9, (0.32, 0.31, 0.52, 0.78))
    del desk.world.bodies["me"]
    desk.world.objects = (upper,)
    desk.run(0.6)
    desk.world.bodies["me"] = ME_SMALL
    desk.run(2)
    assert not desk.tracker.accompanied
    desk.world.leave("me")
    desk.world.objects = ()
    desk.run(1)
    seat = (0.66, 0.31, 0.78, 0.59)
    desk.world.enter("me", seat)
    seen = desk.run(15)
    assert "ABSENT" not in labels(seen)
    assert seen[-1].face_present and desk.tracker.anchor == pytest.approx(seat)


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


def test_analysis_passes_the_flag(desk: Desk) -> None:
    """Sau mỗi khung, cờ của bộ cảnh bằng `accompanied` mà khung sau sẽ dùng."""
    scene = desk.analysis.scene_detector
    assert scene.crowded is False
    desk.world.enter("big", BIG)
    for _ in range(2 * FPS):
        desk.run(1 / FPS)
        assert scene.crowded == desk.tracker.accompanied
    assert scene.crowded is True
