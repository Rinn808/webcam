"""Bộ đo dùng đồng hồ giả nên số mili giây và FPS là chính xác."""

import numpy as np
import pytest

from focuscam.ui import perf
from focuscam.utils.profiler import PROCESSING, Profiler


class Ticker:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def measured() -> Profiler:
    """100 khung, mỗi khung 50 ms: face 20 ms, pose 30 ms ở khung chẵn, YOLO mỗi 5."""
    clock = Ticker()
    profiler = Profiler(clock=clock)
    for i in range(100):
        start = i * 0.05
        clock.now = start
        with profiler.stage(PROCESSING), profiler.stage("face"):
            clock.now += 0.020
        if i % 2 == 0:
            profiler.add("pose", 30.0)
        if i % 5 == 0:
            profiler.add("yolo", 26.0)
        profiler.tick("display")
    return profiler


def test_cost_per_frame_ranks_sparse_stages(measured: Profiler) -> None:
    """Pose 30 ms nhưng chạy nửa số khung nên rẻ hơn face 20 ms mỗi khung."""
    face, pose, yolo = measured.stats()
    assert (face.name, pose.name, yolo.name) == ("face", "pose", "yolo")
    assert face.frame_ms == pytest.approx(20)
    assert pose.frame_ms == pytest.approx(15)
    assert yolo.background and yolo.per_frame == pytest.approx(0.2)


def test_rates_and_reset(measured: Profiler) -> None:
    assert measured.fps("display") == pytest.approx(20)
    assert measured.processing_fps() == pytest.approx(50)
    assert measured.fps("camera") is None
    assert "luồng nền" in measured.table() and PROCESSING not in [
        s.name for s in measured.stats()
    ]
    measured.reset()
    assert measured.stats() == [] and measured.processing_fps() is None


def test_stage_is_recorded_when_block_raises() -> None:
    profiler = Profiler()
    with pytest.raises(RuntimeError), profiler.stage("face"):
        raise RuntimeError
    assert profiler.stats()[0].name == "face"


def test_panel_image_is_cached(measured: Profiler) -> None:
    measured.quality = "2/4"
    rows = perf.snapshot(measured)
    image = perf.render(rows)
    assert rows[-1][-1] == "2/4" and image.shape[1] == perf.WIDTH
    assert perf.render(perf.snapshot(measured)) is image
    assert "2/4" in measured.table()
    assert np.ptp(image) > 100


def test_panel_shows_box_lag_and_frame_ids(measured: Profiler) -> None:
    measured.box_lag.extend([1.0, 4.0])
    measured.frame_ids = 41, 41
    rows = perf.snapshot(measured)
    assert rows[-2][2:] == ("TB 2.5", "max 4.0") and rows[-1][2:] == ("41", "41")
    measured.reset()
    assert not measured.box_lag
