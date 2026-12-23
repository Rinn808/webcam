"""Chấm bộ nhận diện hành động trên các bản ghi có nhãn thật."""

import argparse
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import build_monitor
from src.focuscam.alerts.config import load_alerts
from src.focuscam.evaluation import (
    Second,
    describe_evaluation,
    judge,
    split_people,
    summarize_evaluation,
)
from src.focuscam.evaluation_alerts import AlertTally, judge_alerts, merge
from src.focuscam.files import atomic_write
from src.focuscam.platform.process import setup_process
from src.focuscam.settings import ROOT, SettingsError, load_settings
from src.focuscam.storage.recording import RecordingError, read_recording

BASELINE = ROOT / "baseline" / "moc_buoc_B.json"


def compare(now: dict[str, Any]) -> str:
    """Chỉ so khi cùng một bộ tệp, vì đổi dữ liệu thì điểm đổi theo."""
    if not BASELINE.is_file():
        return "Chưa có mốc. Lưu mốc bằng: python3 tasks.py evaluate --save-baseline"
    old = json.loads(BASELINE.read_text(encoding="utf-8"))
    if old["files"] != now["files"]:
        return "Không so với mốc: bộ tệp đã khác."
    before, after = old["macro_f1"] or 0.0, now["macro_f1"] or 0.0
    state = "GIẢM" if after < before else "không giảm"
    return f"So với mốc: macro-F1 {before:.0%} → {after:.0%}, {state}."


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
    parser.add_argument(
        "--save-baseline", action="store_true", help=f"Lưu kết quả vào {BASELINE.name}."
    )
    args = parser.parse_args()
    try:
        config = load_settings()
        files = args.files or sorted(config.journal.recordings_dir.glob("*.jsonl"))
        rules = load_alerts()
        seconds: list[Second] = []
        alerts: dict[str, list[AlertTally]] = {}
        for path in files:
            recording = read_recording(path)
            found = judge(path.stem, recording, config, build_monitor)
            alerts[path.stem] = judge_alerts(recording, config, rules, build_monitor)
            if not found:
                print(f"Bỏ qua {path.name}: không có đoạn nào gắn nhãn để chấm.")
            seconds += found
        if not seconds:
            print("Chưa có bản ghi nào có nhãn. Xem docs/ghi-kich-ban.md.")
            return 1
        test, tuning = split_people(seconds, config.evaluation)
        used = {s.source for s in test or tuning}
        tallies = merge([t for name in used for t in alerts[name]])
        title = f"Đánh giá hành động {time.strftime('%d/%m/%Y %H:%M')}"
        text = describe_evaluation(seconds, config, title, tallies)
        summary = summarize_evaluation(seconds, config, tallies)
        text += f"\n{compare(summary)}\n"
        if args.save_baseline:
            data = {"date": time.strftime("%Y-%m-%d"), **summary}
            body = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
            atomic_write(BASELINE, body.encode("utf-8"))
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
