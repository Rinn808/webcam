"""Ghi một dòng khi hành động đổi sau làm mượt, và một mẫu mỗi giây."""

import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..activity.states import Activity, ActivityResult, AttentionLevel
from ..alerts.engine import AlertRecord
from ..clock import Clock
from ..settings import JournalSettings
from ..vision.observer import Observation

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
CREATE TABLE IF NOT EXISTS context_events(
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    context TEXT NOT NULL, start_ts REAL NOT NULL, end_ts REAL NOT NULL,
    others INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ai_suggestions(
    session_id INTEGER NOT NULL REFERENCES sessions(id), ts REAL NOT NULL,
    rule TEXT, activity TEXT NOT NULL, confidence REAL NOT NULL,
    description TEXT NOT NULL, evidence TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS returns(
    session_id INTEGER NOT NULL REFERENCES sessions(id), ts REAL NOT NULL,
    away_s REAL NOT NULL, app TEXT, app_s REAL, refocus_s REAL);
"""
OTHER_PERSON = "OTHER_PERSON_PRESENT"


def forget_apps(path: Path) -> int:
    """Xóa tên và thời gian dùng ứng dụng, trả số dòng đã xóa."""
    if not path.exists():
        return 0
    db = sqlite3.connect(path)
    try:
        # Không có dòng này thì tên cũ còn nằm trong phần trống của tệp.
        db.execute("PRAGMA secure_delete = ON")
        db.executescript(SCHEMA)  # Tệp cũ chưa có bảng returns
        count = db.execute(
            "UPDATE returns SET app = NULL, app_s = NULL WHERE app IS NOT NULL"
        ).rowcount
        db.commit()
        return count
    finally:
        db.close()


@dataclass(eq=False)
class Return:
    """Một lần quay lại. refocus_s chỉ có khi sau đó tập trung liên tục đủ lâu."""

    at: float
    away_s: float
    app: str | None
    app_s: float | None
    refocus_s: float | None = None


@dataclass(frozen=True)
class Company:
    """Thời gian có người khác trong khung và điểm trung bình theo thời gian."""

    seconds: float
    score_with: float | None  # Chỉ tính lúc người dùng có mặt
    score_alone: float | None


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
        self._return_rows: dict[Return, int] = {}
        self.closed = False
        # Lần cập nhật trước: ts, others, điểm, người dùng có mặt
        self._last: tuple[float, int, float, bool] | None = None
        self._stretch: tuple[int, float, float] | None = None  # others, start, end
        self._company_s = 0.0
        self._present_s = [0.0, 0.0]  # Chỉ lúc có mặt: [một mình, có người]
        self._score_s = [0.0, 0.0]  # Tổng điểm × giây, cùng thứ tự

    @property
    def company(self) -> Company:
        """Còn đọc được sau khi đóng phiên."""
        alone, with_ = (
            total / seconds if seconds else None
            for total, seconds in zip(self._score_s, self._present_s, strict=True)
        )
        return Company(self._company_s, with_, alone)

    def _insert(self, sql: str, values: tuple[object, ...]) -> int:
        row = self._db.execute(sql, values).lastrowid
        assert row is not None
        return row

    def update(
        self, result: ActivityResult, score: float, now: float, others: int = 0
    ) -> bool:
        """Trả True khi bắt đầu một sự kiện mới."""
        ts = self._offset + now
        self._count_company(ts, others, score, result.attention)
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

    def _count_company(
        self, ts: float, others: int, score: float, attention: AttentionLevel
    ) -> None:
        """Khoảng giữa hai lần cập nhật thuộc về giá trị của lần trước."""
        if self._last is not None:
            last_ts, was, was_score, was_present = self._last
            seconds = ts - last_ts
            self._company_s += seconds if was else 0.0
            if was_present:
                self._present_s[was > 0] += seconds
                self._score_s[was > 0] += was_score * seconds
        self._last = (ts, others, score, attention != AttentionLevel.ABSENT)
        if self._stretch is not None and self._stretch[0] != others:
            self._close_stretch(ts)
        if others > 0:
            first = self._stretch[1] if self._stretch else ts
            self._stretch = (others, first, ts)

    def _close_stretch(self, end: float | None = None) -> None:
        # Không commit ở đây: số người nhấp nháy từng khung, đã có commit mỗi giây.
        if self._stretch is None:
            return
        others, start, last = self._stretch
        self._stretch = None
        self._db.execute(
            "INSERT INTO context_events VALUES (?, ?, ?, ?, ?)",
            (self.session, OTHER_PERSON, start, last if end is None else end, others),
        )

    def interrupt(self) -> None:
        """Tạm dừng hoặc hiệu chuẩn lại: đóng sự kiện tại lần thấy cuối."""
        self._last = None
        self._close_stretch()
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

    def save_return(self, back: Return) -> None:
        """Ghi lúc quay lại, cập nhật khi đã tập trung ổn định."""
        row = self._return_rows.get(back)
        if row is None:
            self._return_rows[back] = self._insert(
                "INSERT INTO returns VALUES (?, ?, ?, ?, ?, ?)",
                (
                    self.session,
                    self._offset + back.at,
                    back.away_s,
                    back.app,
                    back.app_s,
                    back.refocus_s,
                ),
            )
        else:
            self._db.execute(
                "UPDATE returns SET refocus_s = ? WHERE rowid = ?",
                (back.refocus_s, row),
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

    def save_suggestion(
        self, seen: Observation, ts: float, rule: Activity | None
    ) -> None:
        """Nhãn gợi ý của AI cạnh nhãn của luật tại lúc chụp, không có ảnh."""
        self._db.execute(
            "INSERT INTO ai_suggestions VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                self.session,
                self._offset + ts,
                rule,
                seen.activity,
                seen.confidence,
                seen.description,
                ", ".join(seen.evidence),
            ),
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
                self._close_stretch()
                self._close()
                self._db.execute(
                    "UPDATE sessions SET end = ? WHERE id = ?",
                    (self._offset + now, self.session),
                )
                self._db.commit()
            finally:
                self._db.close()
        return self.session
