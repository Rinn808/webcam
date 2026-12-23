"""Kiểm tra điểm vào dự án mà không truy cập webcam."""

import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_cli_help(tmp_path: Path) -> None:
    """Hỗ trợ chạy từ ngoài thư mục dự án."""
    result = subprocess.run(
        [sys.executable, str(ROOT / "main.py"), "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--check" in result.stdout


@pytest.mark.skipif(sys.platform != "darwin", reason="Trình mở Finder cho macOS")
def test_finder_launcher(tmp_path: Path) -> None:
    """Tệp chạy nhanh tìm đúng .venv khi đường dẫn có dấu và khoảng trắng."""
    result = subprocess.run(
        [str(ROOT / "FocusCam.command"), "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--check" in result.stdout


@pytest.mark.parametrize("check", [True, False])
def test_main_wires_analysis(monkeypatch: pytest.MonkeyPatch, check: bool) -> None:
    """Bật phân tích khi chạy thật và không ghi đè mốc khi kiểm tra nhanh."""
    monkeypatch.syspath_prepend(str(ROOT))
    import main
    from src.focuscam.detectors import face

    monkeypatch.setattr(face, "FaceDetector", Mock())
    monkeypatch.setattr(main, "build_scene", Mock())
    monkeypatch.setattr(main, "ActivityJournal", Mock())
    app = main.build_app(main.load_settings(), check)
    assert app.analysis is not None
    assert (app.analysis.store is None) == check
    assert (app.journal is None) == check
    assert (app.resume is None) == check
    assert app.snapshots is None
    assert app.analysis.calibration.progress == 0
    assert app.analysis.scene_detector is not None
    assert app.analysis.tracker is app.analysis.detector._tracker
    app.analysis.close()
    app.analysis.scene_detector.close.assert_called_once()


def test_failed_second_face_model_closes_the_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bộ quét không mở được thì bộ bám đã mở phải được đóng."""
    monkeypatch.syspath_prepend(str(ROOT))
    import main
    from src.focuscam.detectors import face
    from src.focuscam.model import ModelError

    follower = Mock()
    broken = Mock(side_effect=[follower, ModelError("hỏng")])
    monkeypatch.setattr(face, "FaceDetector", broken)
    with pytest.raises(ModelError):
        main._analysis(main.load_settings(), True, Mock())
    follower.close.assert_called_once()


def test_core_app_does_not_need_optional_libraries() -> None:
    """Bản cài gọn không có PyTorch, Whisper hay thư viện gọi mạng."""
    optional = ("torch", "mlx_whisper", "faster_whisper", "huggingface_hub", "google")
    code = (
        "import sys\n"
        f"for name in {optional}: sys.modules[name] = None\n"
        "import main, download_model\n"
        "from src.focuscam.settings import load_settings\n"
        "from src.focuscam.clock import MonotonicClock\n"
        "from src.focuscam.platform.factory import get_platform_services\n"
        "cfg = load_settings()\n"
        "main._speech(cfg, MonotonicClock(), get_platform_services(cfg.platform))\n"
    )
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True)
    assert done.returncode == 0, done.stderr.decode()
