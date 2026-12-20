"""Dáng và hộp person nào là của người dùng."""

from dataclasses import replace

import pytest
from world import body_box, body_pose

from focuscam.detectors.observations import (
    Box,
    Hand,
    ObjectBox,
    Point,
    Pose,
    Scene,
    Sighting,
)
from focuscam.detectors.ownership import (
    Shoulders,
    follow_others,
    own_hands,
    own_objects,
    own_person,
    own_pose,
)
from focuscam.detectors.primary_person import PrimaryTracker
from focuscam.settings import Settings

ME: Box = (0.40, 0.30, 0.60, 0.70)
BIG: Box = (0.65, 0.10, 1.00, 0.80)
FAR: Box = (0.05, 0.30, 0.25, 0.70)
HANDS = tuple(Hand(((x, 0.9),) * 21) for x in (0.1, 0.3, 0.6, 0.9))
CUP = ObjectBox("cup", 0.6, (0.1, 0.8, 0.2, 0.9))


def nose(x: float, y: float = 0.5) -> Pose:
    return Pose((x, y), (None, None), (None, None), (None, None))


def torso(x: float, width: float = 0.3) -> Pose:
    """Dáng quay lưng: chỉ thấy hai vai, điểm giữa ở x."""
    pair = ((x - width / 2, 0.8), (x + width / 2, 0.8))
    return Pose(None, pair, (None, None), (None, None))


LAST: Shoulders = ((0.5, 0.8), 0.3)  # Điểm giữa hai vai và bề rộng vai


@pytest.mark.parametrize(
    ("poses", "shoulders", "expected"),
    [
        ([nose(0.69), nose(0.52)], None, 1),  # Mũi gần tâm mặt nhất
        ([nose(0.69)], None, 0),  # Lệch 0,95 bề rộng mặt
        ([nose(0.71)], None, None),  # Quá một bề rộng mặt
        ([nose(0.5, 0.91)], None, None),  # Quá một chiều cao mặt
        ([torso(0.5)], None, None),  # Không thấy mũi
        ([torso(0.75), torso(0.55)], LAST, 1),  # Vai gần chỗ cũ nhất
        ([torso(0.79)], LAST, 0),
        ([torso(0.81)], LAST, None),  # Quá một bề rộng vai
        ([torso(0.85, 0.6)], LAST, None),  # Vai họ rộng hơn không nới ngưỡng
        ([torso(0.65, 0.1)], LAST, None),  # Vai họ hẹp thì theo vai hẹp
        ([nose(0.5)], LAST, None),  # Thiếu vai
        ([], None, None),
    ],
)
def test_own_pose(
    poses: list[Pose], shoulders: Shoulders | None, expected: int | None
) -> None:
    assert own_pose(poses, ME, shoulders) == expected


@pytest.mark.parametrize(
    ("poses", "expected"),
    [
        ([torso(0.62)], None),  # Gần chỗ người khác (0,7) hơn
        ([torso(0.58)], 0),
        ([torso(0.62), torso(0.45)], 1),
        ([torso(0.62), torso(0.69)], 0),  # Chỗ 0,7 đã có thân gần hơn
        ([torso(0.25, 0.1)], 0),  # Vai trông hẹp vẫn theo bề rộng của người dùng
        ([torso(0.19)], None),  # Quá một bề rộng vai
    ],
)
def test_own_pose_beside_somebody(poses: list[Pose], expected: int | None) -> None:
    assert own_pose(poses, ME, LAST, [(0.7, 0.8), (0.95, 0.8)]) == expected


SEAT: Box = (0.3, 0.2, 0.7, 1.0)


