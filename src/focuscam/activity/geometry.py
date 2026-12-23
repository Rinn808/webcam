"""Đối chiếu vật thể, mốc bàn tay và tư thế trong cùng hệ tọa độ."""

from dataclasses import dataclass
from math import dist, hypot

from ..detectors.observations import Box, Hand, Point, Pose, Scene
from .config import ActivitySettings


def gap(a: Box, b: Box) -> float:
    """Khoảng cách giữa hai hộp, bằng 0 khi chạm nhau."""
    dx = max(a[0] - b[2], b[0] - a[2], 0.0)
    dy = max(a[1] - b[3], b[1] - a[3], 0.0)
    return hypot(dx, dy)


def _near(point: Point, box: Box, distance: float) -> bool:
    return gap((*point, *point), box) <= distance


def _in_front(hand: Hand, face: Box, cfg: ActivitySettings) -> bool:
    """Tay giơ giữa mặt và ống kính, chỉ chồng lên mặt trên ảnh."""
    # shortcut: ảnh phẳng không có độ sâu, nên tay nắm, nghiêng hoặc trông nhỏ giơ
    # cách mặt một chút vẫn bị tính là chạm; cần camera đo độ sâu nếu muốn hơn thế.
    w, h = face[2] - face[0], face[3] - face[1]
    p = [(x / w, y / h) for x, y in hand.points]  # Đo bằng cỡ mặt
    knuckles = (5, 9, 13, 17)
    length, width = dist(p[0], p[9]), dist(p[5], p[17])
    size = max(length, width)
    flat = width > cfg.open_palm_ratio * length and all(
        dist(p[i + 3], p[0]) > cfg.open_finger_ratio * dist(p[i], p[0])
        for i in knuckles
    )
    # Tay xòe mà nhỏ so với mặt thì đang ở sát mặt, như khi che miệng
    return size > (cfg.open_palm_size if flat else cfg.near_palm_size)


def head_drop(pose: Pose | None, cfg: ActivitySettings) -> float | None:
    """Độ thấp của mũi so với đường nối vai. Trục ảnh Y hướng xuống."""
    if not pose or not pose.nose:
        return None
    left, right = pose.shoulders
    if left is None or right is None:
        return None
    line = (left[1] + right[1]) / 2
    if line < cfg.slump_shoulder_y:  # Đầu ở ngoài khung, mũi là model đoán
        return None
    return pose.nose[1] - line


def lift(pose: Pose | None) -> float | None:
    """Khoảng cổ tay cao hơn vai cùng bên."""
    if pose is None:
        return None
    raised = [
        s[1] - w[1] for s, w in zip(pose.shoulders, pose.wrists, strict=True) if s and w
    ]
    return max(raised, default=None)


@dataclass
class Contacts:
    """Các tương tác đủ gần thay vì suy diễn từ vật nằm trên bàn."""

    mouth: bool = False
    touch: bool = False
    phone: float = 0.0
    cup: float = 0.0  # Đang cầm trên tay, chưa chắc đã kề miệng
    drink: float = 0.0
    food: float = 0.0
    book: float = 0.0


def contacts(scene: Scene, cfg: ActivitySettings, foods: set[str]) -> Contacts:
    """Tìm tương tác tay–mặt, tay–vật và vật–miệng."""
    points = [p for hand in scene.hands for p in hand.points]
    face, mouth = scene.face_box, scene.mouth
    cue = Contacts()
    if face:
        close = [
            p for h in scene.hands if not _in_front(h, face, cfg) for p in h.points
        ]
        cue.touch = any(_near(p, face, cfg.face_touch_padding) for p in close)
    if mouth:  # Xét mọi tay: tay cầm cốc, cầm thìa gần ống kính hơn mặt nên trông to
        cue.mouth = any(dist(p, mouth) <= cfg.mouth_distance for p in points)
    for obj in scene.objects:
        held = any(_near(p, obj.box, cfg.object_hand_distance) for p in points)
        near = mouth is not None and _near(mouth, obj.box, cfg.mouth_distance)
        if obj.label == "book":
            cue.book = max(cue.book, obj.confidence)
        if obj.label == "cell phone" and (
            held or (face and gap(face, obj.box) <= cfg.phone_face_distance)
        ):
            cue.phone = max(cue.phone, obj.confidence)
        if obj.label in ("cup", "bottle"):
            if held:
                cue.cup = max(cue.cup, obj.confidence)
            if near and (held or cue.mouth):
                cue.drink = max(cue.drink, obj.confidence)
        if obj.label in foods and (held or near):
            cue.food = max(cue.food, obj.confidence)
    return cue
