"""Mã lỗi, nhật ký lỗi, gói chẩn đoán và cô lập model phụ."""

import logging
import re
import sqlite3
import time
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np
import pytest
from test_mydata import cfg  # noqa: F401

from focuscam.camera.stream import CameraError
from focuscam.detectors.observations import Sighting
from focuscam.detectors.scene import build_scene
from focuscam.diagnostics import KEEP_LINES, describe, redact
from focuscam.errors import PROBLEMS, close_log, code_of, open_log
from focuscam.model import ModelError
from focuscam.platform.base import PlatformError
from focuscam.settings import SettingsError, load_settings
from focuscam.speech.microphone import BUSY, LOST, NO_DEVICE, NO_LIBRARY
from focuscam.storage.mydata import MyData
from focuscam.ui.support_screen import SupportScreen

ROOT = Path(__file__).resolve().parents[1]
FRAME = np.zeros((40, 40, 3), np.uint8)


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (CameraError("x"), "CAM-02"),
        (CameraError("x", "CAM-01"), "CAM-01"),
        (ModelError("x"), "MDL-01"),
        (SettingsError("x"), "CFG-01"),
        (PlatformError("x"), "SYS-02"),
        (sqlite3.OperationalError("x"), "DAT-01"),
        (OSError("x"), "DAT-02"),
        (ImportError("x"), "SYS-01"),
        (cv2.error("x"), "SYS-02"),
        (ZeroDivisionError(), "SYS-99"),
    ],
)
def test_every_error_has_a_code(error, code) -> None:
    """Mã nào cũng tra được nguyên nhân và cách sửa."""
    assert code_of(error) == code
    assert PROBLEMS[code].cause and PROBLEMS[code].fix


def test_microphone_messages_show_their_code() -> None:
    """Câu hiện trên màn hình bắt đầu bằng mã."""
    for text in (BUSY, LOST, NO_DEVICE, NO_LIBRARY):
        assert text.split(":")[0] in PROBLEMS


def test_support_page_lists_every_code() -> None:
    """SUPPORT.md và ứng dụng luôn khớp nhau."""
    page = (ROOT / "SUPPORT.md").read_text(encoding="utf-8")
    assert set(re.findall(r"[A-Z]{3}-\d{2}", page)) == set(PROBLEMS)
    for code, problem in PROBLEMS.items():
        assert f"| {code} | {problem.title} |" in page
        assert problem.fix in page


def test_error_log_is_personal_data(cfg, tmp_path) -> None:  # noqa: F811
    """Chỉ ghi cảnh báo và lỗi; xóa tất cả và tự xóa đều gồm nhật ký lỗi."""
    folder = cfg.support.logs_dir
    open_log(cfg.support)
    try:
        logging.getLogger("focuscam.x").info("thường")
        assert not list(folder.glob("*"))
        logging.getLogger("focuscam.x").error("[CAM-02] hỏng")
        (path,) = folder.glob("loi_*.log")
        text = path.read_text(encoding="utf-8")
        assert "CAM-02" in text and "thường" not in text
        data = MyData(cfg, tmp_path)
        assert "Nhật ký lỗi" in [p.name for p in data.places()]
        data.delete_all()
        logging.getLogger("focuscam.x").error("sau khi xóa")
        assert not list(folder.glob("*"))
    finally:
        close_log()


def test_diagnostics_hide_personal_details(cfg, monkeypatch) -> None:  # noqa: F811
    """Không có tên người dùng, khóa hay tên micro; có phiên bản, cấu hình, lỗi."""
    monkeypatch.setattr(Path, "home", lambda: Path("/Users/nguyenan"))
    folder = cfg.support.logs_dir
    folder.mkdir(parents=True)
    lines = [f"dòng {i}" for i in range(KEEP_LINES + 50)]
    lines.append(f"[DAT-02] /Users/nguyenan/a.csv AIza{'x' * 35}")
    (folder / "loi_20261223.log").write_text("\n".join(lines), encoding="utf-8")
    raw = {
        "speech": {"device": "AirPods của An"},
        "storage": {"data_dir": "/Users/nguyenan/x"},
        "evaluation": {"tuning_people": ["P01"]},
        "camera": {"index": 0},
    }
    text = describe(raw, cfg.support)
    for secret in ("nguyenan", "AIza", "AirPods", "P01", "dòng 10\n"):
        assert secret not in text
    for wanted in ("FocusCam", "mediapipe", "camera: {index: 0}", "~/a.csv", "DAT-02"):
        assert wanted in text


def test_redact_windows_path(monkeypatch) -> None:
    """Đường dẫn Windows, kể cả khi bị nhân đôi dấu gạch trong traceback."""
    monkeypatch.setattr(Path, "home", lambda: Path(r"C:\Users\An"))
    assert "An" not in redact(r"C:\Users\An\a C:\\Users\\An\\b")


@pytest.mark.parametrize(("answer", "saved"), [("1", 1), ("0", 0), ("", 0)])
def test_nothing_saved_before_the_preview(tmp_path, answer, saved) -> None:
    """Xem hết nội dung trước; chỉ nút Lưu mới tạo tệp và tệp đúng như bản xem."""
    text = "\n".join(f"dòng {i}" for i in range(40))
    window, pages = Mock(), []

    def menu(title, lines, options) -> str:
        assert not list(tmp_path.glob("*"))
        pages.extend(lines)
        keys = [k for k, _ in options]
        return "8" if "8" in keys and len(pages) < 40 else answer

    window.menu.side_effect = menu
    note = SupportScreen(window, lambda: text, tmp_path).export()
    assert set(text.splitlines()) <= set(pages)
    files = list(tmp_path.glob("FocusCam_chan_doan_*.txt"))
    assert len(files) == saved and bool(note) == bool(saved)
    if files:
        assert files[0].read_text(encoding="utf-8") == text