@pytest.mark.parametrize(
    ("boxes", "last", "others", "expected"),
    [
        ([(0.45, 0.4, 0.55, 0.6), SEAT], None, (), 1),  # Lớn nhất chứa tâm mặt
        ([(0.6, 0.0, 1.0, 1.0)], None, (), None),  # Không chứa tâm mặt
        ([(0.5, 0.2, 0.9, 1.0), (0.35, 0.2, 0.75, 1.0)], SEAT, (), 1),  # IoU cao nhất
        ([(0.6, 0.2, 1.0, 1.0)], SEAT, (), None),  # IoU 1/7
        ([SEAT], SEAT, (BIG,), 0),  # Mặt người khác ở ngoài hộp
        ([SEAT], SEAT, ((0.6, 0.3, 0.7, 0.5),), None),  # Hộp của người lạ
        ([SEAT], None, ((0.6, 0.3, 0.7, 0.5),), None),
        ([], SEAT, (), None),
    ],
)
def test_own_person(
    boxes: list[Box], last: Box | None, others: tuple[Box, ...], expected: int | None
) -> None:
    assert own_person(boxes, ME, last, others, 0.3) == expected


@pytest.mark.parametrize(
    ("starts", "expected"),  # Chỗ người dùng từ 0,3, chỗ người khác từ 0,5
    [([0.42], None), ([0.38], 0), ([0.42, 0.49], 0)],
)
def test_own_person_beside_somebody(starts: list[float], expected: int | None) -> None:
    boxes, other = [(x, 0.2, x + 0.4, 1.0) for x in starts], (0.5, 0.2, 0.9, 1.0)
    assert own_person(boxes, ME, SEAT, (), 0.3, [other]) == expected


@pytest.mark.parametrize(
    ("seen", "moved"),
    [
        ([1.0], (1.0, 5.0)),
        ([4.0, 5.5], (0.0, 5.5)),  # Chỗ 5 theo thân gần nhất
        ([2.4], (0.0, 5.0)),  # Xa quá 2
        ([6.8], (0.0, 5.0)),  # Gần chỗ người dùng hơn
        ([0.5, 4.0, 5.2], (0.5, 4.0)),  # Thừa một thân: 5,2 là của người dùng
        ([], (0.0, 5.0)),
    ],
)
def test_follow_others(seen: list[float], moved: tuple[float, ...]) -> None:
    """Chỗ người khác ở 0 và 5, chỗ người dùng ở 8."""
    spots = (0.0, 5.0)
    assert follow_others(spots, 8.0, seen, lambda a, b: abs(a - b), 2.0) == moved


def wrists(*points: Point) -> Pose:
    """Dáng chỉ thấy cổ tay."""
    left, right = (*points, None)[:2]
    return Pose(None, (None, None), (None, None), (left, right))


def hand(x: float) -> Hand:
    """Cổ tay ở (x, 0,9), lòng bàn tay ở tận góc: chỉ luật theo cổ tay nhận ra."""
    return Hand(((x, 0.9), *((0.0, 0.0),) * 20))


def low(x: float) -> Hand:
    """Cổ tay dưới mép ảnh, lòng bàn tay còn trong ảnh."""
    return Hand(((x, 1.04), *((x, 0.9),) * 20))


def flat(x: float) -> Hand:
    """Cổ tay và lòng bàn tay cùng một chỗ."""
    return Hand(((x, 0.9),) * 21)


HIS: Box = (0.6, 0.0, 1.0, 1.0)  # Chồng lên SEAT từ 0,6 đến 0,7


