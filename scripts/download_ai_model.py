"""Tải model thị giác chạy trên máy."""

import logging
import sys
from pathlib import Path

from huggingface_hub import snapshot_download

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.focuscam.platform.factory import get_platform_services
from src.focuscam.platform.process import setup_process
from src.focuscam.settings import SettingsError, load_settings


def main() -> int:
    """Phần đã có trên máy được giữ lại, tải dở thì tải tiếp."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    try:
        config = load_settings()
        ai = config.ai
        if "mlx" not in get_platform_services(config.platform).engines:
            logging.error("Model trên máy chỉ chạy được trên Mac chip Apple.")
            return 1
        logging.info("Đang tải %s, có thể tới vài GB...", ai.local_repo)
        snapshot_download(
            ai.local_repo, revision=ai.local_revision, local_dir=ai.local_path
        )
    except (SettingsError, OSError) as exc:
        logging.error("Không tải được model AI. %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    setup_process()
    raise SystemExit(main())
