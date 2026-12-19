"""Đếm thời lượng từng điều kiện và quyết định khi nào báo, ở mức nào."""

from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from math import inf
from typing import Protocol

from ..activity.states import ActivityResult, AttentionLevel
from ..voice.lines import LinePicker
from .config import AlertRule, AlertSettings
from .notifiers import BaseNotifier

HOUR = 3600.0


class ActivityObserver(Protocol):
    """Nhận kết quả mỗi khung hình; None nghĩa là mất dữ liệu hoặc tạm dừng."""

    def update(self, result: ActivityResult | None, now: float) -> None:
        """Nhận hành động của khung vừa phân tích."""
        ...


@dataclass(eq=False)
class AlertRecord:
    """Một lần báo. response_s chỉ có khi lúc báo người dùng chưa ở mức xanh."""

    rule: str
    level: int  # Mức đã dùng, 1 là nhẹ nhất
    start: float
    acknowledged: bool = False
    response_s: float | None = None


@dataclass
class _Track:
    since: float | None = None  # Đầu đợt đang diễn ra
    total: float = 0.0  # Dùng cho mode total
    fired: int = 0  # Số lần đã báo trong đợt, quyết định mức kế tiếp
    next_at: float = -inf  # Hết cooldown


class AlertEngine:
    """Observer của pipeline. Không biết gì về camera, SQLite hay giao diện."""

    def __init__(
        self,
        config: AlertSettings,
        notifiers: Mapping[str, BaseNotifier],
        lines: LinePicker,
        local_time: Callable[[], datetime] = datetime.now,
        on_record: Callable[[AlertRecord], None] | None = None,
    ) -> None:
        missing = {c for r in config.rules for lv in r.levels for c in lv} - set(
            notifiers
        )
        if missing:
            raise ValueError(f"Thiếu kênh báo {sorted(missing)}")
        self.cfg = config
        self.labels = {r.name: r.label for r in config.rules}
        self._notifiers = notifiers
        self._lines = lines
        self._local = local_time
        self.on_record = on_record or (lambda record: None)
        self._tracks = {r.name: _Track() for r in config.rules}
        self._last: float | None = None
        self._green = False
        self._recent: deque[float] = deque()
        self._waiting: list[AlertRecord] = []
        self.records: list[AlertRecord] = []
        self.snoozed_until = -inf
        self.dnd = False
        self.paused = False

    def update(self, result: ActivityResult | None, now: float) -> None:
        """Gọi mỗi khung hình; thời lượng tính theo đồng hồ, không theo FPS."""
        dt = 0.0 if self._last is None else now - self._last
        self._last = None if result is None else now
        if result is None:
            # Khoảng trống cắt các đợt liên tục; mode missing vẫn đếm tiếp.
            for rule in self.cfg.rules:
                if rule.mode == "continuous":
                    self._end(rule, self._tracks[rule.name])
            return
        self._green = result.attention == AttentionLevel.FOCUSED
        if self._green:
            self._resolve(now)
        for rule in self.cfg.rules:
            self._check(rule, self._tracks[rule.name], rule.matches(result), dt, now)

    def snooze(self, now: float) -> None:
        """Phím S: hoãn mọi cảnh báo và tắt tiếng đang phát."""
        self.snoozed_until = now + self.cfg.snooze_s
        self._cancel()
        self._status("snoozed")

    def toggle_dnd(self) -> None:
        """Phím D: bật hoặc tắt Không làm phiền."""
        self.dnd = not self.dnd
        if self.dnd:
            self._cancel()
        self._status("dnd_on" if self.dnd else "dnd_off")

    def _check(
        self, rule: AlertRule, track: _Track, hit: bool, dt: float, now: float
    ) -> None:
        if rule.mode == "total":
            track.total += dt if hit else 0.0
            elapsed = track.total
        else:
            active = hit if rule.mode == "continuous" else not hit
            if not active:
                self._end(rule, track)
                return
            if track.since is None:
                track.since = now
            elapsed = now - track.since
        if elapsed < rule.after_s or now < track.next_at:
            return
        if track.fired >= rule.max_repeats or (not rule.pause and self._muted(now)):
            return
        self._fire(rule, track, now, elapsed)

    def _fire(self, rule: AlertRule, track: _Track, now: float, elapsed: float) -> None:
        step = min(track.fired, len(rule.levels) - 1)
        minutes = max(1, round(elapsed / 60))
        line = self._lines.pick(
            rule.name, track.fired > 0, self._local(), minutes, rule.urgent
        )
        for channel in rule.levels[step]:
            self._notifiers[channel].send_line(line)
        record = AlertRecord(rule.name, step + 1, now)
        if not self._green:
            self._waiting.append(record)
        self.records.append(record)
        self.on_record(record)
        track.next_at = now + rule.cooldown_s
        if rule.mode == "total":
            track.total = 0.0
        else:
            track.fired += 1
        if rule.pause:
            self.paused = True
        else:
            self._recent.append(now)

    def _end(self, rule: AlertRule, track: _Track) -> None:
        track.since, track.fired = None, 0
        if rule.pause:
            self.paused = False

    def _resolve(self, now: float) -> None:
        if not self._waiting:
            return
        for record in self._waiting:
            record.acknowledged = True
            record.response_s = now - record.start
            self.on_record(record)
        self._waiting.clear()
        self._cancel()

    def _muted(self, now: float) -> bool:
        if self.dnd or now < self.snoozed_until:
            return True
        while self._recent and now - self._recent[0] >= HOUR:
            self._recent.popleft()
        return len(self._recent) >= self.cfg.max_per_hour or self.cfg.quiet(
            self._local()
        )

    def _cancel(self) -> None:
        for notifier in self._notifiers.values():
            notifier.cancel()

    def _status(self, key: str) -> None:
        overlay = self._notifiers.get("overlay")
        if overlay is not None:
            overlay.send(self.cfg.status[key])
