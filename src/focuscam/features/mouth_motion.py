"""Nhịp hàm và độ đa dạng khẩu hình trong vài giây, để tách nhai với nói."""

from collections import deque
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from ..settings import MouthSettings
from .extractor import FrameFeatures

Array = NDArray[np.float64]
# Thứ tự của FrameFeatures.mouth_shapes.
SHAPES = (
    *("jawForward", "jawLeft", "jawOpen", "jawRight", "mouthClose"),
    *("mouthDimpleLeft", "mouthDimpleRight", "mouthFrownLeft", "mouthFrownRight"),
    *("mouthFunnel", "mouthLeft", "mouthLowerDownLeft", "mouthLowerDownRight"),
    *("mouthPressLeft", "mouthPressRight", "mouthPucker", "mouthRight"),
    *("mouthRollLower", "mouthRollUpper", "mouthShrugLower", "mouthShrugUpper"),
    *("mouthSmileLeft", "mouthSmileRight", "mouthStretchLeft", "mouthStretchRight"),
    *("mouthUpperUpLeft", "mouthUpperUpRight"),
)
SPOKEN = [
    SHAPES.index(name)
    for name in SHAPES
    if name.startswith(
        ("mouthPucker", "mouthFunnel", "mouthStretch", "mouthRoll", "mouthPress")
    )
]
LEFT, RIGHT = SHAPES.index("mouthLeft"), SHAPES.index("mouthRight")


@dataclass(frozen=True)
class MouthMotion:
    """Số đo của cả cửa sổ; hàm đứng yên thì ba số đầu bằng 0."""

    lips_closed_ratio: float  # Phần thời gian môi khép dù hàm vẫn cử động
    rhythm_hz: float  # Số nhịp hàm mỗi giây
    regularity: float  # 1 là lặp lại y hệt, gần 0 là không có nhịp
    jaw_std: float  # Biên độ hàm, theo chiều cao mặt
    shape_variety: float  # Chu môi, tròn môi, kéo môi, mím môi thay đổi nhiều hay ít
    sway: float  # Miệng lệch trái phải nhiều hay ít


def rhythm(
    signal: Array, rate: float, low_hz: float, high_hz: float
) -> tuple[float, float]:
    """Tần số và độ đều theo tự tương quan: lệch đúng một nhịp thì tín hiệu trùng."""
    n = len(signal)
    time = np.arange(n)
    x = signal - np.polyval(np.polyfit(time, signal, 1), time)  # Bỏ trôi do gật đầu
    # Không xét độ trễ quá nửa cửa sổ, vì phần chồng ngắn dễ trùng ngẫu nhiên.
    lags = np.arange(int(rate / high_hz) - 1, min(int(rate / low_hz), n // 2) + 2)
    score = np.array(
        [
            x[:-k] @ x[k:] / max(np.linalg.norm(x[:-k]) * np.linalg.norm(x[k:]), 1e-12)
            for k in lags
        ]
    )
    peaks = np.flatnonzero((score[1:-1] >= score[:-2]) & (score[1:-1] > score[2:])) + 1
    if not len(peaks) or score[peaks].max() <= 0:
        return 0.0, 0.0
    # Hai, ba nhịp cũng trùng, nên lấy đỉnh sớm nhất gần bằng đỉnh cao nhất.
    best = peaks[score[peaks] >= 0.9 * score[peaks].max()][0]
    return float(rate / lags[best]), float(score[best])


class MouthWindow:
    """Cửa sổ trượt theo giây; nội suy về nhịp cố định nên không phụ thuộc FPS."""

    def __init__(self, config: MouthSettings) -> None:
        self._config = config
        self._times: deque[float] = deque()
        self._rows: deque[Array] = deque()

    def reset(self) -> None:
        """Mất mặt hoặc tạm dừng thì gom lại từ đầu."""
        self._times.clear()
        self._rows.clear()

    def update(
        self, features: FrameFeatures | None, rest_mar: float | None, now: float
    ) -> MouthMotion | None:
        """Trả None khi chưa đủ một cửa sổ liền mạch."""
        cfg = self._config
        jaw = features.jaw_drop if features is not None else None
        if (
            features is None
            or jaw is None
            or rest_mar is None
            or len(features.mouth_shapes) != len(SHAPES)
        ):
            self.reset()
            return None
        if self._times and now - self._times[-1] > cfg.gap_s:
            self.reset()
        shapes = np.array(features.mouth_shapes)
        closed = features.mar - rest_mar < cfg.lips_closed_delta
        sway = shapes[LEFT] - shapes[RIGHT]
        self._times.append(now)
        self._rows.append(np.array((jaw, closed, sway, *shapes[SPOKEN])))
        start = now - cfg.window_s
        while len(self._times) > 1 and self._times[1] <= start:
            self._times.popleft()
            self._rows.popleft()
        return self._measure(start) if self._times[0] <= start else None

    def _measure(self, start: float) -> MouthMotion:
        cfg = self._config
        times, rows = np.array(self._times), np.array(self._rows)
        grid = start + np.arange(round(cfg.window_s * cfg.rate_hz)) / cfg.rate_hz
        after = np.searchsorted(times, grid, side="right")
        span = times[after] - times[after - 1]
        weight = ((grid - times[after - 1]) / span)[:, None]
        rows = rows[after - 1] * (1 - weight) + rows[after] * weight
        spread = rows.std(axis=0)
        moving = spread[0] >= cfg.jaw_std_min
        hz, regularity = (
            rhythm(rows[:, 0], cfg.rate_hz, cfg.rhythm_min_hz, cfg.rhythm_max_hz)
            if moving
            else (0.0, 0.0)
        )
        return MouthMotion(
            lips_closed_ratio=float(rows[:, 1].mean()) if moving else 0.0,
            rhythm_hz=hz,
            regularity=regularity,
            jaw_std=float(spread[0]),
            shape_variety=float(spread[3:].mean()),
            sway=float(spread[2]),
        )
