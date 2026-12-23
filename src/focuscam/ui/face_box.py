"""Khung quanh mặt, hoặc quanh thân khi gục bàn, màu theo mức tập trung."""

from collections.abc import Sequence
from functools import lru_cache
from math import cos, hypot, pi, radians, sin

import cv2
import numpy as np
from PIL import ImageColor

from ..activity.states import Activity, AttentionLevel
from ..analysis import AnalysisResult
from ..detectors.base import Frame
from ..detectors.observations import Box, Pose
from ..features.geometry import Points
from ..settings import BoxFilterSettings, OverlaySettings
from ..utils.one_euro import OneEuroFilter
from ..utils.profiler import PROFILER
from .style import Canvas, font, px, text_width

INK = "#0C1119"
MIN_SIDE = 4  # Khung nhỏ hơn số pixel này thì không vẽ
SHIFT = 4  # Số bit phần lẻ của pixel khi vẽ
CORNER_LENGTH, CORNER_ARC = 0.24, 0.1  # Theo cạnh ngắn của khung
BACK_LIGHT = 0.6  # Độ sáng các cạnh phía sau của hộp 3D
Color = tuple[float, float, float]


def body_box(pose: Pose | None) -> Box | None:
    """Hộp bao các mốc thân trên còn thấy, cần ít nhất hai điểm."""
    if pose is None:
        return None
    points = [p for p in (pose.nose, *pose.shoulders, *pose.elbows, *pose.wrists) if p]
    if len(points) < 2:
        return None
    xs, ys = zip(*points, strict=True)
    return min(xs), min(ys), max(xs), max(ys)


class BoxFilter:
    """One Euro cho từng số của (tâm x, tâm y, góc nghiêng, rộng, cao)."""

    def __init__(self, config: BoxFilterSettings) -> None:
        self._cfg = config
        self._key: str | None = None
        self._filters: list[OneEuroFilter] = []

    def update(
        self, key: str | None, values: Sequence[float], now: float
    ) -> list[float]:
        """Đổi từ mặt sang thân hoặc mất dấu thì đặt lại, không trượt khung."""
        if key != self._key:
            self._key = key
            kinds = [self._cfg.position] * 3 + [self._cfg.size] * 2
            self._filters = [OneEuroFilter(kind) for kind in kinds]
        if key is None:
            return []
        pairs = zip(self._filters, values, strict=True)
        return [f.update(v, now) for f, v in pairs]


def _corners(x: float, y: float, angle: float, width: float, height: float) -> Points:
    """Bốn đỉnh theo chiều kim đồng hồ, bắt đầu từ trên bên trái."""
    c, s = cos(angle) / 2, sin(angle) / 2
    across, down = np.array([c, s]) * width, np.array([-s, c]) * height
    middle = np.array([x, y])
    return np.array(
        [
            middle - across - down,
            middle + across - down,
            middle + across + down,
            middle - across + down,
        ]
    )


def _lines(
    region: Frame, lines: list[Points], closed: bool, color: Color, width: int
) -> None:
    """Giữ phần lẻ của pixel để khung trôi êm, không nhảy từng pixel."""
    fixed = [np.round(line * (1 << SHIFT)).astype(np.int32) for line in lines]
    cv2.polylines(region, fixed, closed, color, width, cv2.LINE_AA, SHIFT)


def _rounded_corners(quad: Points) -> list[Points]:
    """Mỗi góc gồm hai đoạn thẳng nối bằng một cung bo."""
    t = np.linspace(0, 1, 6)[:, None]
    lines = []
    for i, corner in enumerate(quad):
        before, after = quad[i - 1] - corner, quad[(i + 1) % 4] - corner
        # Cùng bán kính cho hai cạnh, nếu không góc của khung dài sẽ bị méo.
        short = min(np.linalg.norm(before), np.linalg.norm(after))
        a, b = (v / max(np.linalg.norm(v), 1e-6) * short for v in (before, after))
        start, end = corner + a * CORNER_ARC, corner + b * CORNER_ARC
        arc = start * (1 - t) ** 2 + corner * 2 * t * (1 - t) + end * t**2
        lines.append(
            np.vstack((corner + a * CORNER_LENGTH, arc, corner + b * CORNER_LENGTH))
        )
    return lines


def _upright(box: Box) -> tuple[float, ...]:
    x1, y1, x2, y2 = box
    return (x1 + x2) / 2, (y1 + y2) / 2, 0.0, x2 - x1, y2 - y1


def pulse(now: float, hz: float) -> float:
    """Độ sáng dao động 0,55–1 để nhấp nháy nhẹ, không tắt hẳn."""
    return 0.775 + 0.225 * sin(2 * pi * hz * now)


