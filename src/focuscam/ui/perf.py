"""Panel hiệu năng bật bằng phím F; chỉ dựng lại ảnh khi số liệu đổi."""

from functools import lru_cache

from ..detectors.base import Frame
from ..utils.profiler import Profiler
from .style import MUTED, PANEL, TEXT, Canvas, font

WIDTH, ROW, PAD = 340, 19, 10
COLUMNS = (180, 255, 330)  # Mép phải của ba cột số
Row = tuple[str, str, str, str]


def _number(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f}"


def snapshot(profiler: Profiler) -> tuple[Row, ...]:
    """Làm tròn trước để hai lần đo gần giống nhau dùng chung ảnh cache."""
    rows: list[Row] = [("Giai đoạn", "ms/lần", "lần/khung", "ms/khung")]
    for r in profiler.stats():
        name = f"{r.name} (nền)" if r.background else r.name
        rows.append((name, f"{r.ms:.1f}", f"{r.per_frame:.2f}", f"{r.frame_ms:.1f}"))
    camera, display = profiler.fps("camera"), profiler.fps("display")
    processing = profiler.processing_fps()
    rows.append(
        ("FPS cam/xử lý/hiện", _number(camera), _number(processing), _number(display))
    )
    if profiler.box_lag:
        lags = list(profiler.box_lag)
        mean, worst = sum(lags) / len(lags), max(lags)
        rows.append(("Khung mặt trễ, px", "", f"TB {mean:.1f}", f"max {worst:.1f}"))
    if profiler.frame_ids is not None:
        shown, analyzed = profiler.frame_ids
        rows.append(("Frame ảnh / kết quả", "", f"{shown}", f"{analyzed}"))
    if profiler.quality is not None:
        rows.append(("Mức chất lượng", "", "", profiler.quality))
    return tuple(rows)


@lru_cache(maxsize=2)
def render(rows: tuple[Row, ...]) -> Frame:
    """Ảnh BGR của bảng; dòng tiêu đề màu nhạt."""
    draw = Canvas(WIDTH, PAD * 2 + ROW * len(rows), PANEL)
    for i, row in enumerate(rows):
        y, color = PAD + i * ROW, MUTED if i == 0 else TEXT
        draw.text((PAD, y), row[0], color, font=font(13, i == 0))
        for x, cell in zip(COLUMNS, row[1:], strict=True):
            draw.text((x, y), cell, color, font=font(13), anchor="ra")
    return draw.bgr()
