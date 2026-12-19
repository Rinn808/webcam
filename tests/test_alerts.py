"""Cảnh báo dùng thời gian giả và kênh giả, không cần camera hay loa."""

import shutil
import sqlite3
import subprocess
from contextlib import closing
from dataclasses import replace
from datetime import datetime
from unittest.mock import Mock

import pytest
from conftest import FakeClock, FakePlayer

from focuscam.activity.states import Activity as A
from focuscam.activity.states import ActivityResult
from focuscam.activity.states import AttentionLevel as L
from focuscam.alerts.config import ALERTS_PATH, CHANNELS, AlertSettings, load_alerts
from focuscam.alerts.engine import AlertEngine, AlertRecord
from focuscam.alerts.notifiers import (
    BaseNotifier,
    OverlayNotifier,
    SoundNotifier,
)
from focuscam.platform.macos import OsascriptNotifier, SayVoice
from focuscam.settings import Settings, SettingsError
from focuscam.storage.journal import ActivityJournal
from focuscam.storage.report import describe_alerts
from focuscam.voice.lines import LinePicker, load_lines


class FakeNotifier(BaseNotifier):
    """Ghi lại để kiểm thử, không phát gì ra ngoài."""

    def __init__(self) -> None:
        self.sent: list[str] = []
        self.cancelled = 0

    def send(self, message: str) -> None:
        """Nhớ câu nhắc."""
        self.sent.append(message)

    def cancel(self) -> None:
        """Đếm số lần thu hồi."""
        self.cancelled += 1


TRICKY = "Đừng \"quên\" 'uống' nước & $(rm -rf ~) `id` \\ -v ; nhé"


def seen(activity: A, attention: L) -> ActivityResult:
    return ActivityResult(activity, attention, 0.9, ["thử"], str(activity), "#fff")


SCREEN = seen(A.WORKING_SCREEN, L.FOCUSED)
READ = seen(A.READING, L.FOCUSED)
AWAY = seen(A.LOOKING_AWAY, L.DISTRACTED)
DRINK = seen(A.DRINKING, L.DISTRACTED)
GONE = seen(A.ABSENT, L.ABSENT)


def quiet(text: str):
    start, end = (datetime.strptime(t, "%H:%M").time() for t in text.split("-"))
    return ((start, end),)


@pytest.fixture
def rules() -> AlertSettings:
    return load_alerts()


def picker(rules: AlertSettings) -> LinePicker:
    return LinePicker(load_lines(r.name for r in rules.rules))


class Engine:
    """Engine kèm bốn kênh giả và giờ địa phương chỉnh được."""

    def __init__(self, rules: AlertSettings, **changes: object) -> None:
        self.local = datetime(2026, 1, 5, 10, 0)
        self.ch = {name: FakeNotifier() for name in CHANNELS}
        self.saved: list[AlertRecord] = []
        self.engine = AlertEngine(
            replace(rules, **changes),
            self.ch,
            picker(rules),
            lambda: self.local,
            self.saved.append,
        )

    def feed(self, result, start: float, end: float, step: float = 1.0) -> None:
        """Gửi cùng kết quả từ start đến end, gồm cả hai đầu."""
        for i in range(round((end - start) / step) + 1):
            self.engine.update(result, start + i * step)

    def fired(self, rule: str | None = None) -> list[AlertRecord]:
        return [r for r in self.engine.records if rule in (None, r.rule)]


@pytest.mark.parametrize("step", [1.0, 0.05])
def test_fires_on_time_not_before(rules: AlertSettings, step: float) -> None:
    """Mất tập trung 60 giây mới báo, ở cả 1 và 20 khung hình mỗi giây."""
    e = Engine(rules)
    e.feed(AWAY, 0, 60 - step, step)
    assert e.fired() == [] and e.ch["overlay"].sent == []
    e.engine.update(AWAY, 60)
    assert [r.rule for r in e.fired()] == ["distracted_long"]
    message = e.ch["notify"].sent[0]
    assert e.ch["overlay"].sent == [message] and e.ch["sound"].sent == []


def test_cooldown_escalation_and_max_repeats(rules: AlertSettings) -> None:
    """Còn mất tập trung thì sau cooldown báo mạnh hơn, tối đa max_repeats lần."""
    e = Engine(rules)
    e.feed(AWAY, 0, 600)
    records = e.fired("distracted_long")
    assert [(r.start, r.level) for r in records] == [(60, 1), (180, 2), (300, 3)]
    assert len(e.ch["sound"].sent) == 2 and len(e.ch["voice"].sent) == 1


