"""Cảnh giả dùng chung: những người đang có mặt và các bộ nhận diện đọc cảnh đó."""

from collections.abc import Callable
from concurrent.futures import Executor, Future
from unittest.mock import Mock

import numpy as np

from focuscam.analysis import AnalysisResult, FaceAnalysis
from focuscam.behavior.monitor import BehaviorMonitor
from focuscam.calibration.session import Calibrator
from focuscam.detectors.face import FaceDetection
from focuscam.detectors.observations import Box, Hand, ObjectBox, Point, Pose
from focuscam.detectors.primary_person import PrimaryFaceDetector, PrimaryTracker
from focuscam.detectors.scene import SceneDetector
from focuscam.features.extractor import FrameFeatures
from focuscam.settings import Settings

WIDTH, HEIGHT = 720 * 16 // 9, 720
FACE = 255
FPS = 30


class World:
    """Mặt và thân những người đang có mặt, theo tên và hộp mặt chuẩn hóa.

    Ai quay đi thì xóa khỏi `people` mà vẫn còn trong `bodies`.
    """

    def __init__(self) -> None:
        self.people: dict[str, Box] = {}
        self.bodies: dict[str, Box] = {}
        self.shoulders: dict[str, float] = {}  # Vai hẹp lại khi ngồi nghiêng
        self.hands: tuple[Hand, ...] = ()
        self.objects: tuple[ObjectBox, ...] = ()  # Ngoài các hộp person
        self.noise = 0.0  # Độ lệch chuẩn khi đọc mốc dáng

    def enter(self, name: str, face: Box) -> None:
        """Vào khung với cả mặt và thân."""
        self.people[name] = self.bodies[name] = face

    def leave(self, name: str) -> None:
        """Ra khỏi khung."""
        self.people.pop(name, None)
        del self.bodies[name]

    def frame(self) -> np.ndarray:
        """Ảnh 720×1280 nền 0, vùng mặt của người đang có mặt là 255."""
        image = np.zeros((HEIGHT, WIDTH), dtype=np.uint8)
        for x1, y1, x2, y2 in self.people.values():
            image[round(y1 * HEIGHT) : round(y2 * HEIGHT)][
                :, round(x1 * WIDTH) : round(x2 * WIDTH)
            ] = FACE
        return image


class FakeFace:
    """Đóng vai FaceDetector: chỉ thấy mặt có pixel ở tâm bằng 255.

    num_faces=1 thì dính vào mặt đang bám đến khi mặt đó biến mất, rồi mới
    chọn mặt lớn nhất, như MediaPipe.
    """

    def __init__(self, world: World, num_faces: int = 1) -> None:
        self._world = world
        self._num_faces = num_faces
        self._locked: str | None = None
        self.frames: list[np.ndarray] = []  # Mọi ảnh đã nhận, để soi ảnh đã che
        self.calls = 0

    def detect_all(
        self, frame: np.ndarray, timestamp_ms: int
    ) -> tuple[FaceDetection, ...]:
        """Các mặt thấy được, lớn trước."""
        self.calls += 1
        self.frames.append(frame)
        seen = {
            name: box
            for name, box in self._world.people.items()
            if frame[round((box[1] + box[3]) / 2 * HEIGHT)][
                round((box[0] + box[2]) / 2 * WIDTH)
            ]
            == FACE
        }
        order = sorted(seen, key=lambda n: -_area(seen[n]))
        if self._num_faces == 1 and self._locked in seen:
            order = [self._locked]
        order = order[: self._num_faces]
        self._locked = order[0] if order else None
        return tuple(_detection(seen[name]) for name in order)

    def detect(self, frame: np.ndarray, timestamp_ms: int) -> FaceDetection | None:
        """Mặt đầu tiên, hoặc None."""
        return next(iter(self.detect_all(frame, timestamp_ms)), None)

    def close(self) -> None:
        """Không có gì để giải phóng."""


def _area(box: Box) -> float:
    return (box[2] - box[0]) * (box[3] - box[1])


