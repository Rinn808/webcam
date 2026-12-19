"""Bảng điểm và lịch sử hành vi dưới vùng camera."""

from functools import lru_cache

from ..activity.states import Activity, ActivityResult
from ..behavior.monitor import FocusStatus
from ..behavior.states import BehaviorResult
from ..behavior.states import BehaviorState as State
from ..detectors.base import Frame
from ..settings import load_settings
from .style import LINE, MUTED, TEXT, Canvas, font, text_width

STRIP_HEIGHT = 108
SURFACE = "#101722"


@lru_cache
def behavior_color(state: State) -> str:
    """Dùng cùng bảng màu YAML khi chạy độc lập với dữ liệu Phase 3."""
    key = Activity.WORKING_SCREEN if state == State.FOCUSED else Activity(state.value)
    return load_settings().activity.result(key, 0.0).color


def _score(draw: Canvas, score: float, color: str) -> None:
    draw.text((22, 21), "ĐIỂM TẬP TRUNG", MUTED, font=font(13, True), anchor="lm")
    draw.text((22, 53), f"{score:.1f}", TEXT, font=font(29, True), anchor="lm")
    draw.text((178, 55), "/ 100", MUTED, font=font(15), anchor="rm")
    draw.rounded_rectangle((22, 80, 178, 88), 4, fill=LINE)
    if score > 0:
        draw.rounded_rectangle(
            (22, 80, 22 + round(156 * score / 100), 88), 4, fill=color
        )


def _eyes(draw: Canvas, width: int, status: FocusStatus) -> None:
    blink = "—" if status.blink_rate is None else f"{status.blink_rate:.0f}"
    perclos = "—" if status.perclos is None else f"{status.perclos:.1%}"
    for y, title, value in [(33, "Chớp/phút", blink), (74, "PERCLOS", perclos)]:
        draw.text((width - 174, y), title, MUTED, font=font(14, True), anchor="lm")
        draw.text((width - 20, y), value, TEXT, font=font(17, True), anchor="rm")


def _badge(draw: Canvas, status: FocusStatus, left: int, right: int) -> None:
    result: ActivityResult | BehaviorResult
    if status.activity:
        result = status.activity.result
        name, color = result.label, result.color
    else:
        result = status.result
        name, color = result.state.value, behavior_color(result.state)
    label = f"{name}  ·  {result.confidence:.0%}"
    edge = left + round(text_width(label, font(14, True))) + 26
    draw.rounded_rectangle((left, 14, edge, 44), 8, fill=color)
    draw.text((left + 13, 29), label, SURFACE, font=font(14, True), anchor="lm")
    reason = " · ".join(result.reasons)
    available = right - edge - 14
    if text_width(reason, font(15)) > available:
        reason = reason[: max(1, int(available / 9))] + "…"
    draw.text((edge + 14, 29), reason, TEXT, font=font(15), anchor="lm")


def _timeline(draw: Canvas, status: FocusStatus, left: int, right: int) -> None:
    draw.rectangle((left, 60, right - 1, 71), fill=LINE)
    spans = status.activity.history if status.activity else status.history
    for span in spans:
        pixels = (right - left) / status.window_s
        start = max(left, right - round((status.now - span.start) * pixels))
        end = min(right, right - round((status.now - span.end) * pixels))
        if start < end:
            color = span.value if status.activity else behavior_color(span.value)
            draw.rectangle((start, 60, end - 1, 71), fill=color)
    draw.text(
        (left, 88), f"−{status.window_s:g} giây", MUTED, font=font(13), anchor="lm"
    )
    draw.text((right, 88), "Hiện tại", MUTED, font=font(13), anchor="rm")


def focus_strip(width: int, status: FocusStatus) -> Frame:
    """Dành khu vực riêng để không che khuôn mặt hoặc trục 3D."""
    layout = max(width, 960)
    draw = Canvas(layout, STRIP_HEIGHT, SURFACE)
    draw.line((0, 0, layout, 0), fill=LINE)
    for x in [200, layout - 196]:
        draw.line((x, 16, x, 92), fill=LINE)
    color = (
        status.activity.result.color
        if status.activity
        else behavior_color(status.result.state)
    )
    _score(draw, status.score, color)
    _eyes(draw, layout, status)
    _badge(draw, status, 222, layout - 218)
    _timeline(draw, status, 222, layout - 218)
    return draw.bgr((width, STRIP_HEIGHT) if width != layout else None)
