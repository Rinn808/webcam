"""Xóa tên ứng dụng đã lưu trong nhật ký, giữ lại các mốc thời gian."""

import logging
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.focuscam.platform.process import setup_process
from src.focuscam.settings import SettingsError, load_settings
from src.focuscam.storage.journal import forget_apps


def main() -> int:
    """Mã thoát khác 0 khi chưa xóa được."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    try:
        count = forget_apps(load_settings().journal.path)
    except (SettingsError, sqlite3.Error) as exc:
        logging.error("Chưa xóa được: %s", exc)
        return 1
    print(f"Đã xóa tên ứng dụng ở {count} lần quay lại.")
    print("Để không ghi tiếp: đặt resume.track_apps: false trong config/default.yaml")
    return 0


if __name__ == "__main__":
    setup_process()
    raise SystemExit(main())
