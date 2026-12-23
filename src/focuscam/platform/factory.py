"""Nơi duy nhất kiểm tra sys.platform."""

import logging
import platform
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from shutil import which

import cv2

from ..alerts.notifiers import BaseNotifier, CommandNotifier
from . import macos, windows
from .base import AudioPlayer, CameraBackend, Desktop, Permissions, PlatformError
from .common import PlyerNotifier, SoundDevicePlayer
from .config import PlatformSettings
from .macos import MacDesktop, MacPermissions, OsascriptNotifier, SayVoice
from .windows import (
    Sapi5Voice,
    ToastNotifier,
    WindowsDesktop,
    WindowsPermissions,
    display_scale,
)

logger = logging.getLogger(__name__)

# MJPG nén ảnh trên cáp USB, nhiều webcam chỉ đạt 30 FPS ở 720p với kiểu này.
_CAMERAS: dict[str, Callable[[], CameraBackend]] = {
    "avfoundation": lambda: CameraBackend(cv2.CAP_AVFOUNDATION),
    "msmf": lambda: CameraBackend(cv2.CAP_MSMF, cv2.CAP_DSHOW, fourcc="MJPG"),
    "dshow": lambda: CameraBackend(cv2.CAP_DSHOW, fourcc="MJPG"),
}
_NOTIFIERS: dict[str, Callable[[str], BaseNotifier]] = {
    "osascript": OsascriptNotifier,
    "toast": ToastNotifier,
    "plyer": PlyerNotifier,
}
_VOICES: dict[str, Callable[[str], CommandNotifier]] = {
    "say": SayVoice,
    "sapi5": Sapi5Voice,
}


@dataclass(frozen=True)
class _System:
    permissions: Callable[[], Permissions]
    camera: str
    notifier: str
    tool: str  # Lệnh mà notifier cần
    voice: str
    engines: tuple[str, ...]  # Bộ nhận dạng giọng nói, ưu tiên trước
    display_scale: Callable[[int, int], float]
    desktop: Callable[[], Desktop]
    package: str  # Tên gói trong bản kê cập nhật
    install_update: Callable[[Path, Path, float], None]
    uninstall: Callable[[Path], None] | None  # None: gỡ trong cài đặt của hệ điều hành


_SYSTEMS = {
    "darwin": _System(
        MacPermissions,
        "avfoundation",
        "osascript",
        "osascript",
        "say",
        ("mlx", "faster"),
        lambda width, height: 1.0,  # macOS tự phóng cửa sổ trên màn hình Retina
        MacDesktop,
        "macos-arm64",
        macos.install_update,
        macos.uninstall,
    ),
    "win32": _System(
        WindowsPermissions,
        "msmf",
        "toast",
        "powershell.exe",
        "sapi5",
        ("faster",),
        display_scale,
        WindowsDesktop,
        "windows-x64",
        windows.install_update,
        None,
    ),
}


@dataclass(frozen=True)
class PlatformServices:
    """Các bản cài đặt đã chọn cho máy đang chạy."""

    permissions: Permissions
    camera: CameraBackend
    player: Callable[[], AudioPlayer]  # Mỗi kênh một bộ phát riêng
    notifier_name: str
    voice_name: str
    engines: tuple[str, ...]
    display_scale: Callable[[int, int], float]
    desktop: Callable[[], Desktop]
    package: str
    install_update: Callable[[Path, Path, float], None]
    uninstall: Callable[[Path], None] | None

    def notifier(self, title: str) -> BaseNotifier:
        """Kênh thông báo của hệ điều hành."""
        return _NOTIFIERS[self.notifier_name](title)

    def system_voice(self, voices: Mapping[str, str]) -> CommandNotifier:
        """Giọng dự phòng; tên giọng khác nhau giữa các hệ điều hành."""
        return _VOICES[self.voice_name](voices[self.voice_name])


def get_platform_services(config: PlatformSettings) -> PlatformServices:
    """Chọn theo hệ điều hành; giá trị khác auto trong config được ưu tiên."""
    system = _SYSTEMS.get(sys.platform)
    if system is None:
        raise PlatformError(f"FocusCam chưa hỗ trợ {sys.platform}.")

    def pick(chosen: str, default: str) -> str:
        return default if chosen == "auto" else chosen

    notifier = pick(config.notifier, system.notifier)
    if config.notifier == "auto" and which(system.tool) is None:
        logger.warning("Không thấy %s, dùng plyer để thông báo.", system.tool)
        notifier = "plyer"
    voice = pick(config.voice, system.voice)
    if voice == "sapi5" and find_spec("pyttsx3") is None:
        logger.warning("Chưa cài pyttsx3 nên sẽ không có giọng đọc.")
    return PlatformServices(
        system.permissions(),
        _CAMERAS[pick(config.camera, system.camera)](),
        SoundDevicePlayer,
        notifier,
        voice,
        system.engines,
        system.display_scale,
        system.desktop,
        system.package,
        system.install_update,
        system.uninstall,
    )


def system_name() -> str:
    """Tên và phiên bản hệ điều hành cho gói chẩn đoán."""
    return platform.platform()
