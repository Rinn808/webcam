"""Các tín hiệu tổng hợp cho mười lăm hành động, không bật webcam."""

from dataclasses import replace

import pytest
from conftest import FakeClock

from focuscam.activity.recognizer import ActivityInput, ActivityRecognizer
from focuscam.activity.states import Activity as A
from focuscam.behavior.states import BehaviorResult
from focuscam.behavior.states import BehaviorState as S
from focuscam.calibration.session import Baseline
from focuscam.detectors.observations import Hand, ObjectBox, Pose, Scene
from focuscam.features.extractor import FrameFeatures
from focuscam.settings import Settings

UPRIGHT = Pose((0.5, 0.35), ((0.3, 0.6), (0.7, 0.6)), (None, None), (None, None))
MISSING = BehaviorResult(S.ABSENT, 0.95, ["Phase 3 mất mặt"])


def _hand(x: float, y: float) -> Hand:
    return Hand(((x, y),) * 21)


def _palm(wrist: float, knuckles: float, tips: float, width: float) -> Hand:
    """Bàn tay dựng đứng giữa khung: tung độ cổ tay, gốc ngón, đầu ngón và bề ngang."""
    points = [(0.5, wrist), *((0.5 + width, knuckles),) * 4]
    for i in range(4):
        x = 0.5 + width * (0.5 - i / 3)
        points += [(x, knuckles), *((x, (knuckles + tips) / 2),) * 2, (x, tips)]
    return Hand(tuple(points))


def _object(name: str, confidence: float = 0.90) -> ObjectBox:
    return ObjectBox(name, confidence, (0.45, 0.42, 0.55, 0.65))


@pytest.fixture
def context(neutral: FrameFeatures, baseline: Baseline) -> ActivityInput:
    """Người đang làm việc thẳng trước màn hình."""
    scene = Scene(pose=UPRIGHT, face_box=(0.35, 0.18, 0.65, 0.55), mouth=(0.50, 0.45))
    return ActivityInput(
        scene, neutral, baseline, True, BehaviorResult(S.FOCUSED, 0.89, ["Mắt mở"])
    )


@pytest.fixture
def recognizer(config: Settings) -> ActivityRecognizer:
    """Tách các bộ đếm giữa các ca."""
    return ActivityRecognizer(
        config.activity, config.behavior, config.sensors.food_classes
    )


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (S.FOCUSED, A.WORKING_SCREEN),
        (S.TALKING, A.TALKING),
        (S.YAWNING, A.YAWNING),
        (S.DROWSY, A.DROWSY),
        (S.LOOKING_AWAY, A.LOOKING_AWAY),
        (S.UNKNOWN, A.UNKNOWN),
    ],
)
def test_uses_phase3(
    recognizer: ActivityRecognizer, context: ActivityInput, state: S, expected: A
) -> None:
    """Các tín hiệu Phase 3 vẫn được dùng khi không có dấu hiệu mạnh hơn."""
    result = recognizer.predict(
        replace(context, behavior=BehaviorResult(state, 0.88, ["Phép đo"])), 0.0
    )
    assert (
        result.activity == expected and result.reasons and 0 <= result.confidence <= 1
    )


def test_sleep_vs_absence(
    recognizer: ActivityRecognizer, clock: FakeClock, context: ActivityInput
) -> None:
    """Mất mặt không đồng nghĩa vắng mặt, chỉ tính vắng từ lúc mất cả người."""
    noface = ActivityInput(Scene(pose=UPRIGHT), None, context.baseline, False, MISSING)
    assert recognizer.predict(noface, clock.now()).activity == A.UNKNOWN
    assert recognizer.predict(noface, clock.advance(4)).activity == A.UNKNOWN
    slumped = replace(noface, scene=Scene(pose=replace(UPRIGHT, nose=(0.5, 0.76))))
    recognizer.predict(slumped, clock.now())
    assert recognizer.predict(slumped, clock.advance(1)).activity == A.SLEEPING
    person = replace(noface, scene=Scene(objects=(_object("person"),)))
    assert recognizer.predict(person, clock.advance(4)).activity == A.UNKNOWN
    empty = replace(noface, scene=Scene())
    assert recognizer.predict(empty, clock.now()).activity == A.UNKNOWN
    assert recognizer.predict(empty, clock.advance(3)).activity == A.UNKNOWN
    assert recognizer.predict(empty, clock.advance(0.1)).activity == A.ABSENT
    assert recognizer.predict(noface, clock.now()).activity == A.UNKNOWN


