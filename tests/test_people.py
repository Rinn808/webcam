"""Kịch bản nhiều người qua cả luồng phân tích và bộ luật thật."""

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import FakeClock
from world import FPS, WIDTH, Desk, body_box, body_pose, mouth

from focuscam.analysis import AnalysisResult
from focuscam.detectors.observations import Box, Hand, ObjectBox, Point
from focuscam.features.extractor import FrameFeatures
from focuscam.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
ME: Box = (0.40, 0.30, 0.60, 0.70)
BIG: Box = (0.65, 0.10, 1.00, 0.80)
FAR: Box = (0.05, 0.30, 0.25, 0.70)
NEAR: Box = (0.75, 0.30, 0.95, 0.70)  # Cùng cỡ ME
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


def tell_faces_apart(desk: Desk) -> FrameFeatures:
    """Mặt không ở ME cho số đo khác; trả số đo của người dùng."""
    mine = desk.features
    theirs = replace(mine, yaw=mine.yaw + 40)
    desk.analysis.extractor.extract.side_effect = lambda face, *_: (
        face and (mine if face.points[0, 0] == pytest.approx(ME[0] * WIDTH) else theirs)
    )
    return mine


def test_passer_by(desk: Desk) -> None:
    """Người lạ mặt to hơn đi từ mép trái tới sát mặt tôi rồi quay ra trong 3 giây."""
    mine = tell_faces_apart(desk)
    seen = []
    for i in range(3 * FPS):
        left = 0.16 * (1 - abs(i / (1.5 * FPS) - 1))  # Sát nhất: mép mặt chạm mặt tôi
        desk.world.enter("passer", (left, 0.20, left + 0.24, 0.80))
        seen += desk.run(1 / FPS)
    desk.world.leave("passer")
    assert any(r.other_faces for r in seen)
    seen += desk.run(3)
    assert all(r.features == mine for r in seen)
    assert set(labels(seen)) == {"WORKING_SCREEN"}
    assert seen[-1].others == 0


def pass_while_turned_away(desk: Desk, seconds: float) -> list[AnalysisResult]:
    """Tôi quay đi, bộ dáng chỉ thấy khách; họ đi rồi 1 giây sau tôi quay lại."""
    del desk.world.people["me"]
    seen = desk.run(1)
    body = desk.world.bodies.pop("me")
    desk.world.enter("passer", FAR)
    desk.world.bodies["me"] = body  # Đứng sau nên bộ một dáng trả dáng của khách
    seen += desk.run(seconds)
    desk.world.leave("passer")
    seen += desk.run(1)
    desk.world.people["me"] = ME
    return seen + desk.run(5)


def no_poses(desk: Desk) -> None:
    """Bộ dáng không thấy ai, dù một mình hay có người khác."""
    scene = desk.analysis.scene_detector
    for engine in (scene.pose, scene.crowd[0]):
        engine.detect.side_effect = lambda *_: ()


@pytest.mark.parametrize("posed", [False, True])
@pytest.mark.parametrize("seconds", [0.6, 1, 2])
def test_passer_by_while_turned_away(desk: Desk, seconds: float, posed: bool) -> None:
    """YOLO còn thấy thân tôi ở ghế thì mặt đi ngang không phải là tôi."""
    mine = tell_faces_apart(desk)
    if not posed:
        no_poses(desk)
    seen = pass_while_turned_away(desk, seconds)
    assert all(r.features in (None, mine) for r in seen)
    assert "ABSENT" not in labels(seen)
    assert labels(seen)[-1] == "WORKING_SCREEN"


def test_passer_by_when_my_body_is_unseen(desk: Desk) -> None:
    """Giới hạn còn lại: không thấy cả dáng lẫn thân tôi thì khách bị nhận nhầm."""
    no_poses(desk)
    del desk.world.people["me"], desk.world.bodies["me"]
    desk.run(1)
    desk.world.enter("passer", FAR)
    desk.run(1)
    assert desk.tracker.anchor == pytest.approx(FAR)


