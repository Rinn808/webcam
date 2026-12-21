"""Dựng giao diện tiếng Việt trong bộ nhớ, giữ đúng tỉ lệ hình webcam."""

import time
from collections.abc import Sequence
from functools import lru_cache

import cv2

from ..analysis import AnalysisResult
from ..detectors.base import Frame
from ..settings import OverlaySettings, PreviewSettings
from ..speech.microphone import MicState
from ..storage.journal import Event
from ..utils.profiler import PROFILER
from . import perf
from .face_box import FaceBox
from .focus import STRIP_HEIGHT, focus_strip
from .metrics import SIDEBAR, draw_axes, draw_prompt, metrics_panel
from .people import draw_others, people_text
from .style import (
    BACKGROUND,
    GOLD,
    LINE,
    MINT,
    MUTED,
    PANEL,
    TEXT,
    Canvas,
    font,
    px,
    text_width,
    use_font,
    use_scale,
)

HEADER, FOOTER = 64, 56
KEY_GAP = 16  # Khoảng cách giữa các phím ở chân cửa sổ
LOCK_SPACE = 46  # Biểu tượng khóa và lề phải
BANNER_FONT, BANNER_FONT_MIN = 18, 12
CAPTION_FONT, CAPTION_STEP, CAPTION_LINES = 21, 28, 2
MIC_LEFT = 200  # Ngay sau tên ứng dụng
PERF_REFRESH_S = 0.5  # Số liệu nhảy nhanh hơn thì mắt không kịp đọc


def _header(draw: Canvas, width: int, paused: bool) -> None:
    draw.rectangle((0, 0, width, HEADER - 1), fill=PANEL)
    draw.rounded_rectangle((22, 15, 56, 49), radius=10, fill=MINT)
    draw.rounded_rectangle((29, 22, 49, 42), radius=6, outline=PANEL, width=2)
    draw.ellipse((35, 28, 43, 36), fill=PANEL)
    draw.text((68, 31), "FocusCam", TEXT, font=font(23, True), anchor="lm")

    accent = GOLD if paused else MINT
    label = "Camera đã tắt" if paused else "Camera đang bật"
    x = width - 150
    draw.text((x, 31), label, accent, font=font(16, True), anchor="rm")
    dot = x - round(text_width(label, font(16, True))) - 14
    draw.ellipse((dot - 4, 28, dot + 4, 36), fill=accent)
    draw.line((width - 130, 20, width - 130, 44), fill=LINE)
    draw.text((width - 22, 32), "FPS", MUTED, font=font(14, True), anchor="rm")


def _footer(draw: Canvas, width: int, y: int, paused: bool) -> None:
    draw.rectangle((0, y, width, y + FOOTER), fill=PANEL)
    y += FOOTER // 2
    action = "Tiếp tục" if paused else "Tạm dừng"
    keys = [("P", action), ("Q", "Thoát")]
    if not paused:
        keys += [
            ("C", "Hiệu chuẩn"),
            ("L", "Trục 3D"),
            ("S", "Hoãn"),
            ("D", "Không làm phiền"),
            ("F", "Hiệu năng"),
            ("R", "Ghi"),
            ("M", "Mic"),
        ]
    x = 22
    for key, name in keys:
        draw.rounded_rectangle(
            (x, y - 13, x + 27, y + 13), 6, fill="#232E3E", outline="#415065"
        )
        draw.text((x + 14, y), key, TEXT, font=font(15, True), anchor="mm")
        draw.text((x + 38, y), name, TEXT, font=font(16), anchor="lm")
        x += 38 + round(text_width(name, font(16))) + KEY_GAP

    label = "Chỉ xử lý trên máy"
    if x + text_width(label, font(15)) + LOCK_SPACE > width:
        return  # Cửa sổ hẹp: ưu tiên phím tắt
    draw.text((width - 22, y), label, MUTED, font=font(15), anchor="rm")
    x = width - 40 - round(text_width(label, font(15)))
    draw.arc((x - 4, y - 8, x + 4, y + 2), 180, 360, fill=MUTED, width=2)
    draw.rounded_rectangle((x - 6, y - 3, x + 6, y + 7), 2, outline=MUTED, width=2)


