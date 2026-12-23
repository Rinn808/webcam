"""Dữ liệu của tôi: chỉ thử trên thư mục tạm, không đụng dữ liệu thật."""

import sqlite3
import time
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock
from zipfile import ZipFile

import numpy as np
import pytest

from focuscam.activity.states import Activity, ActivityResult, AttentionLevel
from focuscam.app import FocusCamApp
from focuscam.files import TEMP_PREFIX
from focuscam.fps import FPSCounter
from focuscam.settings import Settings, load_settings
from focuscam.storage.journal import ActivityJournal
from focuscam.storage.mydata import DAY, MyData
from focuscam.ui.data_screen import DataScreen

NOW = time.mktime((2026, 12, 23, 10, 0, 0, 0, 0, -1))


@pytest.fixture
def cfg(tmp_path: Path) -> Settings:
    """Cấu hình thật với mọi đường dẫn trỏ vào thư mục tạm."""
    from focuscam.settings import DEFAULT_PATH

    text = DEFAULT_PATH.read_text(encoding="utf-8")
    text = text.replace("data_dir: null", f"data_dir: {tmp_path / 'FocusCam'}")
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    return load_settings(path)


def _session(cfg: Settings, clock, start: float, close: bool = True) -> int:
    """Một phiên 10 giây cùng báo cáo, bản ghi và ảnh của nó."""
    offset = start - clock.now()
    journal = ActivityJournal(
        cfg.journal,
        clock,
        cfg.activity.level_labels,
        wall=lambda: offset + clock.now(),
    )
    seen = ActivityResult(
        Activity.READING, AttentionLevel.FOCUSED, 0.9, ["x"], "Bí mật", "#fff"
    )
    for i in range(11):
        journal.update(seen, 70, clock.now() + i)
    if close:
        journal.close(clock.now() + 10)
    else:
        journal._db.close()  # Mất điện giữa phiên
    stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(start + 5))
    for folder, name in (
        (cfg.journal.reports_dir, f"phien_{journal.session}_x.csv"),
        (cfg.journal.recordings_dir, f"P01_kinh_{stamp}.jsonl"),
        (cfg.journal.snapshots_dir, f"{stamp}_READING.jpg"),
    ):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text("x")
    return journal.session


def _files(cfg: Settings) -> list[str]:
    return sorted(p.name for p in cfg.data_dir.rglob("*") if p.is_file())


def _count(cfg: Settings, table: str) -> int:
    db = sqlite3.connect(cfg.journal.path)
    try:
        return db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    finally:
        db.close()


def test_delete_one_session_takes_its_files(cfg, clock, tmp_path) -> None:
    """Phiên kia còn nguyên cả dòng lẫn tệp."""
    first = _session(cfg, clock, NOW - 3600)
    second = _session(cfg, clock, NOW - 1800, close=False)
    data = MyData(cfg, tmp_path)
    assert [s.id for s in data.sessions()] == [second, first]
    assert data.delete_session(first) == 3
    assert [s.id for s in data.sessions()] == [second]
    assert _count(cfg, "samples") == 11 and len(_files(cfg)) == 4
    assert data.delete_session(second) == 3  # Phiên không có giờ kết thúc
    assert _files(cfg) == ["focuscam.sqlite"] and _count(cfg, "samples") == 0


def test_deleted_rows_leave_no_trace(cfg, clock, tmp_path) -> None:
    """Nội dung đã xóa không còn nằm trong phần trống của tệp SQLite."""
    number = _session(cfg, clock, NOW)
    db = sqlite3.connect(cfg.journal.path)
    db.execute(
        "INSERT INTO transcripts VALUES (?, 0, 'mic', 'câu rất riêng tư', 1)", (number,)
    )
    db.commit()
    db.close()
    secret = "riêng tư".encode()
    assert secret in cfg.journal.path.read_bytes()
    MyData(cfg, tmp_path).delete_session(number)
    assert secret not in cfg.journal.path.read_bytes()


def test_delete_all_keeps_foreign_files(cfg, clock, tmp_path) -> None:
    """Xóa cả tệp tạm và bản cũ, nhưng không xóa tệp lạ của người dùng."""
    _session(cfg, clock, NOW)
    root = cfg.data_dir
    cfg.privacy.consent_path.write_text("{}")
    cfg.calibration.path.write_text("{}")
    (root / f"{TEMP_PREFIX}abc").write_text("x")
    (root / "luan_van.docx").write_text("quan trọng")
    (root.parent / f".{root.name}-dở").mkdir()
    old = tmp_path / "reports"
    old.mkdir()
    (old / "phien_1_cu.csv").write_text("x")
    data = MyData(cfg, tmp_path)
    data.delete_all()
    assert _files(cfg) == ["luan_van.docx"] and not list(old.iterdir())
    assert not list(root.parent.glob(f".{root.name}-*"))
    assert data.places() == [] and data.sessions() == []


