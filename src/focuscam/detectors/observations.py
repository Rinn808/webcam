"""Kết quả gọn, đã chia tọa độ cho chiều rộng và chiều cao ảnh."""

from dataclasses import dataclass

Point = tuple[float, float]
Pair = tuple[Point | None, Point | None]
Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class Pose:
    """Mốc thân trên theo thứ tự trái, phải. Mốc khuất có giá trị None."""

    nose: Point | None
    shoulders: Pair
    elbows: Pair
    wrists: Pair


@dataclass(frozen=True)
class Hand:
    """Hai mươi mốt điểm trên một bàn tay."""

    points: tuple[Point, ...]

    @property
    def center(self) -> Point:
        """Tâm lòng bàn tay dùng để đo chuyển động."""
        palm = [self.points[i] for i in (0, 5, 9, 13, 17)]
        return sum(p[0] for p in palm) / len(palm), sum(p[1] for p in palm) / len(palm)


@dataclass(frozen=True)
class ObjectBox:
    """Nhãn COCO và hộp x1, y1, x2, y2 sau lọc trùng."""

    label: str
    confidence: float
    box: Box


@dataclass(frozen=True)
class Scene:
    """Các tín hiệu phụ trợ trong một khung, không giữ ảnh."""

    pose: Pose | None = None
    hands: tuple[Hand, ...] = ()
    objects: tuple[ObjectBox, ...] = ()
    face_box: Box | None = None
    mouth: Point | None = None
    hands_at: float | None = None


@dataclass(frozen=True)
class Sighting:
    """Mọi người trong khung, chưa lọc theo ai là người dùng."""

    poses: tuple[Pose, ...] = ()
    hands: tuple[Hand, ...] = ()
    objects: tuple[ObjectBox, ...] = ()
    hands_at: float | None = None
    objects_at: float | None = None  # Mốc ảnh của lượt YOLO, để phân biệt hai lượt
