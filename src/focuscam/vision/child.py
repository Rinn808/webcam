"""Tiến trình AI chạy bằng .venv-ai: mỗi dòng JSON vào là một dòng JSON ra."""

import base64
import json
import os
import signal
import sys
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from queue import SimpleQueue
from threading import Thread
from typing import Any

from .observer import BaseVisionObserver, Context, VisionError, VisionUnavailable

Load = Callable[[dict[str, Any]], BaseVisionObserver]


def load_observer(setup: dict[str, Any]) -> BaseVisionObserver:
    """Nạp model trên máy."""
    os.environ["HF_HUB_OFFLINE"] = "1"  # Model đã tải sẵn, không cần ra mạng
    from .local import LocalVLMObserver

    return LocalVLMObserver(Path(setup["path"]))


def _failure(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, VisionError):
        return {"error": str(exc), "fatal": isinstance(exc, VisionUnavailable)}
    if isinstance(exc, ImportError):
        text = "Thiếu thư viện AI. Chạy: python3 tasks.py install-ai"
        return {"error": text, "fatal": True}
    # Chỉ nêu loại lỗi: nội dung có thể chứa lời nói.
    return {"error": f"AI gặp lỗi {type(exc).__name__}.", "fatal": False}


def _listen(lines: "SimpleQueue[str]") -> None:
    for line in sys.stdin:
        lines.put(line)
    os._exit(0)  # App đã đóng hoặc bị tắt ngang, đừng chờ model trả lời xong


def serve(load: Load = load_observer) -> None:
    """Chạy đến khi app đóng đường ống, nên không sót lại khi app bị tắt ngang."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # App lo việc dọn dẹp
    if hasattr(os, "nice"):
        os.nice(10)  # Nhường CPU cho video
    # Thư viện in ra stdout sẽ làm hỏng giao thức, nên chuyển chúng sang stderr.
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)

    def reply(data: dict[str, Any]) -> None:
        out.write(json.dumps(data) + "\n")
        out.flush()

    lines: SimpleQueue[str] = SimpleQueue()
    Thread(target=_listen, args=(lines,), daemon=True).start()
    try:
        observer = load(json.loads(lines.get()))
    except Exception as exc:
        reply(_failure(exc))
        return
    reply({"ready": True})
    while True:
        line = lines.get()
        try:
            data = json.loads(line)
            context = Context(data["voice"], data["transcript"])
            seen = observer.describe(base64.b64decode(data["image"]), context)
            reply({"seen": asdict(seen)})
        except Exception as exc:
            reply(_failure(exc))


if __name__ == "__main__":
    serve()
