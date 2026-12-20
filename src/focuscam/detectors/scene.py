"""Điều phối ba detector bổ sung mà không xếp hàng ảnh cũ."""

from concurrent.futures import Executor, Future, ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import replace

from ..activity.config import SensorSettings
from ..features.geometry import Points
from ..features.mouth import LIPS
from ..settings import PrimarySettings
from ..utils.profiler import PROFILER
from .base import Detector, Frame
from .observations import Hand, ObjectBox, Pose, Scene, Sighting, face_box


def with_face(scene: Scene, points: Points, width: int, height: int) -> Scene:
    """Đưa vùng mặt và tâm môi về tọa độ chuẩn hóa của các detector."""
    box = face_box(points, width, height) if len(points) > max(LIPS) else None
    if box is None:
        return scene
    x, y = (points[LIPS, :2] / [width, height]).mean(axis=0)
    return replace(scene, face_box=box, mouth=(x, y))


class SceneDetector:
    """Xen kẽ pose và tay, dành riêng một luồng chạy YOLO."""

    def __init__(
        self,
        config: SensorSettings,
        pose: Detector[tuple[Pose, ...]],
        hand: Detector[tuple[Hand, ...]],
        objects: Detector[tuple[ObjectBox, ...]],
        worker: Executor | None = None,
        crowd: tuple[Detector[tuple[Pose, ...]], Detector[tuple[Hand, ...]]]
        | None = None,
    ) -> None:
        self.cfg = config
        self.pose = pose
        self.hand = hand
        self.objects = objects
        self.crowd = crowd  # (dáng, tay) nhận nhiều người, chỉ chạy khi crowded
        self.crowded = False  # Bật khi có người khác trong khung
        self.scale = 1  # QualityController tăng lên khi máy chậm
        self._worker = worker or ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="focuscam-yolo"
        )
        self._pending: Future[tuple[ObjectBox, ...] | None] | None = None
        self.reset()

    def reset(self) -> None:
        """Loại cả kết quả đang chạy dở trước khi tạm dừng."""
        self._index = 0
        self._scene = Sighting()
        self._submitted: int | None = None
        self._ready: int | None = None
        self._last_objects: tuple[ObjectBox, ...] = ()

    def _poll(
        self, frame: Frame, ms: int
    ) -> tuple[tuple[ObjectBox, ...], float | None]:
        """Vật còn hạn và mốc ảnh của lượt YOLO đó, hết hạn thì ((), None)."""
        if self._pending is not None and self._pending.done():
            if self._submitted is not None:
                self._last_objects = self._pending.result() or ()
                self._ready = self._submitted
            self._pending = None
        interval = self.cfg.object_interval_s * 1000 * self.scale
        due = self._submitted is None or ms - self._submitted >= interval
        if due and self._pending is None:
            self._submitted = ms
            self._pending = self._worker.submit(self._objects, frame.copy(), ms)
        ttl = self.cfg.object_ttl_s * 1000 * self.scale
        if self._ready is None or ms - self._ready > ttl:
            return (), None
        return self._last_objects, self._ready / 1000

    def _objects(self, frame: Frame, ms: int) -> tuple[ObjectBox, ...] | None:
        with PROFILER.stage("yolo"):
            return self.objects.detect(frame, ms)

    def detect(self, frame: Frame, timestamp_ms: int) -> Sighting:
        """Dùng mốc thời gian chụp ảnh cho cả nhận diện và kiểm tra tuổi dữ liệu."""
        scene = self._scene
        pose_engine, hand_engine = (
            self.crowd if self.crowded and self.crowd else (self.pose, self.hand)
        )
        objects, objects_at = self._poll(frame, timestamp_ms)
        if self._index % (self.cfg.pose_every_n * self.scale) == 0:
            with PROFILER.stage("pose"):
                poses = pose_engine.detect(frame, timestamp_ms) or ()
            scene = replace(scene, poses=poses)
        # Không chỉ xét tay gần mặt: WRITING và USING_PHONE cần cả tay để thấp.
        active = scene.hands or any(any(pose.wrists) for pose in scene.poses)
        every = self.cfg.hand_every_n if active else self.cfg.hand_idle_every_n
        if (self._index + 1) % (every * self.scale) == 0:
            with PROFILER.stage("hands"):
                hands = hand_engine.detect(frame, timestamp_ms) or ()
            scene = replace(scene, hands=hands, hands_at=timestamp_ms / 1000)
        self._index += 1
        self._scene = replace(scene, objects=objects, objects_at=objects_at)
        return self._scene

    def close(self) -> None:
        """Chờ luồng nền nhả ảnh trước khi đóng model."""
        with ExitStack() as cleanup:
            for model in (self.pose, self.hand, self.objects, *(self.crowd or ())):
                cleanup.callback(model.close)
            self._worker.shutdown(wait=True, cancel_futures=True)
        self._pending = None
        self.reset()


def build_scene(config: SensorSettings, primary: PrimarySettings) -> SceneDetector:
    """Nếu thiếu model nào, đóng luôn các model đã mở thành công."""
    from .hand import HandDetector
    from .object import ObjectDetector
    from .pose import PoseDetector

    with ExitStack() as cleanup:
        pose = PoseDetector(config)
        cleanup.callback(pose.close)
        hand = HandDetector(config)
        cleanup.callback(hand.close)
        objects = ObjectDetector(config)
        cleanup.callback(objects.close)
        crowd_pose = PoseDetector(config, primary.max_poses)
        cleanup.callback(crowd_pose.close)
        crowd_hand = HandDetector(config, primary.max_hands)
        cleanup.callback(crowd_hand.close)
        detector = SceneDetector(
            config, pose, hand, objects, crowd=(crowd_pose, crowd_hand)
        )
        cleanup.pop_all()
        return detector
