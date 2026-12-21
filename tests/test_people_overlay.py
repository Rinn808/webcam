"""Dòng số người và viền xám quanh người khác."""

from dataclasses import replace

import numpy as np
import pytest

from focuscam.activity.monitor import ActivityStatus
from focuscam.activity.states import Activity as A
from focuscam.analysis import AnalysisResult
from focuscam.behavior.monitor import FocusStatus
from focuscam.behavior.states import BehaviorResult
from focuscam.behavior.states import BehaviorState as S
from focuscam.settings import Settings
from focuscam.ui.overlay import Overlay
from focuscam.ui.people import draw_others, people_text

FACE = (0.4, 0.3, 0.6, 0.6)
LINE = "2 người trong khung · đang theo dõi bạn"
LOST = "Chưa thấy bạn · ngồi lại chỗ cũ hoặc bấm C"


def with_activity(config: Settings, base: AnalysisResult, a: A) -> AnalysisResult:
    status = ActivityStatus(config.activity.result(a, 0.87), (), S.FOCUSED, None)
    focus = FocusStatus(
        BehaviorResult(S.FOCUSED, 0.9, ["x"]), 70, None, None, (), 1, 60
    )
    return replace(base, focus=replace(focus, activity=status))


def test_text_counts_everyone(result: AnalysisResult) -> None:
    """Số người gồm cả người dùng."""
    assert people_text(replace(result, others=1)) == LINE
    assert people_text(replace(result, others=3)) == LINE.replace("2", "4")


def test_text_when_user_is_away(config: Settings, result: AnalysisResult) -> None:
    """Vắng mà còn người khác thì nói chưa thấy bạn; vắng một mình thì im."""
    away = with_activity(config, result, A.ABSENT)
    assert people_text(replace(away, others=1)) == LOST
    assert people_text(away) is None


def test_text_when_face_is_turned_away(
    config: Settings, result: AnalysisResult
) -> None:
    """UNKNOWN (quay mặt đi) cùng mức chú ý với ABSENT nhưng không phải vắng."""
    unknown = with_activity(config, result, A.UNKNOWN)
    assert people_text(replace(unknown, others=1)) == LINE


def test_no_text_alone_or_before_baseline(result: AnalysisResult) -> None:
    assert people_text(result) is None
    assert people_text(replace(result, others=2, baseline=None)) is None


def test_outline_is_grey_one_pixel_and_clipped() -> None:
    region = np.zeros((100, 200, 3), np.uint8)
    draw_others(region, [FACE, (-0.5, -0.5, -0.1, -0.1), (0.9, 0.9, 1.5, 1.5)])
    assert (region[..., 0] == region[..., 1]).all()
    assert (region[..., 1] == region[..., 2]).all()
    assert region[30, 80:121].all() and region[60, 80:121].all()
    assert not region[31:60, 81:120].any()  # Viền 1 px, bên trong để nguyên
    assert region[90:, 180:].any()  # Hộp nhô ra ngoài vẫn vẽ phần nằm trong ảnh
    assert not region[:30, :60].any()  # Hộp nằm hẳn ngoài thì không vẽ gì


def test_outline_visible_on_light_and_dark() -> None:
    for base in (0, 255):
        region = np.full((100, 100, 3), base, np.uint8)
        draw_others(region, [FACE])
        assert (region != base).any()


def test_no_faces_leaves_picture(result: AnalysisResult) -> None:
    region = np.full((50, 50, 3), 7, np.uint8)
    draw_others(region, [])
    assert (region == 7).all()


@pytest.fixture
def scene() -> np.ndarray:
    return np.full((480, 640, 3), 90, np.uint8)


def draw(
    config: Settings,
    frame: np.ndarray,
    result: AnalysisResult,
    banner: str | None = None,
    **style: object,
) -> np.ndarray:
    """Overlay mới mỗi lần, vì bộ lọc khung và bảng số liệu giữ trạng thái."""
    overlay = Overlay(config.preview, replace(config.overlay, **style))
    return overlay.render(frame, 30.0, result, banner=banner)


def test_overlay_shows_line_where_banner_goes(
    config: Settings, result: AnalysisResult, scene: np.ndarray
) -> None:
    crowd = replace(result, others=1)
    assert np.array_equal(draw(config, scene, crowd), draw(config, scene, result, LINE))


def test_warning_banner_wins_over_line(
    config: Settings, result: AnalysisResult, scene: np.ndarray
) -> None:
    crowd = replace(result, others=1)
    assert np.array_equal(
        draw(config, scene, crowd, "Cảnh báo"), draw(config, scene, result, "Cảnh báo")
    )


def test_overlay_outlines_other_faces(
    config: Settings, result: AnalysisResult, scene: np.ndarray
) -> None:
    crowd = replace(result, other_faces=(FACE,))
    alone, busy = draw(config, scene, result), draw(config, scene, crowd)
    changed = (alone != busy).any(axis=2)
    assert changed.any()
    assert (busy[changed] == busy[changed][:, :1]).all()  # Chỉ có màu xám


def test_user_box_is_drawn_over_grey(
    config: Settings, result: AnalysisResult, scene: np.ndarray
) -> None:
    """Viền xám trùng đúng khung màu của người dùng thì bị khung màu che hết."""
    focus = with_activity(config, result, A.WORKING_SCREEN)
    mine = replace(focus, scene=replace(focus.scene, face_box=FACE), features=None)
    pad = config.overlay.box_padding
    x0, y0, x1, y1 = FACE
    same = (x0 - (x1 - x0) * pad, y0 - (y1 - y0) * pad)
    same += (x1 + (x1 - x0) * pad, y1 + (y1 - y0) * pad)
    crowd = replace(mine, others=1, other_faces=(same,))
    alone = draw(config, scene, mine, box_corners=False)
    busy = draw(config, scene, crowd, box_corners=False)
    rows = slice(130, None)  # Dưới dòng số người ở các hàng trên cùng
    assert np.array_equal(alone[rows], busy[rows])
