"""Khung màu: lọc One Euro, ba kiểu khung, khung thân khi gục bàn, nhấp nháy."""

from dataclasses import replace
from math import cos, radians, sin

import cv2
import numpy as np
import pytest
from PIL import ImageColor

from focuscam.activity.monitor import ActivityStatus
from focuscam.activity.states import Activity as A
from focuscam.analysis import AnalysisResult
from focuscam.behavior.monitor import FocusStatus
from focuscam.behavior.states import BehaviorResult
from focuscam.behavior.states import BehaviorState as S
from focuscam.detectors.observations import Pose, Scene
from focuscam.detectors.scene import with_face
from focuscam.features.geometry import rolled_rect
from focuscam.features.head_pose import (
    INDICES,
    MODEL_POINTS,
    NO_DISTORTION,
    camera_matrix,
    estimate_head_pose,
)
from focuscam.settings import BOX_STYLES, Settings
from focuscam.ui.face_box import BoxFilter, FaceBox, body_box, pulse
from focuscam.utils.profiler import PROFILER

FACE = (0.4, 0.3, 0.6, 0.6)
POSE = Pose((0.5, 0.75), ((0.3, 0.7), (0.7, 0.7)), (None, None), ((0.35, 0.9), None))


def analysis(
    config: Settings, activity: A, scene: Scene, now: float = 1.0
) -> AnalysisResult:
    status = ActivityStatus(config.activity.result(activity, 0.87), (), S.FOCUSED, None)
    focus = FocusStatus(
        BehaviorResult(S.FOCUSED, 0.9, ["x"]), 74.4, None, None, (), now, 60, status
    )
    return AnalysisResult(None, None, 1, False, True, False, focus, scene)


def draw(config: Settings, result: AnalysisResult, **style) -> np.ndarray:
    region = np.zeros((300, 400, 3), np.uint8)
    FaceBox(replace(config.overlay, **style)).draw(region, result, 1.0)
    return region


def extent(region: np.ndarray) -> tuple[int, int, int, int]:
    """Hộp bao các điểm đã vẽ: trái, trên, phải, dưới."""
    ys, xs = np.nonzero(region.any(axis=2))
    return xs.min(), ys.min(), xs.max(), ys.max()


def test_filter_resets_instead_of_sliding(config: Settings) -> None:
    """Mất dấu hoặc đổi từ mặt sang thân thì nhảy thẳng tới khung mới."""
    smooth = BoxFilter(config.overlay.box_filter)
    face, body = (0.5, 0.5, 0.0, 0.2, 0.3), (0.4, 0.8, 0.0, 0.6, 0.4)
    smooth.update("face", face, 0.0)
    assert smooth.update("body", body, 0.03) == list(body)
    assert smooth.update(None, (), 0.06) == []
    assert smooth.update("face", face, 0.09) == list(face)


def test_center_is_quicker_than_size(config: Settings) -> None:
    """Cùng một bước nhảy, tâm đi được nhiều hơn kích thước."""
    smooth = BoxFilter(config.overlay.box_filter)
    smooth.update("face", (0.5, 0.5, 0.0, 0.2, 0.3), 0.0)
    x, _, _, width, _ = smooth.update("face", (0.52, 0.5, 0.0, 0.22, 0.3), 1 / 30)
    assert 0.8 < (x - 0.5) / 0.02 < 1 and 0 < width - 0.2 < x - 0.5


def test_body_box() -> None:
    assert body_box(POSE) == (0.3, 0.7, 0.7, 0.9)
    assert body_box(Pose(None, (None, None), (None, None), (None, None))) is None


def test_pulse_stays_visible() -> None:
    values = [pulse(t / 100, 1.2) for t in range(100)]
    assert 0.54 < min(values) and max(values) <= 1.0


def edge(image: np.ndarray, x: int, y: int) -> tuple[int, ...]:
    """Điểm sáng nhất quanh nét viền dày 2 px có khử răng cưa."""
    patch = image[y - 1 : y + 2, x - 1 : x + 2].reshape(-1, 3)
    return tuple(int(c) for c in patch[patch.sum(axis=1).argmax()])


