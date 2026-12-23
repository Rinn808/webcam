"""Bản cài đặt cho Windows 10/11: toast qua PowerShell và giọng SAPI5."""

import ctypes
import shutil
import subprocess
import sys
from base64 import b64encode
from pathlib import Path, PureWindowsPath
from tempfile import mkdtemp
from typing import Any

from ..alerts.notifiers import CommandNotifier, Popen
from .base import Access, Desktop, Device, Permissions

# {title} và {message} là base64, nên dấu nháy hay $(...) trong câu không bao giờ
# được PowerShell đọc như mã lệnh.
_TEXT = """
$ErrorActionPreference = 'Stop'
function Text($data) {{
  [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($data))
}}
"""
_ASK = (
    _TEXT
    + """
Add-Type -AssemblyName Microsoft.VisualBasic
[Console]::OutputEncoding = [Text.Encoding]::UTF8
[Microsoft.VisualBasic.Interaction]::InputBox((Text '{question}'), 'FocusCam')
"""
)
_TOAST = (
    _TEXT
    + """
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
)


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

    def status(self, device: Device) -> Access:
        """Chỉ biết khi mở thử thiết bị."""
        return Access.UNKNOWN

    def ensure(self, device: Device, timeout: int) -> None:
        """Không có gì để chờ."""

    def help(self, device: Device) -> str:
        """Đường dẫn trong Windows Settings."""
        pane = "Camera" if device == "camera" else "Microphone"
        name = pane.lower()
        return (
            f"Trong Settings > Privacy & security > {pane}, bật "
            f'"Let desktop apps access your {name}" rồi mở lại.'
        )


def _base64(text: str) -> str:
    return b64encode(text.encode()).decode("ascii")


def _powershell(script: str) -> list[str]:
    """Dùng -Command nên không cần nới ExecutionPolicy."""
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]


class WindowsDesktop(Desktop):
    """InputBox của PowerShell và tên tệp chương trình đang ở phía trước."""

    def __init__(self, popen: Popen = subprocess.Popen, system: Any = ctypes) -> None:
        super().__init__(popen)
        self._system = system

    def command(self, question: str) -> list[str]:
        """Bấm Cancel thì in dòng trống."""
        return _powershell(_ASK.format(question=_base64(question)))

    def _front(self) -> tuple[int, str] | None:
        # shortcut: ứng dụng từ Microsoft Store hiện là ApplicationFrameHost,
        # cần duyệt cửa sổ con khi thấy phiền.
        user32, kernel32 = self._system.windll.user32, self._system.windll.kernel32
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
        # 0x1000 là PROCESS_QUERY_LIMITED_INFORMATION, đủ để đọc đường dẫn.
        handle = kernel32.OpenProcess(0x1000, False, pid.value)
        if not handle:
            return None
        path = ctypes.create_unicode_buffer(1024)
        size = ctypes.c_ulong(len(path))
        try:
            found = kernel32.QueryFullProcessImageNameW(
                handle, 0, path, ctypes.byref(size)
            )
        finally:
            kernel32.CloseHandle(handle)
        return (pid.value, PureWindowsPath(path.value).stem) if found else None


class ToastNotifier(CommandNotifier):
    """Thông báo ở góc màn hình qua PowerShell có sẵn."""

    def __init__(self, title: str, popen: Popen = subprocess.Popen) -> None:
        super().__init__(popen)
        self.title = title

    def command(self, message: str) -> list[str]:
        """Tiêu đề và nội dung đi dưới dạng base64."""
        return _powershell(
            _TOAST.format(title=_base64(self.title), message=_base64(message))
        )

    def cancel(self) -> None:
        """Thông báo đã hiện thì để Action Center giữ."""


class Sapi5Voice(CommandNotifier):
    """Đọc câu nhắc bằng pyttsx3 và giọng SAPI5."""

    def __init__(self, voice: str, popen: Popen = subprocess.Popen) -> None:
        super().__init__(popen)
        self.voice = voice

    def command(self, message: str) -> list[str]:
        """Không thấy giọng đã chọn thì Windows dùng giọng mặc định."""
        # Bản đóng gói không chạy được tệp .py nên tự gọi lại chính nó.
        frozen = getattr(sys, "frozen", False)
        start = "--speak" if frozen else str(Path(__file__).with_name("speak.py"))
        return [sys.executable, start, self.voice, message]


def install_update(
    package: Path, app: Path, timeout: float, popen: Popen = subprocess.Popen
) -> None:
    """Mở bộ cài im lặng rồi để app thoát; packaging/windows.iss lo phần còn lại.

    Windows không cho thay tệp đang chạy, nên việc sao lưu, tự kiểm tra và quay lại
    bản cũ nằm trong bộ cài.
    """
    copy = Path(mkdtemp(prefix="focuscam-")) / package.name
    shutil.copyfile(package, copy)
    flags = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
    popen([str(copy), *flags, f"/DIR={app}"])
