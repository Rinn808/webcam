"""Bộ từ và các mẫu môi .npz; chỉ có số đo, không có ảnh hay video."""

import time
import unicodedata
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import yaml
from numpy.typing import NDArray

from ..settings import ROOT, SettingsError
from ..speech.config import LipSettings
from ..speech.segmenter import Segmenter
from .features import LipFrame, motion, resample

VOCAB_PATH = ROOT / "config" / "lip_vocab.yaml"
OTHER, SILENT = "_khac", "_im_lang"
MAX_WORDS = 30


@dataclass(frozen=True)
class Vocabulary:
    """Các từ cần ghi và cách ghi."""

    words: tuple[str, ...]
    samples: int
    seconds: float

    @property
    def labels(self) -> tuple[str, ...]:
        """Thêm hai lớp dùng để từ chối."""
        return (*self.words, OTHER, SILENT)


def remaining(vocab: Vocabulary, recorded: Sequence[str]) -> list[str]:
    """Các lượt còn thiếu, xen kẽ từng từ để các mẫu không giống nhau quá mức."""
    have = Counter(recorded)
    return [w for i in range(vocab.samples) for w in vocab.labels if have[w] <= i]


def normalize(word: str) -> str:
    """Gộp hai cách mã hóa dấu tiếng Việt thành một."""
    return unicodedata.normalize("NFC", word).strip().lower()


def load_vocab(path: Path = VOCAB_PATH) -> Vocabulary:
    """Báo tên tệp khi YAML sai."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        words = tuple(normalize(str(w)) for w in data["words"])
        if not 2 <= len(words) <= MAX_WORDS or len(set(words)) != len(words):
            raise ValueError(f"words cần 2 đến {MAX_WORDS} từ khác nhau")
        vocab = Vocabulary(words, int(data["samples"]), float(data["seconds"]))
        if vocab.samples < 1 or vocab.seconds <= 0:
            raise ValueError("samples và seconds phải là số dương")
        return vocab
    except (OSError, yaml.YAMLError, TypeError, KeyError, ValueError) as exc:
        raise SettingsError(f"Kiểm tra cấu hình {path}: {exc}") from exc


def word_frames(
    frames: Sequence[LipFrame], config: LipSettings
) -> list[LipFrame] | None:
    """Cắt phần môi cử động đầu tiên, cùng cách với lúc chạy thật."""
    cutter = Segmenter(config.pad_s, config.hold_s, config.min_s, config.max_s)
    for i, frame in enumerate(frames):
        moving = motion(frames[: i + 1], config.motion_window_s) >= config.motion_speed
        segment = cutter.update(moving, frame.time)
        if segment is not None:
            if segment.cut:
                return None
            return [f for f in frames if segment.start <= f.time <= segment.end]
    return None


def save_sample(folder: Path, word: str, frames: Sequence[LipFrame]) -> Path:
    """Mỗi mẫu một tệp để xóa riêng từng mẫu hỏng."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{word.replace(' ', '-')}_{time.time_ns()}.npz"
    np.savez_compressed(
        path,
        word=np.array(word),
        times=np.array([f.time for f in frames]),
        vectors=np.stack([f.vector for f in frames]),
    )
    return path


def load_samples(folder: Path, count: int) -> tuple[NDArray[np.float32], list[str]]:
    """Mọi mẫu đã đưa về count khung, kèm nhãn."""
    sequences, words = [], []
    for path in sorted(folder.glob("*.npz")):
        with np.load(path, allow_pickle=False) as data:
            frames = [
                LipFrame(float(t), v)
                for t, v in zip(data["times"], data["vectors"], strict=True)
            ]
            words.append(normalize(str(data["word"])))
        sequences.append(resample(frames, count))
    if not sequences:
        return np.empty((0, count, 0), np.float32), []
    return np.stack(sequences), words
