"""Kiểm tra micro: thiết bị, quyền, độ lớn và giọng người. Không ghi tệp âm thanh."""

import logging
import sys
from pathlib import Path
from time import sleep

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.focuscam.model import ModelError
from src.focuscam.platform.base import PlatformError
from src.focuscam.platform.factory import get_platform_services
from src.focuscam.platform.process import setup_process
from src.focuscam.settings import Settings, SettingsError, load_settings
from src.focuscam.speech.config import SpeechSettings
from src.focuscam.speech.microphone import (
    BUSY,
    NO_DEVICE,
    NO_LIBRARY,
    RATE,
    Audio,
    loudness,
)
from src.focuscam.speech.vad import CHUNK, SileroVad
from src.focuscam.voice.recording import Take

SECONDS = 3


def voice_probability(audio: Audio, path: Path) -> float | None:
    """Xác suất cao nhất trong cả đoạn; None khi chưa có model."""
    try:
        vad = SileroVad(path)
    except ModelError as exc:
        print(f"Không đo được giọng người. {exc}")
        return None
    chunks = audio[: len(audio) // CHUNK * CHUNK].reshape(-1, CHUNK)
    return max((vad.probability(chunk) for chunk in chunks), default=0.0)


def advice(
    level: float, voice: float | None, others: list[str], config: SpeechSettings
) -> str | None:
    """Việc nên làm tiếp, None khi micro dùng được."""
    if level < config.quiet_dbfs:
        if others:
            names = "\n".join(f'  speech.device: "{name}"' for name in others)
            return (
                "Micro gần như không có tín hiệu. Thử micro khác trong "
                f"config/default.yaml rồi chạy lại lệnh này:\n{names}"
            )
        return "Micro gần như không có tín hiệu. Tăng âm lượng đầu vào của hệ thống."
    if voice is not None and voice < config.vad.threshold:
        return "Micro có tiếng nhưng không giống giọng nói. Nói to, gần micro hơn."
    return None


def check(config: Settings) -> int:
    """In từng bước; mã 1 khi micro chưa dùng được."""
    permissions = get_platform_services(config.platform).permissions
    speech = config.speech
    try:
        import sounddevice
    except (ImportError, OSError):
        print(NO_LIBRARY)
        return 1
    names = [d["name"] for d in sounddevice.query_devices() if d["max_input_channels"]]
    try:
        used = sounddevice.query_devices(speech.device, "input")["name"]
    except Exception:  # ValueError hoặc PortAudioError tùy cách tìm
        if names:
            print("Không có micro nào khớp speech.device. Dùng một trong các tên:")
        else:
            print(NO_DEVICE)
        print("\n".join(names))
        return 1
    print("Micro (* đang dùng):")
    for name in names:
        print(f"{'*' if name == used else ' '} {name}")
    try:
        permissions.ensure("micro", config.camera.permission_timeout_s)
    except PermissionError as exc:
        print(f"{exc} {permissions.help('micro')}")
        return 1
    print(f"Quyền micro: {permissions.status('micro')}")
    print(f"Hãy nói bình thường trong {SECONDS} giây...")
    try:
        take = Take(RATE, speech.device)
    except Exception as exc:  # PortAudio có kiểu lỗi riêng
        print(f"{BUSY} ({exc})")
        return 1
    try:
        sleep(SECONDS)
    finally:
        audio = take.finish()
    level = loudness(audio)
    voice = voice_probability(audio, speech.vad.model_path)
    print(f"Độ lớn: {level:.0f} dBFS (cần từ {speech.quiet_dbfs:.0f})")
    if voice is not None:
        print(f"Giọng người: {voice:.0%} (cần từ {speech.vad.threshold:.0%})")
    problem = advice(level, voice, [n for n in names if n != used], speech)
    print(problem or "Micro hoạt động tốt.")
    return 1 if problem else 0


def main() -> int:
    """Mã thoát khác 0 khi micro chưa dùng được."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    try:
        return check(load_settings())
    except (SettingsError, PlatformError) as exc:
        logging.error("%s", exc)
        return 1
    except KeyboardInterrupt:
        print("Đã dừng.")
        return 1


if __name__ == "__main__":
    setup_process()
    raise SystemExit(main())
