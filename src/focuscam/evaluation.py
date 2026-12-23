"""So nhãn ứng dụng hiện ra với nhãn thật trong bản ghi, theo từng giây."""

import re
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import astuple, dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

from .activity.states import Activity
from .evaluation_alerts import AlertTally, rate_interval
from .features.mouth_motion import MouthMotion, MouthWindow
from .replay import MonitorFactory, play
from .settings import EvaluationSettings, Settings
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
    T.USING_PHONE,
    T.SLEEPING,
)
ALIASES = {Activity.DROWSY: T.SLEEPING}  # Nhãn thật không tách buồn ngủ với ngủ
CONDITIONS = {  # Ghi trong tên tệp, ví dụ P03_kinh_toi_20261219.jsonl
    "thuong": "Bình thường",
    "kinh": "Đeo kính",
    "khautrang": "Khẩu trang",
    "toi": "Phòng tối",
    "nguocsang": "Ngược sáng",
    "lech": "Camera lệch góc",
}
Matrix = NDArray[np.float64]  # Hàng là nhãn thật, cột là lớp app báo
RESAMPLES = 2000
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
    ai: Activity | None = None  # AI nói gì về ảnh chụp trong giây này

    @property
    def person(self) -> str | None:
        """Mã người ở đầu tên tệp; không có thì None."""
        found = re.match(r"(P\d+)(?:_|$)", self.source)
        return found[1] if found else None

    @property
    def conditions(self) -> tuple[str, ...]:
        """Điều kiện quay ghi trong tên tệp."""
        found = tuple(p for p in self.source.split("_")[1:] if p in CONDITIONS)
        return found or ("thuong",)

    @property
    def predicted(self) -> TrueLabel:
        """Hành động quy về các lớp cần chấm."""
        return _class(self.activity)


def _class(activity: Activity) -> TrueLabel:
    if activity in ALIASES:
        return ALIASES[activity]
    name = activity.value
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
    guesses: dict[int, Activity] = {}
    window = MouthWindow(config.mouth)
    label: TrueLabel | None = None
    since = 0.0
    for entry, focus in play(recording, config, build_monitor):
        if entry is None or focus is None:
            label = None  # Sau khi tạm dừng, luật phải gom lại bằng chứng từ đầu
            window.reset()
            continue
        if entry.ai is not None:
            guesses[int(entry.ai.ts)] = entry.ai.activity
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
            guesses.get(s),
        )
        for s in sorted(votes)
    ]


def split_people(
    seconds: Iterable[Second], config: EvaluationSettings
) -> tuple[list[Second], list[Second]]:
    """Tập kiểm tra và tập chỉnh ngưỡng; tệp không rõ của ai thuộc tập sau."""
    test: list[Second] = []
    tuning: list[Second] = []
    for s in seconds:
        known = s.person is not None and s.person not in config.tuning_people
        (test if known else tuning).append(s)
    return test, tuning


def by_condition(seconds: Iterable[Second]) -> list[tuple[str, list[Second]]]:
    """Một tệp có hai điều kiện được tính vào cả hai."""
    groups: dict[str, list[Second]] = {}
    for s in seconds:
        for name in s.conditions:
            groups.setdefault(name, []).append(s)
    return [(name, groups[name]) for name in CONDITIONS if name in groups]


def unknown_rate(seconds: Iterable[Second]) -> float | None:
    """Tỉ lệ giây app trả lời Chưa xác định."""
    return _share([s.activity is Activity.UNKNOWN for s in seconds])


def _counts(seconds: Iterable[Second]) -> Matrix:
    found = np.zeros((len(TrueLabel), len(CLASSES)))
    rows = list(TrueLabel)
    for (truth, said), n in Counter((s.truth, s.predicted) for s in seconds).items():
        # Báo đúng một nửa thì bỏ khỏi cột đó, như trong precision.
        if said not in PARTLY.get(truth, ()):
            found[rows.index(truth), CLASSES.index(said)] += n
    return found


def _macro_f1(counts: Matrix) -> float:
    """Trung bình F1 của các lớp có trong nhãn thật; không có lớp nào thì nan."""
    order = [list(TrueLabel).index(c) for c in CLASSES]
    hits = np.diagonal(counts[order])
    truth, claimed = counts[order].sum(axis=1), counts.sum(axis=0)
    present = truth > 0
    if not present.any():
        return float("nan")
    return float(np.mean(2 * hits[present] / (truth + claimed)[present]))


def _recall_of(label: TrueLabel) -> Callable[[Matrix], float]:
    row, column = list(TrueLabel).index(label), CLASSES.index(label)

    def rate(counts: Matrix) -> float:
        total = counts[row].sum()
        return float(counts[row, column] / total) if total else float("nan")

    return rate


