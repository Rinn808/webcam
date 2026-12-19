"""Ghép nhãn ổn định với điểm và màu mà không thay bộ luật Phase 3."""

from dataclasses import dataclass

from ..behavior.smoothing import MajorityVote
from ..behavior.states import BehaviorState as S
from ..intervals import Span, TimeWindow
from .config import ActivitySettings
from .recognizer import ActivityInput, BaseActivityRecognizer
from .states import Activity as A
from .states import ActivityResult


@dataclass(frozen=True)
class ActivityStatus:
    """Nhãn hiển thị, các đoạn màu và quy tắc điểm của hành động hiện tại."""

    result: ActivityResult
    history: tuple[Span[str], ...]
    charge: S
    rate: float | None


class ActivityMonitor:
    """Áp dụng biểu quyết theo giây cho mọi bộ nhận diện hành động."""

    def __init__(
        self, config: ActivitySettings, model: BaseActivityRecognizer, timeline_s: float
    ) -> None:
        self._cfg = config
        self._model = model
        self._vote = MajorityVote[ActivityResult](config.vote_window_s)
        self._colors = TimeWindow[str](timeline_s)
        self._visibility: tuple[bool, bool] | None = None

    def interrupt(self, last: float | None) -> None:
        """Không nối chuyển động hay màu qua khoảng nghỉ."""
        if last is not None:
            self._colors.push(last, None)
        self._model.reset()
        self._vote.reset()
        self._visibility = None

    def _charge(self, stable: A, raw: A, previous: S) -> tuple[S, float | None]:
        # Luật nền có thể đã kết thúc trong lúc nhãn cũ còn chiếm đa số.
        inherited = stable in {
            A.WORKING_SCREEN,
            A.LOOKING_AWAY,
            A.TALKING,
            A.DROWSY,
            A.YAWNING,
        }
        if stable != raw or (inherited and previous == S.UNKNOWN):
            return S.UNKNOWN, None
        score = self._cfg.entries[stable].score
        if isinstance(score, str):
            return S(score), None
        return S.UNKNOWN, float(score)

    def update(self, sample: ActivityInput, previous: S, now: float) -> ActivityStatus:
        """Chỉ tính điểm khi biểu quyết và nhãn mới cùng kết luận."""
        raw = self._model.predict(sample, now)
        if sample.baseline is None and sample.face_present:
            raw = self._cfg.result(A.UNKNOWN, 0.0, sample.behavior.reasons[0])
        visibility = (sample.face_present, raw.activity == A.ABSENT)
        if self._visibility != visibility:
            self._vote.reset()
        self._visibility = visibility
        stable = self._vote.update(raw, now)
        if sample.baseline is not None:
            self._colors.push(now, stable.color)
        state, rate = self._charge(stable.activity, raw.activity, previous)
        return ActivityStatus(stable, self._colors.spans(now), state, rate)
