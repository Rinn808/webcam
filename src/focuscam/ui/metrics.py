"""Bảng số đo, mốc cá nhân và tiến trình hiệu chuẩn."""

from collections.abc import Sequence
from functools import lru_cache

import cv2

from ..analysis import AnalysisResult
from ..detectors.base import Frame
from ..features.geometry import Pixel
from ..settings import MAX_PANEL_EVENTS
from ..storage.journal import Event
from ..storage.report import clock_text, duration_text
from .style import GOLD, LINE, MINT, MUTED, TEXT, Canvas, font, px, text_width

SIDEBAR = 256
HEIGHT = 504
SURFACE = "#101722"
AXES_BGR = ((80, 85, 255), (130, 242, 96), (255, 160, 80))


def _status(draw: Canvas, result: AnalysisResult) -> None:
    if result.save_failed:
        label, color = "Chưa lưu được mốc", GOLD
    elif not result.face_present:
        label, color = "Chưa thấy mặt", GOLD
    elif result.features is None:
        label, color = "Chưa đủ dữ liệu", GOLD
    elif result.baseline is None and not result.facing:
        label, color = "Chờ bạn nhìn thẳng", GOLD
    elif result.baseline is None:
        label, color = "Đang hiệu chuẩn", GOLD
    else:
        label, color = "Đã hiệu chuẩn", MINT
    draw.text((18, 25), label, color, font=font(16, True), anchor="lm")
    draw.text(
        (238, 25),
        f"{int(result.progress * 100)}%",
        color,
        font=font(14, True),
        anchor="rm",
    )
    draw.rounded_rectangle((18, 46, 238, 51), 2, fill=LINE)
    if result.progress > 0:
        draw.rounded_rectangle(
            (18, 46, 18 + round(220 * result.progress), 51), 2, fill=color
        )


def _value(value: float | None, angle: bool) -> str:
    if value is None:
        return "—"
    return f"{value:.1f}°" if angle else f"{value:.3f}"


def _table(draw: Canvas, result: AnalysisResult) -> None:
    for x, title, anchor in [
        (18, "Chỉ số", "lm"),
        (154, "Hiện tại", "rm"),
        (238, "Mốc", "rm"),
    ]:
        draw.text((x, 80), title, MUTED, font=font(14, True), anchor=anchor)
    keys = ("yaw", "pitch", "roll", "ear", "mar", "gaze_ratio")
    for i, (key, name) in enumerate(
        zip(keys, ("Yaw", "Pitch", "Roll", "EAR", "MAR", "Gaze"), strict=True)
    ):
        y = 114 + 32 * i
        live = _value(getattr(result.features, key, None), i < 3)
        base = _value(getattr(result.baseline, key, None), i < 3)
        draw.text((18, y), name, TEXT, font=font(16), anchor="lm")
        draw.text((154, y), live, TEXT, font=font(16, True), anchor="rm")
        draw.text(
            (238, y), base, MINT if base != "—" else MUTED, font=font(15), anchor="rm"
        )
    draw.line((18, 300, 238, 300), fill=LINE)


def _events(draw: Canvas, events: Sequence[Event]) -> None:
    draw.text((18, 322), "HOẠT ĐỘNG GẦN ĐÂY", MUTED, font=font(13, True), anchor="lm")
    if not events:
        draw.text((18, 352), "Chưa có sự kiện", MUTED, font=font(14), anchor="lm")
    for i, e in enumerate(events[:MAX_PANEL_EVENTS]):
        y = 350 + 32 * i
        draw.ellipse((18, y - 4, 26, y + 4), fill=e.color)
        draw.text((34, y), e.label, e.color, font=font(14, True), anchor="lm")
        hours = f"{clock_text(e.start)}–{clock_text(e.end)}"
        span = f"{hours} · {duration_text(e.duration)}"
        draw.text((34, y + 15), span, MUTED, font=font(12), anchor="lm")


@lru_cache(maxsize=8)
def _prompt(text: str) -> Frame:
    face = font(18, True)
    width = round(text_width(text, face)) + 60
    draw = Canvas(width, 42, SURFACE)
    draw.text((width // 2, 21), text, TEXT, font=face, anchor="mm")
    return draw.bgr()


def draw_axes(region: Frame, result: AnalysisResult, scale: float) -> None:
    """Vẽ trục 3D trong ảnh đã căn giữa, chạy ở mọi khung."""

    def scaled(p: Pixel) -> Pixel:
        """Quy đổi điểm gốc sang tọa độ trong vùng xem trước."""
        return round(p[0] * scale), round(p[1] * scale)

    features = result.features
    if features is None or not result.show_axes or not features.axes:
        return
    for point in features.markers:
        cv2.circle(region, scaled(point), px(3), (180, 240, 255), -1, cv2.LINE_AA)
    origin, *tips = features.axes
    for tip, color in zip(tips, AXES_BGR, strict=True):
        cv2.line(region, scaled(origin), scaled(tip), color, px(2), cv2.LINE_AA)
        cv2.circle(region, scaled(tip), px(3), color, -1, cv2.LINE_AA)


def metrics_panel(
    result: AnalysisResult, events: Sequence[Event], height: int
) -> Frame:
    """Bảng dữ liệu bên phải video, cao tối đa bằng vùng xem trước."""
    draw = Canvas(SIDEBAR, HEIGHT, SURFACE)
    _status(draw, result)
    _table(draw, result)
    _events(draw, events)
    return draw.bgr((SIDEBAR, height) if height < HEIGHT else None)


def draw_prompt(view: Frame, text: str) -> None:
    """Việc cần làm khi chưa có mốc hiệu chuẩn."""
    prompt = _prompt(text)
    h, w = prompt.shape[:2]
    x, y = (view.shape[1] - w) // 2, px(16)
    view[y : y + h, x : x + w] = prompt
