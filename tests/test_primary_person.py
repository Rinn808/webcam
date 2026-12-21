"""Bộ theo dõi người chính: chọn, bám, và cờ "đang có người khác"."""

from dataclasses import replace
from math import isclose
from unittest.mock import Mock

import pytest
from world import HEIGHT, WIDTH, FakeFace, World, body_box

from focuscam.detectors.face import FaceDetection
from focuscam.detectors.observations import Box, ObjectBox, Pose, Sighting, face_box
from focuscam.detectors.primary_person import (
    MASK,
    PrimaryFaceDetector,
    PrimaryTracker,
    iou,
)
from focuscam.settings import Settings

ME: Box = (0.40, 0.30, 0.60, 0.70)
BIG: Box = (0.65, 0.10, 1.00, 0.80)
FAR: Box = (0.05, 0.30, 0.25, 0.70)
ABSENT_S = 3.0


@pytest.fixture
def tracker(config: Settings) -> PrimaryTracker:
    """Bộ theo dõi mới, chưa chọn ai."""
    return PrimaryTracker(config.primary_person, ABSENT_S)


def seated(tracker: PrimaryTracker, *others: Box) -> None:
    """Chọn ME ở giây 0, rồi cho người khác vào nếu có."""
    assert tracker.scan([ME], 0.0) == 0
    if others:
        tracker.scan([ME, *others], 0.1)


def scaled(box: Box, k: float) -> Box:
    """Phóng rộng và cao k lần quanh tâm."""
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    w, h = (box[2] - box[0]) * k, (box[3] - box[1]) * k
    return x - w / 2, y - h / 2, x + w / 2, y + h / 2


def pose(nose: tuple[float, float]) -> Pose:
    """Dáng chỉ có mũi."""
    return Pose(nose, (None, None), (None, None), (None, None))


def people(*boxes: Box, at: float) -> Sighting:
    """Một lượt YOLO thấy các hộp person."""
    found = tuple(ObjectBox("person", 0.9, b) for b in boxes)
    return Sighting(objects=found, objects_at=at)


def test_iou_example() -> None:
    assert isclose(iou((0, 0, 200, 250), (20, 0, 220, 250)), 45000 / 55000)
    assert iou((0, 0, 1, 1), (2, 2, 3, 3)) == 0


def test_picks_large_and_central(tracker: PrimaryTracker) -> None:
    assert tracker.scan([FAR, ME], 0.0) == 1
    tracker.restart()
    assert tracker.scan([(0, 0, 0.22, 0.44), ME], 0.0) == 1
    tracker.restart()
    near = (0.45, 0.30, 0.65, 0.70)  # Cùng cỡ FAR và ME, lệch giữa ít hơn FAR
    assert tracker.scan([FAR, near], 0.0) == 1


def test_bigger_face_does_not_steal(tracker: PrimaryTracker) -> None:
    seated(tracker)
    for i in range(20):
        assert tracker.scan([BIG, ME], 0.1 * i) == 1
    assert tracker.follow(BIG, 2.0) is False
    assert tracker.accompanied


def test_stranger_left_behind(tracker: PrimaryTracker) -> None:
    seated(tracker, BIG)
    lost = []
    for i in range(1, 11):
        assert tracker.scan([BIG], float(i)) is None
        lost.append(tracker.lost_for(float(i)))
    assert lost == sorted(lost) and lost[-1] > 9
    assert tracker.scan([BIG, ME], 11.0) == 1
    assert tracker.lost_for(11.0) == 0


def test_return_needs_similar_size(tracker: PrimaryTracker) -> None:
    seated(tracker, BIG)
    assert tracker.accompanied
    assert tracker.scan([scaled(ME, 1.7)], 5.0) is None
    assert tracker.scan([scaled(ME, 1.5)], 6.0) == 0


