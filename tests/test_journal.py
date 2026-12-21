"""Nhật ký chỉ ghi khi hành động đổi, báo cáo và CSV dùng dữ liệu giả."""

import csv
import sqlite3
from dataclasses import replace
from unittest.mock import Mock

import numpy as np
import pytest

from focuscam.activity.monitor import ActivityStatus
from focuscam.activity.states import Activity as A
from focuscam.activity.states import AttentionLevel as L
from focuscam.analysis import AnalysisResult
from focuscam.app import FocusCamApp
from focuscam.behavior.monitor import FocusStatus
from focuscam.behavior.states import BehaviorResult
from focuscam.behavior.states import BehaviorState as S
from focuscam.fps import FPSCounter
from focuscam.settings import JournalSettings, Settings
from focuscam.storage.journal import (
    OTHER_PERSON,
    SCHEMA,
    ActivityJournal,
    Company,
    Event,
)
from focuscam.storage.report import (
    describe_company,
    duration_text,
    export_csv,
    summarize,
)

WALL = 1_700_000_000.0


@pytest.fixture
def journal(config: Settings, clock, tmp_path) -> ActivityJournal:
    """Phiên mới trong thư mục tạm, đồng hồ treo tường cố định."""
    cfg = replace(config.journal, path=tmp_path / "log.sqlite", reports_dir=tmp_path)
    return ActivityJournal(cfg, clock, config.activity.level_labels, wall=lambda: WALL)


def feed(journal, config, clock, activity: A, seconds: float, fps: float = 30) -> None:
    """Gửi cùng một nhãn đã làm mượt ở nhịp khung hình cho trước."""
    for _ in range(round(seconds * fps)):
        journal.update(config.activity.result(activity, 0.8), 70.0, clock.now())
        clock.advance(1 / fps)


def rows(journal: ActivityJournal, table: str) -> list[tuple]:
    db = sqlite3.connect(journal._cfg.path)
    try:
        return db.execute(f"SELECT * FROM {table}").fetchall()  # noqa: S608
    finally:
        db.close()


def test_event_only_on_change(journal, config, clock) -> None:
    """90 khung cùng nhãn chỉ thành một dòng, ghi khi nhãn đổi."""
    feed(journal, config, clock, A.WORKING_SCREEN, 3)
    assert rows(journal, "activity_events") == []
    feed(journal, config, clock, A.USING_PHONE, 2)
    events = rows(journal, "activity_events")
    assert len(events) == 1
    session, activity, attention, start, end, duration, conf = events[0]
    assert (activity, attention) == ("WORKING_SCREEN", "FOCUSED")
    assert start == WALL and duration == pytest.approx(3.0)
    assert conf == pytest.approx(0.8)


@pytest.mark.parametrize("fps", [12, 30, 60])
def test_one_sample_per_second(journal, config, clock, fps: float) -> None:
    """Số mẫu không phụ thuộc FPS."""
    feed(journal, config, clock, A.READING, 5, fps)
    samples = rows(journal, "samples")
    assert len(samples) == 5
    assert samples[0][2:] == ("READING", "FOCUSED", 70.0)


def test_pause_and_recent(journal, config, clock) -> None:
    """Tạm dừng đóng sự kiện tại lần thấy cuối; bảng hiện mới nhất trước."""
    feed(journal, config, clock, A.WRITING, 2)
    journal.interrupt()
    clock.advance(30)
    feed(journal, config, clock, A.WRITING, 1)
    recent = journal.recent()
    assert [e.activity for e in recent] == [A.WRITING, A.WRITING]
    assert recent[1].duration == pytest.approx(2 - 1 / 30)
    assert recent[0].start == pytest.approx(WALL + 32)
    for activity in (A.TALKING, A.EATING, A.DRINKING, A.STRETCHING, A.READING):
        feed(journal, config, clock, activity, 1)
    assert len(journal.recent()) == config.journal.panel_events


def test_close_sets_session_end(journal, config, clock) -> None:
    feed(journal, config, clock, A.READING, 4)
    assert journal.close(clock.now()) == journal.session
    journal.close(clock.now())  # gọi lại vẫn an toàn
    [(_, start, end)] = rows(journal, "sessions")
    assert end - start == pytest.approx(4.0)
    assert len(rows(journal, "activity_events")) == 1


def event(level: L, label: str, start: float, end: float) -> Event:
    return Event(A.UNKNOWN, level, label, "#000000", start, end, 0.9)