@pytest.mark.parametrize(
    ("seen", "mine", "others", "my_box", "other_boxes", "kept"),
    [
        (hand(0.30), wrists((0.2, 0.9)), [wrists((0.5, 0.9))], None, [], True),
        (hand(0.30), wrists((0.2, 0.9)), [wrists((0.38, 0.9))], SEAT, [], False),
        (
            hand(0.30),
            wrists((0.3, 0.8)),
            [wrists((0.3, 1.0))],
            SEAT,
            [],
            False,
        ),  # Bằng nhau
        (hand(0.40), None, [wrists((0.9, 0.9)), wrists((0.5, 0.9))], SEAT, [], False),
        (low(0.40), wrists((0.2, 0.9)), [wrists((0.6, 0.9))], SEAT, [HIS], True),
        (low(0.65), wrists((0.2, 0.9)), [], SEAT, [HIS], False),  # Trong cả hai hộp
        (low(0.80), None, [], SEAT, [HIS], False),
        (low(0.80), None, [], SEAT, [], False),
        (low(0.40), None, [], None, [], False),  # Không có hộp
        # Chỉ một bên thấy cổ tay gần đó và một hộp chứa tay: theo hộp
        (flat(0.55), wrists((0.2, 0.9)), [wrists((0.62, 0.9))], SEAT, [HIS], True),
        (flat(0.72), wrists((0.65, 0.9)), [], SEAT, [HIS], False),
        (flat(0.72), wrists((0.65, 0.9)), [], None, [HIS], True),  # Chưa rõ hộp tôi
        # Cả hai bên thấy cổ tay: theo cổ tay
        (flat(0.55), wrists((0.45, 0.9)), [wrists((0.6, 0.9))], SEAT, [HIS], False),
        (flat(0.72), wrists((0.7, 0.9)), [wrists((0.8, 0.9))], SEAT, [HIS], True),
        # Tay trong cả hai hộp hoặc ngoài cả hai: theo cổ tay
        (flat(0.65), wrists((0.6, 0.9)), [], SEAT, [HIS], True),
        (flat(0.65), None, [wrists((0.7, 0.9))], SEAT, [HIS], False),
        (hand(0.40), wrists((0.35, 0.9)), [], SEAT, [HIS], True),
        (hand(0.40), None, [wrists((0.35, 0.9))], SEAT, [HIS], False),
    ],
)
def test_own_hands(
    seen: Hand,
    mine: Pose | None,
    others: list[Pose],
    my_box: Box | None,
    other_boxes: list[Box],
    kept: bool,
) -> None:
    found = own_hands([seen], mine, others, my_box, other_boxes, 0.15)
    assert found == ((seen,) if kept else ())


@pytest.mark.parametrize(
    ("label", "box", "kept"),
    [
        ("cell phone", (0.76, 0.85, 0.80, 0.95), False),  # Cạnh cổ tay người kia
        ("cell phone", (0.42, 0.85, 0.46, 0.95), True),
        ("book", (0.70, 0.80, 0.90, 1.00), False),  # Trên bàn người kia
        ("book", (0.40, 0.80, 0.80, 1.00), True),  # Chạm cả hai cổ tay
    ],
)
def test_own_objects(label: str, box: Box, kept: bool) -> None:
    thing = ObjectBox(label, 0.9, box)
    mine, others = [ME, (0.4, 0.9, 0.4, 0.9)], [BIG, (0.75, 0.9, 0.75, 0.9)]
    assert own_objects([thing], mine, others) == ((thing,) if kept else ())
    assert own_objects([thing], [], []) == (thing,)  # Không có gì để so


@pytest.fixture
def tracker(config: Settings) -> PrimaryTracker:
    """Đã chọn ME ở giây 0, cờ tắt."""
    tracker = PrimaryTracker(config.primary_person, config.behavior.absent_s)
    tracker.scan([ME], 0.0)
    return tracker


def sighting(*bodies: Box) -> Sighting:
    """Dáng và hộp person của từng người, bốn bàn tay và một cái cốc."""
    boxes = (ObjectBox("person", 0.9, body_box(b)) for b in bodies)
    return Sighting(tuple(map(body_pose, bodies)), HANDS, (*boxes, CUP), 1.5, 1.0)


@pytest.mark.parametrize("bodies", [(), (ME,), (BIG, FAR)])
def test_alone_scene_is_identical(
    tracker: PrimaryTracker, bodies: tuple[Box, ...]
) -> None:
    raw = sighting(*bodies)
    expected = Scene(
        pose=raw.poses[0] if raw.poses else None,
        hands=HANDS,
        objects=raw.objects,
        hands_at=1.5,
    )
    assert tracker.own(raw) == expected  # Đang thấy mặt
    tracker.follow(None, 0.1)
    assert tracker.own(raw) == expected  # Mất mặt


