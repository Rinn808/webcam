"""Bộ lệnh chung, không chạy lệnh thật."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tasks


@pytest.fixture
def calls(monkeypatch, tmp_path):
    """Ghi lại lệnh; .venv giả theo kiểu Windows."""
    python = tmp_path / "Scripts" / "python.exe"
    python.parent.mkdir()
    python.touch()
    monkeypatch.setattr(tasks, "VENV", tmp_path)
    found: list[list[str]] = []
    monkeypatch.setattr(tasks, "call", lambda c: found.append(c) or 0)
    return found


def test_extra_arguments_and_replay_default(calls, tmp_path, monkeypatch) -> None:
    python = str(tmp_path / "Scripts" / "python.exe")
    assert tasks.main(["build-voice", "--compare"]) == 0
    assert calls.pop() == [python, "scripts/build_voice_pack.py", "--compare"]
    tasks.main(["replay"])
    assert calls.pop()[1:] == ["main.py", "--replay", tasks.SAMPLE]
    monkeypatch.chdir(tmp_path)
    tasks.main(["replay", "a.jsonl"])
    assert calls.pop()[-1] == str(tmp_path.resolve() / "a.jsonl")
    assert (ROOT / tasks.SAMPLE).is_file()
    for _, commands in tasks.TASKS.values():
        for first, *_ in commands:
            assert first == "-m" or (ROOT / first).is_file()


def test_lint_runs_everything_and_reports_failure(calls, monkeypatch) -> None:
    codes = iter([1, 0, 0])
    monkeypatch.setattr(tasks, "call", lambda c: calls.append(c) or next(codes))
    assert tasks.main(["lint"]) == 1 and len(calls) == 3


def test_install_steps(calls, monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.setattr(tasks, "ROOT", tmp_path)
    assert tasks.main(["install", "--no-models"]) == 0
    assert [c[2] for c in calls] == ["pip"]
    (tmp_path / ".git").mkdir()
    tasks.main(["install"])
    assert [c[1:3] for c in calls[2:]] == [["download_model.py"], ["-m", "pre_commit"]]
    monkeypatch.setattr(tasks, "VENV", tmp_path / "chưa có")
    monkeypatch.setattr(tasks, "PYTHON", (2, 7))
    monkeypatch.setattr(tasks, "which", lambda name: None)
    assert tasks.main(["install"]) == 1 and "3.11" in capsys.readouterr().out
    assert tasks.main(["run"]) == 1 and "install" in capsys.readouterr().out
