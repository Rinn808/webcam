"""Dữ liệu giả dùng chung cho các bài kiểm thử thời gian."""

import os
from concurrent.futures import Future
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import mkdtemp

import numpy as np
import platformdirs
import pytest

# Đặt trước khi nạp focuscam: bài nào lắp app bằng cấu hình thật cũng không được
# đọc, ghi hay tự xóa dữ liệu thật của người đang chạy kiểm thử.
_REAL = platformdirs.user_data_path
_SAFE = Path(mkdtemp(prefix="focuscam-test-"))
platformdirs.user_data_path = lambda *_, **__: _SAFE / "FocusCam"  # type: ignore

from focuscam.analysis import AnalysisResult
from focuscam.calibration.session import Baseline
from focuscam.detectors.observations import Hand, ObjectBox, Pose, Scene
from focuscam.features.extractor import FrameFeatures
from focuscam.platform.base import Access, AudioPlayer, Permissions
from focuscam.settings import Settings, load_settings


@dataclass
class FakeClock:
    """Đồng hồ chỉ tiến khi bài kiểm thử yêu cầu."""

    seconds: float = 0.0

    def now(self) -> float:
        """Mốc hiện tại theo giây."""
        return self.seconds

    def advance(self, seconds: float) -> float:
        """Tua thời gian mà không phải ngủ."""
        self.seconds += seconds
        return self.seconds


class FakePermissions(Permissions):
    """Cho phép mọi thiết bị, hoặc ném lỗi được giao."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.asked: list[tuple[str, int]] = []

    def ensure(self, device: str, timeout: int) -> None:
        """Ghi lại lần hỏi quyền."""
        self.asked.append((device, timeout))
        if self.error is not None:
            raise self.error

    def status(self, device: str) -> Access:
        """Bị chặn khi được giao một lỗi."""
        return Access.AUTHORIZED if self.error is None else Access.DENIED

    def help(self, device: str) -> str:
        """Chỉ dẫn giả."""
        return f"Privacy {device}"


class FakePlayer(AudioPlayer):
    """Ghi lại để kiểm thử, không phát ra loa. Tiếng chạy đến khi gọi finish."""

    def __init__(self) -> None:
        self.played: list[tuple[Path, ...]] = []
        self.stopped = 0
        self.done: Future[None] = Future()

    def play(self, *paths: Path) -> Future[None]:
        """Nhớ các tệp được ghép."""
        self.done = Future()
        self.played.append(paths)
        return self.done

    def finish(self, error: Exception | None = None) -> None:
        """Phát hết hoặc gặp lỗi."""
        if error is not None:
            self.done.set_exception(error)
        elif not self.done.done():
            self.done.set_result(None)

    def stop(self) -> None:
        """Dừng tiếng đang phát như bộ phát thật."""
        self.stopped += 1
        self.finish()


@pytest.fixture
def clock() -> FakeClock:
    """Mỗi ca bắt đầu tại giây 0."""
    return FakeClock()


@pytest.fixture(scope="session")
def config() -> Settings:
    """Đọc đúng cấu hình mặc định của ứng dụng."""
    return load_settings()


@pytest.fixture
def baseline() -> Baseline:
    """Mốc cá nhân lệch so với gốc camera."""
    return Baseline(12.0, -9.0, 0.30, 0.08)


@pytest.fixture
def neutral(baseline: Baseline) -> FrameFeatures:
    """Gương mặt ở tư thế hiệu chuẩn."""
    return FrameFeatures(
        yaw=baseline.yaw,
        pitch=baseline.pitch,
        roll=0.0,
        ear=baseline.ear,
        mar=baseline.mar,
        ear_left=0.3,
        ear_right=0.3,
        gaze_ratio=0.5,
        eye_blink_left=0.0,
        eye_blink_right=0.0,
        jaw_open=0.0,
        error_ratio=0.02,
        axes=(),
        markers=(),
    )


@pytest.fixture
def result(neutral, baseline) -> AnalysisResult:
    """Cảnh đủ mọi loại dữ liệu, tọa độ kiểu NumPy như khi chạy thật."""
    scene = Scene(
        pose=Pose((0.5, 0.3), ((0.3, 0.6), None), (None, None), (None, (0.7, 0.9))),
        hands=(Hand(((np.float32(0.25), 0.5),) * 21),),
        objects=(ObjectBox("cup", 0.5, (0.1, 0.2, 0.3, 0.4)),),
        face_box=(0.3, 0.2, 0.6, 0.5),
        mouth=(0.5, 0.45),
        hands_at=1.5,
    )
    features = replace(neutral, axes=((1, 2), (3, 4)))
    return AnalysisResult(features, baseline, 1, False, True, False, scene=scene)


_PROJECT = Path(__file__).resolve().parents[1]
_PROTECTED = (
    _REAL("FocusCam", appauthor=False),
    _PROJECT / "data",
    _PROJECT / "reports",
    _PROJECT / "models",
)


@pytest.fixture(autouse=True)
def _real_data_is_off_limits(monkeypatch) -> None:
    """Không bài nào xóa được dữ liệu thật, kể cả khi viết nhầm đường dẫn."""
    assert load_settings().data_dir not in _PROTECTED

    def guard(name: str) -> None:
        original = getattr(Path, name)

        def checked(self: Path, *args, **kwargs):
            full = Path(os.path.abspath(self))
            if any(full == p or p in full.parents for p in _PROTECTED):
                raise AssertionError(f"Kiểm thử định đổi dữ liệu thật: {full}")
            return original(self, *args, **kwargs)

        monkeypatch.setattr(Path, name, checked)

    for name in ("unlink", "rmdir", "rename", "replace"):
        guard(name)
