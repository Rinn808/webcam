"""Nhớ chỗ ngồi của người dùng, cờ "đang có người khác", và bộ nhận mặt người chính."""

from collections.abc import Sequence
from math import hypot
from typing import TYPE_CHECKING

from ..settings import PrimarySettings
from ..utils.one_euro import OneEuroFilter
from .base import Frame
from .observations import Box, Point, Pose, Sighting, face_box

if TYPE_CHECKING:  # Chỉ để chú thích kiểu, không nạp mediapipe
    from .face import FaceDetection, FaceDetector

MASK = 127  # Xám giữa, không giống da hay nền nên bộ bám không thấy mặt
CONTAINED = 0.8  # Hộp person nằm trong hộp người dùng quá tỉ lệ này là hộp trùng
HALF_DIAGONAL = hypot(0.5, 0.5)  # Từ giữa khung tới góc, tọa độ chuẩn hóa


def _area(box: Box) -> float:
    return max(box[2] - box[0], 0.0) * max(box[3] - box[1], 0.0)


def _overlap(a: Box, b: Box) -> float:
    return _area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def _center(box: Box) -> Point:
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def iou(a: Box, b: Box) -> float:
    """Phần chung chia phần phủ của hai hộp; rời nhau thì bằng 0."""
    shared = _overlap(a, b)
    return shared / (_area(a) + _area(b) - shared)


class PrimaryTracker:
    """Theo dõi mặt người dùng và biết khi nào có người khác trong khung."""

    def __init__(self, config: PrimarySettings, absent_s: float) -> None:
        self._cfg = config
        self._absent_s = absent_s
        self.restart()

    def restart(self) -> None:
        """Quên người đang theo dõi, dùng khi người dùng ngồi lại và chọn lại."""
        self.anchor: Box | None = None  # Vị trí người dùng, đã qua One Euro
        self.present = False  # Khung này thấy mặt người dùng
        self.accompanied = False  # Cờ "đang có người khác"
        self.other_faces: tuple[Box, ...] = ()  # Từ lần quét gần nhất
        self.rescan = True  # Xin quét ở khung sau; khung đầu luôn quét
        self._asked = False  # Đã xin quét kể từ lượt quét định kỳ trước
        self._filters: tuple[OneEuroFilter, ...] = ()
        self._seen_at = 0.0
        self._alive_at: float | None = None  # Lần cuối thấy mặt, dáng, tay hoặc person
        self._poses: tuple[Pose, ...] = ()
        self._people = 0  # Số người trong lượt YOLO gần nhất, không kể hộp trùng
        self._yolo_at: float | None = None
        # Dáng của từng lượt quét liền nhau chỉ thấy một mặt không gắn dáng
        self._unlinked: list[tuple[Pose, ...]] = []

    def observe(self, sighting: Sighting, now: float) -> None:
        """Nhận dáng, tay và vật của khung này; gọi trước scan và follow."""
        self._poses = sighting.poses
        persons = [o.box for o in sighting.objects if o.label == "person"]
        if sighting.poses or sighting.hands or persons or self._alive_at is None:
            self._alive_at = now
        elif now - self._alive_at >= self._absent_s:
            self.accompanied = False
        if sighting.objects_at is None or sighting.objects_at == self._yolo_at:
            return  # Cùng một lượt YOLO thì không đếm lại
        before, self._people = self._people, self._count_people(persons)
        self._yolo_at = sighting.objects_at
        if before >= 2 and self._people >= 2:
            self.accompanied = True

    def scan(self, faces: Sequence[Box], now: float) -> int | None:
        """Chỉ số mặt của người dùng trong lượt quét, hoặc None nếu không chắc."""
        forced, self.rescan = self.rescan, False
        if not forced:
            self._asked = False
        self.present = False
        self.other_faces = tuple(faces)
        if faces:
            self._alive_at = now
        if len(faces) >= 2:
            self.accompanied = True
        index = self._best(faces)
        if index is not None:
            self._unlinked = []
            self._update(faces[index], now)
        else:
            index = self._pick(faces) if self.anchor is None else self._adopt(faces)
            if index is not None:
                self._unlinked = []
                self._filters = ()
                self._update(faces[index], now)
        if index is not None:
            self.other_faces = tuple(f for i, f in enumerate(faces) if i != index)
        self._settle()
        return index

    def follow(self, face: Box | None, now: float) -> bool:
        """Bám mặt trên ảnh đã che; mặt lạ không bao giờ được nhận ở đây."""
        self.present = False
        if face is not None:
            self._alive_at = now
        if face is not None and self._score(face) is not None:
            self._update(face, now)
            self._settle()
            return True
        if face is not None and not self._asked:
            self.rescan = self._asked = True
        return False

    def lost_for(self, now: float) -> float:
        """Số giây từ lần cuối thấy mặt người dùng; 0 khi chưa chọn ai."""
        return 0.0 if self.anchor is None else now - self._seen_at

    def _score(self, face: Box) -> tuple[float, float] | None:
        """(IoU, -độ lệch) nếu mặt khớp vị trí cũ, ngược lại None."""
        old = self.anchor
        if old is None:
            return None
        old_w, old_h = old[2] - old[0], old[3] - old[1]
        w, h = face[2] - face[0], face[3] - face[1]
        if max(w / old_w, old_w / w, h / old_h, old_h / h) > self._cfg.max_size_ratio:
            return None
        (ox, oy), (x, y) = _center(old), _center(face)
        shift = hypot((x - ox) / old_w, (y - oy) / old_h)
        overlap = iou(old, face)
        if overlap < self._cfg.min_iou and shift > self._cfg.max_shift:
            return None
        return overlap, -shift

    def _best(self, faces: Sequence[Box]) -> int | None:
        scores = {i: s for i, f in enumerate(faces) if (s := self._score(f))}
        return max(scores, key=lambda i: scores[i], default=None)

    @staticmethod
    def _pick(faces: Sequence[Box]) -> int | None:
        """Mặt to và gần giữa khung nhất."""

        def value(face: Box) -> float:
            x, y = _center(face)
            return _area(face) * (1 - hypot(x - 0.5, y - 0.5) / HALF_DIAGONAL)

        return max(range(len(faces)), key=lambda i: value(faces[i]), default=None)

    def _adopt(self, faces: Sequence[Box]) -> int | None:
        """Một mặt lạ vị trí mà cờ tắt: người dùng đổi chỗ, nếu dáng không phản đối."""
        if self.accompanied or len(faces) != 1:
            self._unlinked = []
            return None
        x, y = _center(faces[0])
        w, h = faces[0][2] - faces[0][0], faces[0][3] - faces[0][1]
        if not self._poses or any(
            p.nose and hypot((p.nose[0] - x) / w, (p.nose[1] - y) / h) <= 1
            for p in self._poses
        ):
            return 0
        # Dáng chỉ cập nhật mỗi vài khung nên có thể cũ. Dáng y hệt lượt trước thì
        # chưa chắc được chụp sau lượt quét ấy, không tính là lượt xác nhận
        if not self._unlinked or self._unlinked[-1] != self._poses:
            self._unlinked.append(self._poses)
        self.accompanied = len(self._unlinked) >= 2
        return None

    def _update(self, face: Box, now: float) -> None:
        x, y = _center(face)
        w, h = face[2] - face[0], face[3] - face[1]
        if not self._filters:  # Đổi người hoặc chỗ thì không để bộ lọc trượt từ cũ
            kinds = [self._cfg.filter.position] * 2 + [self._cfg.filter.size] * 2
            self._filters = tuple(OneEuroFilter(k) for k in kinds)
        fx, fy, fw, fh = (
            f.update(v, now) for f, v in zip(self._filters, (x, y, w, h), strict=True)
        )
        self.anchor = fx - fw / 2, fy - fh / 2, fx + fw / 2, fy + fh / 2
        self.present, self._seen_at = True, now

    def _settle(self) -> None:
        """Hạ cờ khi thấy người dùng và không dấu hiệu nào của người khác."""
        if self.present and not self.other_faces and self._people <= 1:
            self.accompanied = False

    def _count_people(self, boxes: list[Box]) -> int:
        """Số hộp person, bỏ hộp nằm gọn trong hộp của người dùng."""
        held = boxes
        if self.anchor is not None:
            x, y = _center(self.anchor)
            held = [b for b in boxes if b[0] <= x <= b[2] and b[1] <= y <= b[3]]
        user = max(held, key=_area, default=None)
        return sum(
            user is None or b is user or _overlap(b, user) < CONTAINED * _area(b)
            for b in boxes
        )


