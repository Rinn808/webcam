"""Số liệu bước B: chia theo người, khoảng tin cậy, báo sai mỗi giờ, độ trễ."""

import json
import runpy
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from focuscam.activity.states import Activity as A
from focuscam.alerts.config import load_alerts
from focuscam.detectors.observations import Hand, ObjectBox, Scene
from focuscam.evaluation import (
    Second,
    by_condition,
    describe_evaluation,
    interval,
    macro_f1,
    split_people,
    summarize_evaluation,
    unknown_rate,
)
from focuscam.evaluation_alerts import AlertTally, judge_alerts, rate_interval
from focuscam.storage.labels import KEYS
from focuscam.storage.labels import TrueLabel as T
from focuscam.storage.recording import Entry, Recorder, Recording, read_recording

ROOT = Path(__file__).resolve().parents[1]
FPS = 5
PHONE = Scene(
    hands=(Hand(((0.5, 0.7),) * 21),),
    objects=(ObjectBox("cell phone", 0.9, (0.45, 0.6, 0.55, 0.8)),),
    face_box=(0.35, 0.18, 0.65, 0.55),
    mouth=(0.5, 0.45),
)
DESK = Scene(face_box=(0.35, 0.18, 0.65, 0.55), mouth=(0.5, 0.45))


@pytest.fixture
def build_monitor(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    import main

    return main.build_monitor


def seconds(source, truth, activity, count=1) -> list[Second]:
    return [Second(source, truth, activity)] * count


# --- Nhãn mới


def test_new_labels_can_be_read_back(tmp_path, result) -> None:
    """Điện thoại và ngủ có phím riêng; bộ đọc cũ vẫn đọc được tệp."""
    assert (KEYS["8"], KEYS["9"]) == (T.USING_PHONE, T.SLEEPING)
    recorder = Recorder(tmp_path, 0)
    for i, label in enumerate((T.USING_PHONE, T.SLEEPING, T.ABSENT, T.TALKING)):
        recorder.write(result, float(i), label)
    recorder.close()
    found = [e.label for e in read_recording(recorder.path).entries if e]
    assert found == [T.USING_PHONE, T.SLEEPING, T.ABSENT, T.TALKING]
    rows = recorder.path.read_text(encoding="utf-8").splitlines()[1:]
    assert [json.loads(r)["label"] for r in rows] == ["OTHER"] * 3 + ["TALKING"]


def test_drowsy_and_sleeping_are_one_class() -> None:
    assert Second("a", T.SLEEPING, A.DROWSY).predicted is T.SLEEPING
    assert Second("a", T.USING_PHONE, A.USING_PHONE).predicted is T.USING_PHONE


# --- Chia theo người


def test_people_used_for_tuning_never_reach_the_test_set(config) -> None:
    """Tệp không có mã người coi như đã dùng để chỉnh ngưỡng."""
    cfg = replace(config.evaluation, tuning_people=("P01",))
    rows = [
        *seconds("P01_kinh_20261219", T.OTHER, A.READING),
        *seconds("P02_20261219", T.OTHER, A.READING, 2),
        *seconds("20261219_142308", T.OTHER, A.READING, 4),
    ]
    test, tuning = split_people(rows, cfg)
    assert {s.source for s in test} == {"P02_20261219"}
    assert len(tuning) == 5


def test_conditions_come_from_the_file_name() -> None:
    row = Second("P02_kinh_toi_20261219", T.OTHER, A.READING)
    assert row.person == "P02" and row.conditions == ("kinh", "toi")
    assert Second("P02_20261219", T.OTHER, A.READING).conditions == ("thuong",)
    assert Second("Phong_kinh", T.OTHER, A.READING).person is None


def test_scores_by_condition() -> None:
    rows = [
        *seconds("P02_kinh_1", T.TALKING, A.TALKING, 3),
        *seconds("P02_kinh_1", T.TALKING, A.UNKNOWN, 1),
        *seconds("P02_1", T.TALKING, A.TALKING, 2),
    ]
    found = dict(by_condition(rows))
    assert set(found) == {"kinh", "thuong"} and len(found["kinh"]) == 4
    assert unknown_rate(found["kinh"]) == 0.25


# --- Điểm


def test_macro_f1_weighs_classes_equally() -> None:
    """TALKING: P=1, R=0,5. OTHER: P=8/9, R=1. Trung bình hai F1."""
    rows = [
        *seconds("a", T.TALKING, A.TALKING),
        *seconds("a", T.TALKING, A.WORKING_SCREEN),
        *seconds("a", T.OTHER, A.READING, 8),
    ]
    assert macro_f1(rows) == pytest.approx((2 / 3 + 16 / 17) / 2)
    assert macro_f1([]) is None


def test_interval_needs_enough_people(config) -> None:
    """Một người ghi rất lâu vẫn chỉ là một người."""
    cfg = config.evaluation
    one = seconds("P01", T.TALKING, A.TALKING, 9999)
    assert interval(one, macro_f1_of, cfg) is None
    many = [
        s
        for i in range(cfg.min_people)
        for s in (
            *seconds(f"P{i:02}", T.TALKING, A.TALKING, 60 + 10 * i),
            *seconds(f"P{i:02}", T.TALKING, A.READING, 40),
        )
    ]
    low, high = interval(many, macro_f1_of, cfg)
    assert 0.6 < low < macro_f1(many) < high < 0.9
    assert interval(many, macro_f1_of, cfg) == (low, high)  # Chạy lại ra cùng số


def macro_f1_of(matrix):
    from focuscam.evaluation import _macro_f1

    return _macro_f1(matrix)


def test_zero_false_alerts_is_not_proof_of_zero() -> None:
    """0 lần trong 1 giờ: thực tế vẫn có thể tới gần 4 lần mỗi giờ."""
    assert rate_interval(0, 1.0) == pytest.approx((0, 3.689), abs=0.01)
    assert rate_interval(10, 2.0) == pytest.approx((2.398, 9.195), abs=0.01)


# --- Cảnh báo


def part(features, baseline, label, start, length, scene=DESK) -> list[Entry]:
    return [
        Entry(start + i / FPS, True, features, scene, baseline, label)
        for i in range(length * FPS)
    ]


def tally(found: list[AlertTally], name: str) -> AlertTally:
    return next(t for t in found if t.name == name)


def test_alert_on_time_false_and_missed(
    config, neutral, baseline, build_monitor
) -> None:
    rules = load_alerts()
    phone = next(r for r in rules.rules if r.name == "phone_usage")
    name = phone.label
    length = round(phone.after_s) + 20

    def run(label, scene) -> AlertTally:
        entries = part(neutral, baseline, label, 0, length, scene)
        entries += part(neutral, baseline, T.OTHER, length, 20)
        found = judge_alerts(Recording(0, entries), config, rules, build_monitor)
        return tally(found, name)

    right = run(T.USING_PHONE, PHONE)
    assert (right.expected, right.missed, right.false) == (1, 0, 0)
    assert 0 <= right.delays[0] < 5
    assert right.hours == pytest.approx((length + 20) / 3600, rel=0.02)
    missed = run(T.USING_PHONE, DESK)
    assert (missed.expected, missed.missed, missed.false) == (1, 1, 0)
    wrong = run(T.OTHER, PHONE)
    assert (wrong.expected, wrong.missed, wrong.false) == (0, 0, 1)


def test_unlabelled_time_is_not_counted(
    config, neutral, baseline, build_monitor
) -> None:
    """Không có nhãn thật thì không biết báo đúng hay sai."""
    entries = part(neutral, baseline, None, 0, 60, PHONE)
    found = judge_alerts(Recording(0, entries), config, load_alerts(), build_monitor)
    assert all((t.hours, t.false, t.expected) == (0, 0, 0) for t in found)


# --- Báo cáo


def test_report_says_when_there_is_not_enough_data(config) -> None:
    rows = seconds("20261219", T.DRINKING, A.DRINKING, 100)
    text = describe_evaluation(rows, config, "Mốc")
    assert (
        "chưa đủ dữ liệu" in text and "KHÔNG phải độ chính xác trên người mới" in text
    )
    assert "| Kiểm tra | 0 | 0.00 |" in text and "| Chỉnh ngưỡng | 1 | 0.03 |" in text


def test_report_uses_only_the_test_people(config) -> None:
    cfg = replace(config, evaluation=replace(config.evaluation, tuning_people=("P01",)))
    rows = [
        *seconds("P01", T.TALKING, A.TALKING, 50),
        *seconds("P02", T.TALKING, A.READING, 50),
    ]
    text = describe_evaluation(rows, cfg, "Mốc")
    assert "| Nói chuyện | 50 | — | 0% |" in text


def test_summary_is_plain_numbers(config) -> None:
    rows = seconds("P02_kinh", T.TALKING, A.TALKING, 50)
    alerts = [AlertTally("Dùng điện thoại", 0.5, 1, 2, 1, (3.0,))]
    data = json.loads(json.dumps(summarize_evaluation(rows, config, alerts)))
    assert data["people"] == 1 and data["macro_f1"] == 1.0 and data["enough"] is False
    assert data["alerts"]["Dùng điện thoại"]["false_per_hour"] == 2.0


@pytest.mark.parametrize("change", [{"min_people": 0}, {"alert_tolerance_s": -1}])
def test_bad_evaluation_settings(config, change) -> None:
    with pytest.raises(ValueError):
        replace(config.evaluation, **change)


def test_script_writes_and_compares_the_baseline(
    config, neutral, baseline, tmp_path, monkeypatch, capsys
) -> None:
    monkeypatch.syspath_prepend(str(ROOT))
    main = runpy.run_path(str(ROOT / "scripts" / "evaluate_activity.py"))["main"]
    journal = replace(
        config.journal, recordings_dir=tmp_path / "rec", reports_dir=tmp_path / "out"
    )
    names = main.__globals__
    names["load_settings"] = lambda: replace(config, journal=journal)
    names["BASELINE"] = tmp_path / "moc.json"
    (tmp_path / "rec").mkdir()
    (tmp_path / "rec" / "P02_1.jsonl").touch()
    entries = part(neutral, baseline, T.OTHER, 0, 20)
    names["read_recording"] = lambda path: Recording(0, entries)
    monkeypatch.setattr("sys.argv", ["evaluate_activity.py", "--save-baseline"])
    assert main() == 0
    assert json.loads((tmp_path / "moc.json").read_text())["macro_f1"] == 1.0
    monkeypatch.setattr("sys.argv", ["evaluate_activity.py"])
    capsys.readouterr()
    assert main() == 0 and "So với mốc: macro-F1 100%" in capsys.readouterr().out
    entries[:] = part(neutral, baseline, T.USING_PHONE, 0, 20)
    assert main() == 0 and "GIẢM" in capsys.readouterr().out


def test_recordings_hold_no_media(tmp_path, result) -> None:
    """Người tham gia gửi tệp này đi, nên nó chỉ được có số."""
    recorder = Recorder(tmp_path, 0)
    recorder.write(result, 1.0, T.OTHER, 0.5)
    recorder.close()
    for row in recorder.path.read_text(encoding="utf-8").splitlines():
        for key in ("image", "audio", "frame", "transcript", "goal", "app"):
            assert f'"{key}"' not in row
    assert np.max([len(r) for r in recorder.path.read_text().splitlines()]) < 40_000
