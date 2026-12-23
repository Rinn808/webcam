"""Kết hợp tín hiệu Phase 3 với tư thế, tay và đồ vật."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from ..behavior.config import BehaviorSettings
from ..behavior.smoothing import Hysteresis
from ..behavior.states import BehaviorResult, BehaviorState
from ..calibration.session import Baseline
from ..conditions import CLEAR, Conditions
from ..detectors.observations import Scene
from ..features.extractor import FrameFeatures
from .config import ActivitySettings
from .geometry import Contacts, contacts, head_drop, lift
from .motion import EatingMotion, HandMotion
from .states import Activity as A
from .states import ActivityResult


@dataclass(frozen=True)
class ActivityInput:
    """Dữ liệu cùng khung với nhãn đã làm mượt của Phase 3."""

    scene: Scene
    features: FrameFeatures | None
    baseline: Baseline | None
    face_present: bool
    behavior: BehaviorResult
    beside: bool = False  # Thấy mặt người khác bên cạnh
    conditions: Conditions = CLEAR


class BaseActivityRecognizer(ABC):
    """Hợp đồng để thay bộ luật bằng mô hình học máy."""

    @abstractmethod
    def predict(self, sample: ActivityInput, now: float) -> ActivityResult:
        """Ước lượng hành động tại thời điểm now theo giây."""
        ...

    @abstractmethod
    def reset(self) -> None:
        """Bỏ lịch sử khi tạm dừng hoặc hiệu chuẩn lại."""


class ActivityRecognizer(BaseActivityRecognizer):
    """Ưu tiên bằng chứng cụ thể hơn tư thế nhìn vào màn hình."""

    def __init__(
        self,
        config: ActivitySettings,
        behavior: BehaviorSettings,
        food_classes: list[str],
    ) -> None:
        self.cfg = config
        self.behavior = behavior
        self.foods = set(food_classes)
        self.reset()

    def reset(self) -> None:
        """Xóa bộ đếm liên tục và lịch sử cử động."""
        cfg = self.cfg
        self._absent = Hysteresis(self.behavior.absent_s)
        self._slump = Hysteresis(cfg.slump_s)
        self._closed = Hysteresis(cfg.sleep_s)
        self._stretch = Hysteresis(cfg.stretch_s)
        self._touch = Hysteresis(cfg.touch_s)
        self._phone = Hysteresis(cfg.contact_s)
        self._drink = Hysteresis(cfg.contact_s)
        self._hand = HandMotion(cfg)
        self._eating = EatingMotion(cfg)
        self._cup: tuple[float, float] | None = None  # Lúc cuối thấy cầm cốc, độ tin

    def _sleeping(self, s: ActivityInput, now: float) -> list[ActivityResult]:
        drop = head_drop(s.scene.pose, self.cfg) if not s.face_present else None
        down = self._slump.update(
            drop is not None and drop > self.cfg.slump_margin,
            drop is None or drop < 0,
            now,
        )
        ratio = None
        if s.features and s.baseline and s.baseline.ear > 0:
            ratio = s.features.ear / s.baseline.ear
        closed = self._closed.update(
            ratio is not None and ratio < self.behavior.ear_close_ratio,
            ratio is None or ratio > self.behavior.ear_open_ratio,
            now,
        )
        if closed:
            reason = self.cfg.eyes_closed_reason.format(
                seconds=self._closed.elapsed(now)
            )
            confidence = self.behavior.confidence_ceiling
            return [self.cfg.result(A.SLEEPING, confidence, reason)]
        if down:
            return [self.cfg.result(A.SLEEPING, self.cfg.motion_confidence)]
        return []

    def _presence(self, s: ActivityInput, now: float) -> list[ActivityResult]:
        scene = s.scene
        person = (
            s.face_present
            or scene.pose is not None
            or bool(scene.hands)
            or any(obj.label == "person" for obj in scene.objects)
        )
        missing = self._absent.update(not person, person, now)
        results = self._sleeping(s, now)
        if missing:
            results.append(self.cfg.result(A.ABSENT, self.behavior.confidence_ceiling))
        return results

    def _hidden_cup(self, cue: Contacts, now: float) -> None:
        """Tay lên mặt ngay sau khi cầm cốc là đang uống, dù YOLO mất dấu cốc."""
        # shortcut: đặt cốc rồi chống cằm ngay vẫn báo uống đến hết drink_memory_s;
        # cần bản ghi có nhãn cho cảnh này nếu thấy phiền.
        if cue.cup:
            self._cup = now, cue.cup
        if self._cup and (cue.mouth or cue.touch):
            if now - self._cup[0] <= self.cfg.drink_memory_s:
                cue.drink = max(cue.drink, self._cup[1])

    def _gestures(
        self, s: ActivityInput, cue: Contacts, now: float
    ) -> list[ActivityResult]:
        cfg = self.cfg
        height = lift(s.scene.pose)
        raised = self._stretch.update(
            height is not None and height > cfg.wrist_margin,
            height is None or height < 0,
            now,
        )
        delta = s.features.mar - s.baseline.mar if s.features and s.baseline else None
        self._hidden_cup(cue, now)
        eat = self._eating.update(cue, delta, now)
        touch = self._touch.update(cue.touch, not cue.touch, now)
        phone = self._phone.update(bool(cue.phone), not cue.phone, now)
        drink = self._drink.update(bool(cue.drink), not cue.drink, now)
        checks = [
            (A.STRETCHING, raised, cfg.motion_confidence),
            (A.HAND_ON_FACE, touch, cfg.motion_confidence),
            (A.USING_PHONE, phone, cue.phone),
            (A.DRINKING, drink, cue.drink),
            (A.EATING, eat and not s.conditions.masked, cfg.motion_confidence),
        ]
        return [
            cfg.result(activity, confidence)
            for activity, ok, confidence in checks
            if ok
        ]

    def _work(self, s: ActivityInput, cue: Contacts) -> list[ActivityResult]:
        if s.features is None or s.baseline is None:
            return []
        cfg = self.cfg
        pitch = s.features.pitch - s.baseline.pitch
        matches = []
        if cue.book and cfg.read_pitch_min <= pitch <= cfg.read_pitch_max:
            matches.append(cfg.result(A.READING, cue.book))
        if self._hand.writing and pitch >= cfg.write_pitch_min:
            matches.append(cfg.result(A.WRITING, cfg.motion_confidence))
        if (
            s.behavior.state == BehaviorState.FOCUSED
            and self._hand.speed <= cfg.screen_max_speed
        ):
            matches.append(cfg.result(A.WORKING_SCREEN, s.behavior.confidence))
        return matches

    def predict(self, sample: ActivityInput, now: float) -> ActivityResult:
        """Xét đủ tín hiệu trước khi chọn hành động theo thứ tự trong YAML."""
        cue = contacts(sample.scene, self.cfg, self.foods)
        self._hand.update(sample.scene, now)
        results = self._presence(sample, now)
        results.extend(self._gestures(sample, cue, now))
        results.extend(self._work(sample, cue))
        previous = sample.behavior
        if sample.face_present and previous.state in (
            BehaviorState.TALKING,
            BehaviorState.LOOKING_AWAY,
            BehaviorState.DROWSY,
            BehaviorState.YAWNING,
        ):
            reason = previous.reasons[0]
            if sample.beside and previous.state == BehaviorState.TALKING:
                reason = self.cfg.beside_reason
            results.append(
                self.cfg.result(A(previous.state.value), previous.confidence, reason)
            )
        matches = {
            r.activity: r for r in results if r.confidence >= self.cfg.min_confidence
        }
        for key in self.cfg.priority:
            if key in matches:
                return matches[key]
        return self.cfg.result(A.UNKNOWN, 0.0)