def test_green_cancels_measures_response_and_resets_level(
    rules: AlertSettings,
) -> None:
    """Quay lại xanh: tắt banner và tiếng, ghi thời gian phản hồi, hạ mức về 1."""
    e = Engine(rules)
    e.feed(AWAY, 0, 60)
    e.engine.update(SCREEN, 67)
    first = e.fired()[0]
    assert first.acknowledged and first.response_s == pytest.approx(7)
    assert e.saved == [first, first]  # Ghi lúc báo và lúc phản hồi
    assert all(ch.cancelled == 1 for ch in e.ch.values())
    e.feed(AWAY, 70, 200)
    assert [(r.start, r.level) for r in e.fired()[1:]] == [(180, 1)]


def test_reminders_have_no_response_time(rules: AlertSettings) -> None:
    """Nhắc nghỉ mắt lúc đang xanh: không chờ phản hồi, không bị hủy."""
    e = Engine(rules)
    e.feed(SCREEN, 0, 1200, 10)
    (record,) = e.fired()
    assert record.rule == "eye_break_20_20_20" and record.response_s is None
    assert e.ch["overlay"].cancelled == 0


def test_hourly_limit(rules: AlertSettings) -> None:
    """Đã đủ số lần trong một giờ thì chờ lần cũ nhất ra khỏi cửa sổ."""
    e = Engine(rules, max_per_hour=1)
    e.feed(AWAY, 0, 3600, 10)
    assert len(e.fired()) == 1
    e.feed(AWAY, 3610, 3700, 10)
    assert len(e.fired()) == 2 and e.fired()[1].start == 3660


def test_snooze_and_do_not_disturb(rules: AlertSettings) -> None:
    """S hoãn 10 phút; D chặn đến khi tắt; cả hai hiện câu trạng thái."""
    e = Engine(rules)
    e.engine.snooze(0)
    assert e.ch["overlay"].sent == [rules.status["snoozed"]]
    e.feed(AWAY, 0, 599)
    assert e.fired() == []
    e.engine.update(AWAY, 600)
    assert len(e.fired()) == 1

    e = Engine(rules)
    e.engine.toggle_dnd()
    e.feed(AWAY, 0, 300)
    assert e.fired() == [] and e.engine.dnd
    e.engine.toggle_dnd()
    e.engine.update(AWAY, 301)
    assert len(e.fired()) == 1
    status = e.ch["overlay"].sent[:2]
    assert status == [rules.status["dnd_on"], rules.status["dnd_off"]]


def test_quiet_hours_across_midnight(rules: AlertSettings) -> None:
    e = Engine(rules, quiet_hours=quiet("22:00-07:00"))
    for hour, minute in ((23, 30), (6, 59)):
        e.local = datetime(2026, 1, 5, hour, minute)
        e.feed(AWAY, 0, 100)
        assert e.fired() == []
        e.engine.update(None, 101)
    e.local = datetime(2026, 1, 5, 7, 0)
    e.feed(AWAY, 200, 260)
    assert len(e.fired()) == 1
    noon = replace(rules, quiet_hours=quiet("12:00-13:00"))
    assert noon.quiet(datetime(2026, 1, 5, 12, 30))
    assert not noon.quiet(datetime(2026, 1, 5, 13, 0))


def test_absent_pause_and_resume(rules: AlertSettings) -> None:
    """Vắng 5 phút thì tạm dừng phiên, kể cả khi bật Không làm phiền."""
    e = Engine(rules)
    e.engine.toggle_dnd()
    e.feed(GONE, 0, 299)
    assert not e.engine.paused
    e.engine.update(GONE, 300)
    assert e.engine.paused and e.fired()[0].rule == "absent_pause"
    e.feed(GONE, 301, 399)
    assert len(e.fired()) == 1
    e.engine.update(SCREEN, 400)
    assert not e.engine.paused
    assert e.fired()[0].response_s == pytest.approx(100)


def test_total_mode_skips_other_states_and_gaps(rules: AlertSettings) -> None:
    """Nghỉ mắt cộng dồn giờ nhìn màn hình; đọc sách và khoảng trống không tính."""
    e = Engine(rules)
    e.feed(SCREEN, 0, 600)
    e.feed(READ, 601, 900)
    e.engine.update(None, 901)
    e.feed(SCREEN, 2000, 2599)
    assert e.fired() == []
    e.engine.update(SCREEN, 2600)
    assert [r.rule for r in e.fired()] == ["eye_break_20_20_20"]


