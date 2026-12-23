"""Chạy lại bộ luật trên số đo đã ghi, không cần camera, model hay cửa sổ."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path

from .behavior.monitor import BehaviorMonitor, FocusStatus
from .clock import Clock
from .settings import Settings
from .storage.journal import ActivityJournal, Company, Event
from .storage.recording import Entry, Recording
from .storage.report import (
    clock_text,
    describe,
    describe_company,
    duration_text,
    summarize,
)


@dataclass
class ReplayClock:
    """Đồng hồ đi theo mốc thời gian trong tệp ghi."""

    seconds: float = 0.0

    def now(self) -> float:
        """Mốc của khung đang phát."""
        return self.seconds


MonitorFactory = Callable[[Settings, Clock], BehaviorMonitor]


def play(
    recording: Recording, config: Settings, build_monitor: MonitorFactory
) -> Iterator[tuple[Entry | None, FocusStatus | None]]:
    """Từng khung kèm kết quả của luật hiện tại; (None, None) là lúc tạm dừng."""
    clock = ReplayClock()
    monitor = build_monitor(config, clock)
    for entry in recording.entries:
        if entry is None:
            monitor.interrupt()
            yield None, None
            continue
        clock.seconds = entry.now
        yield (
            entry,
            monitor.update(
                entry.features,
                entry.now,
                entry.face_present,
                entry.baseline,
                entry.scene,
                False,  # Tệp ghi không có vị trí người khác nên không biết có mặt
                entry.conditions,
            ),
        )


def replay(
    recording: Recording, config: Settings, build_monitor: MonitorFactory
) -> tuple[list[Event], Company]:
    """Trả chuỗi hành động và thời gian có người khác; SQLite gốc không bị đụng tới."""
    # shortcut: không chạy cảnh báo, nên đoạn vắng trên 5 phút vẫn được tính;
    # thêm AlertEngine với kênh rỗng khi cần gỡ lỗi luật báo.
    clock = ReplayClock()
    journal = ActivityJournal(
        replace(config.journal, path=Path(":memory:")),
        clock,
        config.activity.level_labels,
        wall=lambda: recording.wall_offset + clock.now(),
    )
    for entry, focus in play(recording, config, build_monitor):
        if entry is None or focus is None:
            journal.interrupt()
            continue
        clock.seconds = entry.now
        if entry.baseline is None or focus.activity is None:
            journal.interrupt()
        else:
            journal.update(focus.activity.result, focus.score, entry.now, entry.others)
    journal.close(clock.now())
    return journal.events, journal.company


def describe_replay(events: list[Event], company: Company, config: Settings) -> str:
    """Dòng thời gian từng hành động rồi đến báo cáo tổng hợp."""
    if not events:
        return "Tệp ghi không có đoạn nào sau khi hiệu chuẩn."
    lines = [
        f"{clock_text(e.start, seconds=True)}  {e.activity:<15}"
        f"{duration_text(e.duration):>9}  {e.label}"
        for e in events
    ]
    report = describe(summarize(events), "phát lại", config.activity.level_labels)
    extra = describe_company(company)
    return "\n".join([*lines, "", report, *([extra] if extra else [])])
