"""Bộ theo dõi người chính: chọn, bám, và cờ "đang có người khác"."""

from math import isclose

import pytest

from focuscam.detectors.observations import Box, ObjectBox, Pose, Sighting
from focuscam.detectors.primary_person import PrimaryTracker, iou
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


def test_flag_stays_while_yolo_sees_two(tracker: PrimaryTracker) -> None:
    seated(tracker, BIG)
    tracker.observe(people(ME, BIG, at=1.0), 1.0)
    assert tracker.scan([ME], 1.0) == 0
    assert tracker.present and tracker.accompanied
    tracker.observe(people(ME, at=2.0), 2.0)
    assert tracker.scan([ME], 2.0) == 0
    assert not tracker.accompanied