def test_alone_moves_seat(tracker: PrimaryTracker, config: Settings) -> None:
    seated(tracker)
    for t in (0.5, 1.0):
        assert tracker.follow(None, t) is False
    assert tracker.follow(FAR, 1.1) is False
    assert tracker.rescan
    assert tracker.scan([FAR], 1.2) == 0
    assert tracker.anchor == pytest.approx(FAR)  # Bộ lọc không trượt từ chỗ cũ
    assert not tracker.rescan

    # Dáng cũ còn ở ME nên mặt FAR chưa chắc là người dùng
    other = PrimaryTracker(config.primary_person, ABSENT_S)
    seated(other)
    other.observe(Sighting(poses=(pose((0.5, 0.5)),)), 1.0)
    assert other.scan([FAR], 1.0) is None
    other.observe(Sighting(poses=(pose((0.15, 0.5)),)), 1.3)
    assert other.scan([FAR], 1.3) == 0
    assert other.anchor == pytest.approx(FAR)


def test_visitor_while_user_turned(tracker: PrimaryTracker) -> None:
    seated(tracker)
    body = Sighting(poses=(pose((0.5, 0.5)),))
    tracker.observe(body, 1.0)
    assert tracker.scan([FAR], 1.0) is None
    assert not tracker.accompanied
    tracker.observe(Sighting(poses=(pose((0.5, 0.51)),)), 1.3)
    assert tracker.scan([FAR], 1.3) is None
    assert tracker.accompanied


def test_empty_frame_then_one_person(tracker: PrimaryTracker, config: Settings) -> None:
    seated(tracker, BIG)
    for t in (1.0, 2.0):
        tracker.observe(Sighting(), t)
    assert tracker.accompanied
    assert tracker.scan([FAR], 2.0) is None

    other = PrimaryTracker(config.primary_person, ABSENT_S)
    seated(other, BIG)
    for t in (1.0, 2.0, 3.1):
        other.observe(Sighting(), t)
    assert not other.accompanied
    assert other.scan([FAR], 3.1) == 0


def test_two_enter_empty_room(tracker: PrimaryTracker) -> None:
    seated(tracker)
    for t in (1.0, 2.0, 3.5):
        tracker.observe(Sighting(), t)
    assert tracker.scan([FAR, BIG], 3.6) is None
    assert tracker.accompanied


def test_single_yolo_blip(tracker: PrimaryTracker) -> None:
    pair = (ME, FAR)
    tracker.observe(people(*pair, at=1.0), 1.0)
    tracker.observe(people(ME, at=2.0), 2.0)
    assert not tracker.accompanied
    for _ in range(5):  # Cùng một lượt YOLO không tính hai lần
        tracker.observe(people(*pair, at=3.0), 3.0)
    assert not tracker.accompanied
    tracker.observe(people(*pair, at=4.0), 4.0)
    assert tracker.accompanied


def test_duplicate_person_box(tracker: PrimaryTracker) -> None:
    seated(tracker)
    inside = (0.42, 0.40, 0.58, 0.60)
    for i in range(3):
        tracker.observe(people((0.3, 0.1, 0.7, 0.95), inside, at=float(i)), i)
    assert not tracker.accompanied
    tracker.observe(people((0.3, 0.1, 0.7, 0.95), inside, FAR, at=3.0), 3.0)
    tracker.observe(people((0.3, 0.1, 0.7, 0.95), inside, FAR, at=4.0), 4.0)
    assert tracker.accompanied


def test_big_box_over_the_user_is_another_person(tracker: PrimaryTracker) -> None:
    seated(tracker)
    mine, big = (0.2, 0.3, 0.8, 1.0), (0.3, 0.1, 1.0, 1.0)  # big che 83% của mine
    tracker.own(people(mine, at=0.5))
    for t in (1.0, 1.5):
        tracker.observe(people(big, mine, at=t), t)
        tracker.scan([ME], t)
        tracker.own(people(big, mine, at=t))
    assert tracker.accompanied


def test_upper_and_full_box_are_one_person(tracker: PrimaryTracker) -> None:
    seated(tracker)
    upper, full = (0.32, 0.3, 0.68, 0.8), (0.2, 0.3, 0.8, 1.0)
    tracker.own(people(upper, at=0.5))
    for t in (1.0, 1.5):
        tracker.observe(people(full, upper, at=t), t)
    assert not tracker.accompanied


