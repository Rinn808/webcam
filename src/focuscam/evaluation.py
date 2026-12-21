"""So nhãn ứng dụng hiện ra với nhãn thật trong bản ghi, theo từng giây."""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import astuple, dataclass

import numpy as np

from .activity.states import Activity
from .features.mouth_motion import MouthMotion, MouthWindow
from .replay import MonitorFactory, play
from .settings import Settings
from .storage.labels import NAMES, TrueLabel
from .storage.recording import Recording

T = TrueLabel
# Tên lớp trùng tên Activity; mọi hành động còn lại, như đọc sách, gộp vào OTHER.
CLASSES = (
    T.TALKING,
    T.EATING,
    T.EATING_TALKING,
    T.DRINKING,
    T.HAND_ON_FACE,
    T.OTHER,
    T.ABSENT,
)
# Đúng một nửa thì không tính là báo nhầm cho lớp đó.
PARTLY = {
    T.EATING_TALKING: {T.TALKING, T.EATING},
    T.CHEWING_GUM: {T.EATING},
}

MOUTH_COLUMNS = (  # Theo thứ tự các trường của MouthMotion
    "Môi khép khi hàm cử động",
    "Nhịp hàm (lần/giây)",
    "Độ đều",
    "Biên độ hàm",
    "Đa dạng khẩu hình",
    "Lệch trái phải",
)


@dataclass(frozen=True)
class Second:
    """Một giây đã chấm: nhãn thật và hành động hiện lâu nhất trong giây đó."""

    source: str
    truth: TrueLabel
    activity: Activity
    voice: float | None = None  # Phần thời gian có giọng người; None khi mic tắt
    mouth: MouthMotion | None = None  # Số đo miệng ở cuối giây

    @property
    def predicted(self) -> TrueLabel:
        """Hành động quy về các lớp cần chấm."""
        name = self.activity.value
        return T(name) if name in {c.value for c in CLASSES} else T.OTHER


def _share(found: Sequence[bool]) -> float | None:
    return sum(found) / len(found) if found else None


def judge(
    source: str, recording: Recording, config: Settings, build_monitor: MonitorFactory
) -> list[Second]:
    """Chạy lại luật hiện tại; bỏ lúc chưa hiệu chuẩn và ngay sau khi đổi nhãn."""
    votes: dict[int, Counter[tuple[TrueLabel, Activity]]] = {}
    voices: dict[int, list[bool]] = {}
    mouths: dict[int, MouthMotion | None] = {}
    window = MouthWindow(config.mouth)
    label: TrueLabel | None = None
    since = 0.0
    for entry, focus in play(recording, config, build_monitor):
        if entry is None or focus is None:
            label = None  # Sau khi tạm dừng, luật phải gom lại bằng chứng từ đầu
            window.reset()
            continue
        rest = entry.baseline.mar if entry.baseline is not None else None
        mouth = window.update(entry.features, rest, entry.now)
        if entry.label != label:
            label, since = entry.label, entry.now
        ready = entry.baseline is not None and focus.activity is not None
        if label is None or not ready or focus.activity is None:
            continue
        if entry.now - since < config.evaluation.settle_s:
            continue
        pair = label, focus.activity.result.activity
        votes.setdefault(int(entry.now), Counter())[pair] += 1
        mouths[int(entry.now)] = mouth
        if entry.voice is not None:
            loud = entry.voice >= config.speech.vad.threshold
            voices.setdefault(int(entry.now), []).append(loud)
    return [
        Second(
            source,
            *votes[s].most_common(1)[0][0],
            _share(voices.get(s, ())),
            mouths[s],
        )
        for s in sorted(votes)
    ]


def recall(seconds: Iterable[Second], label: TrueLabel) -> float | None:
    """Trong số giây thật sự là label, tỉ lệ nhận ra."""
    found = [s.predicted == label for s in seconds if s.truth == label]
    return _share(found)


def precision(seconds: Iterable[Second], label: TrueLabel) -> float | None:
    """Trong số giây báo là label, tỉ lệ báo đúng."""
    claimed = [
        s.truth == label
        for s in seconds
        if s.predicted == label and label not in PARTLY.get(s.truth, ())
    ]
    return _share(claimed)


def mistaken(
    seconds: Iterable[Second], truth: TrueLabel, predicted: TrueLabel
) -> float | None:
    """Tỉ lệ giây truth bị báo thành predicted."""
    found = [s.predicted == predicted for s in seconds if s.truth == truth]
    return _share(found)


def confusion(seconds: Sequence[Second]) -> float | None:
    """Tỉ lệ nhầm hai chiều Nói ↔ Ăn; None khi thiếu dữ liệu một trong hai."""
    pair = {T.TALKING, T.EATING}
    both = [s for s in seconds if s.truth in pair]
    if {s.truth for s in both} != pair:
        return None
    wrong = sum(s.predicted in pair and s.predicted != s.truth for s in both)
    return wrong / len(both)