def test_old_data_expires(cfg, clock, tmp_path) -> None:
    """Quá hạn thì mất cả phiên lẫn tệp, trong hạn thì còn."""
    old = _session(cfg, clock, NOW - 31 * DAY)
    new = _session(cfg, clock, NOW - 29 * DAY)
    data = MyData(cfg, tmp_path)
    assert data.purge(NOW) == 1
    assert [s.id for s in data.sessions()] == [new] != [old]
    assert len(_files(cfg)) == 4
    short = replace(cfg, privacy=replace(cfg.privacy, keep_days=1))
    MyData(short, tmp_path).purge(NOW)
    assert _files(cfg) == ["focuscam.sqlite"]


def test_export_is_readable(cfg, clock, tmp_path) -> None:
    """Tệp zip có bảng CSV đọc được và các tệp gốc."""
    _session(cfg, clock, NOW)
    path = MyData(cfg, tmp_path).export(tmp_path / "ra")
    with ZipFile(path) as out:
        names = out.namelist()
        assert "bang/samples.csv" in names and "DOC_TRUOC.txt" in names
        assert out.read("bang/samples.csv").decode("utf-8-sig").count("READING") == 11
        assert any(n.endswith("focuscam.sqlite") for n in names)
        assert any(n.endswith(".jsonl") for n in names)


def test_empty_machine(cfg, tmp_path) -> None:
    """Chưa chạy lần nào vẫn mở được màn hình và xuất được."""
    data = MyData(cfg, tmp_path)
    assert data.places() == [] and data.purge(NOW) == 0
    assert data.delete_session(1) == 0
    assert data.export(tmp_path / "ra").exists()


def _screen(cfg, tmp_path, keys: list[str], sure: bool) -> tuple[DataScreen, Mock]:
    window = Mock()
    window.menu.side_effect = keys
    window.confirm.return_value = sure
    return DataScreen(window, MyData(cfg, tmp_path), tmp_path / "ra", 30), window


def test_screen_deletes_only_after_yes(cfg, clock, tmp_path) -> None:
    """Bấm Không thì còn nguyên; phiên đang chạy không nằm trong danh sách."""
    old = _session(cfg, clock, NOW - 3600)
    running = _session(cfg, clock, NOW)
    screen, _ = _screen(cfg, tmp_path, ["2", "1", "0", "0"], sure=False)
    assert screen.open(running) is False
    assert len(MyData(cfg, tmp_path).sessions()) == 2
    screen, window = _screen(cfg, tmp_path, ["2", "1", "2", "1", "3", "0"], sure=True)
    assert screen.open(running) is True  # Lần "2" sau báo không còn phiên cũ
    assert [s.id for s in MyData(cfg, tmp_path).sessions()] == [running] != [old]


def test_screen_explains_a_locked_journal(cfg, clock, tmp_path) -> None:
    """Lỗi hiện lên màn hình, không làm sập app."""
    data = Mock()
    data.places.return_value = []
    data.export.side_effect = OSError("ổ đĩa đầy")
    window = Mock()
    window.menu.side_effect = ["1", "0"]
    assert DataScreen(window, data, tmp_path, 30).open(None) is False
    assert "ổ đĩa đầy" in window.menu.call_args.args[1][0]


def test_delete_all_from_the_running_app(cfg, clock, tmp_path) -> None:
    """Phím T tắt camera, xóa hết rồi đóng app; không ghi lại báo cáo nào."""
    data = MyData(cfg, tmp_path)
    camera, window, analysis = Mock(), Mock(), Mock()
    camera.read.return_value = np.zeros((4, 4, 3), np.uint8)
    analysis.process.return_value = _seen(cfg)
    keys = iter(["r", "", "t"])

    def show(*args, **kwargs) -> str:
        clock.advance(1)
        return next(keys)

    window.show.side_effect = show
    window.menu.side_effect = lambda *_: (camera.close.assert_called(), "3")[1]
    window.confirm.return_value = True
    journal = ActivityJournal(cfg.journal, clock, cfg.activity.level_labels)
    app = FocusCamApp(
        camera,
        window,
        FPSCounter(3),
        clock,
        analysis,
        journal=journal,
        recordings=cfg.journal.recordings_dir,
        data=DataScreen(window, data, tmp_path / "ra", 30),
    )
    app.run()
    assert _files(cfg) == []


def _seen(cfg: Settings):
    from focuscam.analysis import AnalysisResult
    from focuscam.calibration.session import Baseline

    return AnalysisResult(None, Baseline(0, 0, 0.3, 0.1), 1, False, False, False)


def test_tests_cannot_touch_real_data(cfg) -> None:
    """Chốt chặn trong conftest phải còn tác dụng."""
    root = Path(__file__).resolve().parents[1]
    with pytest.raises(AssertionError, match="dữ liệu thật"):
        (root / "reports" / "khong_co_tep_nay").unlink(missing_ok=True)