def test_restart_forgets_position(tracker: PrimaryTracker) -> None:
    assert tracker.scan([FAR], 0.0) == 0
    tracker.restart()
    assert tracker.anchor is None
    assert tracker.scan([FAR, ME], 1.0) == 1


def test_forced_scan_once(tracker: PrimaryTracker) -> None:
    seated(tracker, BIG)
    assert not tracker.rescan
    for t in range(5):
        assert tracker.follow(BIG, 1.0 + t * 0.1) is False
    assert tracker.rescan
    tracker.scan([ME, BIG], 2.0)  # Lượt quét xin thêm
    assert not tracker.rescan
    tracker.follow(BIG, 2.1)
    assert not tracker.rescan  # Chưa tới lượt quét định kỳ
    tracker.scan([ME, BIG], 3.0)  # Lượt quét định kỳ
    tracker.follow(BIG, 3.1)
    assert tracker.rescan


def test_flag_clears_when_alone_again(tracker: PrimaryTracker) -> None:
    seated(tracker, BIG)
    tracker.observe(people(ME, at=1.0), 1.0)
    assert tracker.scan([ME], 1.0) == 0
    assert tracker.present and not tracker.accompanied


def test_follow_keeps_matching_face(tracker: PrimaryTracker) -> None:
    seated(tracker)
    assert tracker.follow(None, 1.0) is False
    assert not tracker.present and tracker.lost_for(1.0) == 1.0
    assert tracker.follow(scaled(ME, 1.1), 1.1) is True
    assert tracker.present and tracker.lost_for(1.1) == 0
    assert not tracker.rescan


def test_stale_pose_does_not_lock_user_out(tracker: PrimaryTracker) -> None:
    seated(tracker)
    stale = Sighting(poses=(pose((0.5, 0.5)),))
    tracker.observe(stale, 1.0)
    assert tracker.follow(FAR, 1.0) is False and tracker.rescan
    assert tracker.scan([FAR], 1.0) is None  # Lượt quét xin thêm
    tracker.observe(stale, 1.1)
    assert tracker.scan([FAR], 1.1) is None  # Dáng chưa đổi nên chưa tính
    assert not tracker.accompanied
    tracker.observe(Sighting(poses=(pose((0.15, 0.5)),)), 1.2)
    assert tracker.scan([FAR], 1.2) == 0


def test_body_in_the_seat_blocks_a_strange_face(tracker: PrimaryTracker) -> None:
    """Hộp person ở ghế chỉ làm chờ: không bật cờ, không tính là lượt xác nhận."""
    seated(tracker)
    seat = people(body_box(ME), at=0.0)
    tracker.observe(seat, 0.0)
    tracker.own(seat)
    against = replace(seat, poses=(pose((0.5, 0.5)),))
    tracker.observe(against, 0.2)
    assert tracker.scan([FAR], 0.2) is None  # Dáng phản đối, lượt đầu
    for t in (0.3, 0.6, 0.9):  # Không còn dáng, chỉ hộp person chặn
        tracker.observe(seat, t)
        assert tracker.scan([FAR], t) is None
    assert not tracker.accompanied and tracker.anchor == pytest.approx(ME)
    tracker.observe(replace(seat, poses=(pose((0.5, 0.51)),)), 1.0)
    assert tracker.scan([FAR], 1.0) is None
    assert not tracker.accompanied  # Hai lượt có dáng phản đối không liền nhau
    # Lượt YOLO mới chỉ thấy người ở FAR: tôi đã đổi ghế
    tracker.observe(people(body_box(FAR), at=1.2), 1.2)
    assert tracker.scan([FAR], 1.2) == 0


def test_empty_seat_goes_to_whoever_comes(tracker: PrimaryTracker) -> None:
    """Tôi đi hẳn, khung trống đủ lâu, rồi có người ngồi chỗ khác."""
    seated(tracker)
    seat = people(body_box(ME), at=0.0)
    tracker.observe(seat, 0.0)
    tracker.own(seat)
    for t in (1.0, 2.0, 3.1):
        tracker.observe(Sighting(), t)
    tracker.observe(people(body_box(FAR), at=3.2), 3.2)
    assert tracker.scan([FAR], 3.2) == 0


