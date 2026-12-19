"""Chọn nghe micro hay đọc môi."""

from enum import StrEnum

from .config import SpeechSettings


class Mode(StrEnum):
    """Nguồn của phụ đề, dùng làm nhãn trên màn hình."""

    MIC = "mic"
    LIPS = "môi"


def select_mode(
    mic_on: bool, level: float, ambient: float, config: SpeechSettings
) -> Mode:
    """Đọc môi khi micro tắt, giọng quá nhỏ hoặc phòng quá ồn (dBFS)."""
    heard = mic_on and level >= config.quiet_dbfs and ambient <= config.noisy_dbfs
    return Mode.MIC if heard else Mode.LIPS
