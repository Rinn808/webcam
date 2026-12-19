"""Tự giãn nhịp khi chậm, tăng lại khi dư và bỏ qua camera chậm."""

import pytest

from focuscam.settings import QualitySettings
from focuscam.utils.quality import QualityController

CONFIG = QualitySettings(target_fps=20, recover_fps=25, hold_s=5, scales=[1, 2, 3])


def _run(
    control: QualityController, fps: float, camera: float, start: int, end: int
) -> int:
    for second in range(start, end + 1):
        control.update(fps, camera, second)
    return control.scale


def test_degrade_and_recover() -> None:
    """Mỗi mức cần đủ 5 giây liên tục, dừng ở hai đầu."""
    control = QualityController(CONFIG)
    assert _run(control, 15, 30, 0, 4) == 1
    assert _run(control, 15, 30, 5, 5) == 2
    assert _run(control, 15, 30, 6, 30) == 3
    assert control.label == "3/3 (thưa ×3)"
    assert _run(control, 22, 30, 31, 60) == 3  # Giữa hai ngưỡng thì giữ nguyên
    assert _run(control, 28, 30, 61, 90) == 1


def test_interruption_restarts_hold() -> None:
    control = QualityController(CONFIG)
    _run(control, 15, 30, 0, 4)
    control.update(28, 30, 4.5)
    assert _run(control, 15, 30, 5, 9) == 1
    control.reset()
    assert _run(control, 15, 30, 100, 104) == 1


def test_dim_camera_does_not_lower_quality() -> None:
    """Webcam chỉ cấp 15 FPS trong phòng tối thì giãn detector là vô ích."""
    assert _run(QualityController(CONFIG), 15, 15, 0, 60) == 1


@pytest.mark.parametrize(
    "bad", [{"recover_fps": 20}, {"scales": []}, {"scales": [0]}, {"hold_s": 0}]
)
def test_bad_settings(bad: dict[str, object]) -> None:
    values = {"target_fps": 20, "recover_fps": 25, "hold_s": 5, "scales": [1]}
    with pytest.raises(ValueError, match=next(iter(bad))):
        QualitySettings(**(values | bad))
