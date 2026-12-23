"""Chấm cảnh báo trên bản ghi có nhãn: báo sai mỗi giờ, bỏ sót và độ trễ."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from math import exp, inf, lgamma, log

from .activity.states import Activity
from .alerts.config import CHANNELS, AlertRule, AlertSettings
from .alerts.engine import AlertEngine
from .alerts.notifiers import BaseNotifier
from .replay import MonitorFactory, play
from .settings import Settings
from .storage.labels import TrueLabel
from .storage.recording import Recording
from .voice.lines import LinePicker, load_lines

T = TrueLabel
HOUR = 3600.0
GAP_S = 1.0  # Hai khung cách nhau hơn mức này thì khoảng giữa không được tính giờ
# Chỉ các cảnh báo có nhãn thật để so; nhắc uống nước, nghỉ mắt thì không có đúng sai.
GROUPS = (("distracted_long",), ("phone_usage",), ("drowsy", "sleeping"))
# Hành động thật ứng với mỗi nhãn, để tra mức tập trung trong default.yaml.
ACTIVITIES = {
    T.OTHER: Activity.WORKING_SCREEN,
    T.TALKING: Activity.TALKING,
    T.EATING: Activity.EATING,
    T.EATING_TALKING: Activity.EATING,
    T.DRINKING: Activity.DRINKING,
    T.HAND_ON_FACE: Activity.HAND_ON_FACE,
    T.CHEWING_GUM: Activity.WORKING_SCREEN,
    T.ABSENT: Activity.ABSENT,
    T.USING_PHONE: Activity.USING_PHONE,
    T.SLEEPING: Activity.SLEEPING,
}


@dataclass(frozen=True)
class AlertTally:
    """Kết quả của một loại cảnh báo trên một hoặc nhiều bản ghi."""

    name: str
    hours: float
    false: int
    expected: int  # Số lần thật sự đáng báo
    missed: int
    delays: tuple[float, ...]  # Báo muộn bao nhiêu giây so với lúc đáng báo


class _Silent(BaseNotifier):
    def send(self, message: str) -> None:
        """Chấm điểm thì không phát gì."""


def _should(rules: Sequence[AlertRule], label: TrueLabel, config: Settings) -> bool:
    if label is T.SLEEPING and any(r.when is Activity.DROWSY for r in rules):
        return True  # Nhãn thật không tách buồn ngủ với ngủ
    result = config.activity.result(ACTIVITIES[label], 1)
    return any(rule.matches(result) for rule in rules)


def judge_alerts(
    recording: Recording,
    config: Settings,
    settings: AlertSettings,
    build_monitor: MonitorFactory,
) -> list[AlertTally]:
    """Chạy đúng bộ báo của app, chỉ khác là không có giờ yên lặng."""
    engine = AlertEngine(
        replace(settings, quiet_hours=()),
        dict.fromkeys(CHANNELS, _Silent()),
        LinePicker(load_lines(r.name for r in settings.rules)),
    )
    track: list[tuple[float, TrueLabel | None]] = []
    for entry, focus in play(recording, config, build_monitor):
        if entry is None or focus is None:
            engine.update(None, track[-1][0] if track else 0.0)
            if track:
                track.append((track[-1][0], None))
            continue
        activity = focus.activity if entry.baseline is not None else None
        label = entry.label if activity is not None else None
        if activity is None or label is None or entry.conditions.dark:
            engine.update(None, entry.now)
        else:
            engine.update(activity.result, entry.now)
        track.append((entry.now, label))
    pairs = [
        (a, b, label)
        for (a, label), (b, _) in zip(track, track[1:], strict=False)
        if label is not None and b - a <= GAP_S
    ]
    hours = sum(b - a for a, b, _ in pairs) / HOUR
    slack = config.evaluation.alert_tolerance_s
    tallies = []
    for names in GROUPS:
        rules = [r for r in settings.rules if r.name in names]
        if not rules:
            continue
        spans: list[list[float]] = []
        for start, end, label in pairs:
            if not _should(rules, label, config):
                continue
            if spans and start <= spans[-1][1]:
                spans[-1][1] = end
            else:
                spans.append([start, end])
        fired = [r.start for r in engine.records if r.rule in names]
        false = sum(not any(a <= t <= b + slack for a, b in spans) for t in fired)
        after = min(rule.after_s for rule in rules)
        due = [(a, b) for a, b in spans if b - a >= after + slack]
        first = [
            min((t for t in fired if a <= t <= b + slack), default=inf) for a, b in due
        ]
        delays = tuple(
            t - a - after for t, (a, _) in zip(first, due, strict=True) if t < inf
        )
        name = " / ".join(rule.label for rule in rules)
        tallies.append(
            AlertTally(name, hours, false, len(due), len(due) - len(delays), delays)
        )
    return tallies


def merge(tallies: Sequence[AlertTally]) -> list[AlertTally]:
    """Cộng các bản ghi lại theo từng loại cảnh báo."""
    groups: dict[str, list[AlertTally]] = {}
    for tally in tallies:
        groups.setdefault(tally.name, []).append(tally)
    return [
        AlertTally(
            name,
            sum(t.hours for t in group),
            sum(t.false for t in group),
            sum(t.expected for t in group),
            sum(t.missed for t in group),
            tuple(d for t in group for d in t.delays),
        )
        for name, group in groups.items()
    ]


def _at_most(count: int, mean: float) -> float:
    """Xác suất Poisson có không quá count lần."""
    if mean <= 0:
        return 1.0
    return sum(exp(k * log(mean) - mean - lgamma(k + 1)) for k in range(count + 1))


def _solve(count: int, target: float) -> float:
    low, high = 0.0, count + 10 * (count + 1) ** 0.5 + 10
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (
            (middle, high) if _at_most(count, middle) > target else (low, middle)
        )
    return low


def rate_interval(count: int, hours: float) -> tuple[float, float]:
    """Khoảng tin cậy 95% chính xác của số lần mỗi giờ, theo phân phối Poisson."""
    low = _solve(count - 1, 0.975) if count else 0.0
    return low / hours, _solve(count, 0.025) / hours
