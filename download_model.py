"""Chuẩn bị model để dùng ngoại tuyến, không truy cập camera."""

import argparse
import logging
from http.client import HTTPException
from urllib.request import urlopen

from src.focuscam.model import (
    HAND_SHA256,
    MODEL_SHA256,
    POSE_SHA256,
    VAD_SHA256,
    YOLO_SHA256,
    ModelError,
    install_model,
    verify_model,
)
from src.focuscam.platform.base import PlatformError
from src.focuscam.platform.factory import get_platform_services
from src.focuscam.platform.process import setup_process
from src.focuscam.settings import Settings, SettingsError, load_settings

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)
BASE = "https://storage.googleapis.com/mediapipe-models/"
POSE_URL = (
    BASE + "pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
)
HAND_URL = BASE + "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
YOLO_URL = (
    "https://huggingface.co/unileon-robotics/YOLO11-ONNX/resolve/"
    "0e2a3f195ae62a25bc038ee9665b8e4ac5b98793/dynamic/yolo11n.onnx"
)

VAD_URL = (  # Mã commit cố định phiên bản
    "https://raw.githubusercontent.com/snakers4/silero-vad/"
    "446da2ad95fc90d67a3b12e12ea3f5410b9b3ec4/"
    "src/silero_vad/data/silero_vad_16k_op15.onnx"
)


def _captions(config: Settings) -> None:
    from huggingface_hub import snapshot_download

    engines = get_platform_services(config.platform).engines
    speech = config.speech.models_for(engines)[0]
    logging.info("Đang kiểm tra %s (khoảng 480 MB)...", speech.repo)
    # Mã commit cố định phiên bản; huggingface_hub kiểm tra từng tệp.
    snapshot_download(speech.repo, revision=speech.revision, local_dir=speech.path)


def main(argv: list[str] | None = None) -> int:
    """Bỏ qua phần đã có trên máy."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captions", action="store_true", help="Chỉ tải Whisper.")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    try:
        cfg = load_settings()
        if args.captions:
            _captions(cfg)
            return 0
        for path, url, digest in [
            (cfg.face.model_path, MODEL_URL, MODEL_SHA256),
            (cfg.sensors.pose_path, POSE_URL, POSE_SHA256),
            (cfg.sensors.hand_path, HAND_URL, HAND_SHA256),
            (cfg.sensors.object_path, YOLO_URL, YOLO_SHA256),
            (cfg.speech.vad.model_path, VAD_URL, VAD_SHA256),
        ]:
            try:
                verify_model(path, digest)
            except ModelError:
                logging.info("Đang tải %s...", path.name)
                with urlopen(url, timeout=cfg.face.download_timeout_s) as response:
                    install_model(path, response.read(), digest)
            logging.info("Đã xác thực SHA-256 của %s", path.name)
    except (SettingsError, PlatformError, OSError, HTTPException, ModelError) as exc:
        logging.error("Không cài được model. %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    setup_process()
    raise SystemExit(main())