def _percent(value: float | None) -> str:
    return "—" if value is None else f"{value:.0%}"


def _table(head: Sequence[str], rows: Iterable[Sequence[object]]) -> list[str]:
    lines = [head, ["---"] * len(head), *rows]
    return [f"| {' | '.join(map(str, line))} |" for line in lines] + [""]


def _matrix(seconds: Sequence[Second]) -> list[str]:
    shown = Counter(s.activity for s in seconds)
    columns = [activity for activity, _ in shown.most_common()]
    counts = Counter((s.truth, s.activity) for s in seconds)
    rows = [
        [NAMES[truth], *(counts[truth, c] or "·" for c in columns)]
        for truth in TrueLabel
        if any(s.truth == truth for s in seconds)
    ]
    return _table(["Thật \\ App báo", *columns], rows)


def _sources(seconds: Sequence[Second]) -> list[str]:
    groups: dict[tuple[str, TrueLabel], list[Second]] = {}
    for second in seconds:
        groups.setdefault((second.source, second.truth), []).append(second)
    rows = []
    for (source, truth), group in groups.items():
        top = Counter(s.activity for s in group).most_common(3)
        said = ", ".join(f"{a} {n / len(group):.0%}" for a, n in top)
        right = _percent(recall(group, truth)) if truth in CLASSES else "—"
        heard = [s.voice for s in group if s.voice is not None]
        voice = _percent(sum(heard) / len(heard)) if heard else "mic tắt"
        rows.append([source, NAMES[truth], len(group), right, voice, said])
    return _table(
        ["Tệp", "Nhãn thật", "Giây", "Đúng", "Có giọng", "App báo nhiều nhất"], rows
    )


def _mouths(seconds: Sequence[Second]) -> list[str]:
    rows = []
    for truth in TrueLabel:
        found = [s.mouth for s in seconds if s.truth == truth and s.mouth is not None]
        if not found:
            continue
        values = np.array([astuple(mouth) for mouth in found])
        low, middle, high = np.percentile(values, (10, 50, 90), axis=0)
        cells = [
            f"{round(m, 4):.3g} ({round(a, 4):.3g}–{round(b, 4):.3g})"
            for a, m, b in zip(low, middle, high, strict=True)
        ]
        rows.append([NAMES[truth], len(found), *cells])
    return _table(["Nhãn thật", "Giây", *MOUTH_COLUMNS], rows)


def describe_evaluation(seconds: Sequence[Second], config: Settings, title: str) -> str:
    """Báo cáo Markdown, chỉ có số tổng hợp."""
    total = confusion(seconds)
    limit = config.evaluation.max_confusion
    if total is None:
        verdict = "chưa đủ dữ liệu, cần cả đoạn nói (phím 1) và đoạn ăn (phím 2)"
    else:
        state = "đạt" if total < limit else "chưa đạt"
        verdict = f"{total:.1%}, {state} mục tiêu dưới {limit:.0%}"
    scores = [
        [
            NAMES[label],
            sum(s.truth == label for s in seconds),
            _percent(precision(seconds, label)),
            _percent(recall(seconds, label)),
        ]
        for label in CLASSES
    ]
    lines = [
        f"# {title}",
        "",
        f"**Nhầm Nói ↔ Ăn: {verdict}.**",
        "",
        # Bỏ sót hết thì tỉ lệ nhầm vẫn là 0%, nên phải xem cùng hai số này.
        f"- Nhận ra Nói: {_percent(recall(seconds, T.TALKING))},"
        f" nhận ra Ăn: {_percent(recall(seconds, T.EATING))}",
        f"- Nói bị báo thành Ăn: {_percent(mistaken(seconds, T.TALKING, T.EATING))}",
        f"- Ăn bị báo thành Nói: {_percent(mistaken(seconds, T.EATING, T.TALKING))}",
        "- Nhai kẹo cao su bị báo thành Nói: "
        f"{_percent(mistaken(seconds, T.CHEWING_GUM, T.TALKING))}",
        "",
        f"Đã chấm {len(seconds)} giây. Bỏ {config.evaluation.settle_s:g} giây sau mỗi"
        " lần đổi nhãn hoặc tạm dừng.",
        "",
        "## Từng lớp",
        "",
        *_table(["Lớp", "Giây thật", "Precision", "Recall"], scores),
        "Precision: khi app báo lớp này thì đúng bao nhiêu. Recall: lớp này diễn ra thì"
        " app nhận ra bao nhiêu.",
        "",
        "## Ma trận nhầm lẫn (giây)",
        "",
        *_matrix(seconds),
        "## Từng tệp",
        "",
        *_sources(seconds),
        "## Số đo miệng theo nhãn thật",
        "",
        "Trung vị (10%–90%). Hai nhãn có khoảng tách rời thì số đo đó dùng được.",
        "",
        *_mouths(seconds),
    ]
    return "\n".join(lines)
