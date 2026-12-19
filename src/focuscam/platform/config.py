"""Mục platform trong YAML: auto hoặc ép dùng một bản cài đặt."""

from dataclasses import dataclass

CAMERAS = ("auto", "avfoundation", "msmf", "dshow")
NOTIFIERS = ("auto", "osascript", "toast", "plyer")
VOICES = ("auto", "say", "sapi5")


@dataclass(frozen=True)
class PlatformSettings:
    """auto để factory chọn theo hệ điều hành."""

    camera: str
    notifier: str
    voice: str

    def __post_init__(self) -> None:
        for key, names in (
            ("camera", CAMERAS),
            ("notifier", NOTIFIERS),
            ("voice", VOICES),
        ):
            if getattr(self, key) not in names:
                raise ValueError(f"platform.{key} phải là một trong {names}")
