"""Dáng, hộp person, tay và vật nào là của người dùng, xét theo vị trí trong ảnh."""

from collections.abc import Callable, Sequence
from math import dist, hypot, inf
from typing import TypeVar

from ..activity.geometry import gap
from .observations import Box, Hand, ObjectBox, Point, Pose, Scene, Sighting

T = TypeVar("T")
Shoulders = tuple[Point, float]  # Điểm giữa hai vai và bề rộng vai


def area(box: Box) -> float:
    """Diện tích, bằng 0 khi hộp rỗng."""
    return max(box[2] - box[0], 0.0) * max(box[3] - box[1], 0.0)


def overlap(a: Box, b: Box) -> float:
    """Diện tích phần chung."""
    return area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def iou(a: Box, b: Box) -> float:
    """Phần chung chia phần phủ của hai hộp; rời nhau thì bằng 0."""
    shared = overlap(a, b)
    return shared / (area(a) + area(b) - shared)


def apart(a: Box, b: Box) -> float:
    """0 khi hai hộp trùng khít, 1 khi rời nhau."""
    return 1 - iou(a, b)


def center(box: Box) -> Point:
    """Tâm hộp."""
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def holds(box: Box, face: Box) -> bool:
    """Hộp có chứa tâm mặt này không."""
    x, y = center(face)
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def offset(point: Point, face: Box) -> float:
    """Khoảng cách tới tâm mặt, tính bằng số lần cỡ mặt."""
    x, y = center(face)
    return hypot(
        (point[0] - x) / (face[2] - face[0]), (point[1] - y) / (face[3] - face[1])
    )


def shoulders_of(pose: Pose) -> Shoulders | None:
    """Vị trí và bề rộng vai, None khi khuất một vai."""
    left, right = pose.shoulders
    if left is None or right is None:
        return None
    return center((*left, *right)), dist(left, right)


def follow_others(
    spots: Sequence[T],
    mine: T,
    seen: Sequence[T],
    away: Callable[[T, T], float],
    limit: float,
) -> tuple[T, ...]:
    """Dời mỗi chỗ của người khác tới thân gần nó nhất; mỗi chỗ chỉ nhận một thân.

    Đứng yên khi thân đó cách quá `limit`, hoặc gần `mine` hay một chỗ khác hơn.
    Kết quả gồm cả chỗ đứng yên; thân nào có trong kết quả là đã có chủ.
    """
    if len(seen) > len(spots):  # Thừa thân thì thân gần `mine` nhất là của người dùng
        seen = sorted(seen, key=lambda s: away(s, mine))[1:]

    def moved(spot: T) -> T:
        body = min(seen, key=lambda s: away(s, spot), default=spot)
        nearest = min((mine, *spots), key=lambda p: away(body, p))
        return body if nearest is spot and away(body, spot) <= limit else spot

    return tuple(map(moved, spots))


def own_pose(
    poses: Sequence[Pose],
    near: Box,
    shoulders: Shoulders | None,
    others: Sequence[Point] = (),
    other_faces: Sequence[Box] = (),
) -> int | None:
    """Dáng có vai gần `shoulders` nhất; không có `shoulders` thì xét mũi và mặt.

    Loại dáng có mũi ở một mặt trong `other_faces` và gần mặt đó hơn `near`, cùng
    dáng thuộc về một chỗ trong `others`.
    """
    gaps: dict[int, float] = {}
    taken: tuple[Point, ...] = ()
    if shoulders:
        middles = [s[0] for p in poses if (s := shoulders_of(p))]
        taken = follow_others(others, shoulders[0], middles, dist, shoulders[1])
    for i, pose in enumerate(poses):
        if pose.nose and any(
            offset(pose.nose, f) < min(offset(pose.nose, near), 1) for f in other_faces
        ):
            continue
        if shoulders is None:
            if pose.nose and (away := offset(pose.nose, near)) <= 1:
                gaps[i] = away
        elif found := shoulders_of(pose):
            away = dist(found[0], shoulders[0])
            # Chưa nhớ ai thì vai hẹp hơn là ngưỡng: người to ngồi sát vẫn ở ngoài
            limit = shoulders[1] if others else min(found[1], shoulders[1])
            if away <= limit and found[0] not in taken:
                gaps[i] = away
    return min(gaps, key=lambda i: gaps[i], default=None)


