"""Bộ phân loại có thể thay bằng mô hình học máy."""

from abc import ABC, abstractmethod
from math import isfinite

from ..calibration.session import Baseline
from ..features.blink import BlinkTracker
from ..features.extractor import FrameFeatures
from .config import BehaviorSettings
from .smoothing import Hysteresis
from .speech import SpeechMotion
from .states import BehaviorResult, unknown
from .states import BehaviorState as S


class BaseClassifier(ABC):
    """Giao diện duy nhất mà luồng xử lý cần từ bộ phân loại."""

    blink_rate: float | None = None
    perclos: float | None = None
    away_since: float | None = None

    @abstractmethod
    def predict(self, features: FrameFeatures | None, now: float) -> BehaviorResult:
        """Nhận mốc giây của khung hiện tại. None nghĩa là không có mặt."""
        ...

    def unavailable(self, now: float) -> BehaviorResult:
        """Mặt có trong ảnh nhưng không đo được tư thế hay các tỉ lệ."""
        return unknown("Có mặt trong khung nhưng thiếu số đo tin cậy")


class RuleBasedClassifier(BaseClassifier):
    """Đối chiếu số đo với một mốc hiệu chuẩn cá nhân."""

    def __init__(self, config: BehaviorSettings, baseline: Baseline | None) -> None:
        self.cfg = config
        self.baseline = baseline
        self._priority = tuple(S(name) for name in config.priority)
        self._missing = Hysteresis(config.absent_s)
        self._away = Hysteresis(config.away_s)
        self._sleep = Hysteresis(config.drowsy_s)
        self._perclos = Hysteresis(0)
        self._yawn = Hysteresis(config.yawn_s)
        self._speech = SpeechMotion(config)
        self._eyes = BlinkTracker(config)

    def _result(self, state: S, reason: str, strength: float) -> BehaviorResult:
        lo, hi = self.cfg.confidence_floor, self.cfg.confidence_ceiling
        confidence = lo + (hi - lo) * min(1.0, max(0.0, strength))
        return BehaviorResult(state, confidence, [reason])

    def _eyes_update(self, ratio: float | None, now: float) -> None:
        self._eyes.update(ratio, now)
        self.blink_rate = self._eyes.blink_rate
        self.perclos = self._eyes.perclos

    def _gap(self, now: float) -> None:
        for gate in (self._away, self._sleep, self._perclos, self._yawn):
            gate.reset()
        self.away_since = None
        self._speech.reset()
        self._eyes_update(None, now)

    def unavailable(self, now: float) -> BehaviorResult:
        """Ngắt các điều kiện liên tục khi thấy mặt nhưng thiếu dữ liệu."""
        self._missing.reset()
        self._gap(now)
        return super().unavailable(now)

    def _absent(self, now: float) -> BehaviorResult:
        self._gap(now)
        absent = self._missing.update(True, False, now)
        seconds = self._missing.elapsed(now)
        reason = f"Không thấy khuôn mặt trong {seconds:.1f} giây"
        if not absent:
            return unknown(reason)
        return self._result(S.ABSENT, reason, seconds / self.cfg.absent_s - 1)

    def _orientation(
        self, yaw: float, pitch: float, now: float
    ) -> BehaviorResult | None:
        cfg = self.cfg
        enter = yaw > cfg.yaw_enter_deg or pitch > cfg.pitch_enter_deg
        leave = yaw < cfg.yaw_exit_deg and pitch < cfg.pitch_exit_deg
        active = self._away.update(enter, leave, now)
        self.away_since = self._away.since
        if self.away_since is None:
            return None
        angle, label = (
            (yaw, "Yaw")
            if yaw / cfg.yaw_enter_deg >= pitch / cfg.pitch_enter_deg
            else (pitch, "Pitch")
        )
        duration = self._away.elapsed(now)
        reason = f"{label} lệch {angle:.0f}° trong {duration:.1f} giây"
        if not active:
            return unknown(reason)
        strength = max(yaw / cfg.yaw_enter_deg, pitch / cfg.pitch_enter_deg) - 1
        return self._result(S.LOOKING_AWAY, reason, strength)

    def _drowsy(self, ratio: float, now: float) -> BehaviorResult | None:
        cfg = self.cfg
        self._eyes_update(ratio, now)
        long_close = self._sleep.update(
            ratio < cfg.ear_close_ratio, ratio > cfg.ear_open_ratio, now
        )
        value = self.perclos or 0.0
        frequent = self._perclos.update(
            value > cfg.perclos_enter, value < cfg.perclos_exit, now
        )
        if long_close:
            reason = (
                f"EAR bằng {ratio:.0%} mốc trong {self._sleep.elapsed(now):.1f} giây"
            )
            return self._result(S.DROWSY, reason, 1 - ratio / cfg.ear_close_ratio)
        if frequent:
            reason = f"PERCLOS {value:.1%} trong {cfg.eye_window_s:g} giây gần đây"
            return self._result(S.DROWSY, reason, value / cfg.perclos_enter - 1)
        if self._sleep.since is not None:
            return unknown("Độ mở mắt giảm, đang chờ xác nhận")
        return None

    def _mouth(
        self, delta: float, smile: float | None, now: float
    ) -> BehaviorResult | None:
        cfg = self.cfg
        if smile is not None and smile > cfg.smile_max:
            # Cười làm miệng mở khép như khi nói; bỏ cả chuỗi đo để không nối sang sau.
            self._speech.reset()
            self._yawn.reset()
            return None
        if self._yawn.update(
            delta > cfg.yawn_enter_delta, delta < cfg.yawn_exit_delta, now
        ):
            self._speech.reset()
            reason = f"MAR tăng {delta:.2f} trong {self._yawn.elapsed(now):.1f} giây"
            return self._result(S.YAWNING, reason, delta / cfg.yawn_enter_delta - 1)
        if self._speech.update(delta, now):
            std = self._speech.deviation
            reason = f"MAR dao động {cfg.talk_window_s:g} giây, độ lệch chuẩn {std:.3f}"
            return self._result(S.TALKING, reason, std / cfg.talk_std_enter - 1)
        if self._yawn.since is not None:
            return unknown("Miệng mở rộng, đang chờ xác nhận")
        return None

    def predict(self, features: FrameFeatures | None, now: float) -> BehaviorResult:
        """Cập nhật mọi luật trước khi chọn kết quả theo thứ tự YAML."""
        if features is None:
            return self._absent(now)
        self._missing.reset()
        base = self.baseline
        if base is None or base.ear <= 0:
            self._gap(now)
            return unknown("Cần hiệu chuẩn với mắt mở tự nhiên")
        yaw = abs(features.yaw - base.yaw)
        pitch = abs(features.pitch - base.pitch)
        ratio = features.ear / base.ear
        delta = features.mar - base.mar
        if (
            not all(map(isfinite, (yaw, pitch, ratio, delta)))
            or ratio < 0
            or features.mar < 0
        ):
            return self.unavailable(now)
        return self._select(yaw, pitch, ratio, delta, features.mouth_smile, now)

    def _select(
        self,
        yaw: float,
        pitch: float,
        ratio: float,
        delta: float,
        smile: float | None,
        now: float,
    ) -> BehaviorResult:
        results = [
            self._orientation(yaw, pitch, now),
            self._drowsy(ratio, now),
            self._mouth(delta, smile, now),
        ]
        matched = {r.state: r for r in results if r is not None}
        for state in self._priority:
            if state in matched:
                return matched[state]
        if S.UNKNOWN in matched:
            return matched[S.UNKNOWN]
        strength = 1 - max(
            yaw / self.cfg.yaw_enter_deg, pitch / self.cfg.pitch_enter_deg
        )
        return self._result(S.FOCUSED, "Mặt hướng về màn hình, mắt mở", strength)