def test_own_scene_with_company(tracker: PrimaryTracker) -> None:
    mine = ObjectBox("person", 0.9, body_box(ME))
    tracker.own(sighting(ME))
    tracker.scan([ME, BIG], 0.1)
    # BIG to hơn và hộp của họ chứa cả tâm mặt ME, nhưng không được ghi đè trí nhớ
    assert tracker.own(sighting(BIG, ME)).pose == body_pose(ME)
    tracker.scan([BIG], 0.2)
    turned = tracker.own(sighting(BIG, ME))
    assert turned == Scene(body_pose(ME), HANDS[1:2], (mine,), hands_at=1.5)
    only_box = Sighting((body_pose(BIG),), HANDS, (mine,), 1.5, 1.0)
    # Bàn tay ở 0,3 gần cổ tay BIG nhưng chỉ nằm trong hộp của mình
    assert tracker.own(only_box) == Scene(None, HANDS[1:3], (mine,), hands_at=1.5)
    assert tracker.own(sighting(BIG)) == Scene(hands_at=1.5)
    # Tôi đã đi thì vật ở đúng chỗ mặt cũ cũng không còn là của tôi
    left = Sighting((body_pose(BIG),), objects=(replace(CUP, box=ME),))
    assert tracker.own(left) == Scene()


def test_new_seat_forgets_the_old_body(tracker: PrimaryTracker) -> None:
    tracker.own(sighting(ME))
    tracker.scan([FAR], 1.0)  # Một mình đổi chỗ, chưa kịp thấy thân ở chỗ mới
    tracker.scan([FAR, BIG], 1.1)
    tracker.scan([BIG], 1.2)
    assert tracker.own(sighting(ME)) == Scene(hands_at=1.5)
    assert tracker.own(sighting(FAR)).pose == body_pose(FAR)


def test_nobody_chosen_owns_nothing(tracker: PrimaryTracker) -> None:
    tracker.restart()
    tracker.accompanied = True
    assert tracker.own(sighting(BIG)) == Scene(hands_at=1.5)


@pytest.mark.parametrize("faces", [[ME, BIG], [ME]])
def test_strangers_box_is_not_remembered(
    tracker: PrimaryTracker, faces: list[Box]
) -> None:
    """Hộp người lạ to hơn chứa tâm mặt ME, dù mặt họ có được thấy hay không."""
    mine = ObjectBox("person", 0.9, (0.38, 0.3, 0.62, 1.0))
    strange = ObjectBox("person", 0.9, (0.48, 0.0, 1.0, 1.0))
    tracker.own(Sighting(objects=(mine,), objects_at=0.0))
    for t in (0.5, 1.0):
        both = Sighting(objects=(mine, strange), objects_at=t)
        tracker.observe(both, t)
        tracker.scan(faces, t)
        tracker.own(both)
    assert tracker.accompanied
    tracker.scan([], 1.5)
    assert tracker.own(both).objects == (mine,)
    assert tracker.own(Sighting(objects=(strange,), objects_at=1.5)).objects == ()


COPY = ((0.3, 0.9), None)  # Gần HANDS[1] và CUP hơn cổ tay của body_pose(ME)


def test_duplicate_box_does_not_claim_my_hands(tracker: PrimaryTracker) -> None:
    """Hộp thứ hai nằm gọn trong hộp của tôi không phải hộp người khác."""
    boxes = (body_box(ME), (0.40, 0.30, 0.60, 1.00))
    objects = tuple(ObjectBox("person", 0.9, b) for b in boxes)
    tracker.scan([ME, BIG], 0.1)
    scene = tracker.own(Sighting((nose(0.5),), (low(0.5),), objects, 1.5))
    assert scene.hands == (low(0.5),)