def macro_f1(seconds: Iterable[Second]) -> float | None:
    """Mỗi lớp có trọng số như nhau, dù ghi được nhiều hay ít giây."""
    value = _macro_f1(_counts(seconds))
    return None if np.isnan(value) else value


def interval(
    seconds: Iterable[Second],
    metric: Callable[[Matrix], float],
    config: EvaluationSettings,
) -> tuple[float, float] | None:
    """Khoảng tin cậy 95%, lấy mẫu lại theo NGƯỜI: giây của một người giống nhau."""
    groups: dict[str, list[Second]] = {}
    for s in seconds:
        groups.setdefault(s.person or s.source, []).append(s)
    if len(groups) < config.min_people:
        return None
    people = np.array([_counts(group) for group in groups.values()])
    random = np.random.default_rng(0)  # Cố định để chạy lại ra cùng số
    draws = random.multinomial(len(people), [1 / len(people)] * len(people), RESAMPLES)
    values = [metric(np.tensordot(draw, people, 1)) for draw in draws]
    if np.isnan(values).all():
        return None
    low, high = np.nanpercentile(values, (2.5, 97.5))
    return float(low), float(high)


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


def _compare(seconds: Sequence[Second]) -> list[str]:
    """Chỉ các giây AI có xem, để hai bên được chấm trên cùng dữ liệu."""
    both = [s for s in seconds if s.ai is not None and s.truth in CLASSES]
    if not both:
        return []
    rows = []
    for truth in CLASSES:
        group = [s for s in both if s.truth == truth]
        if group:
            guessed = [s.ai is not None and _class(s.ai) == truth for s in group]
            rules = _percent(recall(group, truth))
            rows.append([NAMES[truth], len(group), rules, _percent(_share(guessed))])
    return [
        "## Luật và AI",
        "",
        "Chỉ tính những giây AI có xem ảnh. AI chỉ góp ý nên luật vẫn chạy một mình ở"
        " đây.",
        "",
        *_table(["Nhãn thật", "Giây", "Luật đúng", "AI đúng"], rows),
    ]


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


def _people(seconds: Iterable[Second]) -> int:
    return len({s.person or "?" for s in seconds})


def _enough(seconds: Sequence[Second], config: EvaluationSettings) -> bool:
    return _people(seconds) >= config.min_people


def _range(found: tuple[float, float] | None) -> str:
    if found is None:
        return "chưa đủ dữ liệu"
    return f"{found[0]:.0%}–{found[1]:.0%}"


def _classes(seconds: Sequence[Second], config: EvaluationSettings) -> list[str]:
    rows = []
    for label in CLASSES:
        length = sum(s.truth == label for s in seconds)
        sure = interval(seconds, _recall_of(label), config)
        rows.append(
            [
                NAMES[label],
                length,
                _percent(precision(seconds, label)),
                _percent(recall(seconds, label)),
                _range(sure if length >= config.min_class_s else None),
            ]
        )
    head = ["Lớp", "Giây thật", "Precision", "Recall", "Recall, tin cậy 95%"]
    return _table(head, rows)


def _alerts(tallies: Sequence[AlertTally]) -> list[str]:
    rows = []
    for t in tallies:
        rate = sure = "—"
        if t.hours:
            low, high = rate_interval(t.false, t.hours)
            rate, sure = f"{t.false / t.hours:.1f}", f"{low:.1f}–{high:.1f}"
        missed = f"{t.missed}/{t.expected}" if t.expected else "chưa có lần nào"
        delay = f"{np.median(t.delays):.0f} giây" if t.delays else "—"
        rows.append([t.name, f"{t.hours:.2f}", t.false, rate, sure, missed, delay])
    head = ["Loại", "Giờ", "Báo sai", "Sai mỗi giờ", "Tin cậy 95%", "Bỏ sót"]
    return _table([*head, "Báo muộn (trung vị)"], rows)


def _conditions(seconds: Sequence[Second], config: EvaluationSettings) -> list[str]:
    rows = [
        [
            CONDITIONS[name],
            _people(group),
            len(group),
            _percent(macro_f1(group)),
            _range(interval(group, _macro_f1, config)),
            _percent(unknown_rate(group)),
        ]
        for name, group in by_condition(seconds)
    ]
    missing = [
        NAME
        for key, NAME in CONDITIONS.items()
        if key not in dict(by_condition(seconds))
    ]
    lines = _table(
        ["Điều kiện", "Người", "Giây", "Macro-F1", "Tin cậy 95%", "Chưa xác định"], rows
    )
    if missing:
        lines += [f"Chưa có bản ghi nào cho: {', '.join(missing)}.", ""]
    return lines


