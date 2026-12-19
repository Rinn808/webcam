"""Lệnh chung cho macOS và Windows: python tasks.py <việc>. Chỉ dùng thư viện chuẩn."""

import argparse
import io
import os
import subprocess
import sys
from pathlib import Path
from shutil import which

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
SAMPLE = "tests/samples/session.jsonl"
PYTHON = (3, 11)  # Các bản thư viện trong requirements.txt được khóa cho bản này

# Mỗi việc là các lệnh Python chạy lần lượt; tham số thêm đi vào lệnh cuối.
TASKS: dict[str, tuple[str, list[list[str]]]] = {
    "run": ("Mở FocusCam", [["main.py"]]),
    "replay": (f"Phát lại tệp ghi, mặc định {SAMPLE}", [["main.py", "--replay"]]),
    "record-voice": ("Thu giọng người thật", [["scripts/record_voice_pack.py"]]),
    "build-voice": (
        "Tạo voice pack bằng TTS, hoặc --compare để nghe thử",
        [["scripts/build_voice_pack.py"]],
    ),
    "record-lips": ("Ghi mẫu môi", [["scripts/record_lip_words.py"]]),
    "train-lips": ("Huấn luyện đọc môi", [["scripts/train_lip_reader.py"]]),
    "evaluate": (
        "Chấm nhận diện trên các bản ghi có nhãn",
        [["scripts/evaluate_activity.py"]],
    ),
    "test": ("pytest và độ phủ", [["-m", "pytest", "-q", "--cov"]]),
    "lint": (
        "ruff và mypy",
        [
            ["-m", "ruff", "check", "."],
            ["-m", "ruff", "format", "--check", "."],
            ["-m", "mypy"],
        ],
    ),
}


def venv_python() -> Path | None:
    """Python trong .venv; Windows đặt ở Scripts, macOS đặt ở bin."""
    places = (VENV / "Scripts" / "python.exe", VENV / "bin" / "python")
    return next((p for p in places if p.exists()), None)


def call(command: list[str]) -> int:
    """Chạy trong thư mục dự án và trả mã thoát."""
    # Windows mặc định đọc, ghi bằng bảng mã cũ, không có đủ chữ tiếng Việt.
    env = {**os.environ, "PYTHONUTF8": "1"}
    process = subprocess.Popen(command, cwd=ROOT, env=env)
    while True:
        try:
            return process.wait()
        except KeyboardInterrupt:
            pass  # Lệnh con cũng nhận Ctrl+C; chờ nó ghi xong báo cáo rồi thoát


def install(models: bool) -> int:
    """Tạo .venv, cài thư viện, tải model và cài hook khi có Git."""
    if venv_python() is None:
        if sys.version_info[:2] == PYTHON:
            command = [sys.executable, "-m", "venv", str(VENV)]
        elif uv := which("uv"):
            version = ".".join(map(str, PYTHON))
            command = [uv, "venv", "--python", version, "--seed", str(VENV)]
        else:
            print(
                "Cần Python 3.11 từ python.org. Trên Windows: py -3.11 tasks.py install"
            )
            return 1
        if code := call(command):
            return code
    python = str(venv_python())
    steps = [["-m", "pip", "install", "--only-binary=:all:"]]
    steps[0] += ["-r", "requirements-dev.txt"]
    if models:
        steps.append(["download_model.py"])
    if (ROOT / ".git").is_dir():
        steps.append(["-m", "pre_commit", "install"])
    return next((code for step in steps if (code := call([python, *step]))), 0)


def main(argv: list[str] | None = None) -> int:
    """Mã thoát khác 0 khi có lệnh lỗi."""
    parser = argparse.ArgumentParser(description=__doc__)
    tasks = parser.add_subparsers(dest="task", required=True, metavar="việc")
    setup = tasks.add_parser("install", help="Tạo .venv, cài thư viện, tải model")
    setup.add_argument("--no-models", action="store_true", help="Không tải model")
    for name, (text, _) in TASKS.items():
        tasks.add_parser(name, help=text, add_help=False)
    args, extra = parser.parse_known_args(argv)
    if args.task == "install":
        if extra:
            parser.error(f"không hiểu {extra}")
        return install(not args.no_models)
    python = venv_python()
    if python is None:
        print("Chưa có .venv. Chạy trước: python tasks.py install")
        return 1
    if args.task == "replay":
        extra = [str(Path(p).resolve()) for p in extra] or [SAMPLE]
    commands = TASKS[args.task][1]
    commands = [*commands[:-1], [*commands[-1], *extra]]
    # Chạy hết mọi lệnh để lint báo một lần đủ lỗi.
    return max([abs(call([str(python), *command])) for command in commands])


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