@lru_cache(maxsize=64)
def _tag(text: str, color: str) -> Frame:
    size = font(14, True)
    draw = Canvas(round(text_width(text, size)) + 16, 24, color)
    draw.text((8, 12), text, INK, size, anchor="lm")
    return draw.bgr()


class FaceBox:
    """Giữ trạng thái bộ lọc giữa các khung, không giữ ảnh."""

    def __init__(self, config: OverlaySettings) -> None:
        self._cfg = config
        self._filter = BoxFilter(config.box_filter)

    def draw(
        self, region: Frame, result: AnalysisResult, scale: float
    ) -> tuple[int, int] | None:
        """Vẽ vào vùng video đã thu nhỏ; trả chỗ trống ngay dưới khung."""
        focus = result.focus
        activity = focus.activity if focus else None
        if focus is None or activity is None:
            self._filter.update(None, (), 0.0)
            return None
        r = activity.result
        red = r.attention == AttentionLevel.DROWSY
        bright = pulse(focus.now, self._cfg.blink_hz) if red else 1.0
        rgb = ImageColor.getrgb(r.color)
        color = (rgb[2] * bright, rgb[1] * bright, rgb[0] * bright)

        cube = result.features.cube if result.features else ()
        if self._cfg.box_style == "cube3d" and cube and result.scene is not None:
            self._filter.update(None, (), 0.0)
            shape = np.array(cube, np.float64) * scale
            self._draw_back(region, shape, color)
            PROFILER.box_lag.append(0.0)  # Không lọc nên luôn trùng với trục
        else:
            quad = self._flat(region, result, focus.now, scale)
            if quad is None:
                return None
            shape = quad
        low, high = shape.min(axis=0), shape.max(axis=0)
        if (high - low < MIN_SIDE).any():
            return None
        front = shape[:4]
        if self._cfg.box_corners:
            _lines(region, _rounded_corners(front), False, color, px(3))
        else:
            _lines(region, [front], True, color, px(2))
        label = f"{r.label} · {r.confidence:.0%} · Focus {focus.score:.0f}"
        tag_end = self._draw_tag(region, _tag(label, r.color), low, high)
        return max(round(low[0]), 0), max(round(high[1]) + 1, tag_end)

    def _flat(
        self, region: Frame, result: AnalysisResult, now: float, scale: float
    ) -> Points | None:
        """Bốn đỉnh đã lọc của khung phẳng; đầu vào là tọa độ chuẩn hóa."""
        assert result.focus is not None and result.focus.activity is not None
        size = np.array(region.shape[1::-1], np.float64)
        scene, features = result.scene, result.features
        key: str | None = None
        raw: tuple[float, ...] = ()
        if scene is None:
            pass
        elif scene.face_box is not None:
            if self._cfg.box_style == "rotated" and features and features.rolled:
                x, y, w, h = np.array(features.rolled) * scale / [*size, *size]
                key, raw = "rotated", (x, y, radians(features.roll), w, h)
            else:
                key, raw = "face", _upright(scene.face_box)
        elif result.focus.activity.result.activity == Activity.SLEEPING:
            body = body_box(scene.pose)
            if body is not None:
                key, raw = "body", _upright(body)
        smooth = self._filter.update(key, raw, now)
        if key is None:
            return None
        x, y, angle, w, h = smooth
        PROFILER.box_lag.append(
            hypot(*((x - raw[0], y - raw[1]) * size))  # Cùng frame, cùng landmark
        )
        grow = 1 + 2 * self._cfg.box_padding
        width, height = np.array([w, h]) * size * grow
        quad = _corners(x * size[0], y * size[1], angle, width, height)
        # Khung thẳng giữ viền trong ảnh khi mặt sát mép; khung nghiêng thì cắt.
        return quad if key == "rotated" else np.clip(quad, 0, size - 1)

    def _draw_back(self, region: Frame, cube: Points, color: Color) -> None:
        """Các cạnh mảnh và tối hơn cho ra chiều sâu."""
        dim = (color[0] * BACK_LIGHT, color[1] * BACK_LIGHT, color[2] * BACK_LIGHT)
        sides = [cube[[i, i + 4]] for i in range(4)]
        _lines(region, sides, False, dim, px(1))
        _lines(region, [cube[4:], cube[:4]], True, dim, px(1))

    @staticmethod
    def _draw_tag(region: Frame, tag: Frame, low: Points, high: Points) -> int:
        """Nhãn nằm trên khung, hết chỗ thì xuống dưới; trả mép dưới của nhãn."""
        (h, w), (th, tw) = region.shape[:2], tag.shape[:2]
        if tw > w or th > h:
            return 0
        top = round(low[1])
        y = min(max(top - th if top >= th else round(high[1]) + 1, 0), h - th)
        x = min(max(round(low[0]), 0), w - tw)
        region[y : y + th, x : x + tw] = tag
        return y + th
