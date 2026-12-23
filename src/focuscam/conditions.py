"""Điều kiện quay: tối, ngược sáng, khẩu trang. Chỉ đo màu và độ sáng, không lưu ảnh."""

from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray

from .behavior.smoothing import Hysteresis
from .detectors.base import Frame
from .settings import ConditionSettings

DARK = "Không đủ ánh sáng"
STEP = 16  # Lấy một điểm mỗi 16 điểm ảnh, đủ để đo độ sáng
FOREHEAD = [9, 151, 107, 336, 108, 337, 66, 296]
LOWER_FACE = [164, 18, 200, 205, 425]  # Nhân trung, cằm, hai má dưới
LIPS = [0, 17, 37, 267, 84, 314]
BGR_WEIGHTS = (0.114, 0.587, 0.299)
Points = NDArray[np.floating]


@dataclass(frozen=True)
class Conditions:
    """Những điều kiện khiến một phần phép đo không đáng tin."""

    dark: bool = False
    backlit: bool = False
    masked: bool = False


CLEAR = Conditions()


def _luma(pixels: Frame) -> float:
    return float(pixels.reshape(-1, 3).mean(axis=0) @ BGR_WEIGHTS)


def _face_luma(frame: Frame, points: Points) -> float | None:
    h, w = frame.shape[:2]
    x1, y1 = np.clip(points.min(axis=0), 0, (w, h)).astype(int)
    x2, y2 = np.clip(points.max(axis=0), 0, (w, h)).astype(int)
    face = frame[y1:y2:4, x1:x2:4]
    return _luma(face) if face.size else None


def _color(frame: Frame, points: Points, ids: list[int]) -> NDArray[np.float64] | None:
    """Màu trung vị quanh các mốc, chỉ lấy hai kênh màu để ít phụ thuộc bóng đổ."""
    size = max(2, round(float(np.ptp(points[:, 0])) / 40))
    patches = []
    for x, y in points[ids].astype(int):
        patch = frame[
            max(y - size, 0) : max(y + size + 1, 0),
            max(x - size, 0) : max(x + size + 1, 0),
        ]
        patches.append(patch.reshape(-1, 3))
    pixels = np.concatenate(patches)
    if not pixels.size:
        return None
    middle = np.median(pixels, axis=0).astype(np.uint8).reshape(1, 1, 3)
    return cv2.cvtColor(middle, cv2.COLOR_BGR2LAB)[0, 0, 1:].astype(np.float64)


class ConditionMonitor:
    """Theo dõi ánh sáng mỗi khung và khẩu trang theo nhịp thưa."""

    def __init__(self, config: ConditionSettings) -> None:
        self._cfg = config
        self._dark = Hysteresis(config.dark_s)
        self._backlit = Hysteresis(config.dark_s)
        self._mask = Hysteresis(config.mask_s)
        self._mask_at: float | None = None
        self._forced: bool | None = None  # Phím K; None là tự nhận
        self._masked = False

    def reset(self) -> None:
        """Sau lúc tạm dừng thì đo lại từ đầu; lựa chọn bằng phím K vẫn giữ."""
        for gate in (self._dark, self._backlit, self._mask):
            gate.reset()
        self._mask_at = None

    def toggle_mask(self) -> None:
        """Người dùng sửa khi app nhận sai."""
        self._forced = not self._masked
        self._masked = self._forced

    def update(self, frame: Frame, points: Points | None, now: float) -> Conditions:
        """Mặt được màn hình soi sáng thì không tính là tối, dù cả phòng tối."""
        cfg = self._cfg
        room = _luma(frame[::STEP, ::STEP])
        face = None if points is None else _face_luma(frame, points)
        light = room if face is None else face
        dark = self._dark.update(light < cfg.dark_luma, light > cfg.light_luma, now)
        shaded = face is not None and face < cfg.backlight_ratio * room
        backlit = self._backlit.update(shaded, not shaded, now)
        if points is not None and not dark:
            self._look_for_mask(frame, points, now)
        self._masked = self._mask.active if self._forced is None else self._forced
        return Conditions(dark, backlit, self._masked)

    def _look_for_mask(self, frame: Frame, points: Points, now: float) -> None:
        cfg = self._cfg
        if self._mask_at is not None and now - self._mask_at < cfg.mask_interval_s:
            return
        self._mask_at = now
        upper, lower, lips = (
            _color(frame, points, ids) for ids in (FOREHEAD, LOWER_FACE, LIPS)
        )
        if upper is None or lower is None or lips is None:
            return
        change = float(np.hypot(*(upper - lower)))
        redder = float(lips[0] - lower[0])
        self._mask.update(
            change > cfg.mask_color and redder < cfg.mask_lips,
            change < cfg.bare_color or redder > cfg.bare_lips,
            now,
        )
