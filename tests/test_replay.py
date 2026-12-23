"""Ghi số đo bằng phím R và phát lại tệp mẫu từ đầu đến báo cáo."""

import json
from dataclasses import fields, replace
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest

from focuscam.analysis import AnalysisResult
from focuscam.app import NO_LABEL, RECORDING, FocusCamApp
from focuscam.detectors.observations import Scene
from focuscam.fps import FPSCounter
from focuscam.storage.labels import TrueLabel
from focuscam.storage.recording import (
    Entry,
    Recorder,
    RecordingError,
    read_recording,
)

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "tests" / "samples" / "session.jsonl"


def _app(clock, keys: list[str], result: AnalysisResult, folder: Path) -> FocusCamApp:
    analysis, camera, window = Mock(), Mock(), Mock()
    analysis.process.return_value = result
    camera.read.return_value = np.zeros((4, 4, 3), np.uint8)
    pressed = iter(keys)

    def show(*args, **kwargs) -> str:
        clock.advance(0.5)
        return next(pressed)

    window.show.side_effect = show
    return FocusCamApp(
        camera, window, FPSCounter(3), clock, analysis, recordings=folder
    )


def test_key_r_round_trip(clock, tmp_path: Path, result: AnalysisResult) -> None:
    """R bật, tạm dừng để lại dấu ngắt, R lần nữa tắt; đọc lại đúng từng số."""
    keys = ["2", "r", "", "p", "", "p", "", "r", "", "q"]
    app = _app(clock, keys, result, tmp_path / "rec")
    app.run()
    (path,) = (tmp_path / "rec").iterdir()
    entries = read_recording(path).entries
    assert [e is None for e in entries] == [False, False, True, False, False]
    assert entries[0] == Entry(
        1.0, True, result.features, result.scene, result.baseline
    )
    banners = [c.kwargs.get("banner") for c in app.window.show.call_args_list]
    assert banners[1:4] == [None, NO_LABEL, NO_LABEL] and banners[-1] is None


def test_recording_has_no_image() -> None:
    """Định dạng chỉ có số đo và nhãn, không có chỗ cho ảnh hay tiếng."""
    assert [f.name for f in fields(Entry)] == [
        "now",
        "face_present",
        "features",
        "scene",
        "baseline",
        "label",
        "voice",
        "others",
        "ai",  # Nhãn và độ tin, không có câu mô tả
        "conditions",
    ]


def test_digit_keys_label_the_recording(clock, tmp_path, result) -> None:
    """Nhãn giữ đến khi bấm số khác; lần ghi sau bắt đầu lại không nhãn."""
    keys = ["r", "", "2", "", "0", "x", "r", "1", "r", "", "q"]
    app = _app(clock, keys, result, tmp_path / "rec")
    app.recordings = tmp_path / "rec"
    times = iter(("a.jsonl", "b.jsonl"))
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("focuscam.storage.recording.time.strftime", lambda _: next(times))
        app.run()
    first, second = (
        [e.label for e in read_recording(tmp_path / "rec" / name).entries]
        for name in ("a.jsonl", "b.jsonl")
    )
    eat, other = TrueLabel.EATING, TrueLabel.OTHER
    assert first == [None, None, eat, eat, other, other]
    assert second and set(second) == {None}
    banners = [c.kwargs["banner"] for c in app.window.show.call_args_list]
    assert f"{RECORDING} Nhãn: Ăn." in banners


def test_absent_label_is_written_as_other_with_away(clock, tmp_path, result) -> None:
    """Bộ đọc cũ chỉ biết nhãn 0 đến 6, nên vắng mặt ghi là OTHER kèm away."""
    recorder = Recorder(tmp_path, 0.0)
    recorder.write(result, 1.0, TrueLabel.ABSENT)
    recorder.write(result, 2.0, TrueLabel.OTHER)
    recorder.write(result, 3.0, None)
    recorder.close()
    lines = [json.loads(x) for x in recorder.path.read_text().splitlines()[1:]]
    assert (lines[0]["label"], lines[0]["away"]) == ("OTHER", True)
    assert lines[1]["label"] == "OTHER" and "away" not in lines[1]
    assert lines[2]["label"] is None and "away" not in lines[2]
    assert [e.label for e in read_recording(recorder.path).entries] == [
        TrueLabel.ABSENT,
        TrueLabel.OTHER,
        None,
    ]


def test_key_seven_labels_absent(clock, tmp_path, result) -> None:
    app = _app(clock, ["r", "", "7", "", "q"], result, tmp_path / "rec")
    app.recordings = tmp_path / "rec"
    app.run()
    (name,) = (tmp_path / "rec").glob("*.jsonl")
    labels = [e.label for e in read_recording(name).entries]
    assert labels[-1] is TrueLabel.ABSENT
    assert '"away": true' in name.read_text()


def test_version_one_is_still_readable(tmp_path, result) -> None:
    """Tệp ghi trước đây không có nhãn, hình dạng miệng và trục mặt."""
    recorder = Recorder(tmp_path, 0)
    recorder.write(result, 1.0, TrueLabel.TALKING)
    recorder.close()
    header, line = recorder.path.read_text(encoding="utf-8").splitlines()
    data = json.loads(line)
    assert json.loads(header)["version"] == 2 and data.pop("label") == "TALKING"
    for name in ("mouth_shapes", "face_line", "cube", "rolled"):
        del data["features"][name]
    old = tmp_path / "old.jsonl"
    old.write_text(f'{{"version": 1, "wall_offset": 0}}\n{json.dumps(data)}\n')
    (entry,) = read_recording(old).entries
    assert entry and entry.label is None and entry.features == result.features
    data["label"] = "HÁT"
    old.write_text(f'{{"version": 2, "wall_offset": 0}}\n{json.dumps(data)}\n')
    with pytest.raises(RecordingError, match="dòng 2"):
        read_recording(old)


