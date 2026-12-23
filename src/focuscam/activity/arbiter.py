"""Khi nào nghe theo AI. Luật vẫn là chính, AI chỉ lấp chỗ luật không chắc."""

from dataclasses import replace

from ..vision.config import AiSettings
from ..vision.observer import Observation
from .config import ActivitySettings
from .states import Activity as A
from .states import ActivityResult

AI_REASON = "theo AI"
# Cần quan sát theo thời gian, một ảnh không đủ: chớp mắt trông giống đang ngủ.
TIMED = {A.SLEEPING, A.DROWSY, A.YAWNING, A.ABSENT}


# Nói và Ăn đổi qua lại vẫn là cùng một câu hỏi.
SAME = {A.EATING: A.TALKING}


class Arbiter:
    """Nhận nhãn đã biểu quyết của luật, trả nhãn cuối cùng."""

    def __init__(self, config: AiSettings, activity: ActivitySettings) -> None:
        self._cfg = config
        self._activity = activity
        self.reset()

    def reset(self) -> None:
        """Quên hết khi tạm dừng hoặc hiệu chuẩn lại."""
        self.unsure_since: float | None = None
        self.rule: A | None = None  # Nhãn của luật trước khi nghe AI
        self._seen: dict[A, float] = {}
        self._unknown_since: float | None = None
        self._offer: tuple[Observation, float] | None = None

    def offer(self, observation: Observation, taken_at: float) -> None:
        """Ý kiến mới, taken_at là lúc chụp ảnh chứ không phải lúc trả lời."""
        self._offer = observation, taken_at

    def _unsure(self, result: ActivityResult, now: float) -> bool:
        label = result.activity
        self._seen[label] = now
        if label is not A.UNKNOWN:
            self._unknown_since = None
        elif self._unknown_since is None:
            self._unknown_since = now
        if label in TIMED:
            return False
        if self._unknown_since is not None:
            return now - self._unknown_since >= self._cfg.unknown_s
        other = {A.TALKING: A.EATING, A.EATING: A.TALKING}.get(label)
        if other in self._seen and now - self._seen[other] <= self._cfg.conflict_s:
            return True
        return result.confidence < self._cfg.low_confidence

    def update(self, result: ActivityResult, now: float) -> ActivityResult:
        """Đổi sang nhãn AI chỉ khi đủ mọi điều kiện, ngược lại giữ của luật."""
        topic = SAME.get(result.activity, result.activity)
        changed = self.rule is None or topic != SAME.get(self.rule, self.rule)
        self.rule = result.activity
        if not self._unsure(result, now):
            self.unsure_since = None
            return result
        if self.unsure_since is None or changed:
            self.unsure_since = now
        if self._offer is None:
            return result
        seen, taken_at = self._offer
        if (
            seen.confidence < self._cfg.trust_confidence
            or seen.activity in TIMED | {A.UNKNOWN}
            or taken_at < self.unsure_since  # Ảnh chụp trước tình huống này
            or now - taken_at > self._cfg.ttl_s
        ):
            return result
        final = self._activity.result(seen.activity, seen.confidence)
        return replace(final, reasons=[AI_REASON, *seen.evidence])
