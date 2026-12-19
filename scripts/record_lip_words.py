"""Ghi mẫu khẩu hình theo config/lip_vocab.yaml; chỉ lưu số đo, không lưu video."""

import logging
import sys
from contextlib import ExitStack
from functools import lru_cache
from math import ceil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np
from PIL import Image, ImageDraw

from src.focuscam.camera.stream import CameraError, CameraStream
from src.focuscam.clock import MonotonicClock
from src.focuscam.detectors.base import Frame
from src.focuscam.detectors.face import FaceDetector
from src.focuscam.lipread.dataset import (
    OTHER,
    SILENT,
    Vocabulary,
    load_samples,
    load_vocab,
    remaining,
    save_sample,
    word_frames,
)
from src.focuscam.lipread.features import LipFrame, lip_vector
from src.focuscam.model import ModelError
from src.focuscam.platform.base import PlatformError
from src.focuscam.platform.factory import get_platform_services
from src.focuscam.platform.paths import migrate
from src.focuscam.platform.process import setup_process
from src.focuscam.settings import ROOT, SettingsError, load_settings
from src.focuscam.ui.style import GOLD, MINT, PANEL, TEXT, font, to_bgr, use_font

TITLE = "FocusCam"  # HighGUI trên Windows không hiện được dấu trên thanh tiêu đề
COUNTDOWN_S = 3
PROMPTS = {
    OTHER: "Nói một từ bất kỳ NGOÀI danh sách",
    SILENT: "Không nói: mỉm cười, mím hoặc liếm môi",
}


@lru_cache(maxsize=8)
def _text(width: int, title: str, status: str, recording: bool) -> Frame:
    image = Image.new("RGB", (width, 110), PANEL)
    draw = ImageDraw.Draw(image)
    draw.text((20, 34), title, TEXT, font(26, True), anchor="lm")
    color = MINT if recording else GOLD
    draw.text((20, 78), status, color, font(22, True), anchor="lm")
    return to_bgr(image)


class Recorder:
    """Hiện hướng dẫn, đếm ngược và thu đặc trưng của một lần nói."""

    def __init__(
        self, camera: CameraStream, detector: FaceDetector, vocab: Vocabulary
    ) -> None:
        self._camera = camera
        self._detector = detector
        self._vocab = vocab
        self._clock = MonotonicClock()

    def _step(self, title: str, status: str, recording: bool) -> tuple[LipFrame, str]:
        frame = self._camera.read()
        now = self._clock.now()
        face = self._detector.detect(frame, round(now * 1000))
        vector = lip_vector(face.points, face.mouth_shapes) if face else None
        if vector is None:
            status, vector = "Không thấy khuôn mặt", np.empty(0, np.float32)
        panel = _text(frame.shape[1], title, status, recording)
        cv2.imshow(TITLE, np.vstack((panel, frame)))
        key = cv2.waitKey(1) & 0xFF
        closed = cv2.getWindowProperty(TITLE, cv2.WND_PROP_VISIBLE) < 1
        return LipFrame(now, vector), "q" if closed else chr(key).lower()

    def wait(self) -> bool:
        """Chờ phím cách; False khi người dùng thoát."""
        while True:
            _, key = self._step(
                "Ngồi như lúc làm việc, nhìn vào màn hình",
                "Phím cách: bắt đầu    Q: thoát, lần sau ghi tiếp",
                False,
            )
            if key in (" ", "q"):
                return key == " "

    def take(self, label: str, left: int, retry: bool) -> list[LipFrame] | None:
        """Các khung có mặt sau khi đếm 3-2-1, None khi người dùng thoát."""
        title = f"{PROMPTS.get(label, label.upper())}   (còn {left})"
        note = "Chưa bắt được, làm lại. " if retry else ""
        frames: list[LipFrame] = []
        start = self._clock.now() + COUNTDOWN_S
        while (elapsed := self._clock.now() - start) < self._vocab.seconds:
            recording = elapsed >= 0
            status = "BÂY GIỜ" if recording else f"{note}{ceil(-elapsed)}"
            frame, key = self._step(title, status, recording)
            if key == "q":
                return None
            if recording and len(frame.vector):
                frames.append(frame)
        return frames


def main() -> int:
    """Ghi tiếp đến khi mỗi từ đủ số mẫu."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    try:
        config = load_settings()
        cfg, vocab = config.speech.lips, load_vocab()
        use_font(config.overlay.font_path, config.overlay.font_bold_path)
        migrate(ROOT, config.data_dir)
        services = get_platform_services(config.platform)
        _, words = load_samples(cfg.data_dir, cfg.frames)
        todo = remaining(vocab, words)
        if not todo:
            print(f"Đã đủ {vocab.samples} mẫu mỗi từ trong {cfg.data_dir}.")
            return 0
        with ExitStack() as cleanup:
            detector = FaceDetector(config.face)
            cleanup.callback(detector.close)
            camera = CameraStream(config.camera, services.camera, services.permissions)
            cleanup.callback(cv2.destroyAllWindows)
            cleanup.callback(camera.close)
            camera.open()
            recorder = Recorder(camera, detector, vocab)
            if not recorder.wait():
                return 0
            for i, label in enumerate(todo):
                sample, retry = None, False
                while not sample:
                    frames = recorder.take(label, len(todo) - i, retry)
                    if frames is None:
                        return 0
                    sample = word_frames(frames, cfg)
                    if sample is None and label == SILENT:
                        sample = frames  # Môi đứng yên cũng là mẫu im lặng
                    retry = True
                path = save_sample(cfg.data_dir, label, sample)
                logging.info("Đã ghi %s", path.name)
        print("Xong. Chạy tasks.py run để thử, hoặc tasks.py train-lips để train.")
    except KeyboardInterrupt:
        logging.info("Đã dừng. Các mẫu đã ghi vẫn được giữ.")
    except (
        CameraError,
        PlatformError,
        SettingsError,
        ModelError,
        OSError,
        KeyError,
        ValueError,
    ) as exc:
        logging.error("Không ghi được mẫu môi. %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    setup_process()
    raise SystemExit(main())