def test_disk_error_keeps_camera(
    clock, tmp_path, result, caplog, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ổ đầy hoặc không tạo được thư mục thì chỉ ngừng ghi."""
    app = _app(clock, ["r", "", "", "q"], result, tmp_path)
    monkeypatch.setattr(
        "focuscam.storage.recording.Recorder.write", Mock(side_effect=OSError("đầy"))
    )
    app.run()
    assert "Ngừng ghi số đo: đầy" in caplog.text
    blocker = tmp_path / "file"
    blocker.write_text("")
    _app(clock, ["r", "q"], result, blocker).run()
    assert "Không tạo được tệp ghi" in caplog.text


@pytest.mark.parametrize(
    ("text", "line"),
    [
        ("", 1),
        ('{"version": 99, "wall_offset": 0}', 1),
        ('{"version": 1, "wall_offset": 0}\n{"now": 0', 2),
        ('{"version": 1, "wall_offset": 0}\nnull\n{"now": 0}', 3),
    ],
)
def test_broken_file_names_line(tmp_path: Path, text: str, line: int) -> None:
    """Báo dòng hỏng để sửa được tệp."""
    path = tmp_path / "bad.jsonl"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(RecordingError, match=f"dòng {line}"):
        read_recording(path)


def _main(monkeypatch: pytest.MonkeyPatch, path: Path) -> int:
    monkeypatch.syspath_prepend(str(ROOT))
    import main

    monkeypatch.setattr(main, "build_app", Mock(side_effect=AssertionError("camera")))
    monkeypatch.setattr("sys.argv", ["main.py", "--replay", str(path)])
    return main.main()


def test_replay_sample(monkeypatch, capsys) -> None:
    """Tệp mẫu cho đúng chuỗi trạng thái và báo cáo, không mở camera."""
    assert _main(monkeypatch, SAMPLE) == 0
    timeline, report = capsys.readouterr().out.split("\n\n")
    assert [line.split()[1] for line in timeline.splitlines()] == [
        "WORKING_SCREEN",
        "USING_PHONE",
        "WORKING_SCREEN",
        "UNKNOWN",
        "LOOKING_AWAY",
        "WORKING_SCREEN",  # Sau khi tạm dừng
        "UNKNOWN",
        "ABSENT",
        "WORKING_SCREEN",
    ]
    assert report.strip().splitlines() == [
        "Báo cáo phát lại",
        "  Tổng thời gian: 50 giây",
        "  Tập trung 62% · Mất tập trung 17% · Buồn ngủ 0% · Vắng hoặc chưa rõ 21%",
        "  Gây mất tập trung nhiều nhất: Dùng điện thoại 6 giây,"
        " Nhìn đi chỗ khác 3 giây",
        "  Chuỗi tập trung dài nhất: 11 giây",
    ]


def test_replay_edge_files(monkeypatch, capsys, tmp_path: Path) -> None:
    """Tệp thiếu thì thoát mã 1, tệp chưa hiệu chuẩn thì nói rõ là trống."""
    assert _main(monkeypatch, tmp_path / "missing.jsonl") == 1
    empty = tmp_path / "empty.jsonl"
    empty.write_text('{"version": 1, "wall_offset": 0}\n')
    assert _main(monkeypatch, empty) == 0
    assert "không có đoạn nào" in capsys.readouterr().out


def test_others_round_trip_and_leaves_no_positions(clock, tmp_path, result) -> None:
    """Số người khác ghi ở cấp dòng; cảnh không thêm khóa, không có tọa độ mặt."""
    crowded = replace(result, others=2, other_faces=((0.111, 0.222, 0.333, 0.444),))
    recorder = Recorder(tmp_path, 0)
    recorder.write(crowded, 1.0)
    recorder.write(result, 2.0)
    recorder.close()
    lines = recorder.path.read_text(encoding="utf-8").splitlines()
    data = json.loads(lines[1])
    assert data["others"] == 2 and "other_faces" not in data
    assert set(data["scene"]) == {f.name for f in fields(Scene)}
    assert "0.111" not in lines[1]
    first, second = read_recording(recorder.path).entries
    assert first and first.others == 2 and second and second.others == 0


def test_old_files_read_with_no_others() -> None:
    """Tệp mẫu và tệp version 1 chưa có khóa others."""
    entries = [e for e in read_recording(SAMPLE).entries if e]
    assert entries and {e.others for e in entries} == {0}


def test_replay_prints_company_line(monkeypatch, capsys, tmp_path: Path) -> None:
    """Bản ghi có người khác thì in thêm dòng; tệp mẫu thì không."""
    lines = SAMPLE.read_text(encoding="utf-8").splitlines()
    mixed = [lines[0]]
    for i, line in enumerate(lines[1:]):
        data = json.loads(line)
        if data is not None and i >= len(lines) // 2:
            data["others"] = 1
        mixed.append(json.dumps(data))
    path = tmp_path / "crowd.jsonl"
    path.write_text("\n".join(mixed) + "\n", encoding="utf-8")
    assert _main(monkeypatch, path) == 0
    assert "Có người khác bên cạnh:" in capsys.readouterr().out
    assert _main(monkeypatch, SAMPLE) == 0
    assert "Có người khác" not in capsys.readouterr().out