def test_summary() -> None:
    """Chuỗi xanh nối qua các hành động xanh liền nhau, đứt khi có vàng hoặc nghỉ."""
    events = [
        event(L.FOCUSED, "Làm việc", 0, 600),
        event(L.FOCUSED, "Đọc", 600, 900),
        event(L.DISTRACTED, "Điện thoại", 900, 1020),
        event(L.FOCUSED, "Viết", 1020, 1200),
        event(L.FOCUSED, "Viết", 1300, 2000),  # sau 100 giây tạm dừng
        event(L.DROWSY, "Ngáp", 2000, 2030),
        event(L.DISTRACTED, "Nói", 2030, 2090),
        event(L.DISTRACTED, "Điện thoại", 2090, 2150),
        event(L.DISTRACTED, "Ăn", 2150, 2160),
        event(L.ABSENT, "Vắng", 2160, 2260),
    ]
    report = summarize(events)
    assert report.total_s == 2160
    assert report.longest_focus_s == 900
    assert report.shares[L.FOCUSED] == pytest.approx(1780 / 2160)
    assert report.shares[L.ABSENT] == pytest.approx(100 / 2160)
    assert report.distractions == [("Điện thoại", 180), ("Nói", 60), ("Ngáp", 30)]
    assert summarize([]).total_s == 0


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(45, "45 giây"), (840, "14 phút"), (3900, "1 giờ 5 phút")],
)
def test_duration_text(seconds: float, text: str) -> None:
    assert duration_text(seconds) == text


def test_csv_keeps_vietnamese(tmp_path) -> None:
    rows_in = [event(L.FOCUSED, "Làm việc với màn hình", WALL, WALL + 840)]
    path = export_csv(rows_in, tmp_path, 7)
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    with path.open(encoding="utf-8-sig") as f:
        header, row = list(csv.reader(f))
    assert header[3] == "nhan" and row[3] == "Làm việc với màn hình"
    assert row[5] == "840.0"


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("panel_events", 6),
        ("panel_events", 0),
        ("sample_s", 0),
        ("save_snapshots", "no"),
    ],
)
def test_invalid_journal_settings(config: Settings, key: str, value: object) -> None:
    with pytest.raises(ValueError):
        JournalSettings(**{**config.journal.__dict__, key: value})


def test_app_records_and_reports(config: Settings, clock, tmp_path, caplog) -> None:
    """Vòng lặp chỉ ghi sau hiệu chuẩn, tạm dừng ngắt sự kiện, cuối phiên xuất CSV."""
    cfg = replace(
        config.journal, path=tmp_path / "log.sqlite", reports_dir=tmp_path / "r"
    )
    journal = ActivityJournal(
        cfg, clock, config.activity.level_labels, wall=lambda: WALL
    )

    def result(activity: A, calibrated: bool = True) -> AnalysisResult:
        status = ActivityStatus(
            config.activity.result(activity, 0.9), (), S.FOCUSED, None
        )
        focus = FocusStatus(
            BehaviorResult(S.FOCUSED, 0.9, ["x"]),
            80,
            None,
            None,
            (),
            clock.now(),
            60,
            status,
        )
        baseline = Mock() if calibrated else None
        return AnalysisResult(None, baseline, 1, False, True, False, focus, others=1)

    # Giây 0 đang hiệu chuẩn, 1–3 đọc sách, từ giây 4 dùng điện thoại.
    plan = [result(A.UNKNOWN, calibrated=False)] + [result(A.READING)] * 3
    plan += [result(A.USING_PHONE)]
    analysis, camera, window = Mock(), Mock(), Mock()
    analysis.process.side_effect = lambda frame, now: plan[min(len(plan) - 1, int(now))]
    camera.read.return_value = np.zeros((4, 4, 3), np.uint8)
    keys = iter(["", "", "", "", "p", "", "p", "", "q"])

    def show(*args, **kwargs) -> str:
        clock.advance(1)
        return next(keys)

    window.show.side_effect = show
    app = FocusCamApp(camera, window, FPSCounter(3), clock, analysis, journal)
    with caplog.at_level("INFO"):
        app.run()
    assert [e.activity for e in journal.events] == [
        A.READING,
        A.USING_PHONE,
        A.USING_PHONE,
    ]
    assert journal.events[0].duration == pytest.approx(3.0)
    assert journal.closed and app.journal is None
    assert "Báo cáo phiên" in caplog.text
    assert "Có người khác bên cạnh" in caplog.text
    assert len(list((tmp_path / "r").glob("phien_*.csv"))) == 1
    shown = window.show.call_args_list[2].kwargs["events"]
    assert shown[0].activity == A.READING


def crowd(
    journal, config, clock, others: int, score: float, seconds: int, fps: int = 1
) -> None:
    """Khung đều nhịp với số người khác và điểm cho trước."""
    result = config.activity.result(A.WORKING_SCREEN, 0.8)
    for _ in range(seconds * fps):
        journal.update(result, score, clock.now(), others)
        clock.advance(1 / fps)


def test_company_time_and_context_rows(journal, config, clock) -> None:
    """Mỗi đoạn cùng số người một dòng; điểm tính theo thời gian của từng vế."""
    crowd(journal, config, clock, 0, 80, 10, fps=30)
    crowd(journal, config, clock, 1, 60, 20, fps=30)
    crowd(journal, config, clock, 2, 60, 5, fps=30)
    journal.close(clock.now())
    rows_ = rows(journal, "context_events")
    assert [(r[1], r[4]) for r in rows_] == [(OTHER_PERSON, 1), (OTHER_PERSON, 2)]
    assert [r[3] - r[2] for r in rows_] == [
        pytest.approx(20, abs=0.1),
        pytest.approx(5, abs=0.1),
    ]
    company = journal.company  # Còn đọc được sau khi đóng
    assert company.seconds == pytest.approx(25, abs=0.1)
    assert company.score_with == pytest.approx(60) and company.score_alone == 80