def test_sleep_requires_continuous_closure(
    recognizer: ActivityRecognizer, context: ActivityInput, neutral: FrameFeatures
) -> None:
    """PERCLOS cao riêng lẻ chưa đủ kết luận ngủ."""
    tired = replace(context, behavior=BehaviorResult(S.DROWSY, 0.8, ["PERCLOS"]))
    closed = replace(tired, features=replace(neutral, ear=0.1))
    for t in [0.0, 6.0, 10.0]:
        assert recognizer.predict(closed, t).activity == A.DROWSY
    assert recognizer.predict(closed, 10.1).activity == A.SLEEPING
    assert recognizer.predict(tired, 10.2).activity == A.DROWSY
    assert recognizer.predict(closed, 11).activity == A.DROWSY


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("cell phone", A.USING_PHONE),
        ("cup", A.DRINKING),
        ("bottle", A.DRINKING),
        ("book", A.READING),
        ("laptop", A.WORKING_SCREEN),
    ],
)
def test_object_context(
    recognizer: ActivityRecognizer,
    context: ActivityInput,
    neutral: FrameFeatures,
    name: str,
    expected: A,
) -> None:
    """Phải kết hợp đồ vật với góc đầu, tay hoặc miệng."""
    scene = replace(context.scene, objects=(_object(name),))
    sample = replace(context, scene=scene)
    if name == "book":
        sample = replace(sample, features=replace(neutral, pitch=neutral.pitch + 16))
    if name in ("cup", "bottle"):
        sample = replace(sample, scene=replace(scene, hands=(_hand(0.52, 0.44),)))
    recognizer.predict(sample, 0.0)
    assert recognizer.predict(sample, 1.0).activity == expected


@pytest.mark.parametrize(
    ("held", "expected"), [(True, A.DRINKING), (False, A.HAND_ON_FACE)]
)
def test_cup_hidden_by_the_hand(
    config: Settings,
    recognizer: ActivityRecognizer,
    context: ActivityInput,
    held: bool,
    expected: A,
) -> None:
    """Cốc vừa cầm rồi mất dấu khi kề miệng vẫn là uống; cốc để xa thì không."""
    cup = ObjectBox("cup", 0.6, (0.1, 0.7, 0.2, 0.9))
    low = _hand(0.15, 0.8) if held else _hand(0.8, 0.8)
    carry = replace(context, scene=replace(context.scene, hands=(low,), objects=(cup,)))
    sip = replace(context, scene=replace(context.scene, hands=(_hand(0.5, 0.46),)))
    recognizer.predict(carry, 0.0)
    recognizer.predict(sip, 1.0)
    assert recognizer.predict(sip, 2.0).activity == expected
    late = config.activity.drink_memory_s + 0.1
    assert recognizer.predict(sip, late).activity == A.HAND_ON_FACE


def test_drinking_hand_is_nearer_than_the_face(
    recognizer: ActivityRecognizer, context: ActivityInput
) -> None:
    """Tay đưa cốc lên miệng gần ống kính hơn mặt nên trông to, vẫn là uống."""
    cup = ObjectBox("cup", 0.6, (0.1, 0.7, 0.2, 0.9))
    held = replace(context.scene, hands=(_hand(0.15, 0.8),), objects=(cup,))
    big = replace(context.scene, hands=(_palm(0.95, 0.60, 0.50, 0.20),))
    recognizer.predict(replace(context, scene=held), 0.0)
    recognizer.predict(replace(context, scene=big), 1.0)
    result = recognizer.predict(replace(context, scene=big), 2.0)
    assert result.activity == A.DRINKING


