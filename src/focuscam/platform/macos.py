"""Bản cài đặt cho macOS: AVFoundation, osascript và lệnh say."""

import logging
import os
import shutil
import subprocess
from concurrent.futures import Future
from functools import lru_cache
from pathlib import Path
from tempfile import mkdtemp
from typing import Any

from ..alerts.notifiers import CommandNotifier, Popen
from .base import Access, Desktop, Device, Permissions

logger = logging.getLogger(__name__)
USUAL_APPS = "Terminal, VS Code hoặc Codex"
# Nội dung đi vào argv của AppleScript nên dấu nháy không thể phá câu lệnh.
_NOTIFY = (
    "on run argv",
    "display notification (item 1 of argv) with title (item 2 of argv)",
    "end run",
)
# Bấm Bỏ qua hoặc Esc thì osascript thoát với mã lỗi và không in gì.
_ASK = (
    "on run argv",
    'set reply to display dialog (item 1 of argv) default answer ""'
    ' with title (item 2 of argv) buttons {"Bỏ qua", "Bắt đầu"}'
    " default button 2 cancel button 1",
    "return text returned of reply",
    "end run",
)


def host_app(table: str, pid: int) -> str | None:
    """Ứng dụng ngoài cùng đã mở tiến trình pid, theo bảng của lệnh ps."""
    # shortcut: macOS không có API công khai cho biết quyền gán cho ứng dụng nào;
    # tiến trình chạy trong tmux không còn dấu vết ứng dụng nên trả None.
    rows = [line.split(None, 2) for line in table.splitlines()]
    parents = {row[0]: (row[1], row[2]) for row in rows if len(row) == 3}
    name, current = None, str(pid)
    while current in parents:
        current, command = parents.pop(current)
        bundle, found, _ = command.partition(".app/")
        app = bundle.rpartition("/")[2]
        if found and app != "Python":  # Python của python.org cũng là một .app
            name = app
    return name


