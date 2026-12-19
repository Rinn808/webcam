"""Chọn GPU hoặc chip AI theo thứ đang có, không theo tên hệ điều hành."""

import logging
from collections.abc import Sequence
from typing import Any

logger = logging.getLogger(__name__)
CPU = "CPUExecutionProvider"
# Theo thứ tự ưu tiên. OpenVINO cần gói onnxruntime-openvino, CUDA cần onnxruntime-gpu.
ONNX: dict[str, tuple[str, dict[str, str]]] = {
    "coreml": (
        "CoreMLExecutionProvider",
        {
            "ModelFormat": "MLProgram",
            "MLComputeUnits": "CPUAndNeuralEngine",
            "RequireStaticInputShapes": "1",
        },
    ),
    "cuda": ("CUDAExecutionProvider", {}),
    "openvino": ("OpenVINOExecutionProvider", {"device_type": "AUTO:GPU,CPU"}),
}
ONNX_DEVICES = ("auto", *ONNX, "cpu")
TORCH_DEVICES = ("auto", "mps", "cuda", "cpu")


def onnx_providers(device: str, available: Sequence[str]) -> list[Any]:
    """Nhà cung cấp cho ONNX Runtime, CPU luôn đứng cuối để đỡ phần còn lại."""
    wanted = (
        ONNX if device == "auto" else {k: v for k, v in ONNX.items() if k == device}
    )
    found = [spec for spec in wanted.values() if spec[0] in available][:1]
    if not found and device not in ("auto", "cpu"):
        logger.warning("Máy này không có %s cho YOLO, chuyển sang CPU.", device)
    return [*found, CPU]


def torch_device(device: str = "auto") -> str:
    """mps → cuda → cpu."""
    import torch

    ready = {
        "mps": torch.backends.mps.is_available(),
        "cuda": torch.cuda.is_available(),
        "cpu": True,
    }
    if device != "auto":
        if ready[device]:
            return device
        logger.warning("PyTorch không dùng được %s, tự chọn thiết bị khác.", device)
    return next(name for name, ok in ready.items() if ok)


def whisper_device() -> tuple[str, str]:
    """Thiết bị và kiểu số của faster-whisper: float16 cần GPU NVIDIA."""
    import ctranslate2

    if ctranslate2.get_cuda_device_count() > 0:
        return "cuda", "float16"
    return "cpu", "int8"
