"""Đo nhịp tay và các chu kỳ đưa tay lên miệng, đóng mở hàm."""

from collections import deque
from math import dist, sqrt

from ..detectors.observations import Point, Scene
from ..intervals import TimeWindow
from .config import ActivitySettings
from .geometry import Contacts


class HandMotion:
    """Chọn tay thấp, theo tâm gần nhất và tính vận tốc theo giây."""

    def __init__(self, cfg: ActivitySettings) -> None:
        self.cfg = cfg
        self._previous: tuple[float, Point] | None = None
        self._speeds = TimeWindow[float](cfg.writing_window_s)
        self.writing = False
        self.speed = 0.0

    def update(self, scene: Scene, now: float) -> None:
        """Không coi mốc tay lưu đệm là một lần quan sát mới."""
        t = scene.hands_at if scene.hands_at is not None else now
        if self._previous and t == self._previous[0]:
            return
        centers = [hand.center for hand in scene.hands]
        prev = self._previous
        self.writing = False
        self.speed = 0.0
        if not centers or not prev or not 0 < t - prev[0] <= self.cfg.motion_gap_s:
            self._speeds.clear()
            self._previous = (t, max(centers, key=lambda p: p[1])) if centers else None
            return
        start, old = prev
        low = [p for p in centers if p[1] >= self.cfg.low_hand_y]
        point = min(low or centers, key=lambda p: dist(old, p))
        self._previous = t, point
        self.speed = dist(point, old) / (t - start)
        if min(old[1], point[1]) < self.cfg.low_hand_y:
            self._speeds.clear()
            return
        self._speeds.push(start, self.speed)
        self.writing = self._steady(t)

    def _steady(self, now: float) -> bool:
        spans = self._speeds.spans(now)
        total = sum(s.duration for s in spans)
        if total < self.cfg.writing_window_s:
            return False
        mean = sum(s.value * s.duration for s in spans) / total
        if not self.cfg.writing_min_speed <= mean <= self.cfg.writing_max_speed:
            return False
        variance = sum((s.value - mean) ** 2 * s.duration for s in spans) / total
        return sqrt(variance) / mean <= self.cfg.writing_max_cv


class EatingMotion:
    """Kết hợp chu kỳ nhai với thức ăn hoặc động tác tay lặp lại."""

    def __init__(self, cfg: ActivitySettings) -> None:
        self.cfg = cfg
        self._visits: deque[float] = deque()
        self._chews: deque[float] = deque()
        self._near = False
        self._open = False
        self._food_at: float | None = None

    @staticmethod
    def _record(
        events: deque[float], now: float, trigger: bool, gap: float, window: float
    ) -> None:
        while events and events[0] <= now - window:
            events.popleft()
        if trigger and (not events or now - events[-1] >= gap):
            events.append(now)

    def update(self, cue: Contacts, delta: float | None, now: float) -> bool:
        """Chỉ đếm khi miệng khép lại, tránh đếm lặp theo số khung."""
        cfg = self.cfg
        if delta is None or cue.drink:
            self._visits.clear()
            self._chews.clear()
            self._open = self._near = False
            self._food_at = None
            return False
        if cue.food >= cfg.min_confidence:
            self._food_at = now
        self._record(
            self._visits,
            now,
            cue.mouth and not self._near,
            cfg.visit_gap_s,
            cfg.eating_memory_s,
        )
        self._near = cue.mouth
        closed = self._open and delta < cfg.chew_release_delta
        self._open = (self._open or delta > cfg.chew_delta) and not closed
        self._record(self._chews, now, closed, cfg.chew_min_cycle_s, cfg.chew_window_s)
        food = self._food_at is not None and now - self._food_at <= cfg.eating_memory_s
        feeding = food or len(self._visits) >= cfg.mouth_visits
        return feeding and len(self._chews) >= cfg.chew_cycles
