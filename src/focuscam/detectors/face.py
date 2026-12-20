"""MediaPipe Tasks Face Landmarker cho video một người."""

from dataclasses import dataclass
from typing import Any

import mediapipe as mp
import numpy as np

from ..features.geometry import Points
from ..model import ModelError, verify_model
from ..settings import FaceSettings
from .base import Frame
from .landmarker import rgb_image
from .observations import Box

vision = mp.tasks.vision


@dataclass(frozen=True)
class FaceDetection:
    """Tọa độ pixel của ảnh gốc và bốn hệ số biểu cảm."""

    points: Points
    eye_blink_left: float | None
    eye_blink_right: float | None
    jaw_open: float | None
    mouth_smile: float | None = None
    mouth_shapes: tuple[float, ...] = ()  # Mọi hệ số jaw* và mouth*, cho đọc môi


def face_box(points: Points, width: int, height: int) -> Box | None:
    """Hộp chuẩn hóa ôm các điểm; None khi có NaN hoặc hộp rỗng."""
    if not np.isfinite(points[:, :2]).all():
        return None
    x1, y1 = points[:, :2].min(axis=0) / [width, height]
    x2, y2 = points[:, :2].max(axis=0) / [width, height]
    return None if x2 <= x1 or y2 <= y1 else (x1, y1, x2, y2)


class FaceDetector:
    """Nhận từng khung hình theo thứ tự; `num_faces` mặt, lớn trước."""

    def __init__(self, config: FaceSettings, num_faces: int = 1) -> None:
        model = verify_model(config.model_path)
        self._input_width = config.input_width
        self._last_ms = -1
        options = vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_buffer=model),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=num_faces,
            output_face_blendshapes=True,
            min_face_detection_confidence=config.min_detection_confidence,
            min_face_presence_confidence=config.min_presence_confidence,
            min_tracking_confidence=config.min_tracking_confidence,
        )
        try:
            self._engine = vision.FaceLandmarker.create_from_options(options)
        except (ValueError, RuntimeError, OSError) as exc:
            raise ModelError(f"Không khởi tạo được Face Landmarker. {exc}") from exc

    def detect(self, frame: Frame, timestamp_ms: int) -> FaceDetection | None:
        """Mặt đầu tiên của `detect_all`, hoặc None."""
        return next(iter(self.detect_all(frame, timestamp_ms)), None)

    def detect_all(self, frame: Frame, timestamp_ms: int) -> tuple[FaceDetection, ...]:
        """Chuyển BGR sang RGB và ép thời gian tăng chặt theo mili giây."""
        image = rgb_image(frame, self._input_width)
        self._last_ms = max(timestamp_ms, self._last_ms + 1)
        try:
            result = self._engine.detect_for_video(image, self._last_ms)
        except (ValueError, RuntimeError) as exc:
            raise ModelError(f"Lỗi xử lý khung hình của MediaPipe. {exc}") from exc
        if not result.face_landmarks:
            return ()
        h, w = frame.shape[:2]
        shapes = result.face_blendshapes or []
        return tuple(
            _detection(face, shapes[i] if i < len(shapes) else [], w, h)
            for i, face in enumerate(result.face_landmarks)
        )

    def close(self) -> None:
        """Giải phóng tài nguyên của MediaPipe khi kết thúc."""
        self._engine.close()


def _detection(landmarks: Any, scores: Any, w: int, h: int) -> FaceDetection:
    """Đổi một mặt của MediaPipe sang pixel của ảnh gốc."""
    points = np.array([(p.x * w, p.y * h) for p in landmarks], dtype=np.float64)
    values = {s.category_name: float(s.score) for s in scores}
    left, right = values.get("mouthSmileLeft"), values.get("mouthSmileRight")
    return FaceDetection(
        points,
        values.get("eyeBlinkLeft"),
        values.get("eyeBlinkRight"),
        values.get("jawOpen"),
        None if left is None or right is None else (left + right) / 2,
        tuple(values[k] for k in sorted(values) if k.startswith(("jaw", "mouth"))),
    )
