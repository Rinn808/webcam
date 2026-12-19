"""So một đoạn môi với các mẫu đã ghi và từ chối khi không đủ giống."""

import logging
from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from ..model import ModelError
from ..speech.config import LipSettings
from .dataset import OTHER, SILENT, load_samples

logger = logging.getLogger(__name__)
Sequence = NDArray[np.float32]
MIN_STD = 1e-3  # Kênh gần như đứng yên không được khuếch đại thành nhiễu


@dataclass(frozen=True)
class LipWord:
    """Từ đoán được và độ tin cậy trong [0, 1]."""

    text: str
    confidence: float


class BaseLipReader(ABC):
    """Nhận một đoạn đã resample, chọn trong bộ từ cố định."""

    def __init__(self, min_confidence: float) -> None:
        self._min = min_confidence

    @abstractmethod
    def predict(self, sequence: Sequence) -> LipWord:
        """Lớp gần nhất, chưa áp dụng ngưỡng."""

    def read(self, sequence: Sequence) -> LipWord | None:
        """None khi thiếu tin cậy, là từ ngoài bộ hoặc môi im."""
        word = self.predict(sequence)
        rejected = word.confidence < self._min or word.text in (OTHER, SILENT)
        return None if rejected else word


def dtw(templates: Sequence, query: Sequence, band: int) -> NDArray[np.float64]:
    """Khoảng cách trung bình mỗi bước giữa query và từng mẫu.

    Được lệch tối đa band khung nên nói nhanh hay chậm vẫn khớp. Các mẫu được
    tính cùng lúc bằng NumPy.
    """
    squares = (
        (templates**2).sum(axis=2)[:, :, None]
        + (query**2).sum(axis=1)[None, None, :]
        - 2 * templates @ query.T
    )
    cost = np.sqrt(np.maximum(squares, 0))
    n, rows, cols = cost.shape
    total = np.full((n, rows + 1, cols + 1), np.inf)
    total[:, 0, 0] = 0
    for i in range(1, rows + 1):
        for j in range(max(1, i - band), min(cols, i + band) + 1):
            best = np.minimum(total[:, i - 1, j], total[:, i, j - 1])
            best = np.minimum(best, total[:, i - 1, j - 1])
            total[:, i, j] = cost[:, i - 1, j - 1] + best
    return np.asarray(total[:, rows, cols] / rows)


class TemplateLipReader(BaseLipReader):
    """DTW và k mẫu gần nhất, dùng được từ 3 đến 5 mẫu mỗi từ."""

    def __init__(self, samples: Sequence, words: list[str], cfg: LipSettings) -> None:
        super().__init__(cfg.min_confidence)
        self._cfg = cfg
        flat = samples.reshape(-1, samples.shape[2])
        self._mean = flat.mean(axis=0)
        self._std = np.maximum(flat.std(axis=0), MIN_STD)
        self._samples = (samples - self._mean) / self._std
        self._words = words
        self._typical = self._same_word_distance()

    def _same_word_distance(self) -> float:
        # Hai lần ghi cùng một từ thường cách nhau bao xa: thước đo để từ chối.
        nearest = []
        for i, word in enumerate(self._words):
            same = [j for j, w in enumerate(self._words) if w == word and j != i]
            if same:
                found = dtw(self._samples[same], self._samples[i], self._cfg.band)
                nearest.append(found.min())
        if not nearest:
            raise ModelError("Cần ít nhất hai mẫu cho một từ. Ghi thêm mẫu môi.")
        return float(np.median(nearest))

    def predict(self, sequence: Sequence) -> LipWord:
        """Tin cậy bằng tỉ lệ phiếu nhân với độ gần so với mức thông thường."""
        query = (sequence - self._mean) / self._std
        distances = dtw(self._samples, query, self._cfg.band)
        votes: dict[str, float] = defaultdict(float)
        for i in np.argsort(distances)[: self._cfg.neighbors]:
            votes[self._words[i]] += 1 / (distances[i] + self._typical)
        best = max(votes, key=lambda word: votes[word])
        near = min(d for d, w in zip(distances, self._words, strict=True) if w == best)
        limit = self._typical * self._cfg.tolerance
        closeness = min(1.0, limit / near) if near > 0 else 1.0
        return LipWord(best, float(votes[best] / sum(votes.values()) * closeness))


def reader_ready(cfg: LipSettings) -> bool:
    """Đã có mẫu hoặc mạng; chưa có thì tắt đọc môi, micro vẫn dùng được."""
    if cfg.reader == "neural":
        ready, command = cfg.model_path.is_file(), "tasks.py train-lips"
    else:
        ready, command = any(cfg.data_dir.glob("*.npz")), "tasks.py record-lips"
    if not ready:
        logger.info("Đọc môi đang tắt vì chưa có dữ liệu. Chạy %s.", command)
    return ready


def load_reader(cfg: LipSettings) -> Callable[[Sequence], LipWord | None]:
    """Gọi trong tiến trình con của Worker."""
    if cfg.reader == "neural":
        from .neural import NeuralLipReader

        return NeuralLipReader.load(cfg).read
    try:
        samples, words = load_samples(cfg.data_dir, cfg.frames)
    except (OSError, ValueError, KeyError) as exc:
        raise ModelError(f"Mẫu môi trong {cfg.data_dir} bị hỏng: {exc}") from exc
    return TemplateLipReader(samples, words, cfg).read
