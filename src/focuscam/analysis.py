"""Điều phối nhận diện, phép đo và hiệu chuẩn cho một khung."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .behavior.monitor import BehaviorMonitor, FocusStatus
from .calibration.session import Baseline, Calibrator
from .calibration.storage import CalibrationStore
from .conditions import CLEAR, ConditionMonitor, Conditions
from .detectors.base import Detector, Frame
from .detectors.observations import Box, Scene, Sighting
from .detectors.ownership import whole_scene
from .detectors.primary_person import PrimaryTracker
from .detectors.scene import SceneDetector, with_face
from .features.extractor import FeatureExtractor, FrameFeatures
from .utils.profiler import PROFILER

if TYPE_CHECKING:
    from .detectors.face import FaceDetection

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AnalysisResult:
    """Dữ liệu cần thiết để hiển thị, không chứa ảnh."""

    features: FrameFeatures | None
    baseline: Baseline | None
    progress: float
    show_axes: bool
    face_present: bool
    save_failed: bool
    focus: FocusStatus | None = None
    scene: Scene | None = None
    facing: bool = True  # False: chưa nhìn thẳng nên việc lấy mốc đang chờ
    frame_id: int = 0  # Thứ tự của ảnh đã sinh ra kết quả này
    others: int = 0  # Số người khác trong khung; 0 khi một mình
    other_faces: tuple[Box, ...] = ()  # Mặt người khác ở lần quét gần nhất
    conditions: Conditions = CLEAR


@dataclass
class FaceAnalysis:
    """Kết nối bộ phát hiện, bộ trích xuất và phiên hiệu chuẩn."""

    detector: Detector[FaceDetection]
    extractor: FeatureExtractor
    calibration: Calibrator
    store: CalibrationStore | None
    show_axes: bool
    save_failed: bool = False
    monitor: BehaviorMonitor | None = None
    scene_detector: SceneDetector | None = None
    tracker: PrimaryTracker | None = None  # None: coi mọi thứ là của người dùng
    conditions: ConditionMonitor | None = None  # None: luôn coi là đủ sáng

    def process(self, frame: Frame, now: float) -> AnalysisResult:
        """Phân tích ảnh và ghi mốc một lần sau mỗi đợt hiệu chuẩn."""
        ms = int(now * 1000)
        sighting = (
            self.scene_detector.detect(frame, ms) if self.scene_detector else Sighting()
        )
        if self.tracker is not None:
            self.tracker.observe(sighting, ms / 1000)
        with PROFILER.stage("face"):
            face = self.detector.detect(frame, ms)
        others = 0
        other_faces: tuple[Box, ...] = ()
        if self.tracker is None:
            scene = whole_scene(sighting)
        else:
            scene = self.tracker.own(sighting)
            self._restart_if_lost(self.tracker, ms / 1000)
            if self.scene_detector is not None:
                self.scene_detector.crowded = self.tracker.accompanied
            others = self.tracker.others
            if self.tracker.accompanied:
                other_faces = self.tracker.other_faces
        height, width = frame.shape[:2]
        if face is not None and self.scene_detector is not None:
            scene = with_face(scene, face.points, width, height)
        with PROFILER.stage("features"):
            features = self.extractor.extract(face, width, height)
            seen = CLEAR
            if self.conditions is not None:
                points = None if face is None else face.points
                seen = self.conditions.update(frame, points, now)
            # Mốc lấy lúc quá tối sẽ sai cho cả phiên nên chờ đủ sáng.
            baseline = self.calibration.update(None if seen.dark else features, now)
        if baseline is not None:
            self._save(baseline)
        focus = None
        if self.monitor is not None:
            with PROFILER.stage("classifier"):
                focus = self.monitor.update(
                    features,
                    now,
                    face is not None,
                    self.calibration.baseline,
                    scene,
                    bool(other_faces),
                    seen,
                )
        return AnalysisResult(
            features,
            self.calibration.baseline,
            self.calibration.progress,
            self.show_axes,
            face is not None,
            self.save_failed,
            focus,
            scene,
            self.calibration.facing,
            others=others,
            other_faces=other_faces,
            conditions=seen,
        )

    def _restart_if_lost(self, tracker: PrimaryTracker, now: float) -> None:
        """Mất người đang lấy mốc quá lâu thì chọn lại người và lấy mốc từ đầu."""
        waiting = self.calibration.baseline is None
        if waiting and tracker.lost_for(now) >= tracker.absent_s:
            tracker.restart()
            self.calibration.restart()

    def _save(self, baseline: Baseline) -> None:
        if self.store is None:
            return
        try:
            self.store.save(baseline)
            logger.info("Đã lưu mốc hiệu chuẩn tại %s", self.store.path)
        except OSError as exc:
            self.save_failed = True
            logger.error("Không lưu được mốc hiệu chuẩn. %s", exc)

    def handle_key(self, key: str) -> None:
        """Đổi chế độ vẽ, hiệu chuẩn lại hoặc ngắt tính thời gian nghỉ."""
        if key in ("c", "p") and self.monitor is not None:
            self.monitor.interrupt()
        if key in ("c", "p") and self.scene_detector is not None:
            self.scene_detector.reset()
        if key in ("c", "p") and self.tracker is not None:
            self.tracker.restart()
        if key in ("c", "p") and self.conditions is not None:
            self.conditions.reset()
        if key == "k" and self.conditions is not None:
            self.conditions.toggle_mask()
        if key == "c":
            self.calibration.restart()
            self.save_failed = False
        elif key == "l":
            self.show_axes = not self.show_axes
        elif key == "p":
            self.calibration.interrupt()

    def close(self) -> None:
        """Giải phóng MediaPipe khi ứng dụng dừng."""
        try:
            if self.scene_detector is not None:
                self.scene_detector.close()
        finally:
            self.detector.close()