def test_face_box_color_and_label(config: Settings) -> None:
    """Khung xanh quanh mặt và nhãn màu cùng mức tập trung phía trên."""
    result = analysis(config, A.READING, Scene(face_box=FACE))
    region = draw(config, result, box_corners=False)
    bgr = ImageColor.getrgb(config.activity.colors["FOCUSED"])[::-1]
    pad = config.overlay.box_padding
    x1 = round((0.4 - 0.2 * pad) * 400)
    y2 = round((0.6 + 0.3 * pad) * 300) - 1
    assert edge(region, x1, 150) == pytest.approx(bgr, abs=60)
    assert edge(region, 200, y2) == pytest.approx(bgr, abs=60)
    top = round((0.3 - 0.3 * pad) * 300)
    assert (region[top - 20 : top - 4, x1 + 2 : x1 + 30] != 0).any()


def test_sleeping_uses_pose_box(config: Settings) -> None:
    """Gục bàn và mất mặt: vẫn có khung đỏ quanh thân."""
    for style in BOX_STYLES:
        asleep = analysis(config, A.SLEEPING, Scene(pose=POSE), 0.0)
        assert draw(config, asleep, box_style=style)[200:, :].any()
    awake = analysis(config, A.READING, Scene(pose=POSE))
    assert not draw(config, awake).any()


def test_red_box_blinks(config: Settings) -> None:
    hz = config.overlay.blink_hz
    region_a, region_b = (
        draw(
            config,
            analysis(config, A.YAWNING, Scene(face_box=FACE), phase / hz),
            box_corners=False,
        )
        for phase in (0.25, 0.75)
    )
    x = round((0.4 - 0.2 * config.overlay.box_padding) * 400)
    assert sum(edge(region_a, x, 150)) > sum(edge(region_b, x, 150)) > 0


def test_corner_style_leaves_the_sides_open(config: Settings) -> None:
    """Bốn góc có viền, giữa cạnh thì trống."""
    region = draw(config, analysis(config, A.READING, Scene(face_box=FACE)))
    pad = config.overlay.box_padding
    left = round((0.4 - 0.2 * pad) * 400)
    low = round((0.6 + 0.3 * pad) * 300)
    assert not region[130:140, left - 4 : left + 5].any()
    assert region[low - 25 : low - 10, left - 4 : left + 5].any()


def tilted_face(roll: float) -> np.ndarray:
    """Mốc giả đủ 478 điểm: một elip 100x140 nghiêng roll độ."""
    t = np.linspace(0, 2 * np.pi, 478, endpoint=False)
    x, y = 50 * np.cos(t), 70 * np.sin(t)
    c, s = cos(radians(roll)), sin(radians(roll))
    return np.stack((200 + c * x - s * y, 150 + s * x + c * y), axis=1)


@pytest.mark.parametrize("roll", [-35, 0, 20])
def test_rotated_box_follows_roll(config: Settings, neutral, roll: int) -> None:
    """Khung nghiêng ôm sát mặt thay vì phình ra như hộp thẳng."""
    points = tilted_face(roll)
    rect = rolled_rect(points, roll)
    assert rect == pytest.approx((200, 150, 100, 140), abs=0.1)
    assert rolled_rect(points * np.nan, roll) is None
    scene = with_face(Scene(), points, 400, 300)
    result = replace(
        analysis(config, A.READING, scene),
        features=replace(neutral, roll=roll, rolled=rect),
    )
    region = draw(config, result, box_style="rotated", box_corners=False, box_padding=0)
    c, s = cos(radians(roll)), sin(radians(roll))
    middle_right = round(200 + 50 * c), round(150 + 50 * s)
    assert sum(edge(region, *middle_right)) > 100


def seen(yaw: float, shift: float = 0.0) -> np.ndarray:
    """Ảnh 1280x720 của sáu mốc mẫu khi đầu xoay yaw độ, cách camera 50 cm."""
    rotation, _ = cv2.Rodrigues(np.array([0.0, radians(yaw), 0.0]))
    place = np.array([shift, 0.0, 50.0])
    found, _ = cv2.projectPoints(
        MODEL_POINTS, rotation, place, camera_matrix(1280, 720, 1.0), NO_DISTORTION
    )
    points = np.zeros((478, 2))
    points[INDICES] = found.reshape(-1, 2)
    return points