@lru_cache
def _host() -> str | None:
    command = ["ps", "-axo", "pid=,ppid=,comm="]
    try:
        table = subprocess.run(command, capture_output=True, text=True, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("Không dò được ứng dụng đang giữ quyền: %s", exc)
        return None
    return host_app(table.stdout, os.getpid())


class MacPermissions(Permissions):
    """Chờ người dùng trả lời hộp thoại trước khi mở thiết bị lần đầu."""

    def status(self, device: Device) -> Access:
        """Đọc quyết định macOS đã lưu."""
        import AVFoundation as av

        code = av.AVCaptureDevice.authorizationStatusForMediaType_(_media(device))
        return {
            av.AVAuthorizationStatusNotDetermined: Access.NOT_DETERMINED,
            av.AVAuthorizationStatusRestricted: Access.RESTRICTED,
            av.AVAuthorizationStatusDenied: Access.DENIED,
            av.AVAuthorizationStatusAuthorized: Access.AUTHORIZED,
        }.get(code, Access.UNKNOWN)

    def ensure(self, device: Device, timeout: int) -> None:
        """Chỉ xin quyền khi macOS chưa có quyết định của người dùng."""
        status, app = self.status(device), _host() or USUAL_APPS
        logger.info("Quyền %s của %s: %s.", device, app, status)
        if status is Access.AUTHORIZED:
            return
        if status is Access.RESTRICTED:
            raise PermissionError(f"Máy này đang khóa quyền {device}.")
        if status is Access.NOT_DETERMINED and self._ask(device, timeout):
            return
        raise PermissionError(f"Chưa cấp quyền {device}.")

    def _ask(self, device: Device, timeout: int) -> bool:
        import AVFoundation as av

        logger.info("Đang chờ bạn chọn Cho phép trong hộp thoại %s.", device)
        answer: Future[bool] = Future()
        av.AVCaptureDevice.requestAccessForMediaType_completionHandler_(
            _media(device), answer.set_result
        )
        try:
            return answer.result(timeout=timeout)
        except TimeoutError as exc:
            raise PermissionError(f"Hết thời gian chờ cấp quyền {device}.") from exc

    def help(self, device: Device) -> str:
        """Đường dẫn trong System Settings, kèm đúng tên ứng dụng cần bật."""
        if self.status(device) is Access.RESTRICTED:
            return "Kiểm tra Screen Time hoặc hỏi người quản trị máy."
        pane = "Camera" if device == "camera" else "Microphone"
        return (
            f"System Settings > Privacy & Security > {pane}, "
            f"bật {_host() or USUAL_APPS} rồi mở lại."
        )


def _media(device: Device) -> Any:
    import AVFoundation as av

    return av.AVMediaTypeVideo if device == "camera" else av.AVMediaTypeAudio


def _osascript(lines: tuple[str, ...], *args: str) -> list[str]:
    script = [part for line in lines for part in ("-e", line)]
    return ["osascript", *script, "--", *args]


class MacDesktop(Desktop):
    """Hộp thoại của osascript, tên ứng dụng từ NSWorkspace."""

    def __init__(self, popen: Popen = subprocess.Popen) -> None:
        super().__init__(popen)
        import AppKit  # Nạp mất vài trăm mili giây nên làm trước khi bật camera

        self._space = AppKit.NSWorkspace.sharedWorkspace()

    def command(self, question: str) -> list[str]:
        """Truyền câu hỏi qua argv của AppleScript."""
        return _osascript(_ASK, question, "FocusCam")

    def _front(self) -> tuple[int, str] | None:
        app = self._space.frontmostApplication()
        if app is None:
            return None
        # Tên tệp .app dễ hiểu hơn localizedName: VS Code tự xưng là "Code".
        url = app.bundleURL()
        name = Path(url.path()).stem if url is not None else app.localizedName()
        return app.processIdentifier(), str(name)


class OsascriptNotifier(CommandNotifier):
    """Thông báo của macOS qua osascript."""

    def __init__(self, title: str, popen: Popen = subprocess.Popen) -> None:
        super().__init__(popen)
        self.title = title

    def command(self, message: str) -> list[str]:
        """Truyền câu nhắc và tiêu đề qua argv của AppleScript."""
        return _osascript(_NOTIFY, message, self.title)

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


def install_update(
    package: Path, app: Path, timeout: float, run: Any = subprocess.run
) -> None:
    """Đổi chỗ bản mới và bản cũ; bản mới không tự chạy được thì đổi lại."""
    if "AppTranslocation" in app.parts or not os.access(app.parent, os.W_OK):
        raise OSError(
            "Không ghi được vào thư mục cài. Kéo FocusCam vào Applications rồi thử lại."
        )

    def test(bundle: Path) -> None:
        program = bundle / "Contents" / "MacOS" / "FocusCam"
        try:
            run([str(program), "--self-test"], check=True, timeout=timeout)
        except subprocess.SubprocessError as exc:
            raise OSError("Bản mới không tự kiểm tra được.") from exc

    # Cùng thư mục với ứng dụng để rename chỉ đổi tên, không chép từng tệp.
    work = Path(mkdtemp(prefix=".focuscam-", dir=app.parent))
    try:
        run(["ditto", "-x", "-k", str(package), str(work / "moi")], check=True)
        new, old = work / "moi" / "FocusCam.app", work / "cu.app"
        test(new)
        app.rename(old)
        try:
            new.rename(app)
            test(app)
        except BaseException:
            if app.exists():
                app.rename(work / "hong.app")
            old.rename(app)
            raise
    except subprocess.SubprocessError as exc:
        raise OSError("Gói cập nhật không mở được.") from exc
    finally:
        if app.exists():  # Không bao giờ dọn khi bản cũ còn kẹt trong work
            shutil.rmtree(work, ignore_errors=True)


def uninstall(app: Path) -> None:
    """Chuyển ứng dụng vào Thùng rác, người dùng còn lấy lại được."""
    from Foundation import NSURL, NSFileManager

    url = NSURL.fileURLWithPath_(str(app))
    done, _, error = (
        NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(
            url, None, None
        )
    )
    if not done:
        raise OSError(f"Không chuyển được FocusCam vào Thùng rác: {error}")