class PrimaryFaceDetector:
    """Một bộ bám người dùng mỗi khung, một bộ quét mặt khác theo nhịp."""

    def __init__(
        self,
        follower: "FaceDetector",
        scanner: "FaceDetector",
        tracker: PrimaryTracker,
        config: PrimarySettings,
    ) -> None:
        self._follower, self._scanner = follower, scanner
        self._tracker, self._cfg = tracker, config
        self._wait = 0  # Số khung nữa tới lượt quét định kỳ

    def detect(self, frame: Frame, timestamp_ms: int) -> "FaceDetection | None":
        """Quét nếu đến lượt, che mặt người khác, rồi bám người dùng."""
        now, tracker = timestamp_ms / 1000, self._tracker
        height, width = frame.shape[:2]
        if self._wait <= 0 or tracker.rescan:
            found = self._scanner.detect_all(frame, timestamp_ms)
            boxes = (face_box(f.points, width, height) for f in found)
            tracker.scan([b for b in boxes if b is not None], now)
            self._wait = self._cfg.scan_every_n
        self._wait -= 1
        face = self._follower.detect(self._masked(frame), timestamp_ms)
        box = None if face is None else face_box(face.points, width, height)
        return face if tracker.follow(box, now) else None

    def close(self) -> None:
        """Đóng cả hai bộ, bộ bám lỗi cũng không bỏ sót bộ quét."""
        try:
            self._follower.close()
        finally:
            self._scanner.close()

    def _masked(self, frame: Frame) -> Frame:
        """Bản sao tô xám mặt người khác; không có ai để che thì giữ nguyên ảnh."""
        others = self._tracker.other_faces
        if not others:
            return frame
        height, width = frame.shape[:2]
        size = (width, height)
        masked = frame.copy()
        for x1, y1, x2, y2 in others:
            mx = (x2 - x1) * self._cfg.mask_margin
            my = (y2 - y1) * self._cfg.mask_margin
            masked[_area_of((x1 - mx, y1 - my, x2 + mx, y2 + my), size)] = MASK
        if self._tracker.anchor is not None:  # Người dùng luôn nguyên vẹn
            user = _area_of(self._tracker.anchor, size)
            masked[user] = frame[user]
        return masked


def _area_of(box: Box, size: tuple[int, int]) -> tuple[slice, slice]:
    """Chỉ số (hàng, cột) của hộp chuẩn hóa, cắt trong khung."""
    (x1, y1, x2, y2), (w, h) = box, size
    return (
        slice(_clip(y1, h), _clip(y2, h)),
        slice(_clip(x1, w), _clip(x2, w)),
    )


def _clip(value: float, size: int) -> int:
    return min(max(round(value * size), 0), size)
