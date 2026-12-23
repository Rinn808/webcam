"""Ultralytics YOLO11n, suy luận ONNX ngoại tuyến trên thiết bị đã chọn."""

from ast import literal_eval
from dataclasses import dataclass

import cv2
import numpy as np
import onnxruntime as ort
from numpy.typing import NDArray

from ..activity.config import SensorSettings
from ..model import YOLO_SHA256, ModelError, verify_model
from ..platform.accelerator import onnx_providers
from .base import Frame
from .observations import ObjectBox

Tensor = NDArray[np.float32]
PADDING = 114  # Màu viền xám YOLO dùng khi huấn luyện


@dataclass(frozen=True)
class Transform:
    """Kích thước ảnh sau co giãn, trước khi thêm viền."""

    width: int
    height: int
    left: int
    top: int


def letterbox(frame: Frame, cfg: SensorSettings) -> tuple[Tensor, Transform]:
    """Giữ tỉ lệ khung hình, tạo tensor RGB dạng NCHW cho YOLO."""
    h, w = frame.shape[:2]
    W, H = cfg.input_width, cfg.input_height
    scale = min(W / w, H / h)
    width, height = max(1, round(w * scale)), max(1, round(h * scale))
    x, y = (W - width) // 2, (H - height) // 2
    padded = np.full((H, W, 3), PADDING, dtype=np.uint8)
    cv2.resize(frame, (width, height), dst=padded[y : y + height, x : x + width])
    blob = cv2.dnn.blobFromImage(padded, 1 / 255.0, swapRB=True)
    return np.asarray(blob, np.float32), Transform(width, height, x, y)


def _corners(rows: Tensor, transform: Transform) -> tuple[Tensor, Tensor]:
    centers = rows[:, :2] - np.array([transform.left, transform.top], dtype=np.float32)
    half = rows[:, 2:4] / 2
    size = np.array([transform.width, transform.height], dtype=np.float32)
    return np.clip((centers - half) / size, 0, 1), np.clip(
        (centers + half) / size, 0, 1
    )


def decode(
    output: Tensor, transform: Transform, cfg: SensorSettings, labels: dict[int, str]
) -> tuple[ObjectBox, ...]:
    """Lọc điểm tin cậy rồi khử trùng theo lớp trên tọa độ ảnh gốc."""
    rows = output[0].T
    classes = rows[:, 4:].argmax(axis=1)
    scores = rows[np.arange(len(rows)), classes + 4]
    mask = (scores >= cfg.object_confidence) & np.isin(classes, list(labels))
    if not mask.any():
        return ()
    lo, hi = _corners(rows[mask], transform)
    classes, scores = classes[mask], scores[mask]
    boxes = np.column_stack((lo, hi - lo))
    kept = cv2.dnn.NMSBoxesBatched(
        boxes.tolist(),
        scores.tolist(),
        classes.tolist(),
        cfg.object_confidence,
        cfg.nms_iou,
    )
    return tuple(
        ObjectBox(
            labels[int(classes[i])],
            float(scores[i]),
            (*lo[i].tolist(), *hi[i].tolist()),
        )
        for i in kept
        if (hi[i] > lo[i]).all()
    )


class ObjectDetector:
    """Nạp đúng bản YOLO11n đã xác thực, không tải mạng khi chạy."""

    def __init__(self, config: SensorSettings) -> None:
        self.config = config
        verify_model(config.object_path, YOLO_SHA256)
        ort.disable_telemetry_events()  # Bản Windows bật sẵn
        options = ort.SessionOptions()
        options.intra_op_num_threads = config.threads
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        options.log_severity_level = 3  # Ẩn cảnh báo 10 nút CoreML để lại cho CPU
        # CoreML chỉ nhận phần lớn mạng khi kích thước đầu vào cố định.
        for name, size in (
            ("batch", 1),
            ("height", config.input_height),
            ("width", config.input_width),
        ):
            options.add_free_dimension_override_by_name(name, size)
        providers = onnx_providers(config.object_device, ort.get_available_providers())
        try:
            self._model = ort.InferenceSession(
                str(config.object_path),
                options,
                providers=providers,
            )
            names = literal_eval(
                self._model.get_modelmeta().custom_metadata_map["names"]
            )
        except Exception as exc:
            raise ModelError(f"Không nạp được YOLO11n. {exc}") from exc
        wanted = {
            "person",
            "cell phone",
            "cup",
            "bottle",
            "book",
            "laptop",
            *config.food_classes,
        }
        self._labels = {i: name for i, name in names.items() if name in wanted}

    def detect(self, frame: Frame, timestamp_ms: int) -> tuple[ObjectBox, ...]:
        """Chạy một lượt suy luận đồng bộ cho luồng xử lý nền."""
        tensor, transform = letterbox(frame, self.config)
        try:
            output = self._model.run(None, {"images": tensor})[0]
        except Exception as exc:
            raise ModelError(f"Lỗi suy luận YOLO11n. {exc}") from exc
        return decode(output, transform, self.config, self._labels)

    def close(self) -> None:
        """Bỏ tham chiếu tới phiên ONNX."""
        self._model = None
