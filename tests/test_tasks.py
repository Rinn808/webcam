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


def test_install_captions_then_say_how_to_turn_on(calls, capsys) -> None:
    assert tasks.main(["install-captions"]) == 0
    assert calls[0][-2:] == ["-r", "requirements-captions.txt"]
    assert calls[1][1:] == ["download_model.py", "--captions"]
    assert "speech.captions: true" in capsys.readouterr().out


def test_install_ai_keeps_the_main_environment_apart(
    calls, monkeypatch, tmp_path
) -> None:
    """mlx-vlm cần OpenCV và NumPy khác, cài chung sẽ hỏng app."""
    main = str(tmp_path / "Scripts" / "python.exe")
    other = tmp_path / "ai"
    monkeypatch.setattr(tasks, "AI_VENV", other)

    def call(command: list[str]) -> int:
        calls.append(command)
        if command[1:3] == ["-m", "venv"]:
            (other / "bin").mkdir(parents=True)
            (other / "bin" / "python").touch()
        return 0

    monkeypatch.setattr(tasks, "call", call)
    assert tasks.main(["install-ai"]) == 0
    assert calls[0] == [main, "-m", "venv", str(other)]
    assert calls[1][0] == str(other / "bin" / "python")
    assert "requirements-ai.txt" in calls[1]
    assert calls[2][0] == main and calls[2][-1] == "huggingface_hub"
    assert calls[3] == [main, "scripts/download_ai_model.py"]
    calls.clear()
    assert tasks.main(["install-ai"]) == 0 and len(calls) == 3


def test_ai_stops_at_the_first_failed_step(calls, monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(tasks, "AI_VENV", tmp_path)
    monkeypatch.setattr(tasks, "call", lambda c: calls.append(c) or 1)
    assert tasks.main(["install-ai"]) == 1 and len(calls) == 1


def test_package_uses_a_clean_environment(calls, monkeypatch, tmp_path) -> None:
    """Bộ cài không được kéo theo thư viện tùy chọn trong .venv."""
    build = tmp_path / "build"
    python = build / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.touch()
    monkeypatch.setattr(tasks, "BUILD_VENV", build)
    assert tasks.main(["package"]) == 0
    assert {c[0] for c in calls} == {str(python)}
    assert calls[-1][1:] == ["packaging/build.py"]


def test_package_leaves_private_files_out() -> None:
    """Tên từng tệp được kê rõ; giọng người thu bị loại."""
    spec = (ROOT / "packaging" / "focuscam.spec").read_text(encoding="utf-8")
    assert '("assets", "voices", "human")' in spec
    assert "whisper-small" not in spec and "qwen" not in spec
    listed = set((ROOT / ".gitignore").read_text(encoding="utf-8").split())
    assert {"/dist/", "/build/", "/.venv-build/", "*.key", ".env"} <= listed
