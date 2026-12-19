"""Đo thời gian từng giai đoạn bằng trung bình trượt và ba loại FPS."""

import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

# Chạy song song với luồng chính nên không cộng thẳng vào thời gian mỗi khung.
BACKGROUND = frozenset({"face", "pose", "hands", "features", "classifier", "yolo"})
# Tổng của các giai đoạn phân tích, chỉ dùng tính processing FPS.
PROCESSING = "processing"
RECENT = 90  # Số mẫu cho panel, khoảng 3-6 giây


@dataclass(frozen=True)
class StageStats:
    """Một dòng của bảng hiệu năng."""

    name: str
    ms: float  # Trung bình mỗi lần chạy
    per_frame: float  # Số lần chạy trên mỗi khung hiển thị
    background: bool

    @property
    def frame_ms(self) -> float:
        """Chi phí quy về mỗi khung, để so các giai đoạn chạy thưa với chạy dày."""
        return self.ms * self.per_frame


class Profiler:
    """Panel dùng RECENT mẫu cuối; bảng khi thoát dùng cả window, khoảng 1-2 phút."""

    def __init__(
        self, window: int = 1800, clock: Callable[[], float] = time.perf_counter
    ) -> None:
        self._window = window
        self._clock = clock
        self._samples: dict[str, deque[tuple[float, float]]] = {}
        self._ticks: dict[str, deque[float]] = {}
        self.visible = False
        self.quality: str | None = None  # Mức hiện tại của QualityController
        # Khoảng cách từ tâm khung mặt vẽ ra đến tâm landmark của cùng frame, pixel.
        self.box_lag: deque[float] = deque(maxlen=RECENT)
        self.frame_ids: tuple[int, int] | None = None  # Ảnh đang hiện, kết quả vẽ lên

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        """Đo một khối lệnh, kể cả khi khối đó ném ngoại lệ."""
        start = self._clock()
        try:
            yield
        finally:
            end = self._clock()
            self.add(name, (end - start) * 1000, end)

    def add(self, name: str, ms: float, at: float | None = None) -> None:
        """Ghi một lần chạy đo từ nơi khác, ví dụ trong luồng nền."""
        samples = self._samples.setdefault(name, deque(maxlen=self._window))
        samples.append((self._clock() if at is None else at, ms))

    def tick(self, kind: str) -> None:
        """Đánh dấu một khung đã đọc, đã xử lý hoặc đã hiển thị."""
        ticks = self._ticks.setdefault(kind, deque(maxlen=self._window))
        ticks.append(self._clock())

    def fps(self, kind: str, last: int = RECENT) -> float | None:
        """Số lần tick mỗi giây trong last mốc gần nhất."""
        return _rate(list(self._ticks.get(kind, ()))[-last:])

    def stats(self, last: int = RECENT) -> list[StageStats]:
        """Các giai đoạn xếp theo chi phí mỗi khung, tốn nhất trước."""
        frames = self.fps("display", last)
        rows = []
        for name, history in list(self._samples.items()):
            if name == PROCESSING or not history:
                continue
            samples = list(history)[-last:]
            rate = _rate([t for t, _ in samples])
            per_frame = rate / frames if rate and frames else 1.0
            mean = sum(ms for _, ms in samples) / len(samples)
            rows.append(StageStats(name, mean, per_frame, name in BACKGROUND))
        return sorted(rows, key=lambda r: (r.background, -r.frame_ms))

    def table(self) -> str:
        """Bảng chữ cho Terminal, cùng số liệu với panel phím F."""
        lines = [f"{'Giai đoạn':<12}{'ms/lần':>9}{'lần/khung':>11}{'ms/khung':>10}"]
        for r in self.stats(self._window):
            note = "  (luồng nền)" if r.background else ""
            lines.append(
                f"{r.name:<12}{r.ms:>9.1f}{r.per_frame:>11.2f}{r.frame_ms:>10.1f}{note}"
            )
        rates = [
            f"{k} {_text(self.fps(k, self._window))}" for k in ("camera", "display")
        ]
        rates.append(f"processing {_text(self.processing_fps(self._window))}")
        lines.append("FPS: " + " · ".join(rates))
        if self.quality is not None:
            lines.append(f"Mức chất lượng lúc thoát: {self.quality}")
        return "\n".join(lines)

    def processing_fps(self, last: int = RECENT) -> float | None:
        """Số khung có thể phân tích mỗi giây nếu không phải chờ camera hay vẽ."""
        samples = list(self._samples.get(PROCESSING, ()))[-last:]
        total = sum(ms for _, ms in samples)
        return 1000 * len(samples) / total if total else None

    def reset(self) -> None:
        """Xóa số đo, ví dụ sau khi tạm dừng camera."""
        self._samples.clear()
        self._ticks.clear()
        self.box_lag.clear()


def _rate(times: list[float]) -> float | None:
    if len(times) < 2 or times[-1] <= times[0]:
        return None
    return (len(times) - 1) / (times[-1] - times[0])


def _text(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f}"


# Một bộ đo dùng chung như logging: các module chỉ cần `with PROFILER.stage(...)`.
PROFILER = Profiler()
