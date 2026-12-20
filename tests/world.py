"""Cảnh giả dùng chung: những người đang có mặt và bộ nhận mặt đọc pixel thật."""

import numpy as np

from focuscam.detectors.face import FaceDetection
from focuscam.detectors.observations import Box

WIDTH, HEIGHT = 720 * 16 // 9, 720
FACE = 255


class World:
    """Những người đang có mặt, theo tên và hộp chuẩn hóa."""

    def __init__(self, *everyone: tuple[str, Box]) -> None:
        self.everyone = dict(everyone)  # Mọi người từng có thể vào khung
        self.people: dict[str, Box] = {}

    def frame(self) -> np.ndarray:
        """Ảnh 720×1280 nền 0, vùng mặt của người đang có mặt là 255."""
        image = np.zeros((HEIGHT, WIDTH), dtype=np.uint8)
        for x1, y1, x2, y2 in self.people.values():
            image[round(y1 * HEIGHT) : round(y2 * HEIGHT)][
                :, round(x1 * WIDTH) : round(x2 * WIDTH)
            ] = FACE
        return image


class FakeFace:
    """Đóng vai FaceDetector: chỉ thấy mặt có pixel ở tâm bằng 255.

    num_faces=1 thì dính vào mặt đang bám đến khi mặt đó biến mất, rồi mới
    chọn mặt lớn nhất, như MediaPipe.
    """

    def __init__(self, world: World, num_faces: int = 1) -> None:
        self._world = world
        self._num_faces = num_faces
        self._locked: str | None = None
        self.frames: list[np.ndarray] = []  # Mọi ảnh đã nhận, để soi ảnh đã che
        self.calls = 0

    def detect_all(
        self, frame: np.ndarray, timestamp_ms: int
    ) -> tuple[FaceDetection, ...]:
        """Các mặt thấy được, lớn trước."""
        self.calls += 1
        self.frames.append(frame)
        seen = {
            name: box
            for name, box in self._world.everyone.items()
            if frame[round((box[1] + box[3]) / 2 * HEIGHT)][
                round((box[0] + box[2]) / 2 * WIDTH)
            ]
            == FACE
        }
        order = sorted(seen, key=lambda n: -_area(seen[n]))
        if self._num_faces == 1 and self._locked in seen:
            order = [self._locked]
        order = order[: self._num_faces]
        self._locked = order[0] if order else None
        return tuple(_detection(seen[name]) for name in order)

    def detect(self, frame: np.ndarray, timestamp_ms: int) -> FaceDetection | None:
        """Mặt đầu tiên, hoặc None."""
        return next(iter(self.detect_all(frame, timestamp_ms)), None)

    def close(self) -> None:
        """Không có gì để giải phóng."""


def _area(box: Box) -> float:
    return (box[2] - box[0]) * (box[3] - box[1])


def _detection(box: Box) -> FaceDetection:
    """Hai điểm góc đủ để suy ra hộp mặt."""
    corners = np.array(
        [[box[0] * WIDTH, box[1] * HEIGHT], [box[2] * WIDTH, box[3] * HEIGHT]]
    )
    return FaceDetection(corners, None, None, None)
