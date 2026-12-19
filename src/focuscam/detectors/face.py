"""MediaPipe Tasks Face Landmarker cho video một người."""

from dataclasses import dataclass

import mediapipe as mp
import numpy as np

from ..features.geometry import Points
from ..model import ModelError, verify_model
from ..settings import FaceSettings
from .base import Frame
from .landmarker import rgb_image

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


class FaceDetector:
    """Nhận từng khung hình theo thứ tự, chỉ xử lý khuôn mặt đầu tiên."""

    def __init__(self, config: FaceSettings) -> None:
        model = verify_model(config.model_path)
        self._input_width = config.input_width
        self._last_ms = -1
        options = vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_buffer=model),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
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
        """Chuyển BGR sang RGB và ép thời gian tăng chặt theo mili giây."""
        image = rgb_image(frame, self._input_width)
        self._last_ms = max(timestamp_ms, self._last_ms + 1)
        try:
            result = self._engine.detect_for_video(image, self._last_ms)
        except (ValueError, RuntimeError) as exc:
            raise ModelError(f"Lỗi xử lý khung hình của MediaPipe. {exc}") from exc
        if not result.face_landmarks:
            return None
        h, w = frame.shape[:2]
        points = np.array(
            [(p.x * w, p.y * h) for p in result.face_landmarks[0]], dtype=np.float64
        )
        scores = result.face_blendshapes[0] if result.face_blendshapes else []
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

    def close(self) -> None:
        """Giải phóng tài nguyên của MediaPipe khi kết thúc."""
        self._engine.close()
