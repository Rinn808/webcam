"""Cắt khoảng lặng và chỉnh âm lượng để mọi câu nghe đều nhau."""

import numpy as np
from numpy.typing import NDArray

Audio = NDArray[np.float32]
FRAME_S = 0.01
SILENCE_DB = 35.0  # Thấp hơn đoạn to nhất chừng này thì coi là lặng
PAD_S = (0.06, 0.12)  # Giữ lại phụ âm đầu nhẹ và đuôi câu
FADE_S = 0.005
PEAK = 0.89  # -1 dBFS


def polish(samples: Audio, rate: int, level_dbfs: float) -> Audio:
    """Một kênh, cắt hai đầu, đưa phần có tiếng về level_dbfs."""
    if samples.ndim == 2:
        samples = samples.mean(axis=1)
    samples = samples - samples.mean()
    size = round(rate * FRAME_S)
    count = len(samples) // size
    if not count or not np.isfinite(samples).all():
        raise ValueError("Âm thanh quá ngắn hoặc bị hỏng")
    frames = samples[: count * size].reshape(count, size)
    levels = np.sqrt((frames**2).mean(axis=1))
    if levels.max() < 1e-4:
        raise ValueError("Không nghe thấy tiếng nói")
    voiced = np.flatnonzero(levels > levels.max() * 10 ** (-SILENCE_DB / 20))
    start = max(0, voiced[0] * size - round(PAD_S[0] * rate))
    end = (voiced[-1] + 1) * size + round(PAD_S[1] * rate)
    loud = np.sqrt((levels[voiced] ** 2).mean())
    out = samples[start:end] * (10 ** (level_dbfs / 20) / loud)
    out *= min(1.0, PEAK / np.abs(out).max())
    edge = min(round(FADE_S * rate), len(out) // 2)
    ramp = np.linspace(0, 1, edge)
    out[:edge] *= ramp
    out[len(out) - edge :] *= ramp[::-1]
    return out.astype(np.float32)
