"""Điều phối dự đoán, biểu quyết, điểm và lịch sử trong RAM."""

from collections.abc import Callable
from dataclasses import dataclass, replace

from ..activity.monitor import ActivityMonitor, ActivityStatus
from ..activity.recognizer import ActivityInput
from ..calibration.session import Baseline
from ..conditions import CLEAR, DARK, Conditions
from ..detectors.observations import Scene
from ..features.extractor import FrameFeatures
from ..intervals import Span, TimeWindow
from ..scoring.focus_scorer import FocusScorer
from .classifier import BaseClassifier
from .config import BehaviorSettings
from .smoothing import MajorityVote
from .states import BehaviorResult, unknown
from .states import BehaviorState as S

ClassifierFactory = Callable[[Baseline | None], BaseClassifier]


@dataclass(frozen=True)
class FocusStatus:
    """Ảnh chụp số liệu tại cùng một mốc thời gian, không chứa ảnh camera."""

    result: BehaviorResult
    score: float
    blink_rate: float | None
    perclos: float | None
    history: tuple[Span[S], ...]
    now: float
    window_s: float
    activity: ActivityStatus | None = None


class BehaviorMonitor:
    """Quản lý trạng thái theo phiên mà không phụ thuộc loại bộ phân loại."""

    def __init__(
        self,
        config: BehaviorSettings,
        factory: ClassifierFactory,
        scorer: FocusScorer,
        activity: ActivityMonitor | None = None,
    ) -> None:
        self._factory = factory
        self._baseline: Baseline | None = None
        self._model = factory(None)
        self._vote = MajorityVote[BehaviorResult](config.vote_window_s)
        self._activity = activity
        self._history = TimeWindow[S](config.timeline_s)
        self._last: float | None = None
        self.scorer = scorer

    def interrupt(self) -> None:
        """Tạo khoảng trống trên timeline, ngắt chuỗi quan sát và giữ điểm."""
        if self._activity is not None:
            self._activity.interrupt(self._last)
        if self._last is not None:
            self._history.push(self._last, None)
            self._model.unavailable(self._last)
        self._last = None
        self._vote.reset()
        self.scorer.interrupt()

    def _classify(
        self, features: FrameFeatures | None, now: float, present: bool, dark: bool
    ) -> tuple[BehaviorResult, S]:
        if dark:
            self._model.unavailable(now)
            self._vote.reset()
            return unknown(DARK), S.UNKNOWN
        if features is None and present:
            raw = self._model.unavailable(now)
        elif self._baseline is None and present:
            self._model.unavailable(now)
            raw = unknown("Đang lấy mốc cá nhân")
        else:
            raw = self._model.predict(features, now)
        if features is None or self._baseline is None:
            self._vote.reset()
            return raw, raw.state
        stable = self._vote.update(raw, now)
        # Khi nhãn cũ còn chiếm đa số, không tính điểm cho hành vi đã kết thúc.
        charge = stable.state if raw.state == stable.state else S.UNKNOWN
        return stable, charge

    def update(
        self,
        features: FrameFeatures | None,
        now: float,
        face_present: bool,
        baseline: Baseline | None,
        scene: Scene | None = None,
        beside: bool = False,  # Thấy mặt người khác ở lần quét gần nhất
        conditions: Conditions = CLEAR,
    ) -> FocusStatus:
        """Đánh giá sau hiệu chuẩn và xuất các đoạn màu cho cửa sổ gần nhất."""
        if self._baseline != baseline:
            self.interrupt()
            self._baseline = baseline
            self._model = self._factory(baseline)
        self._last = now
        if conditions.masked and features is not None and baseline is not None:
            # Miệng sau khẩu trang là số đoán, nên coi như đang ngậm.
            features = replace(features, mar=baseline.mar, mouth_smile=None)
        dark = conditions.dark
        result, charge = self._classify(features, now, face_present, dark)
        activity = None
        if self._activity is not None:
            sample = ActivityInput(
                scene or Scene(),
                features,
                baseline,
                face_present,
                result,
                beside,
                conditions,
            )
            activity = self._activity.update(sample, charge, now)
        if baseline is not None:
            self.scorer.update(
                activity.charge if activity else charge,
                now,
                rate=activity.rate if activity else None,
                away_since=self._model.away_since,
            )
            self._history.push(now, result.state)
        return self._status(result, activity, now)

    def _status(
        self, result: BehaviorResult, activity: ActivityStatus | None, now: float
    ) -> FocusStatus:
        baseline = self._baseline
        return FocusStatus(
            result,
            self.scorer.display_score,
            self._model.blink_rate if baseline else None,
            self._model.perclos if baseline else None,
            self._history.spans(now),
            now,
            self._history.seconds,
            activity,
        )
