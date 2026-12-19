"""Huấn luyện mạng GRU từ các mẫu môi, in độ chính xác và ma trận nhầm lẫn."""

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.focuscam.lipread.dataset import load_samples
from src.focuscam.lipread.evaluation import accuracy, confusion_table, cross_validate
from src.focuscam.lipread.neural import NeuralLipReader
from src.focuscam.lipread.reader import TemplateLipReader
from src.focuscam.model import ModelError
from src.focuscam.platform.accelerator import torch_device
from src.focuscam.platform.paths import migrate
from src.focuscam.platform.process import setup_process
from src.focuscam.settings import ROOT, SettingsError, load_settings


def main() -> int:
    """So hai bộ đọc bằng kiểm tra chéo rồi lưu mạng học từ mọi mẫu."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    try:
        config = load_settings()
        migrate(ROOT, config.data_dir)
        cfg = config.speech.lips
        samples, words = load_samples(cfg.data_dir, cfg.frames)
        device = torch_device(cfg.device)
        print(f"{len(words)} mẫu, {len(set(words))} lớp, chạy trên {device}")
        for name, build in (
            ("template (DTW + kNN)", lambda x, y: TemplateLipReader(x, y, cfg)),
            ("neural (GRU)", lambda x, y: NeuralLipReader.train(x, y, cfg)),
        ):
            found = cross_validate(samples, words, build)
            rejected = sum(f.confidence < cfg.min_confidence for f in found)
            print(f"\n{name}: đúng {accuracy(words, found):.0%}", end=", ")
            print(f"{rejected}/{len(found)} mẫu dưới ngưỡng tin cậy")
            print(confusion_table(words, found))
        NeuralLipReader.train(samples, words, cfg).save(cfg)
    except (SettingsError, ModelError, OSError, KeyError, ValueError) as exc:
        logging.error("Không huấn luyện được. %s Ghi thêm: tasks.py record-lips.", exc)
        return 1
    print(f"\nĐã lưu {cfg.model_path}. Đặt speech.lips.reader: neural để dùng.")
    return 0


if __name__ == "__main__":
    setup_process()
    raise SystemExit(main())