def test_missing_mode_resets_when_seen(rules: AlertSettings) -> None:
    """Một giờ không thấy uống nước thì nhắc; uống xong đếm lại."""
    e = Engine(rules)
    e.feed(READ, 0, 3590, 10)
    assert e.fired("hydration") == []
    e.engine.update(READ, 3600)
    assert len(e.fired("hydration")) == 1
    e.engine.update(DRINK, 3610)
    e.feed(READ, 3620, 7210, 10)
    assert len(e.fired("hydration")) == 1
    e.engine.update(READ, 7220)
    assert len(e.fired("hydration")) == 2


def test_missing_channel_is_rejected(rules: AlertSettings) -> None:
    with pytest.raises(ValueError, match="voice"):
        AlertEngine(
            rules,
            {c: FakeNotifier() for c in ("overlay", "notify", "sound")},
            picker(rules),
        )


def recorder() -> tuple[list, Mock]:
    """popen giả: ghi tham số, tiến trình trả về luôn đang chạy."""
    calls: list = []

    def popen(args, **kwargs):
        process = Mock(poll=Mock(return_value=None))
        calls.append((args, kwargs, process))
        return process

    return calls, popen


def test_commands_are_argument_lists() -> None:
    """Câu có nháy, dấu $ và tiếng Việt nằm nguyên một tham số, không qua shell."""
    calls, popen = recorder()
    OsascriptNotifier("FocusCam", popen=popen).send(TRICKY)
    SayVoice("Linh", popen=popen).send(TRICKY)
    (mac, kw, _), (voice, _, _) = calls
    assert mac[0] == "osascript" and mac[-2:] == [TRICKY, "FocusCam"]
    assert voice == ["say", "-v", "Linh", "--", TRICKY]
    assert "shell" not in kw and kw["stdout"] == subprocess.DEVNULL


def test_sound_channel_uses_player(rules: AlertSettings) -> None:
    player = FakePlayer()
    channel = SoundNotifier(player, rules.sound)
    channel.send(TRICKY)
    channel.cancel()
    assert player.played == [(rules.sound,)] and rules.sound.is_file()
    assert player.stopped == 1


def test_new_sound_stops_old_one_and_missing_tool_is_logged(caplog) -> None:
    calls, popen = recorder()
    voice = SayVoice("Linh", popen=popen)
    voice.send("một")
    voice.send("hai")
    first, second = calls[0][2], calls[1][2]
    first.terminate.assert_called_once()
    voice.cancel()
    second.terminate.assert_called_once()

    def broken(args, **kwargs):
        raise FileNotFoundError(args[0])

    SayVoice("Linh", popen=broken).send("ba")
    assert "Không chạy được say" in caplog.text


@pytest.mark.skipif(shutil.which("osascript") is None, reason="cần macOS")
def test_osascript_receives_text_unchanged() -> None:
    """Giữ nguyên tham số, chỉ đổi lệnh hiện thông báo thành trả chữ."""
    args = OsascriptNotifier("Tiêu đề 'x'").command(TRICKY)
    line = "display notification (item 1 of argv) with title (item 2 of argv)"
    args[args.index(line)] = 'return (item 1 of argv) & "|" & (item 2 of argv)'
    out = subprocess.run(args, capture_output=True, text=True, timeout=10, check=True)
    assert out.stdout.rstrip("\n") == f"{TRICKY}|Tiêu đề 'x'"


def test_overlay_banner_expires_and_cancels() -> None:
    banner = OverlayNotifier(FakeClock(), 8)
    banner.send("Nghỉ mắt")
    assert banner.text(7.9) == "Nghỉ mắt" and banner.text(8) is None
    banner.send("Lần nữa")
    banner.cancel()
    assert banner.text(0) is None


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("levels: [[overlay]]", "levels: [[pager]]"),
        ("quiet_hours: []", 'quiet_hours: ["25:00-07:00"]'),
        ("mode: total", "mode: tong"),
        ("{activity: DRINKING}", "{activity: SWIMMING}"),
        ("max_per_hour: 12", "max_per_hour: 0"),
    ],
)
def test_bad_config_names_the_file(tmp_path, old: str, new: str) -> None:
    text = ALERTS_PATH.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "alerts.yaml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(SettingsError, match="alerts.yaml"):
        load_alerts(path)


