"""Tạo lại session.jsonl từ số đo tự đặt, không phải dữ liệu của người thật.

Chạy từ thư mục focuscam: PYTHONPATH=src .venv/bin/python tests/samples/make_session.py
"""

import tempfile
from dataclasses import replace
from pathlib import Path

from focuscam.analysis import AnalysisResult
from focuscam.calibration.session import Baseline
from focuscam.detectors.observations import Hand, ObjectBox, Pose, Scene
from focuscam.features.extractor import FrameFeatures
from focuscam.storage.recording import Recorder

TARGET = Path(__file__).with_name("session.jsonl")
WALL = 1_767_250_800.0  # 2026-01-01 14:00, giờ Việt Nam
STEP = 0.2

BASE = Baseline(yaw=0.0, pitch=0.0, ear=0.30, mar=0.08)
FACE = FrameFeatures(
    yaw=0.0,
    pitch=0.0,
    roll=0.0,
    ear=0.30,
    mar=0.08,
    ear_left=0.30,
    ear_right=0.30,
    gaze_ratio=0.5,
    eye_blink_left=0.0,
    eye_blink_right=0.0,
    jaw_open=0.0,
    error_ratio=0.02,
    axes=(),
    markers=(),
    mouth_smile=0.0,
)
SCENE = Scene(
    pose=Pose((0.5, 0.35), ((0.3, 0.6), (0.7, 0.6)), (None, None), (None, None)),
    face_box=(0.35, 0.18, 0.65, 0.55),
    mouth=(0.50, 0.45),
)
PHONE = replace(
    SCENE,
    hands=(Hand(((0.75, 0.60),) * 21),),
    objects=(ObjectBox("cell phone", 0.9, (0.70, 0.50, 0.80, 0.70)),),
)
# Số giây, số đo mặt, cảnh, đã hiệu chuẩn chưa. None là lúc tạm dừng.
PARTS: list[tuple[float, FrameFeatures | None, Scene, bool] | None] = [
    (2, FACE, SCENE, False),
    (10, FACE, SCENE, True),
    (6, FACE, PHONE, True),
    (8, FACE, SCENE, True),
    (6, replace(FACE, yaw=40.0), SCENE, True),
    None,
    (6, FACE, SCENE, True),
    (8, None, Scene(), True),
    (6, FACE, SCENE, True),
]


def main() -> None:
    """Ghi bằng chính Recorder để tệp mẫu luôn đúng định dạng hiện tại."""
    with tempfile.TemporaryDirectory() as folder:
        recorder = Recorder(Path(folder), WALL)
        tick = 0
        for part in PARTS:
            if part is None:
                recorder.gap()
                tick += round(5 / STEP)
                continue
            seconds, features, scene, ready = part
            for _ in range(round(seconds / STEP)):
                now = round(tick * STEP, 3)
                present = features is not None
                result = AnalysisResult(
                    features,
                    BASE if ready else None,
                    1.0,
                    False,
                    present,
                    False,
                    scene=replace(scene, hands_at=now if scene.hands else None),
                )
                recorder.write(result, now)
                tick += 1
        recorder.close()
        TARGET.write_bytes(recorder.path.read_bytes())


if __name__ == "__main__":
    main()
