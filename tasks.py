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
AI_VENV = ROOT / ".venv-ai"  # Tách riêng vì cần OpenCV và NumPy bản khác
BUILD_VENV = ROOT / ".venv-build"  # Sạch, để bộ cài không kéo theo thư viện tùy chọn
SAMPLE = "tests/samples/session.jsonl"
PYTHON = (3, 11)  # Các bản thư viện trong requirements.txt được khóa cho bản này

# Mỗi việc là các lệnh Python chạy lần lượt; tham số thêm đi vào lệnh cuối.
TASKS: dict[str, tuple[str, list[list[str]]]] = {
    "run": ("Mở FocusCam", [["main.py"]]),
    "replay": (f"Phát lại tệp ghi, mặc định {SAMPLE}", [["main.py", "--replay"]]),
    "mic-check": (
        "Kiểm tra micro, quyền và giọng người trong 3 giây",
        [["scripts/mic_check.py"]],
    ),
    "forget-apps": (
        "Xóa tên ứng dụng đã lưu cho thẻ Đang làm dở",
        [["scripts/forget_apps.py"]],
    ),
    "record-voice": ("Thu giọng người thật", [["scripts/record_voice_pack.py"]]),
    "build-voice": (
        "Tạo voice pack bằng Gemini TTS, hoặc --preview để nghe thử",
        [["scripts/build_voice_pack.py"]],
    ),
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


def venv_python(venv: Path | None = None) -> Path | None:
    """Python trong .venv; Windows đặt ở Scripts, macOS đặt ở bin."""
    venv = venv or VENV
    places = (venv / "Scripts" / "python.exe", venv / "bin" / "python")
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


def install_captions(python: Path) -> int:
    """Cài Whisper vào .venv rồi tải model."""
    pip = [str(python), "-m", "pip", "install", "--only-binary=:all:"]
    if code := call([*pip, "-r", "requirements-captions.txt"]):
        return code
    if code := call([str(python), "download_model.py", "--captions"]):
        return code
    print("Xong. Để bật, đặt speech.captions: true trong config/default.yaml.")
    return 0


def install_ai(python: Path) -> int:
    """Tạo .venv-ai, cài thư viện AI rồi tải model."""
    if venv_python(AI_VENV) is None:
        if code := call([str(python), "-m", "venv", str(AI_VENV)]):
            return code
    pip = [str(venv_python(AI_VENV)), "-m", "pip", "install", "--only-binary=:all:"]
    if code := call([*pip, "-r", "requirements-ai.txt"]):
        return code
    hub = ["-c", "requirements-captions.txt", "huggingface_hub"]
    if code := call([str(python), "-m", "pip", "install", *hub]):
        return code
    if code := call([str(python), "scripts/download_ai_model.py"]):
        return code
    print("Xong. Để bật, đặt ai.provider: local trong config/default.yaml.")
    return 0


def package(python: Path) -> int:
    """Dựng bộ cài trong .venv-build; kết quả nằm trong dist/."""
    if venv_python(BUILD_VENV) is None:
        if code := call([str(python), "-m", "venv", str(BUILD_VENV)]):
            return code
    build = str(venv_python(BUILD_VENV))
    steps = [
        ["-m", "pip", "install", "--only-binary=:all:", "-r", "requirements-build.txt"],
        ["download_model.py"],
        ["packaging/build.py"],
    ]
    return next((code for step in steps if (code := call([build, *step]))), 0)


def main(argv: list[str] | None = None) -> int:
    """Mã thoát khác 0 khi có lệnh lỗi."""
    parser = argparse.ArgumentParser(description=__doc__)
    tasks = parser.add_subparsers(dest="task", required=True, metavar="việc")
    setup = tasks.add_parser("install", help="Tạo .venv, cài thư viện, tải model")
    setup.add_argument("--no-models", action="store_true", help="Không tải model")
    tasks.add_parser(
        "install-ai", help="Cài AI quan sát (tùy chọn, khoảng 1 GB và model 3 GB)"
    )
    tasks.add_parser(
        "install-captions",
        help="Cài phụ đề Whisper (tùy chọn, khoảng 1.1 GB và model 480 MB)",
    )
    tasks.add_parser("package", help="Dựng bộ cài cho máy này vào thư mục dist")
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
    setups = {
        "install-ai": install_ai,
        "install-captions": install_captions,
        "package": package,
    }
    if args.task in setups:
        if extra:
            parser.error(f"không hiểu {extra}")
        return setups[args.task](python)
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