def test_problem_page_offers_the_package(tmp_path) -> None:
    """Trang lỗi có mã, nguyên nhân, cách sửa và nút xuất gói."""
    window = Mock()
    window.menu.side_effect = ["1", "0", "0"]
    SupportScreen(window, lambda: "x", tmp_path).problem("CAM-02", "chi tiết")
    title, lines, options = window.menu.call_args_list[0].args
    shown = " ".join(lines)
    assert "CAM-02" in title and PROBLEMS["CAM-02"].fix in shown
    assert "chi tiết" in shown and ("1", "Xuất gói chẩn đoán") in options


def _scene(config, broken: str, error: Exception):
    names = {"pose": "PoseDetector", "hand": "HandDetector", "object": "ObjectDetector"}
    patches = [
        patch(
            f"focuscam.detectors.{module}.{name}",
            side_effect=error if module == broken else lambda *_: Mock(**_GOOD),
        )
        for module, name in names.items()
    ]
    for each in patches:
        each.start()
    try:
        return build_scene(config.sensors, config.primary_person)
    finally:
        for each in patches:
            each.stop()


_GOOD = {"detect.return_value": ()}


@pytest.mark.parametrize("broken", ["pose", "hand", "object"])
def test_missing_spare_model_only_disables_its_part(config, broken, caplog) -> None:
    """Thiếu một model phụ: app vẫn chạy và nói rõ phần nào tắt."""
    scene = _scene(config, broken, ModelError("sai SHA-256"))
    assert len(scene.disabled) == 1 and "MDL-02" in caplog.text
    for ms in range(0, 400, 33):
        assert isinstance(scene.detect(FRAME, ms), Sighting)
    scene.close()


def test_spare_model_breaking_midway(config, caplog) -> None:
    """Model lỗi lúc đang chạy thì tắt và chỉ báo một lần."""
    scene = _scene(config, "", ModelError(""))
    assert scene.disabled == ()
    scene.pose._model.detect.side_effect = RuntimeError("GPU mất")
    for ms in range(0, 600, 33):
        scene.detect(FRAME, ms)
    assert scene.disabled == ("dáng người",)
    assert caplog.text.count("MDL-02") == 1
    scene.close()


def test_app_tells_which_part_is_off(clock) -> None:
    """Dòng báo hiện một lần cho mỗi phần vừa tắt."""
    from focuscam.app import FocusCamApp
    from focuscam.fps import FPSCounter

    analysis, banner = Mock(), Mock()
    analysis.scene_detector.disabled = ("đồ vật",)
    app = FocusCamApp(
        Mock(), Mock(), FPSCounter(3), clock, analysis, banner=banner, quality=Mock()
    )
    app._adapt(30, 0)
    app._adapt(30, 1)
    (call,) = banner.send.call_args_list
    assert "MDL-02" in call.args[0] and "đồ vật" in call.args[0]


def test_broken_voice_model_does_not_stop_the_app() -> None:
    """Silero lỗi lúc đang chạy thì chỉ phần nhận giọng tắt."""
    from focuscam.speech.vad import CHUNK, VoiceMeter

    mic, model = Mock(on=True), Mock()
    mic.since.return_value = (np.zeros(CHUNK, np.float32), 0)
    model.probability.side_effect = RuntimeError("hỏng")
    meter = VoiceMeter(mic, lambda: model)
    meter.update(0)
    meter.update(1)
    assert meter.failed and meter.value is None


@pytest.mark.parametrize("extra", [[], ["--check"]])
def test_startup_failure_is_shown(monkeypatch, extra) -> None:
    """Bản cài không có Terminal nên lỗi phải hiện trong cửa sổ."""
    import sys

    monkeypatch.syspath_prepend(str(ROOT))
    import main

    screen = Mock()
    monkeypatch.setattr(main, "build_window", Mock())
    monkeypatch.setattr(main, "migrate", Mock())
    monkeypatch.setattr(main, "open_log", Mock())
    monkeypatch.setattr(main, "ensure_consent", Mock(return_value=True))
    monkeypatch.setattr(main, "SupportScreen", Mock(return_value=screen))
    monkeypatch.setattr(main, "build_app", Mock(side_effect=ZeroDivisionError("lạ")))
    monkeypatch.setattr(sys, "argv", ["main.py", *extra])
    assert main.main() == 1
    if extra:
        screen.problem.assert_not_called()  # Lệnh kiểm tra chạy tự động, không chờ phím
    else:
        assert screen.problem.call_args.args[0] == "SYS-99"


def test_old_error_logs_expire(cfg, tmp_path) -> None:  # noqa: F811
    """Nhật ký lỗi cũng theo thời hạn giữ dữ liệu."""
    import os

    folder = cfg.support.logs_dir
    folder.mkdir(parents=True)
    now = time.time()
    for name, days in (("loi_a.log", 40), ("loi_b.log", 1)):
        (folder / name).write_text("x")
        os.utime(folder / name, (now - days * 86400,) * 2)
    MyData(cfg, tmp_path).purge(now)
    assert [p.name for p in folder.iterdir()] == ["loi_b.log"]


def test_settings_have_support_section() -> None:
    """Kích thước nhật ký lỗi nằm trong config."""
    assert load_settings().support.log_kb > 0