def own_person(
    boxes: Sequence[Box],
    near: Box,
    last: Box | None,
    other_faces: Sequence[Box],
    min_iou: float,
    others: Sequence[Box] = (),
) -> int | None:
    """Hộp chồng lên `last` nhiều nhất; không có `last` thì hộp lớn nhất chứa mặt.

    Loại hộp chứa tâm một mặt trong `other_faces` và hộp thuộc về một chỗ trong
    `others`.
    """
    free = [i for i, b in enumerate(boxes) if not any(holds(b, f) for f in other_faces)]
    if last is None:
        held = [i for i in free if holds(boxes[i], near)]
        return max(held, key=lambda i: area(boxes[i]), default=None)
    taken = follow_others(others, last, boxes, apart, 1 - min_iou)
    scores = {
        i: s
        for i in free
        if (s := iou(boxes[i], last)) >= min_iou and boxes[i] not in taken
    }
    return max(scores, key=lambda i: scores[i], default=None)


def wrists_of(poses: Sequence[Pose]) -> list[Point]:
    """Mọi cổ tay thấy được trong các dáng."""
    return [w for pose in poses for w in pose.wrists if w]


def own_hands(
    hands: Sequence[Hand],
    mine: Pose | None,
    others: Sequence[Pose],
    my_box: Box | None,
    other_boxes: Sequence[Box],
    distance: float,
) -> tuple[Hand, ...]:
    """Tay gần cổ tay trong dáng của người dùng hơn cổ tay của mọi người khác.

    Không gần cổ tay nào thì lòng bàn tay phải ở trong `my_box` và ngoài mọi
    `other_boxes`; tay để thấp hay có cổ tay dưới mép ảnh nên không xét cổ tay.
    Đã biết `my_box`, chỉ một bên có cổ tay ở gần mà lòng bàn tay nằm trong hộp của
    đúng một bên thì cũng theo hộp, vì cổ tay bên kia có thể đang khuất.
    """

    def is_mine(hand: Hand) -> bool:
        wrist = hand.points[0]
        me, them = (
            min((dist(wrist, w) for w in wrists_of(poses)), default=inf)
            for poses in ((mine,) if mine else (), others)
        )
        spot = (*hand.center, *hand.center)
        in_mine = my_box is not None and holds(my_box, spot)
        in_theirs = any(holds(b, spot) for b in other_boxes)
        one_sided = (
            my_box is not None and max(me, them) > distance and in_mine != in_theirs
        )
        if min(me, them) <= distance and not one_sided:
            return me < them
        return in_mine and not in_theirs

    return tuple(h for h in hands if is_mine(h))


def own_objects(
    objects: Sequence[ObjectBox], mine: Sequence[Box], others: Sequence[Box]
) -> tuple[ObjectBox, ...]:
    """Bỏ vật gần mặt hoặc tay người khác hơn; gần như nhau thì giữ."""

    def nearest(box: Box, places: Sequence[Box]) -> float:
        return min((gap(box, p) for p in places), default=inf)

    return tuple(o for o in objects if nearest(o.box, mine) <= nearest(o.box, others))


def whole_scene(sighting: Sighting) -> Scene:
    """Cảnh khi chỉ có một người: dáng đầu tiên và giữ mọi tay, mọi vật."""
    return Scene(
        pose=next(iter(sighting.poses), None),
        hands=sighting.hands,
        objects=sighting.objects,
        hands_at=sighting.hands_at,
    )
