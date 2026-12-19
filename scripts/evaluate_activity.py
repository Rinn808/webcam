"""Chấm bộ nhận diện hành động trên các bản ghi có nhãn thật."""

import argparse
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import build_monitor
from src.focuscam.evaluation import Second, describe_evaluation, judge
from src.focuscam.files import atomic_write
from src.focuscam.platform.process import setup_process
from src.focuscam.settings import SettingsError, load_settings
from src.focuscam.storage.recording import RecordingError, read_recording


def free_path(folder: Path, day: str) -> Path:
    """Không ghi đè báo cáo cũ cùng ngày, vì đó có thể là mốc để so sánh."""
    path, number = folder / f"eval_{day}.md", 1
    while path.exists():
        number += 1
        path = folder / f"eval_{day}_{number}.md"
    return path


def main() -> int:
    """Chấm mọi tệp trong recordings nếu không chỉ tệp nào."""
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s | %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path, metavar="TỆP")
    args = parser.parse_args()
    try:
        config = load_settings()
        files = args.files or sorted(config.journal.recordings_dir.glob("*.jsonl"))
        seconds: list[Second] = []
        for path in files:
            found = judge(path.stem, read_recording(path), config, build_monitor)
            if not found:
                print(f"Bỏ qua {path.name}: không có đoạn nào gắn nhãn để chấm.")
            seconds += found
        if not seconds:
            print("Chưa có bản ghi nào có nhãn. Xem docs/ghi-kich-ban.md.")
            return 1
        text = describe_evaluation(
            seconds, config, f"Đánh giá hành động {time.strftime('%d/%m/%Y %H:%M')}"
        )
        folder = config.journal.reports_dir
        folder.mkdir(parents=True, exist_ok=True)
        path = free_path(folder, time.strftime("%Y-%m-%d"))
        atomic_write(path, text.encode("utf-8"))
    except (SettingsError, RecordingError, OSError) as exc:
        logging.error("%s", exc)
        return 1
    print(f"\n{text}\nĐã lưu {path}")
    return 0


if __name__ == "__main__":
    setup_process()
    raise SystemExit(main())