def test_flag_stays_while_yolo_sees_two(tracker: PrimaryTracker) -> None:
    seated(tracker, BIG)
    tracker.observe(people(ME, BIG, at=1.0), 1.0)
    assert tracker.scan([ME], 1.0) == 0
    assert tracker.present and tracker.accompanied
    tracker.observe(people(ME, at=2.0), 2.0)
    assert tracker.scan([ME], 2.0) == 0
    assert not tracker.accompanied


def stay(
    tracker: PrimaryTracker, me: Box, start: float, end: float
) -> list[int | None]:
    """Quét mỗi 0,3 giây khi mặt `me` ở yên và BIG ngồi cạnh."""
    count = round((end - start) / 0.3)
    return [tracker.scan([BIG, me], start + 0.3 * i) for i in range(count + 1)]


def moved(box: Box, dx: float) -> Box:
    """Dời ngang."""
    return box[0] + dx, box[1], box[2] + dx, box[3]


def test_seat_follows_a_slow_drift(tracker: PrimaryTracker) -> None:
    """Nhích dần 1,5 bề rộng mặt: ghế là chỗ mới, chỗ đầu tiên thì không."""
    seated(tracker)
    for i in range(16):
        stay(tracker, moved(ME, -0.02 * i), i, i + 0.9)
    end = moved(ME, -0.3)
    for i, dx in enumerate((-0.12, 0.05, 0.2, 0.35)):  # Đi ra, luôn thấy mặt
        assert tracker.scan([BIG, moved(ME, dx)], 16 + 0.3 * i) == 1
    # Lúc đi ra ghế bị kéo theo tối đa nửa bề rộng mặt, nên thử xa hơn thế
    assert tracker.scan([BIG, moved(ME, 0.1)], 17.2) is None
    assert tracker.scan([BIG], 17.5) is None
    assert tracker.scan([BIG, end], 17.8) == 1


def test_seat_is_forgotten_on_restart(tracker: PrimaryTracker) -> None:
    seated(tracker)
    stay(tracker, ME, 0.1, 4)
    tracker.restart()
    assert tracker.scan([FAR], 5) == 0
    assert stay(tracker, ME, 5.3, 12) == [None] * 23


def test_a_missed_scan_restarts_the_wait(tracker: PrimaryTracker) -> None:
    """Vắng lâu rồi: phải thấy ở ghế liền `absent_s`, hụt một lượt là đếm lại."""
    seated(tracker)
    stay(tracker, ME, 0.1, 4)
    stay(tracker, moved(ME, -0.18), 4.2, 4.2)
    stay(tracker, FAR, 4.4, 5)
    assert stay(tracker, ME, 20, 22.7) == [None] * 10
    assert tracker.scan([BIG], 23) is None
    assert stay(tracker, ME, 23.3, 26) == [None] * 10
    assert tracker.scan([BIG, ME], 26.4) == 1


def test_time_away_is_not_time_seated(tracker: PrimaryTracker) -> None:
    """Đi ra mép 1 giây, vắng 10 giây, hiện lại ở mép một lượt: mép không là ghế."""
    seated(tracker)
    stay(tracker, ME, 0.1, 4)
    stay(tracker, moved(ME, -0.18), 4.2, 4.2)
    stay(tracker, FAR, 4.4, 5.3)
    assert tracker.scan([BIG], 6) is None
    assert tracker.scan([BIG, FAR], 15) == 1
    assert tracker.scan([BIG, ME], 15.5) == 1


def detector_for(
    config: Settings, world: World, tracker: PrimaryTracker | None = None
) -> tuple[PrimaryFaceDetector, FakeFace, FakeFace]:
    """Bộ nhận mặt người chính với hai bộ giả cùng đọc một cảnh."""
    follower, scanner = FakeFace(world), FakeFace(world, 3)
    tracker = tracker or PrimaryTracker(config.primary_person, ABSENT_S)
    return (
        PrimaryFaceDetector(follower, scanner, tracker, config.primary_person),
        follower,
        scanner,
    )