def summarize_evaluation(
    seconds: Sequence[Second], config: Settings, alerts: Sequence[AlertTally] = ()
) -> dict[str, Any]:
    """Số gọn để lưu làm mốc và so sánh lần sau."""
    test, tuning = split_people(seconds, config.evaluation)
    used = test or tuning
    return {
        "set": "test" if test else "tuning",
        "enough": bool(test) and _enough(test, config.evaluation),
        "people": _people(used),
        "hours": round(len(used) / 3600, 4),
        "files": sorted({s.source for s in used}),
        "macro_f1": macro_f1(used),
        "unknown_rate": unknown_rate(used),
        "classes": {
            c.value: {
                "seconds": sum(s.truth == c for s in used),
                "precision": precision(used, c),
                "recall": recall(used, c),
            }
            for c in CLASSES
        },
        "alerts": {
            t.name: {
                "hours": round(t.hours, 4),
                "false": t.false,
                "false_per_hour": t.false / t.hours if t.hours else None,
                "expected": t.expected,
                "missed": t.missed,
                "median_delay_s": float(np.median(t.delays)) if t.delays else None,
            }
            for t in alerts
        },
    }


def _verdict(total: float | None, limit: float) -> str:
    if total is None:
        return "chưa đủ dữ liệu, cần cả đoạn nói (phím 1) và đoạn ăn (phím 2)"
    state = "đạt" if total < limit else "chưa đạt"
    return f"{total:.1%}, {state} mục tiêu dưới {limit:.0%}"


def describe_evaluation(
    everything: Sequence[Second],
    config: Settings,
    title: str,
    alerts: Sequence[AlertTally] = (),
) -> str:
    """Báo cáo Markdown, chỉ có số tổng hợp."""
    cfg = config.evaluation
    test, tuning = split_people(everything, cfg)
    seconds = test or tuning
    if not test:
        note = (
            "**Chưa có người nào trong tập kiểm tra.** Các số dưới đây lấy từ chính"
            " dữ liệu đã dùng để chỉnh ngưỡng nên KHÔNG phải độ chính xác trên người"
            " mới."
        )
    elif not _enough(test, cfg):
        note = (
            f"**Chưa đủ dữ liệu:** mới có {_people(test)} người, cần ít nhất"
            f" {cfg.min_people}. Chỉ xem để tham khảo, đừng công bố."
        )
    else:
        note = "Chỉ tính trên người không dùng để chỉnh ngưỡng."
    sets = (("Kiểm tra", test), ("Chỉnh ngưỡng", tuning))
    lines = [
        f"# {title}",
        "",
        note,
        "",
        *_table(
            ["Tập", "Người", "Giờ", "Tệp"],
            [
                [
                    name,
                    _people(part),
                    f"{len(part) / 3600:.2f}",
                    len({s.source for s in part}),
                ]
                for name, part in sets
            ],
        ),
        f"- **Macro-F1: {_percent(macro_f1(seconds))}**, khoảng tin cậy 95%:"
        f" {_range(interval(seconds, _macro_f1, cfg))}. Chỉ tính các lớp có nhãn thật.",
        f"- Chưa xác định: {_percent(unknown_rate(seconds))} số giây",
        f"- Nhầm Nói ↔ Ăn: {_verdict(confusion(seconds), cfg.max_confusion)}",
        # Bỏ sót hết thì tỉ lệ nhầm vẫn là 0%, nên phải xem cùng hai số này.
        f"- Nhận ra Nói: {_percent(recall(seconds, T.TALKING))},"
        f" nhận ra Ăn: {_percent(recall(seconds, T.EATING))}",
        f"- Nói bị báo thành Ăn: {_percent(mistaken(seconds, T.TALKING, T.EATING))}",
        f"- Ăn bị báo thành Nói: {_percent(mistaken(seconds, T.EATING, T.TALKING))}",
        "- Nhai kẹo cao su bị báo thành Nói: "
        f"{_percent(mistaken(seconds, T.CHEWING_GUM, T.TALKING))}",
        "",
        f"Đã chấm {len(seconds)} giây. Bỏ {cfg.settle_s:g} giây sau mỗi"
        " lần đổi nhãn hoặc tạm dừng.",
        "",
        "## Từng lớp",
        "",
        *_classes(seconds, cfg),
        "Precision: khi app báo lớp này thì đúng bao nhiêu. Recall: lớp này diễn ra thì"
        " app nhận ra bao nhiêu.",
        "",
        "## Cảnh báo",
        "",
        *_alerts(alerts),
        "Báo muộn tính từ lúc luật đáng ra phải báo (đã trừ thời gian chờ `after_s`"
        " trong alerts.yaml). Khoảng tin cậy của số lần mỗi giờ coi các lần báo là độc"
        " lập, nên với ít người thì thực tế còn rộng hơn.",
        "",
        "## Theo điều kiện",
        "",
        *_conditions(seconds, cfg),
        *_compare(seconds),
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