def test_cube_moves_exactly_like_the_axes(config: Settings) -> None:
    """Dịch đầu ngang: hộp và trục dời như nhau; xoay đầu: mặt trước dời theo mũi."""
    still, moved, turned = (
        estimate_head_pose(points, 1280, 720, config.pose)
        for points in (seen(0), seen(0, 4.0), seen(30))
    )
    assert still and moved and turned and len(still.cube) == 8
    step = np.subtract(moved.axes[0], still.axes[0])
    assert np.subtract(moved.cube[:4], still.cube[:4]) == pytest.approx(
        np.tile(step, (4, 1)), abs=2
    )
    front, back = np.mean(turned.cube[:4], axis=0), np.mean(turned.cube[4:], axis=0)
    toward = np.subtract(turned.axes[3], turned.axes[0])  # Trục chỉ ra khỏi mặt
    assert np.sign(toward[0]) == np.sign(front[0] - back[0]) != 0


def test_cube_behind_the_camera_is_dropped(config: Settings) -> None:
    """Góc sau ống kính chiếu ra số vô nghĩa nên phải bỏ hộp, giữ trục."""
    near = replace(config.pose, cube_min_cm=(-8, -10, -80))
    pose = estimate_head_pose(seen(0), 1280, 720, near)
    assert pose is not None and pose.cube == () and len(pose.axes) == 4


def test_cube_is_drawn_without_filtering(config: Settings, neutral) -> None:
    """Khung thứ hai phải nằm đúng chỗ ngay, không có độ trễ."""
    cube = ((150, 100), (250, 100), (250, 200), (150, 200))
    cube += ((160, 110), (240, 110), (240, 190), (160, 190))
    box = FaceBox(replace(config.overlay, box_style="cube3d", box_corners=False))
    PROFILER.box_lag.clear()
    for offset in (0, 60):
        region = np.zeros((300, 400, 3), np.uint8)
        moved = tuple((x + offset, y) for x, y in cube)
        result = replace(
            analysis(config, A.READING, Scene(face_box=FACE), 1 + offset / 1800),
            features=replace(neutral, cube=moved),
        )
        box.draw(region, result, 1.0)
        left, _, _, bottom = extent(region[130:])  # Bỏ phần nhãn chữ
        assert (left, bottom) == pytest.approx((150 + offset, 70), abs=3)
    assert list(PROFILER.box_lag) == [0, 0]


def test_lag_is_measured_against_the_same_frame(config: Settings) -> None:
    """Số px trong panel F là khoảng cách tâm khung vẽ ra đến tâm landmark."""
    box, region = FaceBox(config.overlay), np.zeros((300, 400, 3), np.uint8)
    PROFILER.box_lag.clear()
    for i, x in enumerate((0.0, 0.1)):
        face = Scene(face_box=(0.4 + x, 0.3, 0.6 + x, 0.6))
        box.draw(region, analysis(config, A.READING, face, 1 + i / 30), 1.0)
    first, second = PROFILER.box_lag
    assert first == 0 and 0 < second < 4  # Nhảy 40 px, còn lệch dưới 10%


def test_edges_of_the_image(config: Settings, neutral) -> None:
    """Mặt sát mép, quá nhỏ hoặc ở ngoài ảnh đều không làm lỗi vẽ."""
    for style in BOX_STYLES:
        for face in (
            (-0.2, -0.1, 0.2, 0.3),
            (0.5, 0.5, 0.5, 0.5),
            (1.2, 1.2, 1.5, 1.6),
        ):
            x, y = (face[0] + face[2]) * 200, (face[1] + face[3]) * 150
            size = (face[2] - face[0]) * 400
            corners = tuple(
                (round(x + dx * size), round(y + dy * size))
                for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))
            )
            data = replace(neutral, cube=corners * 2, rolled=(x, y, size, size))
            result = analysis(config, A.READING, Scene(face_box=face))
            draw(config, replace(result, features=data), box_style=style)