def test_journal_table_and_session_report(config: Settings, clock, tmp_path) -> None:
    cfg = replace(config.journal, path=tmp_path / "log.sqlite")
    journal = ActivityJournal(cfg, clock, config.activity.level_labels, lambda: 100)
    late = AlertRecord("distracted_long", 1, 5.0)
    journal.save_alert(late)
    late.acknowledged, late.response_s = True, 12.0
    journal.save_alert(late)
    journal.save_alert(AlertRecord("eye_break_20_20_20", 1, 9.0))
    rows = journal._db.execute("SELECT * FROM alerts ORDER BY ts").fetchall()
    assert rows == [
        (journal.session, 105.0, "distracted_long", 1, 1, 12.0),
        (journal.session, 109.0, "eye_break_20_20_20", 1, 0, None),
    ]
    journal.close(clock.now())

    labels = {"distracted_long": "Mất tập trung lâu", "hydration": "Uống nước"}
    records = [
        AlertRecord("hydration", 1, 0),
        late,
        AlertRecord("distracted_long", 2, 30, True, 8.0),
    ]
    text = describe_alerts(records, labels)
    assert "Mất tập trung lâu: 2" in text and "Uống nước: 1" in text
    assert "trung bình: 10 giây" in text and "nhiều nhất: Mất tập trung lâu" in text
    assert describe_alerts([], labels) == "Cảnh báo: không có"


def test_app_keys_pause_banner_and_report(
    config: Settings, rules: AlertSettings, clock, tmp_path, caplog
) -> None:
    """Vắng 2 giây (rút ngắn) thì ngừng ghi phiên; S, D, banner, báo cáo qua app."""
    from focuscam.activity.monitor import ActivityStatus
    from focuscam.analysis import AnalysisResult
    from focuscam.app import FocusCamApp
    from focuscam.behavior.monitor import FocusStatus
    from focuscam.behavior.states import BehaviorResult
    from focuscam.behavior.states import BehaviorState as S
    from focuscam.fps import FPSCounter

    short = tuple(replace(r, after_s=2) if r.pause else r for r in rules.rules)
    banner = OverlayNotifier(clock, rules.banner_s)
    channels = {"overlay": banner, "notify": Mock(), "sound": Mock(), "voice": Mock()}
    alerts = AlertEngine(replace(rules, rules=short), channels, picker(rules))
    cfg = replace(config.journal, path=tmp_path / "log.sqlite", reports_dir=tmp_path)
    journal = ActivityJournal(cfg, clock, config.activity.level_labels, lambda: 0)

    def result(activity: A) -> AnalysisResult:
        status = ActivityStatus(
            config.activity.result(activity, 0.9), (), S.FOCUSED, None
        )
        behavior = BehaviorResult(S.FOCUSED, 0.9, ["x"])
        focus = FocusStatus(behavior, 80, None, None, (), clock.now(), 60, status)
        return AnalysisResult(None, Mock(), 1, False, True, False, focus)

    plan = [A.ABSENT] * 6 + [A.READING] * 3
    analysis, camera, window = Mock(), Mock(), Mock()
    analysis.process.side_effect = lambda frame, now: result(plan[int(now)])
    camera.read.return_value = Mock()
    keys = iter(["s", "d", "", "", "", "", "", "", "q"])

    def show(*args, **kwargs) -> str:
        clock.advance(1)
        return next(keys)

    window.show.side_effect = show
    app = FocusCamApp(
        camera,
        window,
        FPSCounter(3),
        clock,
        analysis,
        journal,
        alerts=alerts,
        banner=banner,
    )
    with caplog.at_level("INFO"):
        app.run()

    assert alerts.dnd and alerts.snoozed_until == pytest.approx(rules.snooze_s)
    # Phím và cảnh báo xử lý sau khi vẽ nên banner hiện ở khung kế tiếp. Ở giây 2
    # tạm dừng phiên vẫn chạy dù đã bật D, và câu của nó thay câu trạng thái.
    shown = [c.kwargs["banner"] for c in window.show.call_args_list]
    assert shown[:3] == [None, rules.status["snoozed"], rules.status["dnd_on"]]
    assert "tạm dừng" in shown[3]
    # Từ giây 2 đến 5 không ghi phiên; đọc sách từ giây 6 được ghi tiếp.
    assert [(e.activity, e.start, e.end) for e in journal.events] == [
        (A.ABSENT, 0, 1),
        (A.READING, 6, 8),
    ]
    query = "SELECT rule, acknowledged, response_time_s FROM alerts"
    with closing(sqlite3.connect(cfg.path)) as db:
        assert db.execute(query).fetchall() == [("absent_pause", 1, 4.0)]
    assert "Vắng mặt, tạm dừng phiên: 1" in caplog.text