def test_changing_seats_alone(desk: Desk, config: Settings) -> None:
    """Đổi ghế khi một mình: nhận lại sau tối đa một lượt YOLO và một lượt quét."""
    late = FPS // 2 + config.primary_person.scan_every_n + 2
    for start in range(0, FPS // 2, 3):  # Đổi ghế ở mọi thời điểm giữa hai lượt YOLO
        for seat in (FAR, ME):
            desk.run(1 + start / FPS)
            desk.world.enter("me", seat)
            assert desk.run(late / FPS)[-1].face_present
            assert desk.tracker.anchor == pytest.approx(seat)
            assert not desk.tracker.accompanied


@pytest.mark.parametrize("seconds", [0, 10])
@pytest.mark.parametrize("seen", [True, False])
def test_coat_on_the_old_seat(desk: Desk, seen: bool, seconds: float) -> None:
    """Áo trên ghế cũ bị nhận là người, thấp hơn chỗ đầu tôi: vẫn nhận tôi ở ghế mới."""
    desk.world.leave("me")
    desk.world.objects = (ObjectBox("person", 0.9, (0.32, 0.65, 0.68, 1.0)),)
    desk.run(seconds)
    desk.world.enter("me", FAR)
    if not seen:  # YOLO chỉ thấy áo, không thấy thân tôi
        del desk.world.bodies["me"]
        no_poses(desk)
    last = desk.run(2)[-1]
    assert last.face_present and desk.tracker.anchor == pytest.approx(FAR)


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


def move(
    desk: Desk, name: str, start: Box, end: Box, seconds: float
) -> list[AnalysisResult]:
    """Đi thẳng từ `start` tới `end`, luôn thấy mặt."""
    seen, count = [], round(seconds * FPS)
    for i in range(1, count + 1):
        x1, y1, x2, y2 = (
            a + (b - a) * i / count for a, b in zip(start, end, strict=True)
        )
        desk.world.enter(name, (x1, y1, x2, y2))
        seen += desk.run(1 / FPS)
    return seen


def back_in_seat_by(desk: Desk, config: Settings) -> int:
    """Số khung tối đa để nhận lại ở ghế: `absent_s` và một lượt quét."""
    scan = config.primary_person.scan_every_n
    return round(desk.tracker.absent_s * FPS) + scan


@pytest.mark.parametrize("hidden", [False, True])
def test_back_in_seat_after_walking_out(
    desk: Desk, config: Settings, hidden: bool
) -> None:
    """Đi ra mép mà vẫn thấy mặt, lần sau thấy lại thì đã ngồi ở ghế."""
    desk.world.enter("near", NEAR)
    if hidden:  # Người phía sau chỉ thấy thân
        desk.world.leave("near")
        desk.world.bodies["near"] = (0.80, 0.35, 0.84, 0.43)
    desk.run(2)
    move(desk, "me", ME, FAR, 1)
    desk.world.leave("me")
    assert labels(desk.run(10))[-1] == "ABSENT"
    desk.world.enter("me", ME)
    back = desk.run(8)
    first = next(i for i, r in enumerate(back) if r.face_present)
    assert first <= back_in_seat_by(desk, config)
    assert all(r.face_present and r.others == 1 for r in back[first:])
    assert desk.tracker.anchor == pytest.approx(ME)
    assert set(labels(back[first + FPS :])) == {"WORKING_SCREEN"}


def test_bending_down_and_up(desk: Desk, config: Settings) -> None:
    """Cúi xuống 1,2 lần chiều cao mặt rồi ngồi dậy, mặt khuất dưới 3 giây."""
    desk.world.enter("near", NEAR)
    desk.run(2)
    x1, y1, x2, y2 = ME
    low = (x1, y1 + 0.48, x2, y2 + 0.48)
    seen = move(desk, "me", ME, low, 0.5)
    del desk.world.people["me"]
    seen += desk.run(1.5)
    desk.world.enter("me", ME)
    back = desk.run(5)
    first = next(i for i, r in enumerate(back) if r.face_present)
    assert first <= config.primary_person.scan_every_n
    assert all(r.face_present for r in back[first:])
    assert "ABSENT" not in labels(seen + back)


@pytest.mark.parametrize("seconds", [1, 2])
@pytest.mark.parametrize("wait", [0, 0.4, 0.8, 1, 5])
def test_neighbour_crosses_the_empty_seat(
    small_desk: Desk, config: Settings, wait: float, seconds: float
) -> None:
    """Tôi đứng dậy đi, người cạnh cùng cỡ mặt đi ngang ghế trống."""
    desk = small_desk
    x1, y1, x2, y2 = ME_SMALL
    near = (x1 + 0.36, y1, x2 + 0.36, y2)
    desk.world.enter("near", near)
    desk.run(2)
    stood = (x1, 0.0, x2, y2 - y1)  # Cao hơn ghế 1,1 lần chiều cao mặt
    move(desk, "me", ME_SMALL, stood, 1)
    desk.run(0.5)
    desk.world.leave("me")
    desk.run(wait)
    crossing = move(desk, "near", near, VISITOR, seconds) + desk.run(5)
    assert not any(r.face_present for r in crossing)
    desk.world.enter("me", ME_SMALL)
    back = desk.run(8)
    assert back[back_in_seat_by(desk, config)].face_present
    assert desk.tracker.anchor == pytest.approx(ME_SMALL)


def test_walking_out_and_back_in_view(desk: Desk) -> None:
    """Quay lại mà thấy mặt suốt đường về thì bám ngay như trước."""
    desk.world.enter("near", NEAR)
    desk.run(2)
    move(desk, "me", ME, FAR, 1)
    desk.world.leave("me")
    desk.run(10)
    back = move(desk, "me", FAR, ME, 1) + desk.run(3)
    assert all(r.face_present for r in back[FPS // 2 :])
    assert desk.tracker.anchor == pytest.approx(ME)
    assert back[-1].others == 1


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


@pytest.mark.parametrize(
    "neighbour",
    [
        (0.56, 0.31, 0.68, 0.59),  # Cùng cỡ, hai vai chồng nhau hơn một phần tư
        (0.467, 0.24, 0.647, 0.66),  # To 1,5 và 2 lần, hộp che 81% hộp của tôi
        (0.515, 0.17, 0.755, 0.73),
    ],
)
def test_absent_when_neighbour_covers_the_seat(
    small_desk: Desk, neighbour: Box
) -> None:
    """Người ngồi lấn vào chỗ tôi, khuất mặt, không bị coi là tôi."""
    desk = small_desk
    desk.world.enter("near", neighbour)
    desk.run(5)
    del desk.world.people["near"]
    assert labels(desk.run(2))[-1] == "WORKING_SCREEN"
    desk.world.leave("me")
    seen = labels(desk.run(25))
    first = seen.index("ABSENT")
    assert 3 <= first / FPS <= 4.5
    assert set(seen[first:]) == {"ABSENT"}


def test_neighbour_shifts_into_the_seat(small_desk: Desk) -> None:
    """Tôi đã đi, người cạnh khuất mặt và nhích dần tới đúng chỗ tôi."""
    desk = small_desk
    x1, y1, x2, y2 = NEIGHBOURS[0]
    desk.world.enter("near", NEIGHBOURS[0])
    desk.run(2)
    desk.world.leave("me")
    del desk.world.people["near"]
    assert labels(desk.run(5))[-1] == "ABSENT"
    for i in range(1, 17):
        desk.world.bodies["near"] = (x1 - 0.02 * i, y1, x2 - 0.02 * i, y2)
        assert set(labels(desk.run(1))) == {"ABSENT"}


def test_sideways_lean_beside_a_visitor(small_desk: Desk) -> None:
    """Ngồi nghiêng nên vai trông hẹp, quay đi và nghiêng xa khỏi khách."""
    desk = small_desk
    desk.world.enter("visitor", VISITOR)
    desk.run(2)
    del desk.world.people["me"]
    desk.world.shoulders["me"] = 0.5
    x1, y1, x2, y2 = ME_SMALL
    desk.world.bodies["me"] = (x1 + 0.2, y1, x2 + 0.2, y2)
    assert "ABSENT" not in labels(desk.run(10))


@pytest.mark.parametrize(
    ("seat", "theirs", "mine", "hidden"),
    [(0.66, -0.04, 0.15, True), (0.80, -0.03, 0.21, False)],
)
def test_leaning_towards_each_other(
    small_desk: Desk, seat: float, theirs: float, mine: float, hidden: bool
) -> None:
    """Quay đi và nghiêng quá nửa đường về phía người cạnh, vẫn thấy cả hai thân."""
    desk = small_desk
    _, y1, _, y2 = ME_SMALL
    desk.world.enter("near", (seat - 0.06, y1, seat + 0.06, y2))
    desk.run(2)
    del desk.world.people["me"]
    if hidden:
        del desk.world.people["near"]
    seen = []
    for i in range(1, FPS + 1):
        me, near = 0.42 + mine * i / FPS, seat + theirs * i / FPS
        desk.world.bodies["me"] = (me - 0.06, y1, me + 0.06, y2)
        desk.world.bodies["near"] = face = (near - 0.06, y1, near + 0.06, y2)
        if not hidden:
            desk.world.people["near"] = face
        seen += labels(desk.run(1 / FPS))
    assert "ABSENT" not in seen + labels(desk.run(10))


def test_neighbour_hidden_while_i_lean_over(small_desk: Desk) -> None:
    """Tôi quay đi, nghiêng che người cạnh 1 giây, rồi ngồi lại gần đúng chỗ cũ."""
    desk = small_desk
    _, y1, _, y2 = ME_SMALL
    near = (0.60, y1, 0.72, y2)
    desk.world.enter("near", near)
    desk.run(2)
    del desk.world.people["me"]
    seen = []
    for start, end, seconds in ((0.42, 0.58, 1), (0.58, 0.58, 1), (0.58, 0.46, 2)):
        if start == end:  # Đang che họ
            del desk.world.bodies["near"]
        else:
            desk.world.bodies["near"] = near
        for i in range(1, seconds * FPS + 1):
            x = start + (end - start) * i / (seconds * FPS)
            desk.world.bodies["me"] = (x - 0.06, y1, x + 0.06, y2)
            seen += labels(desk.run(1 / FPS))
    assert "ABSENT" not in seen + labels(desk.run(10))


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


def test_result_counts_others(desk: Desk) -> None:
    """Một mình thì không có ai; có người ngồi cạnh thì có số và mặt, đi rồi thì hết."""
    alone = desk.run(1)[-1]
    assert (alone.others, alone.other_faces) == (0, ())
    desk.world.enter("big", BIG)
    beside = desk.run(2)[-1]
    assert beside.others == 1 and len(beside.other_faces) == 1
    desk.world.leave("big")
    assert desk.run(3)[-1].others == 0


def test_talking_beside_someone_gives_the_new_reason(
    desk: Desk, config: Settings
) -> None:
    """Người ngồi cạnh có mặt thì lý do TALKING là câu mới ở kết quả cuối."""
    desk.world.enter("big", BIG)
    wide, shut = replace(desk.features, mar=0.3), desk.features
    seen = []
    for i in range(6 * FPS):  # Miệng đóng mở liên tục là đang nói
        desk.features = wide if i % 4 < 2 else shut
        seen += desk.run(1 / FPS)
    talking = [
        r.focus.activity.result
        for r in seen
        if r.focus.activity.result.activity.value == "TALKING"
    ]
    assert talking and {t.reasons[0] for t in talking} == {
        config.activity.beside_reason
    }


def test_without_tracker_there_are_no_others(desk: Desk) -> None:
    desk.analysis.tracker = None
    desk.world.enter("big", BIG)
    result = desk.run(1)[-1]
    assert (result.others, result.other_faces) == (0, ())


def hand(wrist: Point, fingers: Point) -> Hand:
    """Cổ tay ở một chỗ, mọi điểm khác ở đầu ngón."""
    return Hand((wrist, *(fingers,) * 20))


def act(
    desk: Desk, face: Box, side: int, thing: str | None, where: str
) -> list[AnalysisResult]:
    """5 giây người có mặt `face` dùng tay phía `side`; người dùng cúi và nhai."""
    x, y = (face[0] + face[2]) / 2, mouth(face)[1]
    w, features = face[2] - face[0], desk.features
    places = {"low": (x + 0.8 * side * w, 0.9), "mouth": (x, y), "cheek": (x, y - 0.1)}
    px, py = places["low" if where == "writing" else where]
    if thing:
        box = (px - 0.02, py - 0.03, px + 0.02, py + 0.03)
        desk.world.objects = (ObjectBox(thing, 0.9, box),)
    results = []
    for i in range(5 * FPS):
        slide = 0.01 * abs(i % 30 - 15) / 15 if where == "writing" else 0
        desk.world.hands = (hand((px + slide, py + 0.05), (px + slide, py)),)
        chew = 0.06 * (i // 8 % 2)
        desk.features = replace(
            features, pitch=features.pitch + 13, mar=features.mar + chew
        )
        results += desk.run(1 / FPS)
    return results


@pytest.mark.parametrize(
    ("thing", "where", "expected"),
    [
        ("cell phone", "low", "USING_PHONE"),
        ("apple", "mouth", "EATING"),
        ("cup", "mouth", "DRINKING"),
        (None, "cheek", "HAND_ON_FACE"),
        (None, "writing", "WRITING"),
        ("book", "low", "READING"),
    ],
)
def test_neighbour_gestures_are_ignored(
    small_desk: Desk, thing: str | None, where: str, expected: str
) -> None:
    desk, neighbour = small_desk, NEIGHBOURS[0]
    desk.world.enter("near", neighbour)
    desk.run(2)
    assert desk.tracker.accompanied
    theirs = act(desk, neighbour, 1, thing, where)
    assert labels(theirs)[-1] == "WORKING_SCREEN"
    scene = theirs[-1].scene
    assert scene.hands == ()
    assert [o.box for o in scene.objects] == [body_box(ME_SMALL)]
    mine = act(desk, ME_SMALL, -1, thing, where)
    assert desk.tracker.accompanied
    assert labels(mine)[-1] == expected


def test_neighbour_drinks_while_i_rest_my_chin(small_desk: Desk) -> None:
    """Cốc trong tay họ không biến tay chống cằm của tôi thành uống nước."""
    desk, neighbour = small_desk, NEIGHBOURS[0]
    desk.world.enter("near", neighbour)
    desk.run(2)
    (mx, my), (nx, ny) = mouth(ME_SMALL), mouth(neighbour)
    chin = hand((mx, my + 0.12), (mx, my))
    desk.world.hands = (hand((nx, ny + 0.05), (nx, ny)), chin)
    cup = ObjectBox("cup", 0.9, (nx - 0.02, ny - 0.03, nx + 0.02, ny + 0.03))
    desk.world.objects = (cup,)
    last = desk.run(5)[-1]
    assert labels([last]) == ["HAND_ON_FACE"]
    assert last.scene.hands == (chin,)


def test_neighbour_phone_without_their_pose(small_desk: Desk) -> None:
    """Chỉ nhận được dáng tôi, tay người cạnh sát cổ tay tôi nhưng trong hộp họ."""
    desk = small_desk
    desk.world.enter("near", NEIGHBOURS[0])
    desk.run(2)
    crowd = desk.analysis.scene_detector.crowd
    crowd[0].detect.side_effect = lambda *_: (body_pose(ME_SMALL),)
    desk.world.hands = (hand((0.56, 0.95), (0.60, 0.88)),)
    phone = ObjectBox("cell phone", 0.9, (0.60, 0.84, 0.64, 0.90))
    desk.world.objects = (phone,)
    last = desk.run(3)[-1]
    assert labels([last]) == ["WORKING_SCREEN"]
    assert last.scene.hands == () and phone not in last.scene.objects


def test_pose_noise_does_not_trigger(desk: Desk) -> None:
    """Kiểm tra thô độ rung khi nhận hai dáng: vẫn đạt cả khi rung tới 0,2.

    Nửa sau quay đi để xét cả ngủ gục.
    """
    desk.world.enter("big", BIG)
    desk.run(2)
    desk.world.noise = 0.0103
    seen = labels(desk.run(30))
    del desk.world.people["me"]
    last = desk.run(30)
    assert desk.tracker.accompanied and last[-1].scene.pose is not None
    assert not {"SLEEPING", "STRETCHING"} & {*seen, *labels(last)}
