"""Điều phối ba detector bổ sung mà không xếp hàng ảnh cũ."""

import logging
from collections.abc import Callable
from concurrent.futures import Executor, Future, ThreadPoolExecutor
from contextlib import ExitStack, suppress
from dataclasses import replace
from typing import Generic, TypeVar

from ..activity.config import SensorSettings
from ..features.geometry import Points
from ..features.mouth import LIPS
from ..settings import PrimarySettings
from ..utils.profiler import PROFILER
from .base import Detector, Frame
from .observations import Hand, ObjectBox, Pose, Scene, Sighting, face_box

logger = logging.getLogger(__name__)
T = TypeVar("T")
BODY, HANDS, OBJECTS = "dáng người", "bàn tay", "đồ vật"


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

    @property
    def disabled(self) -> tuple[str, ...]:
        """Tên các phần đã tắt vì model hỏng, không trùng nhau."""
        models = (self.pose, self.hand, self.objects, *(self.crowd or ()))
        names = (m.name for m in models if isinstance(m, Spare) and m.broken)
        return tuple(dict.fromkeys(names))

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


class Spare(Generic[T]):
    """Model phụ: không mở được hoặc hỏng giữa chừng thì chỉ phần này tắt."""

    def __init__(self, name: str, load: Callable[[], Detector[T]]) -> None:
        self.name = name
        self._model: Detector[T] | None = None
        try:
            self._model = load()
        except Exception as exc:  # Thư viện suy luận ném đủ loại lỗi
            self._fail(exc)

    @property
    def broken(self) -> bool:
        """Đã tắt."""
        return self._model is None

    def _fail(self, exc: Exception) -> None:
        logger.error("[MDL-02] Tắt phần nhận %s: %s", self.name, exc)

    def detect(self, frame: Frame, timestamp_ms: int) -> T | None:
        """Không có gì khi phần này đã tắt."""
        if self._model is None:
            return None
        try:
            return self._model.detect(frame, timestamp_ms)
        except Exception as exc:
            self._fail(exc)
            model, self._model = self._model, None
            with suppress(Exception):  # Model đã hỏng, đóng được thì tốt
                model.close()
            return None

    def close(self) -> None:
        """Đóng khi còn mở."""
        if self._model is not None:
            self._model.close()


def build_scene(config: SensorSettings, primary: PrimarySettings) -> SceneDetector:
    """Ba loại model phụ; thiếu loại nào thì loại đó tắt, app vẫn chạy."""

    # Nạp trong hàm load để cả lỗi thiếu thư viện cũng chỉ tắt đúng một phần.
    def pose(count: int = 1) -> Detector[tuple[Pose, ...]]:
        from .pose import PoseDetector

        return PoseDetector(config, count)

    def hand(count: int = 2) -> Detector[tuple[Hand, ...]]:
        from .hand import HandDetector

        return HandDetector(config, count)

    def objects() -> Detector[tuple[ObjectBox, ...]]:
        from .object import ObjectDetector

        return ObjectDetector(config)

    return SceneDetector(
        config,
        Spare(BODY, pose),
        Spare(HANDS, hand),
        Spare(OBJECTS, objects),
        crowd=(
            Spare(BODY, lambda: pose(primary.max_poses)),
            Spare(HANDS, lambda: hand(primary.max_hands)),
        ),
    )