def _detection(box: Box) -> FaceDetection:
    """Hai điểm góc để suy ra hộp mặt, các điểm còn lại ở miệng."""
    points = np.array([box[:2], box[2:], *[mouth(box)] * 13]) * [WIDTH, HEIGHT]
    return FaceDetection(points, None, None, None)


def mouth(face: Box) -> Point:
    """Miệng ở ba phần tư chiều cao mặt."""
    return (face[0] + face[2]) / 2, face[1] + 0.75 * (face[3] - face[1])


def body_pose(face: Box, shoulders: float = 1.0) -> Pose:
    """Ngồi thẳng, vai rộng 2,3 lần mặt, hai tay để thấp."""
    (x1, y1, x2, y2), w = face, 1.15 * shoulders * (face[2] - face[0])
    x, shoulder = (x1 + x2) / 2, y2 + 0.3 * (y2 - y1)
    return Pose(
        (x, (y1 + y2) / 2),
        ((x - w, shoulder), (x + w, shoulder)),
        (None, None),
        ((x - w, 0.98), (x + w, 0.98)),
    )


def body_box(face: Box) -> Box:
    """Hộp person từ đỉnh đầu tới cạnh dưới ảnh, rộng 2,6 lần mặt."""
    (x1, y1, x2, _), w = face, 0.8 * (face[2] - face[0])
    return max(x1 - w, 0.0), y1, min(x2 + w, 1.0), 1.0


class Inline(Executor):
    """Chạy YOLO giả ngay khi giao việc để kết quả không phụ thuộc luồng."""

    def submit(self, fn, /, *args, **kwargs) -> Future:
        """Trả kết quả đã xong."""
        future: Future = Future()
        future.set_result(fn(*args, **kwargs))
        return future


def scene_for(world: World, config: Settings) -> SceneDetector:
    """SceneDetector thật; một dáng và hai tay, nhiều hơn khi có người khác."""
    rng = np.random.default_rng(0)

    def reads(value: Callable[[], object]) -> Mock:
        return Mock(**{"detect.side_effect": lambda *_: value()})

    def shaken(point: Point | None) -> Point | None:
        return point and tuple(rng.normal(point, world.noise))

    def poses(count: int) -> tuple[Pose, ...]:
        seen = [
            body_pose(face, world.shoulders.get(name, 1.0))
            for name, face in list(world.bodies.items())[:count]
        ]
        return tuple(
            Pose(
                shaken(p.nose),
                *(tuple(map(shaken, x)) for x in (p.shoulders, p.elbows, p.wrists)),
            )
            for p in seen
        )

    most = config.primary_person
    return SceneDetector(
        config.sensors,
        reads(lambda: poses(1)),
        reads(lambda: world.hands[:2]),
        reads(
            lambda: (
                *(ObjectBox("person", 0.9, body_box(f)) for f in world.bodies.values()),
                *world.objects,
            )
        ),
        Inline(),
        (
            reads(lambda: poses(most.max_poses)),
            reads(lambda: world.hands[: most.max_hands]),
        ),
    )


class Desk:
    """Luồng phân tích thật trên cảnh giả, 30 khung mỗi giây."""

    def __init__(
        self,
        config: Settings,
        features: FrameFeatures,
        monitor: BehaviorMonitor | None = None,
    ) -> None:
        self.world = World()
        self.features = features
        cfg = config.primary_person
        self.tracker = PrimaryTracker(cfg, config.behavior.absent_s)
        self.analysis = FaceAnalysis(
            PrimaryFaceDetector(
                FakeFace(self.world),
                FakeFace(self.world, cfg.max_faces),
                self.tracker,
                cfg,
            ),
            Mock(**{"extract.side_effect": lambda face, *_: face and self.features}),
            Calibrator(config.calibration),
            None,
            False,
            monitor=monitor,
            scene_detector=scene_for(self.world, config),
            tracker=self.tracker,
        )
        self._frames = 0

    def run(self, seconds: float) -> list[AnalysisResult]:
        """Kết quả từng khung trong quãng này."""
        results = []
        for _ in range(round(seconds * FPS)):
            results.append(
                self.analysis.process(self.world.frame(), self._frames / FPS)
            )
            self._frames += 1
        return results
