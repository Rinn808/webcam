"""Nối AI quan sát với app: chụp lúc nào, hỏng thì làm gì."""

import logging
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass, replace

import cv2

from ..activity.arbiter import Arbiter
from ..activity.states import Activity
from ..analysis import AnalysisResult
from ..detectors.base import Frame
from .client import VisionClient
from .config import AiSettings
from .observer import Context, Observation, VisionError, VisionUnavailable
from .schedule import Schedule

logger = logging.getLogger(__name__)
NO_FACE = "Chưa thấy mặt bạn nên AI chưa xem được."
NO_TURNS = "Đã hết lượt hỏi AI trong giờ này."
Listener = Callable[[Observation, float, Activity | None], None]


@dataclass(frozen=True)
class _Photo:
    image: bytes
    context: Context
    taken_at: float
    rule: Activity | None
    asked: bool  # Người dùng bấm A nên lỗi phải hiện lên


def _shrink(frame: Frame, side: int) -> bytes:
    height, width = frame.shape[:2]
    scale = min(1.0, side / max(height, width))
    size = max(1, round(width * scale)), max(1, round(height * scale))
    small = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", small)[1].tobytes()


class Companion:
    """Gọi từ luồng chính sau mỗi khung; không bước nào chờ AI."""

    def __init__(
        self,
        config: AiSettings,
        connect: Callable[[], VisionClient],
        arbiter: Arbiter,
        notify: Callable[[str], None],
    ) -> None:
        self._cfg = config
        self._connect = connect
        self._arbiter = arbiter
        self._notify = notify
        self._plan = Schedule(config)
        self._client: VisionClient | None = None
        self._off = False  # Đã tắt vì lỗi, chờ người dùng bấm A
        self._failures = 0
        self._asked = False
        self._job: tuple[Future[Observation], _Photo] | None = None
        self._seen: tuple[Observation, float] | None = None
        self.on_observation: Listener | None = None

    @property
    def hears(self) -> bool:
        """Mô tả của AI có thể chép lại lời người dùng."""
        return self._cfg.share_transcript

    def ask(self) -> None:
        """Phím A: hỏi ở khung kế tiếp."""
        self._asked = True

    def text(self, now: float) -> str | None:
        """Dòng dưới khung mặt, ẩn khi ý kiến hết hạn."""
        if self._seen is None or now - self._seen[1] > self._cfg.ttl_s:
            return None
        seen, taken_at = self._seen
        return f"AI · {now - taken_at:.0f} giây trước: {seen.description}"

    def interrupt(self) -> None:
        """Tạm dừng: bỏ câu trả lời chưa về."""
        if self._job is not None:
            self._job[0].cancel()  # Còn xếp hàng thì đừng xem nữa
        self._job = self._seen = None
        self._asked = False

    def close(self) -> None:
        """Tắt tiến trình AI."""
        self.interrupt()
        client, self._client = self._client, None
        if client is not None:
            client.close()

    def update(
        self, frame: Frame, result: AnalysisResult, now: float, context: Context
    ) -> None:
        """Nhận câu trả lời, rồi chụp và gửi khi đến lượt."""
        self._collect()
        asked, self._asked = self._asked, False
        if self._job is not None or (self._off and not asked):
            return
        problem = None
        if not result.face_present:
            problem = NO_FACE
        elif asked and not self._plan.take(now):
            problem = NO_TURNS
        if problem is not None:
            if asked:
                self._notify(problem)
            return
        if not asked and not self._due(result, now):
            return
        if not self._cfg.share_transcript:
            context = replace(context, transcript=None)
        image = _shrink(frame, self._cfg.image_side)
        photo = _Photo(image, context, now, self._arbiter.rule, asked)
        if self._off:
            self._off, self._failures = False, 0
        self._send(photo)

    def _due(self, result: AnalysisResult, now: float) -> bool:
        activity = result.focus.activity if result.focus else None
        if result.baseline is None or activity is None:
            return False
        if activity.result.activity is Activity.ABSENT:
            return False
        return self._plan.due(now, self._arbiter.unsure_since)

    def _send(self, photo: _Photo) -> None:
        try:
            if self._client is None:
                self._client = self._connect()
        except VisionUnavailable as exc:
            self._stop(str(exc), loud=photo.asked)
            return
        self._job = self._client.submit(photo.image, photo.context), photo

    def _collect(self) -> None:
        if self._job is None or not self._job[0].done():
            return
        (job, photo), self._job = self._job, None
        error = job.exception()
        if error is None:
            self._failures = 0
            seen = job.result()
            self._seen = seen, photo.taken_at
            self._arbiter.offer(seen, photo.taken_at)
            if self.on_observation is not None:
                self.on_observation(seen, photo.taken_at, photo.rule)
            return
        text = str(error) if isinstance(error, VisionError) else "AI gặp lỗi lạ."
        self._failures += 1
        logger.warning("%s (%s)", text, type(error).__name__)
        if (
            isinstance(error, VisionUnavailable)
            or self._failures >= self._cfg.max_failures
        ):
            self._stop(text, loud=True)
        elif photo.asked:
            self._notify(text)

    def _stop(self, reason: str, loud: bool) -> None:
        logger.info("Tắt AI, app chạy tiếp bằng luật. %s", reason)
        self._off = True
        client, self._client = self._client, None
        if client is not None:
            client.close()
        if loud:
            self._notify(reason)
