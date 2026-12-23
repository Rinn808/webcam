"""Dựng giao diện tiếng Việt trong bộ nhớ, giữ đúng tỉ lệ hình webcam."""

import time
from collections.abc import Sequence
from functools import lru_cache

import cv2
from PIL import ImageFont

from ..analysis import AnalysisResult
from ..detectors.base import Frame
from ..settings import OverlaySettings, PreviewSettings
from ..speech.microphone import METER_BARS, MicMeter, MicState
from ..storage.journal import Event
from ..utils.profiler import PROFILER
from . import perf
from .conditions import notice, setup_text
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
BANNER_STEP = 22
CAPTION_FONT, CAPTION_STEP, CAPTION_LINES = 21, 28, 2
MIC_LEFT = 200  # Ngay sau tên ứng dụng
AI_WIDTH, AI_FONT, AI_STEP = 460, 15, 22
MENU_LEFT, MENU_FONT = 70, 18
Rect = tuple[int, int, int, int]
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
    if paused:
        keys.append(("M", "Mic"))
    else:
        keys += [
            ("C", "Hiệu chuẩn"),
            ("S", "Hoãn"),
            ("D", "Không làm phiền"),
            ("R", "Ghi"),
            ("M", "Mic"),
            ("K", "Khẩu trang"),
        ]
    keys.append(("T", "Dữ liệu của tôi"))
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
        return  # Cửa sổ hẹp thì ưu tiên phím tắt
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
    size, room = BANNER_FONT, width - 32
    while size > BANNER_FONT_MIN and text_width(text, font(size, True)) > room:
        size -= 1
    lines = [text]
    if text_width(text, font(size, True)) > room:  # Nhỏ nhất vẫn không vừa
        size = BANNER_FONT - 2
        lines = _lines(text, room, font(size, True))
    height = 44 + BANNER_STEP * (len(lines) - 1)
    draw = Canvas(width, height, "#3A2F1C")
    draw.rectangle((0, 0, width - 1, height - 1), outline=GOLD, width=2)
    for i, line in enumerate(lines):
        y = 22 + BANNER_STEP * i
        draw.text((width // 2, y), line, TEXT, font=font(size, True), anchor="mm")
    return draw.bgr()


def menu_page(
    config: PreviewSettings,
    title: str,
    lines: Sequence[str],
    options: Sequence[tuple[str, str]],
) -> tuple[Frame, dict[str, Rect]]:
    """Trang chữ với các nút ở dưới, kèm vùng bấm chuột của từng nút."""
    w, h = window_size(config)
    draw = Canvas(w, h, BACKGROUND)
    draw.text((MENU_LEFT, 56), title, GOLD, font=font(26, True), anchor="lm")
    buttons: dict[tuple[str, str], tuple[int, int, int]] = {}
    x, level = MENU_LEFT, 0
    for key, name in options:
        label = f"{key.upper()}  {name}"
        width = round(text_width(label, font(17, True))) + 32
        if x + width > w - MENU_LEFT and x > MENU_LEFT:
            x, level = MENU_LEFT, level + 1
        buttons[key, label] = (x, level, width)
        x += width + 14
    top = h - 70 - 54 * level
    buttons = {k: (x, top + 54 * r, width) for k, (x, r, width) in buttons.items()}
    spots = {}
    size = MENU_FONT
    while True:
        face, step = font(size), size + 11
        rows = [row for line in lines for row in _lines(line, w - 2 * MENU_LEFT, face)]
        if 100 + step * len(rows) <= top - 30 or size <= BANNER_FONT_MIN:
            break
        size -= 1
    for i, row in enumerate(rows):
        draw.text((MENU_LEFT, 110 + step * i), row, TEXT, font=face, anchor="lm")
    for (key, label), (x, y, width) in buttons.items():
        draw.rounded_rectangle(
            (x, y, x + width, y + 42), 8, fill="#232E3E", outline="#415065"
        )
        spot = (x + width // 2, y + 21)
        draw.text(spot, label, MINT, font=font(17, True), anchor="mm")
        spots[key] = (px(x), px(y), px(x + width), px(y + 42))
    return draw.bgr(), spots


def _lines(text: str, room: int, face: ImageFont.FreeTypeFont) -> list[str]:
    lines = [""]
    for word in text.split():
        longer = f"{lines[-1]} {word}".strip()
        if text_width(longer, face) <= room:
            lines[-1] = longer
        else:
            lines.append(word)
    return lines


def _wrap(text: str, room: int) -> list[str]:
    lines = _lines(text, room, font(CAPTION_FONT, True))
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


@lru_cache(maxsize=4)
def _ai_tile(text: str, room: int) -> Frame:
    face = font(AI_FONT)
    lines = _lines(text, room - 20, face)
    width = max(round(text_width(line, face)) for line in lines) + 20
    draw = Canvas(min(width, room), 8 + AI_STEP * len(lines), PANEL)
    for i, line in enumerate(lines):
        y = 4 + AI_STEP * i + AI_STEP // 2
        draw.text((10, y), line, TEXT, font=face, anchor="lm")
    return draw.bgr()


@lru_cache
def _mic_tile(state: MicState, meter: MicMeter | None = None) -> Frame:
    color = {MicState.ON: MINT, MicState.OFF: MUTED}.get(state, GOLD)
    draw = Canvas(260, 34, PANEL)
    draw.rounded_rectangle((7, 5, 15, 19), 4, fill=color)
    draw.arc((3, 9, 19, 24), 0, 180, fill=color, width=2)
    draw.line((11, 24, 11, 29), fill=color, width=2)
    if state is not MicState.ON:
        draw.line((2, 5, 20, 28), fill=color, width=2)
    draw.text((28, 17), state, color, font=font(16, True), anchor="lm")
    if meter is not None:
        x = 40 + round(text_width(state, font(16, True)))
        for i in range(METER_BARS):
            fill = MINT if i < meter.bars else LINE
            draw.rounded_rectangle((x + 7 * i, 10, x + 7 * i + 4, 24), 2, fill=fill)
        x += 7 * METER_BARS + 6
        draw.ellipse((x, 12, x + 10, 22), fill=MINT if meter.voice else LINE)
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
        meter: MicMeter | None = None,
        ai: str | None = None,
    ) -> Frame:
        """Ghép ảnh BGR vào khung hoặc trả nền trống nếu đã tắt camera."""
        if frame is None and mic is None:
            return self._paused
        canvas = (self._paused if frame is None else self._live).copy()
        if mic is not None:
            _paste(canvas, _mic_tile(mic, meter), px(MIC_LEFT), px(15))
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
                draw_prompt(canvas[top : top + h, :w], setup_text(analysis))
            if self._box is not None:
                spot = self._box.draw(region, analysis, scale)
                if ai and spot:
                    self._draw_ai(region, ai, spot)
            if strip is not None:
                _paste(canvas, strip, 0, top + h)
        if analysis is not None:
            told = notice(analysis)
            if told and analysis.conditions.dark:
                banner = told  # Không có cảnh báo nào lúc này, và phải biết vì sao
            banner = (
                banner or " ".join(filter(None, (people_text(analysis), told))) or None
            )
        if banner:
            _paste(canvas, _banner(banner, logical - 24), px(12), top + px(12))
        if caption:
            tile = _caption(caption, logical - 24)
            _paste(canvas, tile, px(12), top + h - px(12) - tile.shape[0])
        if PROFILER.visible:
            self._draw_perf(canvas, top + h - px(12))
        _draw_fps(canvas, fps)
        return canvas

    @staticmethod
    def _draw_ai(region: Frame, text: str, spot: tuple[int, int]) -> None:
        """Dưới khung mặt; hết chỗ thì dời vào trong ảnh."""
        h, w = region.shape[:2]
        tile = _ai_tile(text, min(AI_WIDTH, w * 100 // px(100)))
        th, tw = tile.shape[:2]
        if th <= h and tw <= w:
            _paste(region, tile, min(spot[0], w - tw), min(spot[1], h - th))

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
