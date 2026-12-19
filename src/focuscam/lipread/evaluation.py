"""Đánh giá bộ đọc môi bằng kiểm tra chéo trên các mẫu đã ghi."""

from collections import Counter
from collections.abc import Callable

import numpy as np

from .reader import BaseLipReader, LipWord, Sequence

MIN_SAMPLES = 3
MAX_FOLDS = 5
Build = Callable[[Sequence, list[str]], BaseLipReader]


def cross_validate(samples: Sequence, words: list[str], build: Build) -> list[LipWord]:
    """Mỗi mẫu được đoán bởi bộ đọc chưa từng thấy mẫu đó."""
    counts = Counter(words)
    if len(counts) < 2 or min(counts.values()) < MIN_SAMPLES:
        raise ValueError(f"Cần ít nhất 2 từ, mỗi từ {MIN_SAMPLES} mẫu.")
    folds = min(MAX_FOLDS, *counts.values())
    seen: Counter[str] = Counter()
    fold = []
    for word in words:  # Chia vòng tròn để mỗi phần có đủ các từ
        fold.append(seen[word] % folds)
        seen[word] += 1
    found: dict[int, LipWord] = {}
    for k in range(folds):
        train = [i for i, f in enumerate(fold) if f != k]
        reader = build(samples[np.array(train)], [words[i] for i in train])
        for i, f in enumerate(fold):
            if f == k:
                found[i] = reader.predict(samples[i])
    return [found[i] for i in range(len(words))]


def accuracy(words: list[str], found: list[LipWord]) -> float:
    """Tỉ lệ đoán đúng trước khi áp dụng ngưỡng từ chối."""
    return float(np.mean([w == f.text for w, f in zip(words, found, strict=True)]))


def confusion_table(words: list[str], found: list[LipWord]) -> str:
    """Hàng là từ thật, cột là từ đoán được, đánh số theo cùng thứ tự."""
    names = sorted(set(words))
    cells = Counter((w, f.text) for w, f in zip(words, found, strict=True))
    width = max(len(name) for name in names) + 4
    lines = [" " * width + "".join(f"{i + 1:>4}" for i in range(len(names)))]
    for i, actual in enumerate(names):
        counts = "".join(f"{cells[actual, guess] or '·':>4}" for guess in names)
        lines.append(f"{i + 1:>2}. {actual:<{width - 4}}{counts}")
    return "\n".join(lines)
