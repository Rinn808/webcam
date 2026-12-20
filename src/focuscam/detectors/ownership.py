"""Dáng và hộp person nào là của người dùng, xét theo vị trí trong ảnh."""

from collections.abc import Sequence
from math import dist, hypot

from .observations import Box, Point, Pose, Scene, Sighting

Shoulders = tuple[Point, Point]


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


def both_shoulders(pose: Pose) -> Shoulders | None:
    """Hai vai, None khi khuất một vai."""
    left, right = pose.shoulders
    return None if left is None or right is None else (left, right)


def own_pose(
    poses: Sequence[Pose], near: Box, shoulders: Shoulders | None
) -> int | None:
    """Dáng có vai gần `shoulders` nhất; không có `shoulders` thì xét mũi và mặt."""
    gaps: dict[int, float] = {}
    for i, pose in enumerate(poses):
        if shoulders is None:
            if pose.nose and (gap := offset(pose.nose, near)) <= 1:
                gaps[i] = gap
        elif pair := both_shoulders(pose):
            gap = dist(
                center((*pair[0], *pair[1])), center((*shoulders[0], *shoulders[1]))
            )
            # Vai hẹp hơn mới là ngưỡng: người ngồi sát mà to hơn vẫn ở ngoài
            if gap <= min(dist(*pair), dist(*shoulders)):
                gaps[i] = gap
    return min(gaps, key=lambda i: gaps[i], default=None)


def own_person(
    boxes: Sequence[Box],
    near: Box,
    last: Box | None,
    other_faces: Sequence[Box],
    min_iou: float,
) -> int | None:
    """Hộp chồng lên `last` nhiều nhất; không có `last` thì hộp lớn nhất chứa mặt.

    Hộp chứa tâm một mặt trong `other_faces` bị loại.
    """
    free = [i for i, b in enumerate(boxes) if not any(holds(b, f) for f in other_faces)]
    if last is None:
        held = [i for i in free if holds(boxes[i], near)]
        return max(held, key=lambda i: area(boxes[i]), default=None)
    scores = {i: s for i in free if (s := iou(boxes[i], last)) >= min_iou}
    return max(scores, key=lambda i: scores[i], default=None)


def whole_scene(sighting: Sighting) -> Scene:
    """Cảnh khi chỉ có một người: dáng đầu tiên và giữ mọi tay, mọi vật."""
    return Scene(
        pose=next(iter(sighting.poses), None),
        hands=sighting.hands,
        objects=sighting.objects,
        hands_at=sighting.hands_at,
    )
