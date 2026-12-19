"""Ghi một dòng khi hành động đổi sau làm mượt, và một mẫu mỗi giây."""

import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass

from ..activity.states import Activity, ActivityResult, AttentionLevel
from ..alerts.engine import AlertRecord
from ..clock import Clock
from ..settings import JournalSettings

# Thời gian lưu dạng epoch giây để đọc lại bằng bất kỳ công cụ nào.
SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(
    id INTEGER PRIMARY KEY, start REAL NOT NULL, end REAL);
CREATE TABLE IF NOT EXISTS activity_events(
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    activity TEXT NOT NULL, attention TEXT NOT NULL,
    start_ts REAL NOT NULL, end_ts REAL NOT NULL,
    duration_s REAL NOT NULL, avg_confidence REAL NOT NULL);
CREATE TABLE IF NOT EXISTS samples(
    session_id INTEGER NOT NULL REFERENCES sessions(id), ts REAL NOT NULL,
    activity TEXT NOT NULL, attention TEXT NOT NULL, focus_score REAL NOT NULL);
CREATE TABLE IF NOT EXISTS alerts(
    session_id INTEGER NOT NULL REFERENCES sessions(id), ts REAL NOT NULL,
    rule TEXT NOT NULL, level INTEGER NOT NULL,
    acknowledged INTEGER NOT NULL, response_time_s REAL);
CREATE TABLE IF NOT EXISTS transcripts(
    session_id INTEGER NOT NULL REFERENCES sessions(id), ts REAL NOT NULL,
    mode TEXT NOT NULL, text TEXT NOT NULL, confidence REAL NOT NULL);
"""


@dataclass(frozen=True)
class Event:
    """Một đoạn liên tục của cùng một hành động, thời gian theo đồng hồ treo tường."""

    activity: Activity
    attention: AttentionLevel
    label: str
    color: str
    start: float
    end: float
    confidence: float

    @property
    def duration(self) -> float:
        """Độ dài đoạn, giây."""
        return self.end - self.start


@dataclass
class _Open:
    result: ActivityResult
    start: float
    end: float
    total: float = 0.0
    count: int = 0

    def event(self, end: float | None = None) -> Event:
        r = self.result
        return Event(
            r.activity,
            r.attention,
            r.label,
            r.color,
            self.start,
            self.end if end is None else end,
            self.total / max(1, self.count),
        )


class ActivityJournal:
    """Chỉ ghi số liệu tổng hợp, không ghi ảnh hay mốc khuôn mặt."""

    def __init__(
        self,
        config: JournalSettings,
        clock: Clock,
        levels: dict[AttentionLevel, str],
        wall: Callable[[], float] = time.time,
    ) -> None:
        self._cfg = config
        self.levels = levels
        self.reports_dir = config.reports_dir
        self._offset = wall() - clock.now()
        config.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(config.path)
        self._db.executescript(SCHEMA)
        start = self._offset + clock.now()
        self.session = self._insert("INSERT INTO sessions(start) VALUES (?)", (start,))
        self._db.commit()
        self._open: _Open | None = None
        self.events: list[Event] = []  # Sự kiện đã đóng, dùng cho báo cáo cuối phiên
        self._next_sample: float | None = None
        self._alert_rows: dict[AlertRecord, int] = {}
        self.closed = False

    def _insert(self, sql: str, values: tuple[object, ...]) -> int:
        row = self._db.execute(sql, values).lastrowid
        assert row is not None
        return row

    def update(self, result: ActivityResult, score: float, now: float) -> bool:
        """Trả True khi bắt đầu một sự kiện mới."""
        ts = self._offset + now
        changed = self._open is None or self._open.result.activity != result.activity
        if changed:
            self._close(end=ts)
            self._open = _Open(result, ts, ts)
        assert self._open is not None
        self._open.end = ts
        self._open.total += result.confidence
        self._open.count += 1
        if self._next_sample is None or now >= self._next_sample:
            self._db.execute(
                "INSERT INTO samples VALUES (?, ?, ?, ?, ?)",
                (self.session, ts, result.activity, result.attention, score),
            )
            self._db.commit()
            step = self._cfg.sample_s
            due = (self._next_sample or now) + step
            self._next_sample = due if due > now else now + step
        return changed

    def interrupt(self) -> None:
        """Tạm dừng hoặc hiệu chuẩn lại: đóng sự kiện tại lần thấy cuối."""
        self._close()
        self._next_sample = None

    def _close(self, end: float | None = None) -> None:
        if self._open is None:
            return
        event = self._open.event(end)
        self._open = None
        self._db.execute(
            "INSERT INTO activity_events VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                self.session,
                event.activity,
                event.attention,
                event.start,
                event.end,
                event.duration,
                event.confidence,
            ),
        )
        self._db.commit()
        self.events.append(event)

    def save_alert(self, record: AlertRecord) -> None:
        """Ghi lúc báo, cập nhật lại khi người dùng quay về mức xanh."""
        values = (int(record.acknowledged), record.response_s)
        row = self._alert_rows.get(record)
        if row is None:
            self._alert_rows[record] = self._insert(
                "INSERT INTO alerts VALUES (?, ?, ?, ?, ?, ?)",
                (
                    self.session,
                    self._offset + record.start,
                    record.rule,
                    record.level,
                    *values,
                ),
            )
        else:
            self._db.execute(
                "UPDATE alerts SET acknowledged = ?, response_time_s = ?"
                " WHERE rowid = ?",
                (*values, row),
            )
        self._db.commit()

    def save_transcript(
        self, ts: float, mode: str, text: str, confidence: float
    ) -> None:
        """Chỉ được gọi khi người dùng bật speech.save_transcripts."""
        self._db.execute(
            "INSERT INTO transcripts VALUES (?, ?, ?, ?, ?)",
            (self.session, self._offset + ts, mode, text, confidence),
        )
        self._db.commit()

    def recent(self) -> list[Event]:
        """Các sự kiện mới nhất trước, gồm cả sự kiện đang diễn ra."""
        events = self.events[-self._cfg.panel_events :]
        if self._open is not None:
            events.append(self._open.event())
        return events[::-1][: self._cfg.panel_events]

    def close(self, now: float) -> int:
        """Đóng sự kiện cuối và phiên; gọi lại nhiều lần vẫn an toàn."""
        if not self.closed:
            self.closed = True
            try:
                self._close()
                self._db.execute(
                    "UPDATE sessions SET end = ? WHERE id = ?",
                    (self._offset + now, self.session),
                )
                self._db.commit()
            finally:
                self._db.close()
        return self.session
