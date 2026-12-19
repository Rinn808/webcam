"""Bản cài đặt cho Windows 10/11: toast qua PowerShell và giọng SAPI5."""

import ctypes
import subprocess
import sys
from base64 import b64encode
from typing import Any

from ..alerts.notifiers import CommandNotifier, Popen
from .base import Device, Permissions

# {title} và {message} là base64, nên dấu nháy hay $(...) trong câu không bao giờ
# được PowerShell đọc như mã lệnh.
_TOAST = """
$ErrorActionPreference = 'Stop'
function Text($data) {{
  [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($data))
}}
$ns = 'Windows.UI.Notifications'
[void][Windows.UI.Notifications.ToastNotificationManager, $ns, ContentType=WindowsRuntime]
$kind = [Windows.UI.Notifications.ToastTemplateType]::ToastText02
$manager = [Windows.UI.Notifications.ToastNotificationManager]
$xml = $manager::GetTemplateContent($kind)
$lines = $xml.GetElementsByTagName('text')
[void]$lines.Item(0).AppendChild($xml.CreateTextNode((Text '{title}')))
[void]$lines.Item(1).AppendChild($xml.CreateTextNode((Text '{message}')))
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
$manager::CreateToastNotifier('FocusCam').Show($toast)
"""  # noqa: E501
# Chạy trong tiến trình con để việc đọc không chặn video và dừng được ngay.
_SPEAK = """
import sys, pyttsx3
engine = pyttsx3.init('sapi5')
for voice in engine.getProperty('voices'):
    if sys.argv[1].lower() in voice.name.lower():
        engine.setProperty('voice', voice.id)
        break
engine.say(sys.argv[2])
engine.runAndWait()
"""


MIN_SCALE = 0.5  # Nhỏ hơn thì không đọc được chữ


def display_scale(width: int, height: int, system: Any = ctypes) -> float:
    """Tỉ lệ Scale trong Settings → Display, giảm bớt nếu cửa sổ tràn màn hình.

    Báo với Windows rằng ứng dụng tự vẽ đúng tỉ lệ. Không báo thì Windows kéo giãn
    ảnh chụp cửa sổ và mọi chữ đều bị mờ. Phải gọi trước khi mở cửa sổ đầu tiên.
    """
    # shortcut: theo tỉ lệ màn hình chính lúc mở app; kéo sang màn hình có tỉ lệ khác
    # thì Windows tự kéo giãn, cần per-monitor DPI khi thấy phiền.
    system.windll.shcore.SetProcessDpiAwareness(1)
    user32 = system.windll.user32
    # Vùng trống trừ thanh tác vụ và thanh tiêu đề: SM_CXFULLSCREEN, SM_CYFULLSCREEN.
    room_w, room_h = user32.GetSystemMetrics(16), user32.GetSystemMetrics(17)
    scale = min(user32.GetDpiForSystem() / 96, room_w / width, room_h / height)
    return max(MIN_SCALE, scale)


class WindowsPermissions(Permissions):
    """Windows không hỏi ứng dụng desktop; bị chặn thì mở thiết bị sẽ lỗi."""

    def ensure(self, device: Device, timeout: int) -> None:
        """Không có gì để chờ."""

    def help(self, device: Device) -> str:
        """Đường dẫn trong Windows Settings."""
        pane = "Camera" if device == "camera" else "Microphone"
        name = pane.lower()
        return (
            f"Trong Settings → Privacy & security → {pane}, bật "
            f'"Let desktop apps access your {name}" rồi mở lại.'
        )


def _base64(text: str) -> str:
    return b64encode(text.encode()).decode("ascii")


class ToastNotifier(CommandNotifier):
    """Thông báo ở góc màn hình qua PowerShell có sẵn."""

    def __init__(self, title: str, popen: Popen = subprocess.Popen) -> None:
        super().__init__(popen)
        self.title = title

    def command(self, message: str) -> list[str]:
        """Dùng -Command nên không cần nới ExecutionPolicy."""
        script = _TOAST.format(title=_base64(self.title), message=_base64(message))
        return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]

    def cancel(self) -> None:
        """Thông báo đã hiện thì để Action Center giữ."""


class Sapi5Voice(CommandNotifier):
    """Đọc câu nhắc bằng pyttsx3 và giọng SAPI5."""

    def __init__(self, voice: str, popen: Popen = subprocess.Popen) -> None:
        super().__init__(popen)
        self.voice = voice

    def command(self, message: str) -> list[str]:
        """Không thấy giọng đã chọn thì Windows dùng giọng mặc định."""
        return [sys.executable, "-c", _SPEAK, self.voice, message]
