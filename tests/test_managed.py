"""Một tệp cấu hình cho cả tổ chức, không tắt được quyền riêng tư."""

from pathlib import Path

import pytest

from focuscam.settings import DEFAULT_PATH, SettingsError, load_settings, read_config


def _load(tmp_path: Path, text: str):
    path = tmp_path / "focuscam.yaml"
    path.write_text(text, encoding="utf-8")
    return load_settings(managed=path)


def test_it_can_preset_allowed_values(tmp_path) -> None:
    """Chỉ ghi mục muốn đổi, phần còn lại giữ mặc định."""
    text = "camera: {index: 1}\nprivacy: {keep_days: 7}\nupdate: {enabled: false}\n"
    config, default = _load(tmp_path, text), load_settings()
    assert config.camera.index == 1 and config.camera.width == default.camera.width
    assert config.privacy.keep_days == 7 and not config.update.enabled


def test_missing_or_empty_file_changes_nothing(tmp_path) -> None:
    """Máy cá nhân không có tệp này."""
    assert load_settings(managed=tmp_path / "không có.yaml") == load_settings()
    assert _load(tmp_path, "# chưa đặt gì\n") == load_settings()


@pytest.mark.parametrize(
    "text",
    [
        "privacy: {keep_days: 31}",
        "privacy: {keep_days: 0}",
        "privacy: {consent_path: /tmp/x}",
        "journal: {save_snapshots: true}",
        "storage: {data_dir: /Volumes/chung}",
        "speech: {mic_on_start: true}",
        "speech: {save_transcripts: true}",
        "ai: {provider: local}",
        "update: {public_key: abc}",
        "update: {url: 'https://x'}",
        "support: {logs_dir: /tmp}",
        "resume: {track_apps: 'có'}",
        "khong_co: 1",
        "camera: 3",
        "[1, 2]",
        "camera: {index: 1",
    ],
)
def test_locked_or_wrong_values_stop_the_app(tmp_path, text) -> None:
    """Không âm thầm bỏ qua: lỗi nêu tên tệp để IT sửa."""
    with pytest.raises(SettingsError, match=r"focuscam\.yaml"):
        _load(tmp_path, text)


def test_sample_file_for_it_is_valid() -> None:
    """Tệp mẫu trong docs dùng được ngay và nêu đủ mọi mục cho phép."""
    from focuscam.settings import MANAGED_KEYS

    path = DEFAULT_PATH.parents[1] / "docs" / "focuscam-mau.yaml"
    load_settings(managed=path)
    sample = read_config(path)
    for section, keys in MANAGED_KEYS.items():
        assert section in sample and set(sample[section]) <= keys
