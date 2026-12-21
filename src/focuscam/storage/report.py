"""Tổng hợp một phiên từ SQLite, in ra Terminal và xuất CSV."""

import csv
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from ..activity.states import AttentionLevel
from ..alerts.engine import AlertRecord
from .journal import Company, Event

DISTRACTING = {AttentionLevel.DISTRACTED, AttentionLevel.DROWSY}
TOP_DISTRACTIONS = 3


def duration_text(seconds: float) -> str:
    """45 giây, 14 phút hoặc 1 giờ 5 phút."""
    if seconds < 60:
        return f"{seconds:.0f} giây"
    minutes = round(seconds / 60)
    if minutes < 60:
        return f"{minutes} phút"
    return f"{minutes // 60} giờ {minutes % 60} phút"


def clock_text(ts: float, seconds: bool = False) -> str:
    """Giờ địa phương của máy."""
    return time.strftime("%H:%M:%S" if seconds else "%H:%M", time.localtime(ts))


@dataclass(frozen=True)
class Report:
    """Số liệu để in, không phụ thuộc cách hiển thị."""

    total_s: float
    shares: dict[AttentionLevel, float]
    distractions: list[tuple[str, float]]
    longest_focus_s: float


def summarize(events: list[Event], max_gap_s: float = 1.0) -> Report:
    """Chuỗi tập trung nối các sự kiện xanh liền nhau; tạm dừng làm đứt chuỗi."""
    total = sum(e.duration for e in events)
    by_level: dict[AttentionLevel, float] = defaultdict(float)
    by_label: dict[str, float] = defaultdict(float)
    longest = streak = 0.0
    last_end: float | None = None
    for e in sorted(events, key=lambda e: e.start):
        by_level[e.attention] += e.duration
        if e.attention in DISTRACTING:
            by_label[e.label] += e.duration
        if e.attention == AttentionLevel.FOCUSED:
            joined = last_end is not None and e.start - last_end <= max_gap_s
            streak = (streak if joined else 0.0) + e.duration
            longest = max(longest, streak)
            last_end = e.end
        else:
            streak, last_end = 0.0, None
    shares = {
        level: by_level[level] / total if total else 0.0 for level in AttentionLevel
    }
    worst = sorted(by_label.items(), key=lambda item: -item[1])[:TOP_DISTRACTIONS]
    return Report(total, shares, worst, longest)


def export_csv(events: list[Event], folder: Path, session: int) -> Path:
    """utf-8-sig để Excel trên macOS hiện đúng dấu tiếng Việt."""
    folder.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M", time.localtime(events[0].start))
    path = folder / f"phien_{session}_{stamp}.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        out = csv.writer(f)
        out.writerow(
            [
                "bat_dau",
                "ket_thuc",
                "hanh_dong",
                "nhan",
                "muc_tap_trung",
                "thoi_luong_s",
                "do_tin_cay_tb",
            ]
        )
        for e in events:
            out.writerow(
                [
                    time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(e.start)),
                    time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(e.end)),
                    e.activity,
                    e.label,
                    e.attention,
                    f"{e.duration:.1f}",
                    f"{e.confidence:.2f}",
                ]
            )
    return path


def describe_alerts(records: list[AlertRecord], labels: dict[str, str]) -> str:
    """Số cảnh báo theo loại, thời gian phản hồi trung bình và luật nhiều nhất."""
    if not records:
        return "Cảnh báo: không có"
    counts = Counter(r.rule for r in records)
    lines = ["Cảnh báo theo loại:"]
    lines += [f"  {labels[rule]}: {n}" for rule, n in counts.most_common()]
    times = [r.response_s for r in records if r.response_s is not None]
    average = duration_text(sum(times) / len(times)) if times else "chưa có"
    lines.append(f"  Thời gian phản hồi trung bình: {average}")
    lines.append(f"  Kích hoạt nhiều nhất: {labels[counts.most_common(1)[0][0]]}")
    return "\n".join(lines)


def describe_company(company: Company) -> str | None:
    """Một dòng cho báo cáo cuối phiên; không có người khác thì không in."""
    if round(company.seconds) == 0:
        return None

    def points(score: float | None) -> str:
        return "chưa có" if score is None else f"{score:.0f}"

    return (
        f"  Có người khác bên cạnh: {duration_text(company.seconds)}"
        f" · điểm {points(company.score_with)} khi có người,"
        f" {points(company.score_alone)} khi một mình"
    )


def describe(report: Report, name: str, levels: dict[AttentionLevel, str]) -> str:
    """Văn bản nhiều dòng cho Terminal."""
    shares = " · ".join(
        f"{levels[level]} {report.shares[level]:.0%}" for level in AttentionLevel
    )
    top = ", ".join(f"{label} {duration_text(s)}" for label, s in report.distractions)
    return "\n".join(
        [
            f"Báo cáo {name}",
            f"  Tổng thời gian: {duration_text(report.total_s)}",
            f"  {shares}",
            f"  Gây mất tập trung nhiều nhất: {top or 'không có'}",
            f"  Chuỗi tập trung dài nhất: {duration_text(report.longest_focus_s)}",
        ]
    )