def test_duplicate_pose_is_not_somebody_else(tracker: PrimaryTracker) -> None:
    """Bộ nhận hai dáng báo tôi hai lần, cổ tay thứ hai sát tay tôi hơn."""
    tracker.scan([ME, BIG], 0.1)
    twice = (body_pose(ME), replace(body_pose(ME), nose=(0.55, 0.5), wrists=COPY))
    assert tracker.own(Sighting(twice, HANDS[1:2])).hands == HANDS[1:2]
    assert tracker.own(Sighting(twice, objects=(CUP,))).objects == (CUP,)


SMALL: Box = (0.36, 0.31, 0.48, 0.59)
NEXT: Box = (0.662, 0.27, 0.818, 0.63)  # Ngồi sát SMALL, hai vai chạm nhau


def straight(x: float, y: float) -> Hand:
    """Bàn tay duỗi lên trên, đầu ngón cao hơn cổ tay 0,17."""
    return Hand(tuple((x, y - 0.17 * i / 20) for i in range(21)))


def beside(
    tracker: PrimaryTracker, mine: Pose, his: Pose, seen: Hand, phone: Box
) -> Scene:
    """Người dùng ở SMALL, người cạnh ở NEXT, một bàn tay và một điện thoại."""
    tracker.restart()
    tracker.scan([SMALL], 0.0)
    tracker.scan([SMALL, NEXT], 0.1)
    boxes = (ObjectBox("person", 0.9, body_box(f)) for f in (SMALL, NEXT))
    objects = (*boxes, ObjectBox("cell phone", 0.9, phone))
    return tracker.own(Sighting((mine, his), (seen,), objects, 1.0, 1.0))


def test_phone_at_my_fingertips_is_mine(tracker: PrimaryTracker) -> None:
    """Cổ tay người cạnh gần điện thoại hơn cổ tay tôi, nhưng ngón tôi chạm nó."""
    resting = replace(body_pose(NEXT), wrists=((0.60, 0.80), None))
    mine, box = straight(0.50, 0.93), (0.48, 0.70, 0.52, 0.76)
    scene = beside(tracker, body_pose(SMALL), resting, mine, box)
    assert scene.hands == (mine,)
    assert "cell phone" in [o.label for o in scene.objects]


def test_my_hand_survives_a_hidden_wrist(tracker: PrimaryTracker) -> None:
    """Dáng tôi khuất cổ tay bên đó, chỉ cổ tay người cạnh ở gần."""
    me = replace(body_pose(SMALL), wrists=(body_pose(SMALL).wrists[0], None))
    his = replace(body_pose(NEXT), wrists=((0.58, 0.90), None))
    mine, box = straight(0.46, 0.95), (0.44, 0.72, 0.48, 0.78)
    scene = beside(tracker, me, his, mine, box)
    assert scene.hands == (mine,)
    assert "cell phone" in [o.label for o in scene.objects]


def test_hand_of_someone_behind_my_shoulder(tracker: PrimaryTracker) -> None:
    """Hộp của họ nằm gọn trong hộp tôi nhưng có mặt họ thì không phải hộp trùng."""
    tracker.restart()
    tracker.scan([SMALL], 0.0)
    tracker.scan([SMALL, (0.50, 0.32, 0.56, 0.42)], 0.1)
    boxes = (body_box(SMALL), (0.47, 0.32, 0.60, 0.90))
    objects = tuple(ObjectBox("person", 0.9, b) for b in boxes)
    theirs, mine = Hand(((0.53, 0.70),) * 21), Hand(((0.42, 0.70),) * 21)
    scene = tracker.own(Sighting((body_pose(SMALL),), (theirs, mine), objects, 1.0))
    assert scene.hands == (mine,)


