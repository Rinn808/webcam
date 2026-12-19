"""One Euro Filter (Casiez, Roussel và Vogel, CHI 2012).

Bộ lọc thông thấp tự đổi độ mạnh: tín hiệu đứng yên thì lọc mạnh cho hết rung,
tín hiệu chạy nhanh thì gần như không lọc để bám ngay.
"""

from dataclasses import dataclass
from math import pi


@dataclass(frozen=True)
class OneEuroSettings:
    """Tần số cắt tính bằng Hz; càng cao thì bám càng sát nhưng càng rung."""

    min_cutoff: float  # Khi đứng yên
    beta: float  # Mỗi đơn vị tốc độ nâng tần số cắt thêm bao nhiêu
    d_cutoff: float  # Lọc chính tốc độ, cao thì nhận ra chuyển động sớm hơn

    def __post_init__(self) -> None:
        for name in ("min_cutoff", "d_cutoff", "beta"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{name} phải là số")
            if not 0 <= value < float("inf") or (name != "beta" and value == 0):
                raise ValueError(f"{name} phải lớn hơn 0, riêng beta được bằng 0")


def _weight(cutoff: float, dt: float) -> float:
    return 1 / (1 + 1 / (2 * pi * cutoff * dt))


class OneEuroFilter:
    """Lọc một số thực theo thời gian thật, không phụ thuộc FPS."""

    def __init__(self, config: OneEuroSettings) -> None:
        self._cfg = config
        self._now: float | None = None
        self._raw = self._value = self._speed = 0.0

    def update(self, raw: float, now: float) -> float:
        """Giá trị đầu tiên đi thẳng qua; cùng một mốc thời gian thì giữ nguyên."""
        if self._now is None:
            self._value = raw
        elif now <= self._now:
            return self._value
        else:
            dt = now - self._now
            speed = (raw - self._raw) / dt
            self._speed += _weight(self._cfg.d_cutoff, dt) * (speed - self._speed)
            cutoff = self._cfg.min_cutoff + self._cfg.beta * abs(self._speed)
            self._value += _weight(cutoff, dt) * (raw - self._value)
        self._raw, self._now = raw, now
        return self._value
