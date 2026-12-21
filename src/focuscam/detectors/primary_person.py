"""Nhớ chỗ ngồi của người dùng, cờ "đang có người khác", và bộ nhận mặt người chính."""

from collections.abc import Sequence
from dataclasses import replace
from math import dist, hypot
from typing import TYPE_CHECKING

from ..settings import PrimarySettings
from ..utils.one_euro import OneEuroFilter
from .base import Frame
from .observations import Box, ObjectBox, Point, Pose, Scene, Sighting, face_box
from .ownership import (
    Shoulders,
    apart,
    area,
    center,
    follow_others,
    holds,
    iou,
    offset,
    overlap,
    own_hands,
    own_objects,
    own_person,
    own_pose,
    shoulders_of,
    whole_scene,
    wrists_of,
)

if TYPE_CHECKING:  # Chỉ để chú thích kiểu, không nạp mediapipe
    from .face import FaceDetection, FaceDetector

MASK = 127  # Xám giữa, không giống da hay nền nên bộ bám không thấy mặt
CONTAINED = 0.8  # Hộp person nằm trong hộp người dùng quá tỉ lệ này là hộp trùng
COVERS = 0.95  # Hộp trùm hộp người dùng từ tỉ lệ này là cùng người; hàng xóm 81–83%
HALF_DIAGONAL = hypot(0.5, 0.5)  # Từ giữa khung tới góc, tọa độ chuẩn hóa
STILL = 0.5  # Mặt lệch không quá số lần cỡ mặt này là vẫn ngồi một chỗ


