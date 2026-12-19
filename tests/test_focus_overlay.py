"""Kiểm tra màu và cách cắt thanh lịch sử trên ảnh giả."""

import numpy as np
import pytest
from PIL import ImageColor

from focuscam.analysis import AnalysisResult
from focuscam.behavior.monitor import FocusStatus
from focuscam.behavior.states import BehaviorResult
from focuscam.behavior.states import BehaviorState as S
from focuscam.intervals import Span
from focuscam.settings import Settings
from focuscam.ui.focus import STRIP_HEIGHT, behavior_color, focus_strip
from focuscam.ui.overlay import HEADER, Overlay


def status(state: S) -> FocusStatus:
    """Mẫu có cả thời gian trống và hai trạng thái liên tục."""
    result = BehaviorResult(state, 0.87, ["Yaw lệch 32° trong 2.4 giây"])
    return FocusStatus(
        result,
        74.5,
        12,
        0.15,
        (Span(16.0, 46.0, S.ABSENT), Span(46.0, 61.0, state)),
        61.0,
        60.0,
    )


@pytest.mark.parametrize("state", list(S))
def test_badge_and_timeline(state: S) -> None:
    """Mỗi nhãn có màu trên badge và cùng màu ở thời điểm hiện tại."""
    image = focus_strip(1152, status(state))
    assert image.shape == (STRIP_HEIGHT, 1152, 3)
    bgr = ImageColor.getrgb(behavior_color(state))[::-1]
    match = np.all(image == bgr, axis=2)
    assert match[: STRIP_HEIGHT // 2].any()
    assert match[STRIP_HEIGHT // 2 :].any()


def test_timeline_width_matches_seconds() -> None:
    """30 giây xám cần rộng gấp đôi 15 giây đỏ."""
    image = focus_strip(1152, status(S.DROWSY))[STRIP_HEIGHT // 2 :]

    def pixels(state: S) -> int:
        """Chiều rộng đoạn dài nhất của màu cần đo."""
        bgr = ImageColor.getrgb(behavior_color(state))[::-1]
        return int(np.all(image == bgr, axis=2).sum(axis=1).max())

    assert pixels(S.ABSENT) == pytest.approx(2 * pixels(S.DROWSY), abs=2)


def test_pause_does_not_retain_focus_panel(config: Settings) -> None:
    """Không hiện lại số liệu hay timeline từ khung trước khi camera tắt."""
    overlay = Overlay(config.preview)
    paused = overlay.render(None, None).copy()
    analysis = AnalysisResult(None, None, 0, True, False, False, status(S.ABSENT))
    live = overlay.render(np.zeros((100, 100, 3), dtype=np.uint8), 24.0, analysis)
    top = HEADER + config.preview.height
    assert not np.array_equal(
        live[top : top + STRIP_HEIGHT], paused[top : top + STRIP_HEIGHT]
    )
    assert np.array_equal(paused, overlay.render(None, None))
    assert paused.shape == live.shape
