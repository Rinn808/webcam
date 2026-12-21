"""Cho người dùng biết còn ai trong khung: một dòng chữ và viền xám."""

from collections.abc import Sequence

import cv2

from ..activity.states import AttentionLevel
from ..analysis import AnalysisResult
from ..detectors.base import Frame
from ..detectors.observations import Box

GREY = (128, 128, 128)  # Đủ rõ cả trên ảnh sáng lẫn tối, không cần trong suốt


def people_text(result: AnalysisResult) -> str | None:
    """Dòng báo số người, hoặc None khi một mình hay còn đang lấy mốc."""
    if result.others < 1 or result.baseline is None:
        return None
    activity = result.focus.activity if result.focus else None
    if activity and activity.result.attention == AttentionLevel.ABSENT:
        return "Chưa thấy bạn · ngồi lại chỗ cũ hoặc bấm C"
    return f"{result.others + 1} người trong khung · đang theo dõi bạn"


def draw_others(region: Frame, faces: Sequence[Box]) -> None:
    """Viền xám 1 px, không chữ; cv2 tự cắt phần nhô ra ngoài ảnh."""
    h, w = region.shape[:2]
    for x0, y0, x1, y1 in faces:
        cv2.rectangle(
            region,
            (round(x0 * w), round(y0 * h)),
            (round(x1 * w), round(y1 * h)),
            GREY,
            1,
        )