def test_my_hand_while_my_face_is_covered(tracker: PrimaryTracker) -> None:
    """Hộp tôi chứa mặt người sau vai nên mất mặt tôi là không rõ hộp của ai."""
    behind = (0.50, 0.32, 0.56, 0.42)
    person = ObjectBox("person", 0.9, body_box(SMALL))
    phone = ObjectBox("cell phone", 0.9, (0.53, 0.72, 0.57, 0.78))
    mine = straight(0.55, 0.95)
    tracker.restart()
    tracker.scan([SMALL], 0.0)
    tracker.own(Sighting((body_pose(SMALL),), (), (person,)))
    tracker.scan([SMALL, behind], 0.1)
    tracker.scan([behind], 0.2)
    scene = tracker.own(Sighting((body_pose(SMALL),), (mine,), (person, phone)))
    assert scene == Scene(body_pose(SMALL), (mine,), (phone,))


def two_people(tracker: PrimaryTracker, *bodies: Box) -> None:
    """Hai lượt YOLO liền nhau thấy từng ấy người, sau đó cờ bật."""
    for t in (5.5, 6.0):
        tracker.observe(replace(sighting(*bodies), objects_at=t), t)
    assert tracker.accompanied


def test_seat_is_remembered_while_alone(tracker: PrimaryTracker) -> None:
    """Một mình quay đi rồi nhích dần thì chỗ ngồi đi theo; có người thì đứng yên."""
    tracker.own(sighting(ME))
    tracker.follow(None, 0.1)
    for i in range(7):  # Cuối cùng hộp person không còn chứa chỗ mặt cũ
        x = 0.5 + 0.05 * i
        mine = ObjectBox("person", 0.9, (x - 0.12, 0.3, x + 0.12, 1.0))
        turned = Sighting((torso(x),), HANDS, (mine,), 1.5)
        tracker.own(turned)
    two_people(tracker, (0.7, 0.3, 0.9, 0.7), FAR)
    assert tracker.own(turned) == Scene(torso(x), HANDS[3:], (mine,), hands_at=1.5)
    for x in (0.65, 0.49):  # Cờ bật thì không trôi theo dáng nữa
        shifted = tracker.own(Sighting(poses=(torso(x),)))
    assert shifted.pose is None


def test_neighbour_spot_lasts_until_the_flag_drops(tracker: PrimaryTracker) -> None:
    """Lượt không thấy thân họ vẫn nhớ chỗ cũ; cờ tắt thì quên."""
    # Cách chỗ tôi 0,2 và chỗ FAR 0,15; IoU với hộp tôi 0,47 và hộp FAR 0,56
    person = ObjectBox("person", 0.9, (0.1, 0.3, 0.55, 1.0))
    between = Sighting((torso(0.3),), (), (person,))
    tracker.scan([ME, FAR], 0.1)
    tracker.own(sighting(ME, FAR))
    tracker.own(sighting(ME))
    tracker.scan([], 0.2)
    assert tracker.own(between) == Scene()
    tracker.scan([ME], 0.3)
    assert not tracker.accompanied
    tracker.own(sighting(ME))
    tracker.follow(None, 0.4)
    two_people(tracker, ME, FAR)
    assert tracker.own(between) == Scene(torso(0.3), objects=(person,))


def test_my_torso_is_not_a_neighbour(tracker: PrimaryTracker) -> None:
    """Thấy mặt tôi mà dáng khuất mũi thì không rõ của ai, đừng nhớ thành người khác."""
    tracker.own(sighting(ME))
    tracker.scan([ME, BIG], 0.1)
    tracker.own(Sighting((replace(body_pose(ME), nose=None),)))
    tracker.scan([BIG], 0.2)
    assert tracker.own(Sighting((body_pose(ME),))).pose == body_pose(ME)


def test_visitor_does_not_capture_the_seat(tracker: PrimaryTracker) -> None:
    """Khách ở chỗ khác chiếm dáng và hộp trước khi cờ kịp bật."""
    tracker.own(sighting(ME))
    tracker.follow(None, 0.1)
    visitor = replace(sighting(FAR), poses=(torso(0.15),))
    assert tracker.own(visitor).pose == torso(0.15)  # Cờ tắt: chưa lọc gì
    two_people(tracker, ME, FAR)
    assert tracker.own(visitor) == Scene(hands_at=1.5)
    assert tracker.own(sighting(ME)).pose == body_pose(ME)