@pytest.mark.parametrize("name", ["cell phone", "cup", "bottle", "apple", "book"])
def test_desk_objects_alone_do_not_trigger(
    recognizer: ActivityRecognizer, context: ActivityInput, name: str
) -> None:
    """Điện thoại, cốc hoặc sách trên bàn không đủ để suy đoán hành động."""
    loose = ObjectBox(name, 0.88, (0.02, 0.85, 0.15, 0.97))
    sample = replace(context, scene=replace(context.scene, objects=(loose,)))
    recognizer.predict(sample, 0.0)
    assert recognizer.predict(sample, 2.0).activity == A.WORKING_SCREEN


def test_phone_in_hand_not_near_head(
    recognizer: ActivityRecognizer, context: ActivityInput
) -> None:
    """Vẫn nhận ra điện thoại đang cầm thấp."""
    phone = ObjectBox("cell phone", 0.92, (0.12, 0.65, 0.27, 0.8))
    scene = replace(context.scene, hands=(_hand(0.18, 0.71),), objects=(phone,))
    sample = replace(context, scene=scene)
    recognizer.predict(sample, 0.0)
    assert recognizer.predict(sample, 0.8).activity == A.USING_PHONE


@pytest.mark.parametrize(
    ("hand", "expected"),
    [
        (_palm(0.95, 0.71, 0.48, 0.20), A.WORKING_SCREEN),  # Xòe phẳng trước ống kính
        (_palm(0.95, 0.60, 0.50, 0.20), A.WORKING_SCREEN),  # Nắm, to vì ở gần ống kính
        (_palm(0.85, 0.61, 0.50, 0.20), A.HAND_ON_FACE),  # Ngón cong lên cằm
        (_palm(0.95, 0.71, 0.48, 0.10), A.HAND_ON_FACE),  # Bàn tay nghiêng áp má
        (_palm(0.60, 0.50, 0.35, 0.10), A.HAND_ON_FACE),  # Xòe tay che miệng
    ],
)
def test_hand_held_in_front_of_the_face(
    recognizer: ActivityRecognizer, context: ActivityInput, hand: Hand, expected: A
) -> None:
    """Tay giơ giữa mặt và ống kính chồng lên mặt trên ảnh nhưng không chạm mặt."""
    sample = replace(context, scene=replace(context.scene, hands=(hand,)))
    recognizer.predict(sample, 0.0)
    assert recognizer.predict(sample, 1.0).activity == expected


def test_camera_tilted_below_the_head(
    recognizer: ActivityRecognizer, context: ActivityInput
) -> None:
    """Vai sát mép trên thì đầu đã ra ngoài khung, mũi là do model đoán bừa."""
    guessed = Pose((0.48, 0.33), ((0.68, 0.05), (0.22, 0.03)), (None,) * 2, (None,) * 2)
    tilted = ActivityInput(Scene(pose=guessed), None, context.baseline, False, MISSING)
    recognizer.predict(tilted, 0.0)
    assert recognizer.predict(tilted, 5.0).activity == A.UNKNOWN


def test_touch_and_stretch(
    recognizer: ActivityRecognizer, context: ActivityInput
) -> None:
    """Tay chạm má khác với nâng tay ra xa đầu."""
    touch = replace(context, scene=replace(context.scene, hands=(_hand(0.36, 0.39),)))
    recognizer.predict(touch, 0.0)
    assert recognizer.predict(touch, 0.6).activity == A.HAND_ON_FACE
    raised = replace(UPRIGHT, wrists=((0.1, 0.22), None))
    stretch = replace(context, scene=Scene(pose=raised))
    recognizer.predict(stretch, 1.0)
    assert recognizer.predict(stretch, 2.0).activity == A.STRETCHING