def run(
    detector: PrimaryFaceDetector, world: World, frames: int, start: int = 0
) -> list[FaceDetection | None]:
    """Cho `frames` khung liên tiếp, 33 ms một khung."""
    return [detector.detect(world.frame(), (start + i) * 33) for i in range(frames)]


def who(face: FaceDetection | None) -> Box | None:
    """Hộp chuẩn hóa của mặt đã nhận."""
    return None if face is None else face_box(face.points, WIDTH, HEIGHT)


def test_leave_and_return(config: Settings) -> None:
    world = World()
    detector, _, _ = detector_for(config, world)
    world.people = {"me": ME}
    run(detector, world, 15)
    world.people = {"me": ME, "big": BIG}
    run(detector, world, 15, 15)
    del world.people["me"]
    away = run(detector, world, 60, 30)
    assert all(who(f) != pytest.approx(BIG) for f in away if f)
    world.people["me"] = ME
    back = run(detector, world, 5, 90)
    assert who(back[0]) == pytest.approx(ME) or who(back[1]) == pytest.approx(ME)
    assert all(who(f) == pytest.approx(ME) for f in back[1:])


def test_alone_frame_is_untouched(config: Settings) -> None:
    world = World()
    world.people = {"me": ME}
    detector, follower, _ = detector_for(config, world)
    for i in range(30):
        frame = world.frame()
        assert who(detector.detect(frame, i * 33)) == pytest.approx(ME)
        assert follower.frames[-1] is frame


def test_mask_spares_the_user(config: Settings) -> None:
    me: Box = (0.375, 0.3, 0.625, 0.7)  # 480–800 × 216–504 pixel
    other: Box = (0.525, 0.3, 0.775, 0.7)  # 672–992: chồng 128/320 = 40% lên me
    world = World()
    detector, follower, scanner = detector_for(config, world)
    world.people = {"me": me}
    run(detector, world, 1)
    world.people = {"me": me, "other": other}
    results = []
    for i in range(1, 12):
        frame = world.frame()
        before = frame.copy()
        results.append(detector.detect(frame, i * 33))
        if scanner.calls == 2:
            break
    assert all(who(f) == pytest.approx(me) for f in results)
    assert (frame == before).all()
    expected = before.copy()
    expected[144:576, 592:1072] = MASK  # Hộp của other nới 25% mỗi phía
    expected[216:504, 480:800] = before[216:504, 480:800]
    assert (follower.frames[-1] == expected).all()


def test_mask_outside_the_frame_selects_nothing(config: Settings) -> None:
    world = World()
    detector, follower, _ = detector_for(config, world)
    world.people = {"me": ME}
    run(detector, world, 1)
    detector._tracker.other_faces = ((-0.5, 0.1, -0.2, 0.4), (1.2, 0.5, 1.5, 0.9))
    frame = world.frame()
    detector.detect(frame, 33)
    assert (follower.frames[-1] == frame).all()


def test_rejected_face_is_not_returned(config: Settings) -> None:
    far_left: Box = (0.0, 0.10, 0.35, 0.80)
    world = World()
    detector, _, scanner = detector_for(config, world)
    world.people = {"me": ME}
    run(detector, world, 15)
    world.people = {"me": ME, "big": BIG}
    run(detector, world, 15, 15)
    world.people = {"big": BIG}
    run(detector, world, 3, 30)
    world.people = {"left": far_left}  # BIG đổi bên giữa hai lượt quét
    calls = scanner.calls
    assert detector.detect(world.frame(), 33 * 33) is None
    assert scanner.calls == calls
    assert detector.detect(world.frame(), 34 * 33) is None
    assert scanner.calls == calls + 1


