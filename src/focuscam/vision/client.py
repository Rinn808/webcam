"""Đầu phía app của tiến trình AI. Ảnh chỉ đi qua đường ống, không chạm ổ đĩa."""

import base64
import json
import subprocess
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from threading import Lock, Timer
from typing import Any

from .observer import Context, Observation, VisionError, VisionUnavailable, parse


class VisionClient:
    """Một tiến trình, một câu hỏi mỗi lúc; hỏng thì lượt sau mở lại."""

    def __init__(
        self,
        command: list[str],
        setup: dict[str, Any],
        load_timeout_s: float,
        timeout_s: float,
        folder: Path,
    ) -> None:
        self._command = command
        self._setup = setup
        self._load_timeout = load_timeout_s
        self._timeout = timeout_s
        self._folder = folder
        self._pool = ThreadPoolExecutor(1, "focuscam-ai")
        self._lock = Lock()
        self._closed = False
        self._process: subprocess.Popen[str] | None = None

    def submit(self, image: bytes, context: Context) -> Future[Observation]:
        """Trả về ngay; lần đầu còn phải chờ nạp model."""
        return self._pool.submit(self._ask, image, context)

    def _ask(self, image: bytes, context: Context) -> Observation:
        try:
            process = self._process or self._start()
            reply = self._exchange(
                process,
                {
                    "image": base64.b64encode(image).decode(),
                    "voice": context.voice,
                    "transcript": context.transcript,
                },
                self._timeout,
            )
            return parse(json.dumps(reply["seen"]))
        except (OSError, ValueError, KeyError) as exc:
            self._stop()
            raise VisionError("Tiến trình AI dừng đột ngột hoặc quá giờ.") from exc

    def _start(self) -> "subprocess.Popen[str]":
        with self._lock:
            if self._closed:
                raise VisionError("AI đã đóng.")
            process = self._process = subprocess.Popen(
                self._command,
                cwd=self._folder,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
            )
        try:
            self._exchange(process, self._setup, self._load_timeout)
        except VisionError:
            self._stop()  # Nạp hỏng thì tiến trình con đã thoát
            raise
        return process

    def _exchange(
        self, process: "subprocess.Popen[str]", data: dict[str, Any], timeout: float
    ) -> dict[str, Any]:
        assert process.stdin is not None and process.stdout is not None
        # Windows không select được đường ống, nên quá giờ thì tắt tiến trình.
        timer = Timer(timeout, process.kill)
        timer.start()
        try:
            process.stdin.write(json.dumps(data) + "\n")
            process.stdin.flush()
            reply: dict[str, Any] = json.loads(process.stdout.readline())
        finally:
            timer.cancel()
        if "error" in reply:
            if not reply["fatal"]:
                raise VisionError(reply["error"])
            self._stop()
            raise VisionUnavailable(reply["error"])
        return reply

    def _stop(self) -> None:
        with self._lock:
            process, self._process = self._process, None
        if process is None:
            return
        process.kill()
        process.wait()
        for pipe in (process.stdin, process.stdout):
            try:
                if pipe is not None:
                    pipe.close()
            except OSError:
                pass  # Còn dữ liệu chưa gửi cho tiến trình đã tắt

    def close(self) -> None:
        """Tắt tiến trình ngay, kể cả khi đang trả lời."""
        with self._lock:
            self._closed = True
            if self._process is not None:
                self._process.kill()  # Luồng đang chờ sẽ tự dọn đường ống
        self._pool.shutdown(wait=True, cancel_futures=True)
        self._stop()