@pytest.mark.parametrize("fps", [10, 30])
def test_writing_requires_low_steady_motion(
    recognizer: ActivityRecognizer,
    context: ActivityInput,
    neutral: FrameFeatures,
    fps: int,
) -> None:
    """Cúi và tay tĩnh chưa đủ. Tay di chuyển đều ở dưới mới là viết."""
    sample = replace(context, features=replace(neutral, pitch=neutral.pitch + 17))
    for i in range(3 * fps):
        t = i / fps
        hand = _hand(0.3 + max(0, t - 1) * 0.055, 0.81)
        scene = replace(context.scene, hands=(hand,), hands_at=t)
        out = recognizer.predict(replace(sample, scene=scene), t)
        if t < 1:
            assert out.activity != A.WRITING
    assert out.activity == A.WRITING


@pytest.mark.parametrize("with_food", [True, False])
def test_eating_needs_rhythmic_mouth(
    recognizer: ActivityRecognizer,
    context: ActivityInput,
    neutral: FrameFeatures,
    with_food: bool,
) -> None:
    """Có đồ ăn gần tay hoặc nhiều lượt đưa tay lên miệng, kèm nhai."""
    for i in range(15):
        hand = _hand(0.5, 0.45 if (with_food or i % 6 < 2) else 0.78)
        objects = (_object("banana"),) if with_food else ()
        scene = replace(context.scene, objects=objects, hands=(hand,))
        mouth = replace(neutral, mar=neutral.mar + (0.12 if i % 4 < 2 else 0))
        item = replace(context, scene=scene, features=mouth)
        out = recognizer.predict(item, i * 0.2)
        if i < 4:
            assert out.activity != A.EATING
    assert out.activity == A.EATING


def test_priority_and_low_confidence(config: Settings, context: ActivityInput) -> None:
    """Nhiều luật cùng đúng cần tuân thủ thứ tự trong YAML."""
    order = list(config.activity.priority)
    order.remove(A.TALKING)
    order.insert(0, A.TALKING)
    scene = replace(context.scene, objects=(_object("cell phone"),))
    both = replace(
        context, scene=scene, behavior=BehaviorResult(S.TALKING, 0.8, ["Nói"])
    )
    for priority, expected in [
        (order, A.TALKING),
        (config.activity.priority, A.USING_PHONE),
    ]:
        model = ActivityRecognizer(
            replace(config.activity, priority=priority), config.behavior, []
        )
        model.predict(both, 0.0)
        assert model.predict(both, 1.0).activity == expected
    weak = replace(context, behavior=BehaviorResult(S.FOCUSED, 0.1, ["Yếu"]))
    assert model.predict(weak, 2.0).activity == A.UNKNOWN


@pytest.mark.parametrize(
    ("state", "beside", "reason"),
    [
        (S.TALKING, True, "Đang nói chuyện với người bên cạnh"),
        (S.TALKING, False, "Phép đo"),
        (S.YAWNING, True, "Phép đo"),
        (S.LOOKING_AWAY, True, "Phép đo"),
    ],
)
def test_beside_changes_only_the_talking_reason(
    recognizer: ActivityRecognizer,
    context: ActivityInput,
    state: S,
    beside: bool,
    reason: str,
) -> None:
    """Thấy mặt người khác thì chỉ lý do của TALKING đổi, nhãn giữ nguyên."""
    sample = replace(
        context, beside=beside, behavior=BehaviorResult(state, 0.88, ["Phép đo"])
    )
    result = recognizer.predict(sample, 0.0)
    assert result.reasons == [reason]
    assert result.activity == A(state.value)


def test_beside_reason_must_be_text(config: Settings) -> None:
    """Lý do trống là lỗi cấu hình, bắt ngay khi nạp."""
    with pytest.raises(ValueError, match="beside_reason"):
        replace(config.activity, beside_reason="")
