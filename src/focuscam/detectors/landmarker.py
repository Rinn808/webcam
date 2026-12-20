"""Hạ tầng MediaPipe Tasks dùng chung cho tay và tư thế."""

from pathlib import Path
from typing import Any

import cv2
import mediapipe as mp
import numpy as np

from ..activity.config import SensorSettings
from ..model import ModelError, verify_model
from .base import Frame


def rgb_image(frame: Frame, limit: int) -> mp.Image:
    """Thu nhỏ theo chiều rộng tối đa rồi đổi BGR sang RGB cho MediaPipe."""
    h, w = frame.shape[:2]
    small = frame
    if w > limit:
        small = np.asarray(
            cv2.resize(frame, (limit, max(1, round(h * limit / w)))), np.uint8
        )
    rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
    return mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)


class VideoLandmarker:
    """Chuyển ảnh và đảm bảo timestamp VIDEO tăng nghiêm ngặt."""

    def __init__(
        self, config: SensorSettings, path: Path, digest: str, kind: str, count: int
    ) -> None:
        model = verify_model(path, digest)
        self._width = config.landmark_width
        self._last_ms = -1
        self._count = count
        self._confidence = config.landmark_confidence
        options = dict(
            base_options=mp.tasks.BaseOptions(model_asset_buffer=model),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            min_tracking_confidence=self._confidence,
        )
        try:
            self._engine = self._create(kind, options)
        except (RuntimeError, ValueError, OSError) as exc:
            raise ModelError(f"Không khởi tạo được {kind}. {exc}") from exc

    def _create(self, kind: str, options: dict[str, Any]) -> Any:
        vision = mp.tasks.vision
        if kind == "pose":
            args = vision.PoseLandmarkerOptions(
                **options,
                num_poses=self._count,
                min_pose_detection_confidence=self._confidence,
                min_pose_presence_confidence=self._confidence,
            )
            return vision.PoseLandmarker.create_from_options(args)
        args = vision.HandLandmarkerOptions(
            **options,
            num_hands=self._count,
            min_hand_detection_confidence=self._confidence,
            min_hand_presence_confidence=self._confidence,
        )
        return vision.HandLandmarker.create_from_options(args)

    def _run(self, frame: Frame, timestamp_ms: int) -> Any:
        image = rgb_image(frame, self._width)
        self._last_ms = max(timestamp_ms, self._last_ms + 1)
        try:
            return self._engine.detect_for_video(image, self._last_ms)
        except (RuntimeError, ValueError) as exc:
            raise ModelError(f"MediaPipe không xử lý được khung hình. {exc}") from exc

    def close(self) -> None:
        """Trả tài nguyên suy luận về hệ điều hành."""
        self._engine.close()
