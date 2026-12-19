"""Kiểm tra cấu hình trước khi chạm vào camera."""

from pathlib import Path

import pytest

from focuscam.settings import SettingsError, load_settings


def test_defaults_ignore_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Chạy từ IDE hoặc thư mục khác vẫn tìm đúng YAML."""
    monkeypatch.chdir(tmp_path)
    settings = load_settings()
    assert settings.camera.index == 0
    assert settings.preview.fps_window >= 2


@pytest.mark.parametrize(
    "content",
    ["", "camera: [", "camera: {}", "camera: null", "[]", "bad: 42"],
)
def test_invalid_yaml(tmp_path: Path, content: str) -> None:
    """Tệp hỏng hoặc thiếu khóa được báo rõ ràng."""
    path = tmp_path / "invalid.yaml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(SettingsError, match="invalid.yaml"):
        load_settings(path)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("index", -1),
        ("width", False),
        ("mirror", "no"),
        ("fps", 0),
        ("fps_window", 1),
        ("poll_ms", 0),
        ("height", 1.5),
    ],
)
def test_invalid_parameters(tmp_path: Path, key: str, value: object) -> None:
    """Loại giá trị gây lỗi kích thước, thời gian chờ hoặc tính FPS."""
    import yaml

    path = tmp_path / "bad.yaml"
    default = Path(__file__).parents[1] / "config" / "default.yaml"
    data = yaml.safe_load(default.read_text(encoding="utf-8"))
    group = "camera" if key in data["camera"] else "preview"
    data[group][key] = value
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(SettingsError, match=key):
        load_settings(path)