class PrimaryTracker:
    """Theo dõi mặt người dùng và biết khi nào có người khác trong khung."""

    def __init__(self, config: PrimarySettings, absent_s: float) -> None:
        self._cfg = config
        self.absent_s = absent_s
        self.restart()

    def restart(self) -> None:
        """Quên người đang theo dõi, dùng khi người dùng ngồi lại và chọn lại."""
        self.anchor: Box | None = None  # Vị trí người dùng, đã qua One Euro
        self._seat: Box | None = None  # Chỗ cuối cùng mặt ở yên đủ absent_s
        self._spot: Box | None = None  # Chỗ đang ở, thành ghế nếu ở đủ lâu
        self._spot_at = 0.0
        self._back_at: float | None = None  # Từ lúc này lượt quét nào cũng có mặt ở ghế
        self.present = False  # Khung này thấy mặt người dùng
        self.accompanied = False  # Cờ "đang có người khác"
        self.other_faces: tuple[Box, ...] = ()  # Từ lần quét gần nhất
        self.others = 0  # Số người khác ở khung này; 0 khi cờ tắt
        self.rescan = True  # Xin quét ở khung sau; khung đầu luôn quét
        self._asked = False  # Đã xin quét kể từ lượt quét định kỳ trước
        self._filters: tuple[OneEuroFilter, ...] = ()
        self._seen_at = 0.0
        self._alive_at: float | None = None  # Lần cuối thấy mặt, dáng, tay hoặc person
        self._poses: tuple[Pose, ...] = ()
        self._persons: tuple[Box, ...] = ()  # Hộp person còn hạn ở khung này
        self._people = 0  # Số người trong lượt YOLO gần nhất, không kể hộp trùng
        self._yolo_at: float | None = None
        # Dáng của từng lượt quét liền nhau chỉ thấy một mặt không gắn dáng
        self._unlinked: list[tuple[Pose, ...]] = []
        self._forget_body()

    def _forget_body(self) -> None:
        self._shoulders: Shoulders | None = None  # Chỗ cuối, bề rộng lớn nhất
        self._person: Box | None = None  # Hộp person của người dùng, lần cuối
        self._forget_others()

    def _forget_others(self) -> None:
        self._their_shoulders: tuple[Point, ...] = ()  # Giữa hai vai người khác
        self._their_boxes: tuple[Box, ...] = ()

    def observe(self, sighting: Sighting, now: float) -> None:
        """Nhận dáng, tay và vật của khung này; gọi trước scan và follow."""
        self._poses = sighting.poses
        persons = [o.box for o in sighting.objects if o.label == "person"]
        self._persons = tuple(persons)
        if sighting.poses or sighting.hands or persons or self._alive_at is None:
            self._alive_at = now
        elif now - self._alive_at >= self.absent_s:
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
        before, self.other_faces = self.other_faces, tuple(faces)
        if faces:
            self._alive_at = now
        if len(faces) >= 2:
            self.accompanied = True
        index = self._best(faces, self.anchor)
        if index is not None:
            self._unlinked, self._back_at = [], None
            self._update(faces[index], now)
        else:
            index = self._pick(faces) if self.anchor is None else self._adopt(faces)
            if index is None:
                index = self._back_in_seat(faces, len(before), now)
            if index is not None:
                self._unlinked, self._back_at = [], None
                self._filters = ()
                self._forget_body()  # Thân ở chỗ cũ không còn nói lên điều gì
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
        if face is not None and self._score(face, self.anchor) is not None:
            self._update(face, now)
            self._settle()
            return True
        if face is not None and not self._asked:
            self.rescan = self._asked = True
        return False

    def own(self, sighting: Sighting) -> Scene:
        """Cảnh chỉ của người dùng, gọi sau khi nhận mặt. Cờ tắt thì giữ mọi thứ."""
        scene = whole_scene(sighting)
        pose, person = self._body(sighting)
        if not self.accompanied:
            self._forget_others()
            self.others = 0
            return scene
        others = [p for p in sighting.poses if p is not pose and not self._is_me(p)]
        my_box = person.box if person else None
        boxes = [o.box for o in sighting.objects if o.label == "person"]
        # Không thấy cả mũi lẫn dáng của tôi thì dáng ấy có thể chính là tôi
        theirs = [p for p in others if p.nose or pose or not self.present]
        self._remember_others(theirs, boxes)
        # _count_people có cả người dùng, nên trừ hộp của họ nếu tìm thấy
        bodies = self._count_people(boxes) - (self._user_box(boxes) is not None)
        # Mất mặt mà không chọn được dáng, hộp person vẫn nhận đúng: một dáng là của tôi
        unpicked = pose is None and person is not None and not self.present
        self.others = max(1, len(self.other_faces), len(theirs) - unpicked, bodies)
        hands = own_hands(
            sighting.hands,
            pose,
            others,
            my_box,
            [b for b in boxes if my_box is None or self._is_theirs(b, my_box)],
            self._cfg.hand_wrist_distance,
        )
        # Vật nằm ở đầu ngón nên so với cả bàn tay, không chỉ cổ tay
        mine = wrists_of([pose] if pose else []) + [p for h in hands for p in h.points]
        dropped = [p for h in sighting.hands if h not in hands for p in h.points]
        near = [(*p, *p) for p in mine]
        if self.anchor and (self.present or pose or person):
            near.append(self.anchor)
        things = own_objects(
            [o for o in sighting.objects if o.label != "person"],
            near,
            [*self.other_faces, *((*p, *p) for p in wrists_of(others) + dropped)],
        )
        objects = (person, *things) if person else things
        return replace(scene, pose=pose, hands=hands, objects=objects)

    def _body(self, sighting: Sighting) -> tuple[Pose | None, ObjectBox | None]:
        """Dáng và hộp person của người dùng, đồng thời nhớ lại chỗ ngồi."""
        near, seen = self.anchor, self.present
        if near is None:
            return None, None
        persons = [o for o in sighting.objects if o.label == "person"]
        boxes = [o.box for o in persons]
        i = own_pose(
            sighting.poses,
            near,
            None if seen else self._shoulders,
            self._their_shoulders,
            self.other_faces,
        )
        j = own_person(
            boxes,
            near,
            None if seen else self._person,
            () if seen else self.other_faces,
            self._cfg.min_iou,
            self._their_boxes,
        )
        pose = None if i is None else sighting.poses[i]
        person = None if j is None else persons[j]
        # Có người khác mà mất mặt thì không nhớ tiếp, kẻo chỗ ngồi trôi sang họ
        if self.accompanied and not seen:
            return pose, person
        if pose is not None and (found := shoulders_of(pose)):
            # Ngồi nghiêng làm vai trông hẹp, nên giữ bề rộng lớn nhất đã thấy
            widest = max(found[1], self._shoulders[1]) if self._shoulders else found[1]
            self._shoulders = found[0], widest
        if person is not None:
            # Hai hộp cùng chứa mặt, hay hộp chứa cả mặt người khác: chưa rõ của ai
            sure = not seen or sum(holds(b, near) for b in boxes) == 1
            if sure and not any(holds(person.box, f) for f in self.other_faces):
                self._person = person.box
        return pose, person

    def _remember_others(self, poses: list[Pose], boxes: list[Box]) -> None:
        """Nhớ thân người khác; mất mặt người dùng thì chỉ dời chỗ đã nhớ theo họ."""
        if self.anchor is None:
            return
        middles = [s[0] for p in poses if (s := shoulders_of(p))]
        least = self._cfg.min_iou
        if self.present:
            # So với hộp đã nhớ: hộp người ngồi lấn có thể to hơn và chứa cả mặt tôi
            i = own_person(boxes, self.anchor, self._person or self.anchor, (), least)
            mine = self.anchor if i is None else boxes[i]
            theirs = tuple(b for b in boxes if self._is_theirs(b, mine))
            self._their_shoulders = tuple(middles) or self._their_shoulders
            self._their_boxes = theirs or self._their_boxes
            return
        if self._shoulders:
            seat, width = self._shoulders
            self._their_shoulders = follow_others(
                self._their_shoulders, seat, middles, dist, width
            )
        if self._person:
            self._their_boxes = follow_others(
                self._their_boxes, self._person, boxes, apart, 1 - least
            )

    def _is_theirs(self, box: Box, mine: Box) -> bool:
        """Hộp của người khác, kể cả người sau vai có hộp nằm gọn trong hộp tôi."""
        behind = area(box) < area(mine) and any(holds(box, f) for f in self.other_faces)
        return behind or not self._same_person(box, mine)

    def _is_me(self, pose: Pose) -> bool:
        """Mũi nằm trong mặt người dùng đang thấy: một người bị nhận thành hai dáng."""
        if not (self.present and self.anchor and pose.nose):
            return False
        return holds(self.anchor, (*pose.nose, *pose.nose))

    def lost_for(self, now: float) -> float:
        """Số giây từ lần cuối thấy mặt người dùng; 0 khi chưa chọn ai."""
        return 0.0 if self.anchor is None else now - self._seen_at

    def _score(self, face: Box, old: Box | None) -> tuple[float, float] | None:
        """(IoU, -độ lệch) nếu mặt khớp chỗ `old`, ngược lại None."""
        if old is None:
            return None
        old_w, old_h = old[2] - old[0], old[3] - old[1]
        w, h = face[2] - face[0], face[3] - face[1]
        if max(w / old_w, old_w / w, h / old_h, old_h / h) > self._cfg.max_size_ratio:
            return None
        shift, shared = offset(center(face), old), iou(old, face)
        if shared < self._cfg.min_iou and shift > self._cfg.max_shift:
            return None
        return shared, -shift

    def _best(self, faces: Sequence[Box], old: Box | None) -> int | None:
        scores = {i: s for i, f in enumerate(faces) if (s := self._score(f, old))}
        return max(scores, key=lambda i: scores[i], default=None)

    @staticmethod
    def _pick(faces: Sequence[Box]) -> int | None:
        """Mặt to và gần giữa khung nhất."""

        def value(face: Box) -> float:
            x, y = center(face)
            return area(face) * (1 - hypot(x - 0.5, y - 0.5) / HALF_DIAGONAL)

        return max(range(len(faces)), key=lambda i: value(faces[i]), default=None)

    def _adopt(self, faces: Sequence[Box]) -> int | None:
        """Một mặt lạ chỗ mà cờ tắt: người dùng đổi chỗ, trừ khi dáng, thân phản đối."""
        if self.accompanied or len(faces) != 1:
            self._unlinked = []
            return None
        if not self._poses or any(
            p.nose and offset(p.nose, faces[0]) <= 1 for p in self._poses
        ):
            if self._body_in_seat(faces[0]):  # Chờ lượt YOLO sau, không bật cờ
                self._unlinked = []
                return None
            return 0
        # Dáng chỉ cập nhật mỗi vài khung nên có thể cũ. Dáng y hệt lượt trước thì
        # chưa chắc được chụp sau lượt quét ấy, không tính là lượt xác nhận
        if not self._unlinked or self._unlinked[-1] != self._poses:
            self._unlinked.append(self._poses)
        self.accompanied = len(self._unlinked) >= 2
        return None

    def _back_in_seat(
        self, faces: Sequence[Box], before: int, now: float
    ) -> int | None:
        """Mặt ở ghế khi có người khác: nhận ngay nếu vừa khuất, không thì sau absent_s.

        Không nhiều mặt hơn lượt quét trước (`before` mặt) thì có thể chỉ là người
        khác vừa đi tới ghế, cũng phải chờ.
        """
        index = self._best(faces, self._seat) if self.accompanied else None
        if index is None:
            self._back_at = None
            return None
        if self._back_at is None:
            self._back_at = now
        if now - self._back_at >= self.absent_s:
            return index
        stranger = len(faces) <= before
        return None if stranger or self.lost_for(now) >= self.absent_s else index

    def _body_in_seat(self, face: Box) -> bool:
        """Thân đã nhớ của người dùng vẫn ở ghế, và không phải thân của mặt này."""
        near = self.anchor
        if near is None or self._person is None:
            return False
        # Thân quay đi vẫn che chỗ của đầu; áo khoác trên ghế thì không
        tall = [b for b in self._persons if holds(b, near)]
        args = near, self._person, (face,), self._cfg.min_iou
        return own_person(tall, *args) is not None

    def _update(self, face: Box, now: float) -> None:
        x, y = center(face)
        w, h = face[2] - face[0], face[3] - face[1]
        if not self._filters:  # Đổi người hoặc chỗ thì không để bộ lọc trượt từ cũ
            kinds = [self._cfg.filter.position] * 2 + [self._cfg.filter.size] * 2
            self._filters = tuple(OneEuroFilter(k) for k in kinds)
        fx, fy, fw, fh = (
            f.update(v, now) for f, v in zip(self._filters, (x, y, w, h), strict=True)
        )
        self.anchor = fx - fw / 2, fy - fh / 2, fx + fw / 2, fy + fh / 2
        # Mất mặt quá lâu thì đếm lại, kẻo quãng vắng cũng tính là ngồi yên
        gone = self.lost_for(now) >= self.absent_s
        moved = self._spot and offset(center(self.anchor), self._spot) > STILL
        if self._spot is None or moved or gone:
            self._spot, self._spot_at = self.anchor, now
        elif now - self._spot_at >= self.absent_s:
            self._seat = self.anchor
        self.present, self._seen_at = True, now

    def _settle(self) -> None:
        """Hạ cờ khi thấy người dùng và không dấu hiệu nào của người khác."""
        if self.present and not self.other_faces and self._people <= 1:
            self.accompanied = False

    def _user_box(self, boxes: list[Box]) -> Box | None:
        """Hộp person của người dùng: hộp lớn nhất nếu chưa có chỗ ngồi."""
        if self.anchor is None:
            return max(boxes, key=area, default=None)
        args = (), self._cfg.min_iou
        i = own_person(boxes, self.anchor, self._person, *args)
        if i is None:
            i = own_person(boxes, self.anchor, None, *args)
        return None if i is None else boxes[i]

    def _count_people(self, boxes: list[Box]) -> int:
        """Số hộp person, bỏ hộp nằm gọn trong hộp của người dùng."""
        user = self._user_box(boxes)
        return sum(
            user is None or b is user or not self._same_person(b, user) for b in boxes
        )

    def _same_person(self, box: Box, user: Box) -> bool:
        """Hộp trùng của người dùng: nằm gọn trong hộp đó, hoặc trùm cả hộp và mặt."""
        shared = overlap(box, user)
        if shared >= CONTAINED * area(box):
            return True
        covers = shared >= COVERS * area(user)
        return covers and self.anchor is not None and holds(box, self.anchor)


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
