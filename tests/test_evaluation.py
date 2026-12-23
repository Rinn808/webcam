"""Chấm nhãn theo từng giây: ma trận, precision, recall và tỉ lệ nhầm Nói ↔ Ăn."""

import re
import runpy
from dataclasses import replace
from pathlib import Path

import pytest

from focuscam.activity.states import Activity as A
from focuscam.detectors.observations import Hand, ObjectBox, Scene
from focuscam.evaluation import (
    Second,
    confusion,
    describe_evaluation,
    judge,
    mistaken,
    precision,
    recall,
)
from focuscam.storage.labels import HINT, KEYS, NAMES
from focuscam.storage.labels import TrueLabel as T
from focuscam.storage.recording import AiLabel, Entry, Recording

ROOT = Path(__file__).resolve().parents[1]
FPS = 15


@pytest.fixture
def build_monitor(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    import main

    return main.build_monitor


def part(features, baseline, label, start, seconds, scene=None) -> list[Entry | None]:
    """Đoạn ghi ngồi yên, hoặc có cảnh riêng, cùng một nhãn."""
    scene = scene or Scene(face_box=(0.35, 0.18, 0.65, 0.55), mouth=(0.5, 0.45))
    times = [start + i / FPS for i in range(seconds * FPS)]
    return [Entry(t, True, features, scene, baseline, label) for t in times]


def test_keys_match_the_request() -> None:
    assert [KEYS[k] for k in "01234567"] == [
        T.OTHER,
        T.TALKING,
        T.EATING,
        T.EATING_TALKING,
        T.DRINKING,
        T.HAND_ON_FACE,
        T.CHEWING_GUM,
        T.ABSENT,
    ]
    assert HINT.startswith("0 Khác") and "6 Nhai kẹo" in HINT
    assert HINT.endswith("9 Nhắm mắt, ngủ")


def test_absent_is_scored_as_its_own_class(config) -> None:
    """Giây thật vắng mặt: app báo ABSENT là đúng, báo Khác là bỏ sót."""
    seconds = [
        *[Second("a", T.ABSENT, A.ABSENT)] * 3,
        Second("a", T.ABSENT, A.READING),
        Second("b", T.OTHER, A.ABSENT),
        *[Second("b", T.OTHER, A.READING)] * 4,
    ]
    assert recall(seconds, T.ABSENT) == 0.75
    assert precision(seconds, T.ABSENT) == 0.75
    assert precision(seconds, T.OTHER) == 0.8 and recall(seconds, T.OTHER) == 0.8
    text = describe_evaluation(seconds, config, "Mốc")
    assert "| Vắng mặt | 4 | 75% | 75% | chưa đủ dữ liệu |" in text


def test_judge_runs_the_current_rules(config, neutral, baseline, build_monitor) -> None:
    """Chống cằm và làm việc được nhận đúng; đoạn không chấm được thì bỏ."""
    chin = Scene(
        face_box=(0.35, 0.18, 0.65, 0.55),
        mouth=(0.5, 0.45),
        hands=(Hand(((0.36, 0.53),) * 21),),
    )
    entries = [
        *part(neutral, None, T.OTHER, 0, 5),  # Chưa hiệu chuẩn
        *part(neutral, baseline, None, 5, 5),  # Chưa gắn nhãn
        *part(neutral, baseline, T.OTHER, 10, 10),
        None,
        *part(neutral, baseline, T.OTHER, 30, 10),  # Sau tạm dừng lại chờ
        *part(neutral, baseline, T.HAND_ON_FACE, 40, 10, chin),
    ]
    seconds = judge("thử", Recording(0, entries), config, build_monitor)
    assert len(seconds) == 3 * (10 - config.evaluation.settle_s)
    assert recall(seconds, T.HAND_ON_FACE) == recall(seconds, T.OTHER) == 1


def test_voice_share_per_second(config, neutral, baseline, build_monitor) -> None:
    """Một phần ba số khung có giọng, tính theo ngưỡng trong cấu hình."""
    entries = [
        replace(e, voice=0.9 if i % 3 == 0 else 0.1)
        for i, e in enumerate(part(neutral, baseline, T.OTHER, 0, 6))
    ]
    seconds = judge("thử", Recording(0, entries), config, build_monitor)
    assert [s.voice for s in seconds] == pytest.approx([1 / 3] * 3)
    assert "| 33% |" in describe_evaluation(seconds, config, "Mốc")


def test_rates() -> None:
    """10 giây nói, 10 giây ăn: 2 + 3 giây nhầm lẫn nhau là 25%."""
    seconds = [
        *[Second("a", T.TALKING, A.TALKING)] * 7,
        *[Second("a", T.TALKING, A.EATING)] * 2,
        Second("a", T.TALKING, A.READING),
        *[Second("b", T.EATING, A.EATING)] * 6,
        *[Second("b", T.EATING, A.TALKING)] * 3,
        Second("b", T.EATING, A.UNKNOWN),
    ]
    assert confusion(seconds) == 0.25
    assert mistaken(seconds, T.TALKING, T.EATING) == 0.2
    assert mistaken(seconds, T.EATING, T.TALKING) == 0.3
    assert recall(seconds, T.TALKING) == 0.7 and precision(seconds, T.TALKING) == 0.7
    assert precision(seconds, T.EATING) == 0.75
    # Vừa ăn vừa nói: báo một nửa không tính là nhầm, nhưng cũng chưa phải đúng.
    both = [*seconds, *[Second("c", T.EATING_TALKING, A.EATING)] * 4]
    assert precision(both, T.EATING) == 0.75 and recall(both, T.EATING_TALKING) == 0
    assert confusion(both) == 0.25
    # Kẹo cao su báo thành Nói là nhầm thật.
    gum = [*seconds, *[Second("d", T.CHEWING_GUM, A.TALKING)] * 10]
    assert precision(gum, T.TALKING) == 0.35
    assert confusion(seconds[:10]) is None and recall([], T.DRINKING) is None


def test_report_text(config) -> None:
    good = [Second("nói", T.TALKING, A.TALKING), Second("ăn", T.EATING, A.EATING)]
    text = describe_evaluation(good, config, "Mốc")
    assert "Nhầm Nói ↔ Ăn: 0.0%, đạt" in text
    assert "Nhận ra Nói: 100%, nhận ra Ăn: 100%" in text
    assert "| Nói chuyện | 1 | 100% | 100% |" in text
    assert re.search(r"\| ăn \| Ăn \| 1 \| 100% \| mic tắt \| EATING 100% \|", text)
    bad = [replace(s, activity=A.TALKING) for s in good]
    assert "50.0%, chưa đạt" in describe_evaluation(bad, config, "Mốc")
    assert "chưa đủ dữ liệu" in describe_evaluation(good[:1], config, "Mốc")


def test_script_saves_without_overwriting(
    config, neutral, baseline, tmp_path, monkeypatch, capsys
) -> None:
    """Chạy hai lần trong ngày vẫn còn báo cáo đầu làm mốc."""
    monkeypatch.syspath_prepend(str(ROOT))
    main = runpy.run_path(str(ROOT / "scripts" / "evaluate_activity.py"))["main"]
    journal = replace(
        config.journal, recordings_dir=tmp_path / "rec", reports_dir=tmp_path / "out"
    )
    names = main.__globals__
    names["load_settings"] = lambda: replace(config, journal=journal)
    monkeypatch.setattr("sys.argv", ["evaluate_activity.py"])
    assert main() == 1 and "ghi-kich-ban" in capsys.readouterr().out
    phone = Scene(objects=(ObjectBox("person", 0.9, (0, 0, 1, 1)),))
    entries = part(neutral, baseline, T.OTHER, 0, 6, phone)
    (tmp_path / "rec").mkdir()
    (tmp_path / "rec" / "x.jsonl").touch()
    names["read_recording"] = lambda path: Recording(0, entries)
    assert main() == 0 and main() == 0
    assert len(list((tmp_path / "out").glob("eval_*.md"))) == 2


def test_rules_and_ai_on_the_same_seconds(
    config, neutral, baseline, build_monitor
) -> None:
    """AI được chấm ở giây chụp ảnh, không phải giây trả lời; luật chấm cùng giây đó."""
    entries = part(neutral, baseline, T.EATING, 0, 20)
    late = 12 * FPS  # Trả lời ở giây 12 cho ảnh chụp ở giây 8
    entries[late] = replace(entries[late], ai=AiLabel(8.2, A.EATING, 0.9))
    early = 13 * FPS  # Ảnh ở giây 1, còn trong settle_s nên không chấm
    entries[early] = replace(entries[early], ai=AiLabel(1.0, A.EATING, 0.9))
    seconds = judge("a", Recording(0, entries), config, build_monitor)
    assert [s.ai for s in seconds if s.ai] == [A.EATING]
    assert seconds[8 - 3].ai is A.EATING
    text = describe_evaluation(seconds, config, "Mốc")
    assert f"| {NAMES[T.EATING]} | 1 | 0% | 100% |" in text


def test_report_without_ai_has_no_ai_table(config) -> None:
    text = describe_evaluation([Second("a", T.OTHER, A.READING)], config, "Mốc")
    assert "Luật và AI" not in text
