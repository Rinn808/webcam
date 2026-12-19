"""Đọc câu nhắc và chọn biến thể theo mức leo thang, giờ trong ngày."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from datetime import time as Time
from pathlib import Path
from random import Random

import yaml

from ..settings import ROOT, SettingsError

LINES_PATH = ROOT / "config" / "voice_lines.yaml"
TONES = ("light", "firm", "late")
SLOT = "{minutes}"
TAG = re.compile(r"<[a-z][a-z -]*>")  # Ví dụ <laugh>, <throat-clearing>
MIN_VARIANTS = 2  # Ít hơn thì không tránh được lặp câu


@dataclass(frozen=True)
class Clip:
    """Một đoạn tiếng cố định, tên tệp là id."""

    id: str
    text: str  # Chỉ có lời, dùng để hiện và để biết tiếng còn đúng câu không
    script: str = ""  # Lời kèm thẻ như <laugh>, cho engine hiểu được thẻ


@dataclass(frozen=True)
class Line:
    """Câu đã chọn: chữ để hiện, các đoạn tiếng để ghép theo thứ tự."""

    text: str
    clips: tuple[Clip, ...] = ()
    urgent: bool = False


def spoken(text: str) -> str:
    """Bỏ các thẻ âm thanh như <short pause>, chỉ giữ lời."""
    words = " ".join(TAG.sub(" ", text).split())
    return re.sub(r" ([,.!?…])", r"\1", words)


def minutes_clip(minutes: int) -> Clip:
    """Đoạn "N phút" dùng chung cho mọi câu có thời lượng."""
    text = f"{minutes} phút"
    return Clip(f"minutes.{minutes}", text, text)


def parse_span(text: str) -> tuple[Time, Time]:
    """Đổi "22:00-07:00" thành hai mốc giờ."""
    start, end = (
        datetime.strptime(part.strip(), "%H:%M").time() for part in text.split("-")
    )
    return start, end


def in_span(span: tuple[Time, Time], now: datetime) -> bool:
    """Khung giờ được phép vắt qua nửa đêm."""
    (start, end), t = span, now.time()
    return start <= t < end if start <= end else t >= start or t < end


def _clips(line_id: str, text: str) -> list[Clip | None]:
    """None là chỗ của thời lượng; đoạn chỉ có dấu câu thì bỏ."""
    if SLOT not in text:
        return [Clip(line_id, spoken(text), text)]
    before, after = (part.strip() for part in text.split(SLOT))
    parts: list[Clip | None] = [Clip(f"{line_id}.a", spoken(before), before), None]
    parts.append(Clip(f"{line_id}.b", spoken(after), after))
    return [p for p in parts if p is None or any(c.isalnum() for c in p.text)]


@dataclass(frozen=True)
class Catalog:
    """Mọi câu nhắc: nhóm → giọng điệu → mã câu → chữ."""

    late: tuple[Time, Time]
    minutes: tuple[int, ...]
    groups: dict[str, dict[str, dict[str, str]]]

    def clips(self) -> list[Clip]:
        """Mọi đoạn cần có tiếng, dùng khi thu hoặc tạo voice pack."""
        fixed = [
            clip
            for tones in self.groups.values()
            for lines in tones.values()
            for line_id, text in lines.items()
            for clip in _clips(line_id, text)
            if clip is not None
        ]
        return fixed + [minutes_clip(m) for m in self.minutes]


class LinePicker:
    """Chọn ngẫu nhiên, không lặp câu vừa dùng của cùng nhóm."""

    def __init__(self, catalog: Catalog, rng: Random | None = None) -> None:
        self._catalog = catalog
        self._rng = rng or Random()
        self._last: dict[str, str] = {}

    def pick(
        self, group: str, firm: bool, now: datetime, minutes: int, urgent: bool = False
    ) -> Line:
        """Câu cho lần nhắc này; minutes là thời lượng đã đo."""
        tones = self._catalog.groups[group]
        tone = "light"
        if firm and "firm" in tones:
            tone = "firm"
        elif "late" in tones and in_span(self._catalog.late, now):
            tone = "late"
        ids = [i for i in tones[tone] if i != self._last.get(group)]
        line_id = self._last[group] = self._rng.choice(ids)
        text, length = tones[tone][line_id], minutes_clip(minutes)
        clips = tuple(c or length for c in _clips(line_id, text))
        return Line(spoken(text.replace(SLOT, length.text)), clips, urgent)


def load_lines(groups: Iterable[str], path: Path = LINES_PATH) -> Catalog:
    """Báo tên tệp khi thiếu câu cho một luật hoặc sai cấu trúc."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        found = {
            group: {
                tone: {
                    f"{group}.{tone}.{int(n)}": str(text).strip()
                    for n, text in lines.items()
                }
                for tone, lines in tones.items()
            }
            for group, tones in data["lines"].items()
        }
        missing = set(groups) - set(found)
        if missing:
            raise ValueError(f"thiếu câu cho {sorted(missing)}")
        for group, tones in found.items():
            if "light" not in tones or not set(tones) <= set(TONES):
                raise ValueError(f"{group} cần light và chỉ nhận {TONES}")
            for tone, lines in tones.items():
                if len(lines) < MIN_VARIANTS or not all(lines.values()):
                    raise ValueError(f"{group}.{tone} cần ít nhất {MIN_VARIANTS} câu")
                if any(text.count(SLOT) > 1 for text in lines.values()):
                    raise ValueError(f"{group}.{tone}: {SLOT} chỉ dùng một lần")
                if any(re.search("[<>]", TAG.sub("", t)) for t in lines.values()):
                    raise ValueError(f"{group}.{tone}: thẻ phải có dạng <short pause>")
        minutes = tuple(int(m) for m in data["minutes"])
        return Catalog(parse_span(data["late"]), minutes, found)
    except (
        OSError,
        yaml.YAMLError,
        AttributeError,
        TypeError,
        KeyError,
        ValueError,
    ) as exc:
        raise SettingsError(f"Kiểm tra câu nhắc {path}: {exc}") from exc
