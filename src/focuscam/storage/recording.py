"""Ghi luồng số đo ra JSONL và đọc lại, không chứa ảnh hay video."""

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ..activity.states import Activity
from ..analysis import AnalysisResult
from ..calibration.session import Baseline
from ..conditions import CLEAR, Conditions
from ..detectors.observations import Hand, ObjectBox, Pose, Scene
from ..features.extractor import FrameFeatures
from .labels import TrueLabel

VERSION = 2  # Bản 2 thêm nhãn thật, xác suất giọng và số đo quanh miệng
READABLE = (1, 2)


class RecordingError(ValueError):
    """Tệp ghi không đọc được hoặc sai định dạng."""

    code = "DAT-03"


@dataclass(frozen=True)
class AiLabel:
    """Nhãn gợi ý của AI; ts là lúc chụp ảnh, sớm hơn dòng chứa nó."""

    ts: float
    activity: Activity
    confidence: float


@dataclass(frozen=True)
class Entry:
    """Đầu vào của bộ luật tại một khung; các luật cần cả cảnh và mốc cá nhân."""

    now: float
    face_present: bool
    features: FrameFeatures | None
    scene: Scene | None
    baseline: Baseline | None
    label: TrueLabel | None = None  # Người dùng bấm phím số lúc ghi
    voice: float | None = None  # Xác suất có giọng người; None khi mic tắt
    others: int = 0  # Số người khác trong khung; chỉ số đếm, không có vị trí
    ai: AiLabel | None = None  # Chỉ có ở khung vừa nhận câu trả lời
    conditions: Conditions = CLEAR


@dataclass(frozen=True)
class Recording:
    """Cả phiên ghi; None đánh dấu chỗ người dùng tạm dừng."""

    wall_offset: float  # Cộng với now để ra giờ epoch
    entries: list[Entry | None]


class Recorder:
    """Một tệp cho mỗi lần bấm R, mỗi khung một dòng."""

    def __init__(self, folder: Path, wall_offset: float) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / time.strftime("%Y%m%d_%H%M%S.jsonl")
        self._file = self.path.open("x", encoding="utf-8")
        self._line({"version": VERSION, "wall_offset": wall_offset})

    def _line(self, data: dict[str, Any] | None) -> None:
        # default=float vì tọa độ lấy từ NumPy không phải kiểu float của Python.
        self._file.write(json.dumps(data, default=float) + "\n")

    def write(
        self,
        result: AnalysisResult,
        now: float,
        label: TrueLabel | None = None,
        voice: float | None = None,
        ai: AiLabel | None = None,
    ) -> None:
        """Chỉ ghi đầu vào; nhãn và điểm được tính lại khi phát."""
        entry = Entry(
            now,
            result.face_present,
            result.features,
            result.scene,
            result.baseline,
            label,
            None if voice is None else round(voice, 3),
            result.others,
            ai,
            result.conditions,
        )
        data = asdict(entry)
        if entry.conditions == CLEAR:
            del data["conditions"]
        if label is TrueLabel.ABSENT:
            # Bộ đọc cũ chỉ biết nhãn 0 đến 6 và bỏ qua khóa lạ ở cấp dòng.
            data.update(label=TrueLabel.OTHER, away=True)
        elif label in (TrueLabel.USING_PHONE, TrueLabel.SLEEPING):
            data.update(label=TrueLabel.OTHER, truth=label)
        self._line(data)

    def gap(self) -> None:
        """Đánh dấu lúc tạm dừng để khi phát lại không nối hai đoạn."""
        self._line(None)

    def close(self) -> None:
        """Ghi nốt bộ đệm và đóng tệp."""
        self._file.close()


def _tuples(value: Any) -> Any:
    """JSON trả về list, còn các dataclass gốc dùng tuple."""
    return tuple(map(_tuples, value)) if isinstance(value, list) else value


def _scene(data: dict[str, Any]) -> Scene:
    fields = {k: _tuples(v) for k, v in data.items()}
    fields["pose"] = data["pose"] and Pose(
        **{k: _tuples(v) for k, v in data["pose"].items()}
    )
    fields["hands"] = tuple(Hand(_tuples(h["points"])) for h in data["hands"])
    fields["objects"] = tuple(
        ObjectBox(o["label"], o["confidence"], _tuples(o["box"]))
        for o in data["objects"]
    )
    return Scene(**fields)


def _entry(data: dict[str, Any] | None) -> Entry | None:
    if data is None:
        return None
    features, scene, baseline = data["features"], data["scene"], data["baseline"]
    label = data.get("truth", data.get("label"))
    voice, ai = data.get("voice"), data.get("ai")
    if data.get("away"):
        label = TrueLabel.ABSENT
    return Entry(
        now=float(data["now"]),
        face_present=bool(data["face_present"]),
        features=features
        and FrameFeatures(**{k: _tuples(v) for k, v in features.items()}),
        scene=scene and _scene(scene),
        baseline=baseline and Baseline(**baseline),
        label=TrueLabel(label) if label is not None else None,
        voice=None if voice is None else float(voice),
        others=int(data.get("others", 0)),
        ai=ai
        and AiLabel(float(ai["ts"]), Activity(ai["activity"]), float(ai["confidence"])),
        conditions=Conditions(**data.get("conditions", {})),
    )


def read_recording(path: Path) -> Recording:
    """Báo rõ dòng hỏng thay vì để lỗi JSON thô."""
    number = 1
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
        header = json.loads(lines[0])
        if header["version"] not in READABLE:
            raise ValueError(f"chưa hỗ trợ version {header['version']}")
        entries = []
        for line in lines[1:]:
            number += 1
            entries.append(_entry(json.loads(line)))
        return Recording(float(header["wall_offset"]), entries)
    except OSError as exc:
        raise RecordingError(f"Không mở được {path}: {exc.strerror}") from exc
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        raise RecordingError(f"{path.name} hỏng ở dòng {number}: {exc}") from exc
