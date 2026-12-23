"""Kiểm tra model bằng dữ liệu cục bộ, không truy cập mạng."""

from hashlib import sha256
from pathlib import Path

import pytest

from focuscam.model import ModelError, install_model, verify_model
from focuscam.settings import load_settings


def test_paths_are_relative_to_project() -> None:
    """Tên tệp cố định theo thư mục dự án, kể cả khi chạy từ Finder."""
    config = load_settings()
    root = Path(__file__).resolve().parents[1]
    assert config.face.model_path == root / "models/face_landmarker.task"
    assert config.overlay.font_path.is_relative_to(root / "assets")
    assert config.calibration.path == config.data_dir / "calibration.json"


def test_model_integrity(tmp_path: Path) -> None:
    """Chỉ thay thế tệp sau khi kiểm tra đủ nội dung."""
    target = tmp_path / "models/face_landmarker.task"
    with pytest.raises(ModelError, match="Cài lại FocusCam"):
        verify_model(target)
    digest = sha256(b"ok").hexdigest()
    install_model(target, b"ok", digest)
    verify_model(target, digest)
    with pytest.raises(ModelError, match="SHA-256"):
        install_model(target, b"partial", digest)
    assert target.read_bytes() == b"ok"


def test_download_timeout_from_config() -> None:
    """Thời gian chờ tải model phải được đặt trong YAML."""
    assert load_settings().face.download_timeout_s > 0


@pytest.mark.parametrize("key", ["min_detection_confidence", "min_tracking_confidence"])
def test_invalid_threshold(key: str, tmp_path: Path) -> None:
    """Không truyền xác suất sai miền sang MediaPipe."""
    from focuscam.settings import DEFAULT_PATH, SettingsError

    path = tmp_path / "invalid.yaml"
    path.write_text(
        DEFAULT_PATH.read_text(encoding="utf-8").replace(f"{key}: 0.5", f"{key}: 1.3")
    )
    with pytest.raises(SettingsError, match=key):
        load_settings(path)