def window_size(config: PreviewSettings) -> tuple[int, int]:
    """Kích thước cả cửa sổ ở 100%."""
    return config.width, HEADER + config.height + STRIP_HEIGHT + FOOTER


def _background(config: PreviewSettings, paused: bool) -> Frame:
    w, h = config.width, config.height + STRIP_HEIGHT
    draw = Canvas(w, HEADER + h + FOOTER, BACKGROUND)
    _header(draw, w, paused)
    _footer(draw, w, HEADER + h, paused)
    if paused:
        x, y = w // 2, HEADER + h // 2
        draw.ellipse((x - 35, y - 76, x + 35, y - 6), fill="#2E2923")
        for offset in (-10, 3):
            left = x + offset
            draw.rounded_rectangle((left, y - 53, left + 7, y - 29), 3, fill=GOLD)
        draw.text((x, y + 28), "Đã tạm dừng", TEXT, font=font(25, True), anchor="mm")
        message = "Nhấn P để bật lại camera."
        draw.text((x, y + 65), message, MUTED, font=font(17), anchor="mm")
    return draw.bgr()


@lru_cache(maxsize=8)
def _banner(text: str, width: int) -> Frame:
    draw = Canvas(width, 44, "#3A2F1C")
    size, room = BANNER_FONT, width - 32
    while size > BANNER_FONT_MIN and text_width(text, font(size, True)) > room:
        size -= 1
    draw.rectangle((0, 0, width - 1, 43), outline=GOLD, width=2)
    draw.text((width // 2, 22), text, TEXT, font=font(size, True), anchor="mm")
    return draw.bgr()


def _wrap(text: str, room: int) -> list[str]:
    lines = [""]
    for word in text.split():
        longer = f"{lines[-1]} {word}".strip()
        if text_width(longer, font(CAPTION_FONT, True)) <= room:
            lines[-1] = longer
        else:
            lines.append(word)
    if len(lines) > CAPTION_LINES:  # Câu dài: giữ phần vừa nói
        lines = lines[-CAPTION_LINES:]
        lines[0] = f"… {lines[0]}"
    return lines


@lru_cache(maxsize=8)
def _caption(text: str, width: int) -> Frame:
    lines = _wrap(text, width - 60)
    draw = Canvas(width, 16 + CAPTION_STEP * len(lines), PANEL)
    for i, line in enumerate(lines):
        y = 8 + CAPTION_STEP * i + CAPTION_STEP // 2
        draw.text((width // 2, y), line, TEXT, font(CAPTION_FONT, True), anchor="mm")
    return draw.bgr()


@lru_cache
def _mic_tile(state: MicState) -> Frame:
    color = {MicState.ON: MINT, MicState.OFF: MUTED}.get(state, GOLD)
    draw = Canvas(150, 34, PANEL)
    draw.rounded_rectangle((7, 5, 15, 19), 4, fill=color)
    draw.arc((3, 9, 19, 24), 0, 180, fill=color, width=2)
    draw.line((11, 24, 11, 29), fill=color, width=2)
    if state is not MicState.ON:
        draw.line((2, 5, 20, 28), fill=color, width=2)
    draw.text((28, 17), state, color, font=font(16, True), anchor="lm")
    return draw.bgr()


@lru_cache(maxsize=64)
def _fps_tile(label: str) -> Frame:
    draw = Canvas(64, 34, PANEL)
    draw.text((63, 17), label, TEXT, font=font(20, True), anchor="rm")
    return draw.bgr()


def _paste(canvas: Frame, tile: Frame, x: int, y: int) -> None:
    canvas[y : y + tile.shape[0], x : x + tile.shape[1]] = tile


def _draw_fps(canvas: Frame, fps: float | None) -> None:
    x = canvas.shape[1] - px(125)
    _paste(canvas, _fps_tile("—" if fps is None else f"{fps:.1f}"), x, px(15))


class Overlay:
    """Tái sử dụng nền và nhãn tĩnh, không giữ bản sao ảnh người dùng."""

    def __init__(
        self, config: PreviewSettings, style: OverlaySettings | None = None
    ) -> None:
        if style is not None:
            use_font(style.font_path, style.font_bold_path)
        # auto đã được main đổi thành số; nơi khác dùng 100%.
        use_scale(1.0 if isinstance(config.scale, str) else config.scale)
        self._box = FaceBox(style) if style is not None else None
        self._config = config
        self._refresh = style.panel_refresh_s if style is not None else 0.0
        self._panels: tuple[Frame, Frame | None] | None = None
        self._panels_at = 0.0
        self._perf_tile: Frame | None = None
        self._perf_at = 0.0
        self._live = _background(config, paused=False)
        self._paused = _background(config, paused=True)
        _draw_fps(self._paused, None)

    def render(
        self,
        frame: Frame | None,
        fps: float | None,
        analysis: AnalysisResult | None = None,
        events: Sequence[Event] = (),
        banner: str | None = None,
        caption: str | None = None,
        mic: MicState | None = None,
    ) -> Frame:
        """Ghép ảnh BGR vào khung hoặc trả nền trống nếu đã tắt camera."""
        if frame is None and mic is None:
            return self._paused
        canvas = (self._paused if frame is None else self._live).copy()
        if mic is not None:
            _paste(canvas, _mic_tile(mic), px(MIC_LEFT), px(15))
        if frame is None:
            return canvas
        logical = self._config.width - (SIDEBAR if analysis is not None else 0)
        w, h, top = px(logical), px(self._config.height), px(HEADER)
        source_h, source_w = frame.shape[:2]
        scale = min(w / source_w, h / source_h)
        width = max(1, round(source_w * scale))
        height = max(1, round(source_h * scale))
        x, y = (w - width) // 2, top + (h - height) // 2
        region = canvas[y : y + height, x : x + width]
        cv2.resize(frame, (width, height), dst=region, interpolation=cv2.INTER_LINEAR)
        if analysis is not None:
            draw_others(region, analysis.other_faces)  # Dưới khung của người dùng
            draw_axes(region, analysis, scale)
            side, strip = self._text_panels(analysis, events)
            _paste(canvas, side, canvas.shape[1] - side.shape[1], top)
            if analysis.baseline is None:
                draw_prompt(canvas[top : top + h, :w])
            if self._box is not None:
                self._box.draw(region, analysis, scale)
            if strip is not None:
                _paste(canvas, strip, 0, top + h)
        banner = banner or (people_text(analysis) if analysis else None)
        if banner:
            _paste(canvas, _banner(banner, logical - 24), px(12), top + px(12))
        if caption:
            tile = _caption(caption, logical - 24)
            _paste(canvas, tile, px(12), top + h - px(12) - tile.shape[0])
        if PROFILER.visible:
            self._draw_perf(canvas, top + h - px(12))
        _draw_fps(canvas, fps)
        return canvas

    def _text_panels(
        self, analysis: AnalysisResult, events: Sequence[Event]
    ) -> tuple[Frame, Frame | None]:
        """Vẽ chữ bằng Pillow tốn nhất khung hình nên chỉ làm mới theo nhịp."""
        now = time.perf_counter()
        if self._panels is None or now - self._panels_at >= self._refresh:
            focus = analysis.focus
            self._panels = (
                metrics_panel(analysis, events, self._config.height),
                focus_strip(self._config.width, focus) if focus else None,
            )
            self._panels_at = now
        return self._panels

    def _draw_perf(self, canvas: Frame, bottom: int) -> None:
        now = time.perf_counter()
        if self._perf_tile is None or now >= self._perf_at:
            self._perf_tile = perf.render(perf.snapshot(PROFILER))
            self._perf_at = now + PERF_REFRESH_S
        tile = self._perf_tile
        _paste(canvas, tile, px(12), bottom - tile.shape[0])