def test_score_is_weighted_by_time(journal, config, clock) -> None:
    """Điểm 80 giữ 1 giây rồi 40 giữ 3 giây là 50; trung bình theo khung ra 53."""
    result = config.activity.result(A.WORKING_SCREEN, 0.8)
    for score, gap in ((80, 1), (40, 3), (40, 0)):
        journal.update(result, score, clock.now(), 1)
        clock.advance(gap)
    assert journal.company.score_with == pytest.approx(50)


def test_unknown_does_not_count_towards_scores(journal, config, clock) -> None:
    """UNKNOWN có mức ABSENT: tính giờ có người nhưng không tính điểm."""
    unknown = config.activity.result(A.UNKNOWN, 0.5)
    assert unknown.attention == L.ABSENT
    for _ in range(3):
        journal.update(unknown, 0, clock.now(), 1)
        clock.advance(1)
    company = journal.company
    assert company.seconds == pytest.approx(2)
    assert company.score_with is None


def test_company_counts_absent_time_but_not_its_score(journal, config, clock) -> None:
    """Người dùng đi vắng còn người khác: tính giờ có người, không tính điểm."""
    crowd(journal, config, clock, 1, 60, 10)
    gone = config.activity.result(A.ABSENT, 0.9)
    for _ in range(10):
        journal.update(gone, 0, clock.now(), 1)
        clock.advance(1)
    journal.update(gone, 0, clock.now(), 1)
    company = journal.company
    assert company.seconds == pytest.approx(20)
    assert company.score_with == pytest.approx(60) and company.score_alone is None


def test_interrupt_closes_stretch_and_skips_pause(journal, config, clock) -> None:
    """Tạm dừng đóng đoạn đang mở và khoảng dừng không được cộng."""
    crowd(journal, config, clock, 1, 70, 5)
    journal.interrupt()
    assert len(rows(journal, "context_events")) == 1
    clock.advance(60)
    crowd(journal, config, clock, 1, 70, 3)
    assert journal.company.seconds == pytest.approx(4 + 2)
    journal.close(clock.now())
    assert len(rows(journal, "context_events")) == 2


def test_context_row_does_not_commit_per_frame(journal, config, clock) -> None:
    """Số người nhấp nháy từng khung không thêm lần ghi đĩa nào."""
    crowd(journal, config, clock, 0, 70, 1)
    commits = 0
    real = journal._db

    class Counting:
        def __getattr__(self, name):
            return getattr(real, name)

        def commit(self) -> None:
            nonlocal commits
            commits += 1
            real.commit()

    journal._db = Counting()
    result = config.activity.result(A.WORKING_SCREEN, 0.8)
    for i in range(20):  # Cùng một giây, nên chỉ có khung đầu ghi mẫu
        journal.update(result, 70, clock.now() - 0.9 + i / 100, i % 2)
    assert commits == 0
    journal._db = real


OLD_TABLES = ("sessions", "activity_events", "samples")


def test_old_database_without_context_table(config, clock, tmp_path) -> None:
    """Cơ sở dữ liệu tạo bằng SCHEMA cũ vẫn dùng tiếp, dữ liệu cũ còn nguyên."""
    path = tmp_path / "old.sqlite"
    old = SCHEMA.split("CREATE TABLE IF NOT EXISTS context_events")[0]
    db = sqlite3.connect(path)
    db.executescript(old)
    db.execute("INSERT INTO sessions(start) VALUES (5)")
    db.execute(
        "INSERT INTO activity_events VALUES (1, 'READING', 'FOCUSED', 1, 3, 2, .9)"
    )
    db.execute("INSERT INTO samples VALUES (1, 2, 'READING', 'FOCUSED', 70)")
    db.commit()
    before = {t: db.execute(f"SELECT * FROM {t}").fetchall() for t in OLD_TABLES}
    db.close()
    cfg = replace(config.journal, path=path, reports_dir=tmp_path)
    fresh = ActivityJournal(cfg, clock, config.activity.level_labels, wall=lambda: WALL)
    crowd(fresh, config, clock, 1, 70, 3)
    fresh.close(clock.now())
    assert {t: rows(fresh, t)[:1] for t in OLD_TABLES} == {
        t: v[:1] for t, v in before.items()
    }
    assert len(rows(fresh, "context_events")) == 1


def test_describe_company() -> None:
    """Không có người khác thì không in; thiếu một vế thì ghi chưa có."""
    assert describe_company(Company(0, None, 80)) is None
    assert describe_company(Company(0.4, 70, 80)) is None  # Làm tròn còn 0 giây
    assert describe_company(Company(720, 71.2, 77.6)) == (
        "  Có người khác bên cạnh: 12 phút · điểm 71 khi có người, 78 khi một mình"
    )
    assert describe_company(Company(30, None, None)) == (
        "  Có người khác bên cạnh: 30 giây ·"
        " điểm chưa có khi có người, chưa có khi một mình"
    )
