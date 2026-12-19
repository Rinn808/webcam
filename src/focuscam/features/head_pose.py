"""Tư thế đầu trong hệ tọa độ camera OpenCV, góc tính theo độ."""

from dataclasses import dataclass

import cv2
import numpy as np

from ..settings import PoseSettings
from .geometry import Pixel, Points, distance

INDICES = [1, 152, 33, 263, 61, 291]
# Sáu đỉnh mô hình chuẩn MediaPipe (cm), chuyển gốc về mũi và đảo Y, Z.
MODEL_POINTS = np.array(
    [
        [0, 0, 0],
        [0, 8.276513, 3.211112],
        [-4.445859, -3.790856, 4.302182],
        [4.445859, -3.790856, 4.302182],
        [-2.456206, 3.215756, 3.191720],
        [2.456206, 3.215756, 3.191720],
    ],
    dtype=np.float64,
)

NO_DISTORTION = np.zeros(4)  # Coi ống kính webcam không méo


@dataclass(frozen=True)
class HeadPose:
    """Góc Euler, sai số tương đối, các đầu mút trục và hộp 3D trên ảnh."""

    yaw: float
    pitch: float
    roll: float
    error_ratio: float
    axes: tuple[Pixel, ...]
    cube: tuple[Pixel, ...]  # Rỗng khi một góc hộp nằm sau ống kính


def camera_matrix(width: int, height: int, focal_scale: float) -> Points:
    """Ước lượng tâm quang học ở giữa ảnh, tiêu cự hai chiều bằng nhau."""
    f = width * focal_scale
    return np.array(
        [[f, 0, width / 2], [0, f, height / 2], [0, 0, 1]], dtype=np.float64
    )


def _cube(config: PoseSettings) -> Points:
    """Tám góc: mặt trước rồi mặt sau, cùng thứ tự theo chiều kim đồng hồ."""
    (x1, y1, z1), (x2, y2, z2) = config.cube_min_cm, config.cube_max_cm
    loop = ((x1, y1), (x2, y1), (x2, y2), (x1, y2))
    return np.array([(x, y, z) for z in (z1, z2) for x, y in loop], dtype=np.float64)


def _fit(
    image: Points, k: Points, span: float, config: PoseSettings
) -> HeadPose | None:
    ok, rvec, tvec = cv2.solvePnP(
        MODEL_POINTS, image, k, NO_DISTORTION, flags=cv2.SOLVEPNP_SQPNP
    )
    if not ok:
        return None
    rvec, tvec = cv2.solvePnPRefineLM(MODEL_POINTS, image, k, NO_DISTORTION, rvec, tvec)
    rotation, _ = cv2.Rodrigues(rvec)
    if not np.isfinite(rotation).all() or tvec[2, 0] <= config.axis_length_cm:
        return None
    # Z âm hướng từ mũi ra ngoài khuôn mặt.
    axes = np.diag([1.0, 1.0, -1.0]) * config.axis_length_cm
    cube = _cube(config)
    # Một lần chiếu, cùng rvec và tvec, nên hộp luôn chuyển động y hệt trục.
    projected, _ = cv2.projectPoints(
        np.vstack((MODEL_POINTS, axes, cube)), rvec, tvec, k, NO_DISTORTION
    )
    fitted = projected.reshape(-1, 2)
    residual = fitted[: len(image)] - image
    error = float(np.sqrt(np.mean(np.sum(residual**2, axis=1))) / span)
    if not np.isfinite(error) or error > config.max_error_ratio:
        return None
    pitch, yaw, roll = cv2.RQDecomp3x3(rotation)[0]
    tips = fitted[len(image) :] + (image[0] - fitted[0])
    pixels = tuple((round(x), round(y)) for x, y in np.vstack((image[0], tips)))
    nearest = (cube @ rotation.T + tvec.T)[:, 2].min()
    corners = pixels[1 + len(axes) :] if nearest > 0 else ()
    return HeadPose(yaw, pitch, roll, error, pixels[: 1 + len(axes)], corners)


def estimate_head_pose(
    points: Points, width: int, height: int, config: PoseSettings
) -> HeadPose | None:
    """Khớp sáu mốc 2D với mẫu 3D, bỏ kết quả thiếu tin cậy."""
    if len(points) <= max(INDICES) or min(width, height) <= 0:
        return None
    image = np.ascontiguousarray(points[INDICES, :2], dtype=np.float64)
    if not np.isfinite(image).all():
        return None
    span = distance(image[2], image[3])
    if span < config.min_eye_span_px:
        return None
    try:
        return _fit(
            image, camera_matrix(width, height, config.focal_scale), span, config
        )
    except cv2.error:
        return None
