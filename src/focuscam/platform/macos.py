"""Bản cài đặt cho macOS: AVFoundation, osascript và lệnh say."""

import logging
import subprocess
from concurrent.futures import Future

from ..alerts.notifiers import CommandNotifier, Popen
from .base import Device, Permissions

logger = logging.getLogger(__name__)
# Nội dung đi vào argv của AppleScript nên dấu nháy không thể phá câu lệnh.
_NOTIFY = (
    "on run argv",
    "display notification (item 1 of argv) with title (item 2 of argv)",
    "end run",
)


class MacPermissions(Permissions):
    """Chờ người dùng trả lời hộp thoại trước khi mở thiết bị lần đầu."""

    def ensure(self, device: Device, timeout: int) -> None:
        """Chỉ xin quyền khi macOS chưa có quyết định của người dùng."""
        import AVFoundation as av

        media = av.AVMediaTypeVideo if device == "camera" else av.AVMediaTypeAudio
        capture = av.AVCaptureDevice
        status = capture.authorizationStatusForMediaType_(media)
        if status == av.AVAuthorizationStatusAuthorized:
            return
        if status == av.AVAuthorizationStatusNotDetermined:
            logger.info("Đang chờ bạn chọn Cho phép trong hộp thoại %s.", device)
            answer: Future[bool] = Future()
            capture.requestAccessForMediaType_completionHandler_(
                media, answer.set_result
            )
            try:
                if answer.result(timeout=timeout):
                    return
            except TimeoutError as exc:
                raise PermissionError(
                    f"Đã hết thời gian chờ cấp quyền {device}."
                ) from exc
        raise PermissionError(f"macOS chưa cho phép ứng dụng truy cập {device}.")

    def help(self, device: Device) -> str:
        """Đường dẫn trong System Settings."""
        pane = "Camera" if device == "camera" else "Microphone"
        return (
            f"Trong System Settings → Privacy & Security → {pane}, cấp quyền cho "
            "ứng dụng chạy Python (Terminal, VS Code hoặc Codex) rồi mở lại."
        )


class OsascriptNotifier(CommandNotifier):
    """Thông báo của macOS qua osascript."""

    def __init__(self, title: str, popen: Popen = subprocess.Popen) -> None:
        super().__init__(popen)
        self.title = title

    def command(self, message: str) -> list[str]:
        """Truyền câu nhắc và tiêu đề qua argv của AppleScript."""
        script = [part for line in _NOTIFY for part in ("-e", line)]
        return ["osascript", *script, "--", message, self.title]

    def cancel(self) -> None:
        """Thông báo đã hiện thì để Trung tâm thông báo giữ."""


class SayVoice(CommandNotifier):
    """Đọc câu nhắc bằng lệnh say."""

    def __init__(self, voice: str, popen: Popen = subprocess.Popen) -> None:
        super().__init__(popen)
        self.voice = voice

    def command(self, message: str) -> list[str]:
        """Dấu -- để câu bắt đầu bằng gạch ngang không bị hiểu là tùy chọn."""
        return ["say", "-v", self.voice, "--", message]
