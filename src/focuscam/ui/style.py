"""Màu và phông chữ chung của giao diện."""

from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..detectors.base import Frame
from ..settings import ROOT

BACKGROUND, PANEL = "#0C1119", "#141B26"
TEXT, MUTED, LINE = "#F3F6FA", "#A5B4C6", "#303C4E"
MINT, GOLD = "#59E0BA", "#FBC875"

_FONTS = ROOT / "assets" / "fonts"
_paths = (_FONTS / "BeVietnamPro-Regular.ttf", _FONTS / "BeVietnamPro-Bold.ttf")


_scale = 1.0


def use_scale(scale: float) -> None:
    """Tỉ lệ màn hình, đặt một lần trước khi dựng giao diện."""
    global _scale
    _scale = scale
    font.cache_clear()


def px(value: float) -> int:
    """Đổi độ dài ở 100% sang điểm ảnh thật."""
    return round(value * _scale)


def use_font(regular: Path, bold: Path) -> None:
    """Đổi phông theo cấu hình trước khi vẽ giao diện."""
    global _paths
    _paths = regular, bold
    font.cache_clear()


def to_bgr(image: Image.Image) -> Frame:
    """Đổi ảnh Pillow đã vẽ xong sang thứ tự màu của OpenCV."""
    return np.asarray(cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR), np.uint8)


@lru_cache
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """Phông tiếng Việt đóng gói sẵn hoặc phông trong cấu hình."""
    return ImageFont.truetype(str(_paths[bold]), size * _scale)


class Canvas:
    """Nhận tọa độ ở 100% và vẽ thẳng ở kích thước thật nên chữ luôn nét."""

    def __init__(self, width: int, height: int, color: str) -> None:
        self._image = Image.new("RGB", (px(width), px(height)), color)
        self._draw = ImageDraw.Draw(self._image)

    def _box(self, box: Sequence[float]) -> tuple[int, int, int, int]:
        x1, y1, x2, y2 = box  # Pillow tính cả điểm cuối
        return px(x1), px(y1), px(x2 + 1) - 1, px(y2 + 1) - 1

    def rectangle(
        self,
        box: Sequence[float],
        fill: str | None = None,
        outline: str | None = None,
        width: int = 1,
    ) -> None:
        """Hình chữ nhật."""
        self._draw.rectangle(self._box(box), fill, outline, px(width))

    def rounded_rectangle(
        self,
        box: Sequence[float],
        radius: int,
        fill: str | None = None,
        outline: str | None = None,
        width: int = 1,
    ) -> None:
        """Hình chữ nhật bo góc."""
        self._draw.rounded_rectangle(
            self._box(box), px(radius), fill, outline, px(width)
        )

    def ellipse(self, box: Sequence[float], fill: str) -> None:
        """Hình tròn đặc."""
        self._draw.ellipse(self._box(box), fill)

    def arc(
        self, box: Sequence[float], start: int, end: int, fill: str, width: int
    ) -> None:
        """Cung tròn."""
        self._draw.arc(self._box(box), start, end, fill, px(width))

    def line(self, points: Sequence[float], fill: str, width: int = 1) -> None:
        """Đoạn thẳng."""
        self._draw.line([px(v) for v in points], fill, px(width))

    def text(
        self,
        xy: tuple[float, float],
        text: str,
        fill: str,
        font: ImageFont.FreeTypeFont,
        anchor: str | None = None,
    ) -> None:
        """Chữ; font đã ở kích thước thật."""
        self._draw.text((px(xy[0]), px(xy[1])), text, fill, font, anchor)

    def bgr(self, size: tuple[int, int] | None = None) -> Frame:
        """Ảnh cho OpenCV, thu về size ở 100% nếu có."""
        if size is not None:
            return to_bgr(self._image.resize((px(size[0]), px(size[1]))))
        return to_bgr(self._image)


def text_width(text: str, face: ImageFont.FreeTypeFont) -> float:
    """Độ rộng chữ quy về 100%."""
    return face.getlength(text) / _scale
