"""Thẻ "Đang làm dở": hiện đúng lúc, đo thời gian quay lại, xóa được tên ứng dụng."""

import os
import runpy
import sqlite3
import sys
import time
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest

from focuscam.activity.states import Activity as A
from focuscam.alerts.notifiers import OverlayNotifier
from focuscam.app import FocusCamApp
from focuscam.fps import FPSCounter
from focuscam.platform.base import Desktop
from focuscam.platform.macos import MacDesktop
from focuscam.platform.windows import WindowsDesktop
from focuscam.resume import QUESTION, ResumeCard
from focuscam.settings import SettingsError, load_settings
from focuscam.storage.journal import SCHEMA, ActivityJournal, forget_apps

ROOT = Path(__file__).resolve().parents[1]
WORK, PHONE, GONE = A.WORKING_SCREEN, A.USING_PHONE, A.ABSENT


class FakeDesktop(Desktop):
    """Không mở hộp thoại, không đọc ứng dụng thật."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[str] = []
        self.reply: str | None = None
        self.app: str | None = "VS Code"
        self.reads = 0

    def command(self, question: str) -> list[str]:
        raise AssertionError("không chạy lệnh thật")

    def _front(self) -> None:
        raise AssertionError("không đọc ứng dụng thật")

    def ask(self, question: str) -> None:
        self.asked.append(question)

    def answer(self) -> str | None:
        return self.reply

    def front_app(self) -> str | None:
        self.reads += 1
        return self.app


class Rig:
    """Một phiên giả, mỗi khung cách nhau nửa giây."""

    def __init__(self, config, clock, **change) -> None:
        self.cfg, self.clock = config, clock
        settings = replace(config.resume, **change)
        self.desk = FakeDesktop()
        self.saved: list = []
        self.card = ResumeCard(
            settings, self.desk, OverlayNotifier(clock, settings.card_s)
        )
        self.card.on_return = self.saved.append

    def run(self, activity: A | None, seconds: float) -> None:
        for _ in range(round(seconds * 2)):
            found = None if activity is None else self.cfg.activity.result(activity, 1)
            self.card.update(found, self.clock.now())
            self.clock.advance(0.5)

    @property
    def text(self) -> str | None:
        return self.card.text(self.clock.now())


@pytest.fixture
def rig(config, clock):
    return lambda **change: Rig(config, clock, **change)


def test_card_after_a_long_break(rig) -> None:
    r = rig()
    r.desk.reply = "Bài SQL câu 3"
    r.run(WORK, 18 * 60)
    r.run(GONE, 6 * 60)
    assert r.text is None  # Chưa quay lại thì chưa hiện
    r.run(WORK, 0.5)
    assert r.text == (
        "Bạn rời đi 6 phút. Trước đó: VS Code, 18 phút. Mục tiêu: Bài SQL câu 3."
    )
    r.run(WORK, 7)
    assert r.text is not None
    r.run(WORK, 1)
    assert r.text is None  # Đủ 8 giây


@pytest.mark.parametrize(("seconds", "shown"), [(59, False), (61, True)])
@pytest.mark.parametrize("why", [PHONE, GONE])
def test_only_breaks_over_the_limit(rig, why, seconds, shown) -> None:
    r = rig()
    r.run(WORK, 30)
    r.run(why, seconds)
    r.run(WORK, 0.5)
    assert (r.text is not None) is shown and len(r.saved) == shown


def test_distraction_then_absence_is_one_break(rig) -> None:
    r = rig()
    r.run(WORK, 30)
    r.run(PHONE, 40)
    r.run(A.UNKNOWN, 5)
    r.run(GONE, 40)
    r.run(WORK, 0.5)
    assert r.saved[0].away_s == pytest.approx(85)


def test_unknown_alone_is_not_a_break(rig) -> None:
    """Phòng tối, bạn vẫn ngồi đó: không được báo là đã rời đi."""
    r = rig()
    r.run(WORK, 30)
    r.run(A.UNKNOWN, 300)
    r.run(WORK, 0.5)
    assert r.text is None and r.saved == []


def test_pause_is_not_a_break(rig) -> None:
    r = rig()
    r.run(WORK, 30)
    r.run(PHONE, 40)
    r.run(None, 0.5)
    r.clock.advance(600)
    r.run(PHONE, 5)
    r.run(WORK, 40)
    assert r.saved == []


def test_time_until_steady_focus(rig) -> None:
    """Quay lại 10 giây, cầm điện thoại 5 giây, rồi làm liền 30 giây."""
    r = rig()
    r.run(WORK, 30)
    r.run(GONE, 90)
    r.run(WORK, 10)
    r.run(PHONE, 5)
    r.run(WORK, 29)
    (back,) = r.saved
    assert back.refocus_s is None
    r.run(WORK, 60)
    assert r.saved == [back, back]  # Một lần lưu lúc quay lại, một lần lúc ổn định
    assert back.refocus_s == pytest.approx(45)


def test_leaving_again_leaves_the_first_return_unfinished(rig) -> None:
    r = rig()
    r.run(WORK, 30)
    r.run(GONE, 90)
    r.run(WORK, 10)
    r.run(GONE, 90)
    r.run(WORK, 31)
    first, second = dict.fromkeys(r.saved)
    assert first.refocus_s is None and second.refocus_s == pytest.approx(30)


def test_app_is_the_one_before_leaving(rig) -> None:
    """Ứng dụng mở lúc đang xao nhãng, và chính FocusCam, đều không được tính."""
    r = rig()
    r.run(WORK, 120)
    r.desk.app = None  # FocusCam ở phía trước
    r.run(WORK, 60)
    r.run(PHONE, 2)
    r.desk.app = "YouTube"
    r.run(PHONE, 90)
    r.run(WORK, 0.5)
    assert r.saved[0].app == "VS Code"
    assert r.saved[0].app_s == pytest.approx(120, abs=2)


def test_app_time_adds_up_and_starts_over_after_a_break(rig) -> None:
    r = rig()
    r.run(WORK, 60)
    r.desk.app = "Safari"
    r.run(WORK, 10)
    r.desk.app = "VS Code"
    r.run(WORK, 60)
    r.run(GONE, 90)
    r.run(WORK, 60)
    r.run(GONE, 90)
    r.run(WORK, 0.5)
    times = [b.app_s for b in dict.fromkeys(r.saved)]
    assert times == [pytest.approx(120, abs=2), pytest.approx(60, abs=2)]


def test_tracking_can_be_turned_off(rig) -> None:
    r = rig(track_apps=False)
    r.run(WORK, 60)
    r.run(GONE, 120)
    r.run(WORK, 0.5)
    assert r.text == "Bạn rời đi 2 phút."
    assert r.desk.reads == 0 and r.saved[0].app is None and r.saved[0].app_s is None


def test_goal_is_asked_once_after_calibration(rig) -> None:
    """Hỏi trong lúc lấy mốc thì bạn nhìn bàn phím và mốc bị lệch."""
    r = rig()
    r.run(None, 5)
    assert r.desk.asked == []
    r.run(WORK, 60)
    r.run(None, 5)
    r.run(WORK, 60)
    assert r.desk.asked == [QUESTION]


@pytest.mark.parametrize(
    ("typed", "end"),
    [
        ("Xong bài 3?", "Mục tiêu: Xong bài 3?"),
        ("a\n  b", "Mục tiêu: a b."),
        ("x" * 500, "x…"),
    ],
)
def test_goal_is_one_short_line(rig, typed, end) -> None:
    r = rig()
    r.desk.reply = typed
    r.run(WORK, 5)
    r.run(GONE, 90)
    r.run(WORK, 0.5)
    assert r.text.endswith(end) and "\n" not in r.text and len(r.text) < 180


def test_apps_are_not_read_every_frame(rig) -> None:
    r = rig(poll_s=1.0)
    r.run(WORK, 60)
    assert r.desk.reads == pytest.approx(60, abs=1)


# --- Hộp thoại và ứng dụng phía trước


class Local(Desktop):
    """Dùng Python thay cho hộp thoại thật."""

    code = "print('Bài SQL câu 3')"
    front: tuple[int, str] | None = None

    def command(self, question: str) -> list[str]:
        return [sys.executable, "-X", "utf8", "-c", self.code, question]

    def _front(self) -> tuple[int, str] | None:
        return self.front


def _wait(desktop: Desktop) -> str | None:
    end = time.perf_counter() + 10
    while desktop.dialog is not None and time.perf_counter() < end:
        if found := desktop.answer():
            return found
        time.sleep(0.01)
    return None


def test_dialog_never_blocks() -> None:
    desktop = Local()
    assert desktop.answer() is None
    desktop.ask("?")
    assert _wait(desktop) == "Bài SQL câu 3" and desktop.answer() is None
    desktop.code = "raise SystemExit(1)"  # Bấm Bỏ qua
    desktop.ask("?")
    assert _wait(desktop) is None and desktop.dialog is None
    desktop.code = "import time; time.sleep(60)"
    start = time.perf_counter()
    desktop.ask("?")
    assert desktop.answer() is None
    process = desktop.dialog
    desktop.close()
    assert process.poll() is not None and time.perf_counter() - start < 5
    desktop.close()


def test_missing_dialog_program_is_only_a_warning(caplog) -> None:
    desktop = Local(Mock(side_effect=OSError("không có")))
    desktop.ask("?")
    assert desktop.answer() is None and "không có" in caplog.text


def test_focuscam_and_its_dialog_are_not_apps() -> None:
    desktop = Local(Mock(return_value=Mock(pid=77)))
    assert desktop.front_app() is None
    desktop.front = (os.getpid(), "Python")
    assert desktop.front_app() is None
    desktop.front = (77, "osascript")
    assert desktop.front_app() == "osascript"
    desktop.ask("?")
    assert desktop.front_app() is None


def test_mac_reads_only_the_app_name(monkeypatch) -> None:
    kit = Mock()
    app = kit.NSWorkspace.sharedWorkspace().frontmostApplication()
    app.processIdentifier.return_value = 5
    app.bundleURL().path.return_value = "/Applications/Visual Studio Code.app"
    monkeypatch.setitem(sys.modules, "AppKit", kit)
    assert MacDesktop().front_app() == "Visual Studio Code"
    app.bundleURL.return_value = None
    app.localizedName.return_value = "Code"
    assert MacDesktop().front_app() == "Code"
    kit.NSWorkspace.sharedWorkspace().frontmostApplication.return_value = None
    assert MacDesktop().front_app() is None


def test_mac_library_loads_before_the_video_starts(monkeypatch) -> None:
    """Nạp AppKit mất vài trăm mili giây, nạp giữa vòng lặp thì video khựng."""
    monkeypatch.setitem(sys.modules, "AppKit", kit := Mock())
    desktop = MacDesktop()
    monkeypatch.setitem(sys.modules, "AppKit", None)  # Nạp lại sẽ báo lỗi
    space = kit.NSWorkspace.sharedWorkspace()
    space.frontmostApplication.return_value = None
    assert desktop.front_app() is None
    space.frontmostApplication.assert_called_once()


def test_dialog_text_never_becomes_code() -> None:
    tricky = "'; $(Remove-Item x) \" & quit"
    assert MacDesktop().command(tricky)[-2:] == [tricky, "FocusCam"]
    assert "Remove-Item" not in WindowsDesktop().command(tricky)[-1]


def test_windows_reads_only_the_program_name() -> None:
    system = Mock()
    kernel = system.windll.kernel32

    def owner(window, pid) -> None:
        pid._obj.value = 5

    def name(handle, flags, path, size) -> int:
        path.value = r"C:\Program Files\VS Code\Code.exe"
        return 1

    system.windll.user32.GetWindowThreadProcessId.side_effect = owner
    kernel.QueryFullProcessImageNameW.side_effect = name
    assert WindowsDesktop(system=system).front_app() == "Code"
    kernel.CloseHandle.assert_called_once()
    kernel.OpenProcess.return_value = 0
    assert WindowsDesktop(system=system).front_app() is None


# --- SQLite, lệnh xóa và vòng lặp chính


def _journal(config, clock, tmp_path) -> ActivityJournal:
    cfg = replace(config.journal, path=tmp_path / "log.sqlite", reports_dir=tmp_path)
    return ActivityJournal(
        cfg, clock, config.activity.level_labels, wall=lambda: 1000.0
    )


def _rows(path: Path) -> list[tuple]:
    db = sqlite3.connect(path)
    try:
        return db.execute("SELECT * FROM returns").fetchall()
    finally:
        db.close()


def test_returns_are_saved_and_app_names_can_be_wiped(
    config, clock, rig, tmp_path
) -> None:
    journal, r = _journal(config, clock, tmp_path), rig()
    r.card.on_return = journal.save_return
    r.desk.app = "Ung-dung-bi-mat"
    r.run(WORK, 60)
    r.run(GONE, 120)
    r.run(WORK, 40)
    journal.close(clock.now())
    path = tmp_path / "log.sqlite"
    ((_, ts, away, app, app_s, refocus),) = _rows(path)
    assert (ts, away, refocus) == (1180, 120, 30)
    assert app == "Ung-dung-bi-mat" and app_s == pytest.approx(60, abs=2)
    assert forget_apps(path) == 1 and forget_apps(path) == 0
    assert _rows(path) == [(1, ts, away, None, None, refocus)]
    assert b"Ung-dung-bi-mat" not in path.read_bytes()


def test_old_database_still_opens(config, clock, tmp_path) -> None:
    path = tmp_path / "log.sqlite"
    db = sqlite3.connect(path)
    db.executescript(SCHEMA.split("CREATE TABLE IF NOT EXISTS returns")[0])
    db.execute("INSERT INTO sessions(start) VALUES (5)")
    db.commit()
    db.close()
    assert forget_apps(path) == 0
    journal = _journal(config, clock, tmp_path)
    assert journal.session == 2
    journal.close(1)


def test_forget_command(monkeypatch, config, tmp_path, capsys) -> None:
    names = runpy.run_path(str(ROOT / "scripts" / "forget_apps.py"))["main"]
    path = tmp_path / "chưa có.sqlite"
    cfg = replace(config, journal=replace(config.journal, path=path))
    monkeypatch.setitem(names.__globals__, "load_settings", lambda: cfg)
    assert names() == 0 and not path.exists()
    path.write_text("không phải SQLite", encoding="utf-8")
    assert names() == 1


def test_card_reaches_the_window_and_the_journal(
    config, clock, result, tmp_path
) -> None:
    labels = iter([WORK] * 3 + [GONE] * 8 + [WORK] * 9)
    analysis, camera, window = Mock(), Mock(), Mock()

    def process(frame, now):
        status = Mock(result=config.activity.result(next(labels, WORK), 1.0))
        return replace(result, focus=Mock(activity=status, score=80.0))

    analysis.process.side_effect = process
    camera.read.return_value = np.zeros((4, 4, 3), np.uint8)
    keys = iter([""] * 18 + ["q"])

    def show(*args, **kwargs) -> str:
        clock.advance(10)
        return next(keys)

    window.show.side_effect = show
    r = Rig(config, clock)
    r.desk.close = Mock()
    app = FocusCamApp(
        camera,
        window,
        FPSCounter(3),
        clock,
        analysis,
        _journal(config, clock, tmp_path),
        resume=r.card,
    )
    app.run()
    banners = [c.kwargs["banner"] for c in window.show.call_args_list]
    assert any(b and b.startswith("Bạn rời đi") for b in banners)
    ((*_, refocus),) = _rows(tmp_path / "log.sqlite")
    assert refocus == pytest.approx(30)
    r.desk.close.assert_called_once()


def test_long_card_wraps_instead_of_being_cut(config) -> None:
    from focuscam.ui.overlay import Overlay, _banner

    Overlay(config.preview, config.overlay)
    short = _banner("Bạn rời đi 6 phút.", 800)
    long = _banner("Mục tiêu: " + "viết báo cáo " * 14, 800)
    assert short.shape[0] < long.shape[0]


@pytest.mark.parametrize(
    ("old", "new"),
    [("track_apps: true", 'track_apps: "false"'), ("away_s: 60", "away_s: 0")],
)
def test_bad_settings_are_named(tmp_path, old, new) -> None:
    text = (ROOT / "config" / "default.yaml").read_text(encoding="utf-8")
    assert text.count(old) == 1
    path = tmp_path / "bad.yaml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(SettingsError, match=old.split(":")[0]):
        load_settings(path)