def test_restart_scans_next_frame(config: Settings) -> None:
    far: Box = (0.05, 0.30, 0.25, 0.70)
    world = World()
    tracker = PrimaryTracker(config.primary_person, ABSENT_S)
    detector, _, scanner = detector_for(config, world, tracker)
    world.people = {"me": ME}
    run(detector, world, 15)
    world.people = {"far": far}  # Người dùng ngồi lại chỗ khác
    tracker.restart()
    calls = scanner.calls
    assert who(detector.detect(world.frame(), 15 * 33)) == pytest.approx(far)
    assert scanner.calls == calls + 1


def test_scan_rhythm(config: Settings) -> None:
    world = World()
    detector, _, scanner = detector_for(config, world)
    world.people = {"me": ME}
    run(detector, world, 60)
    assert scanner.calls == 6
    world.people = {"me": ME, "big": BIG}
    run(detector, world, 20, 60)
    del world.people["me"]
    before = scanner.calls
    run(detector, world, 60, 80)
    assert scanner.calls - before <= 12


def test_close_releases_both(config: Settings) -> None:
    follower, scanner = Mock(), Mock()
    follower.close.side_effect = RuntimeError("hỏng")
    detector = PrimaryFaceDetector(
        follower,
        scanner,
        PrimaryTracker(config.primary_person, ABSENT_S),
        config.primary_person,
    )
    with pytest.raises(RuntimeError):
        detector.close()
    scanner.close.assert_called_once()


SIDE: Box = (0.75, 0.20, 0.95, 0.90)  # Người quay ngang: chỉ có hộp person
MY_BODY: Box = (0.30, 0.25, 0.70, 1.00)


def test_sideways_person_counts_without_a_face(tracker: PrimaryTracker) -> None:
    """Chỉ có hộp person cũng là một người khác, nhưng không có mặt để báo."""
    seated(tracker)
    tracker.observe(people(MY_BODY, SIDE, at=1.0), 1.0)
    tracker.observe(people(MY_BODY, SIDE, at=2.0), 2.0)
    assert tracker.scan([ME], 2.0) == 0
    tracker.own(Sighting(objects=people(MY_BODY, SIDE, at=2.0).objects))
    assert tracker.accompanied and tracker.others == 1
    assert tracker.other_faces == ()


def test_own_body_never_counts(tracker: PrimaryTracker) -> None:
    """Hộp và dáng trùng của người dùng không làm tăng số người khác."""
    seated(tracker, BIG)
    sighting = Sighting(
        poses=(pose((0.5, 0.35)), pose((0.51, 0.36))),
        objects=people(MY_BODY, (0.35, 0.3, 0.65, 0.9), at=1.0).objects,
    )
    tracker.observe(sighting, 1.0)
    tracker.scan([ME, BIG], 1.0)
    tracker.own(sighting)
    assert tracker.others == 1  # Chỉ mặt BIG


def test_others_is_the_largest_count_and_resets(tracker: PrimaryTracker) -> None:
    """Hai mặt khác thắng một hộp person; cờ tắt hoặc restart thì về 0."""
    tracker.scan([ME], 0.0)
    assert tracker.others == 0
    tracker.scan([ME, BIG, FAR], 0.1)
    tracker.own(Sighting(objects=people(SIDE, at=1.0).objects))
    assert tracker.others == 2
    tracker.restart()
    assert tracker.others == 0
    seated(tracker)
    tracker.own(Sighting())
    assert tracker.others == 0


def test_turned_away_own_pose_does_not_count(tracker: PrimaryTracker) -> None:
    """Mất mặt, một vai khuất: dáng của người dùng không phải người khác."""
    seated(tracker, BIG)
    mine = Pose(None, ((0.4, 0.6), None), (None, None), (None, None))
    theirs = Pose((0.82, 0.45), ((0.7, 0.6), (0.95, 0.6)), (None, None), (None, None))
    neighbour: Box = (0.65, 0.2, 1.0, 1.0)
    found = people(MY_BODY, neighbour, at=1.0)
    sighting = Sighting(poses=(mine, theirs), objects=found.objects, objects_at=1.0)
    tracker.observe(sighting, 1.0)
    assert tracker.follow(None, 1.0) is False and not tracker.present
    tracker.own(sighting)
    assert tracker.accompanied and tracker.others == 1
