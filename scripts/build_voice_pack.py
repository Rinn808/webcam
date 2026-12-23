"""Tạo voice pack bằng TTS, hoặc nghe thử để chọn giọng."""

import argparse
import logging
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.focuscam.alerts.config import load_alerts
from src.focuscam.platform.process import setup_process
from src.focuscam.settings import SettingsError, load_settings
from src.focuscam.voice.builder import build_pack, fingerprint
from src.focuscam.voice.config import VoiceSettings
from src.focuscam.voice.engines import ClipError, load_engine
from src.focuscam.voice.lines import Clip, load_lines, spoken
from src.focuscam.voice.pack import VoicePack
from src.focuscam.voice.polish import polish

SAMPLE = "Ê, <short pause> mắt díp lại rồi kìa. Đứng dậy rửa mặt cái nhé."


def preview(config: VoiceSettings, text: str) -> int:
    """Lưu cùng một câu bằng từng giọng Gemini vào voice_preview."""
    _, base = config.builds["gemini"]
    print(f"Câu thử: {text}")
    pack = VoicePack.load(config.preview_dir)
    made, failed = 0, []
    for name in config.gemini.preview:
        clip, choice = Clip(name, spoken(text), text), replace(base, voice=name)
        mark = fingerprint(clip, choice, config)
        if pack.current(clip, mark):
            print(f"{name}: đã có sẵn")
            continue
        try:
            style = config.gemini.style(name)
            samples, rate = load_engine(choice, config).synthesize(text, style)
            pack.save(clip, polish(samples, rate, config.level_dbfs), rate, mark)
        except (ClipError, ValueError) as exc:
            print(f"{name}: bỏ qua. {exc}")
            failed.append(name)
            continue
        made += 1
        print(f"{name}: xong")
    print(f"Đã tạo {made} giọng mới, nghe các tệp .wav trong {config.preview_dir}")
    print("Ghi tên giọng bạn thích vào engines.gemini.voice trong config/voice.yaml.")
    if failed:
        print(f"Chưa tạo được: {', '.join(failed)}. Chạy lại để thử tiếp.")
    return 1 if failed else 0


def build(config: VoiceSettings, clips: list[Clip]) -> int:
    """Số câu chưa tạo được."""
    name, choice = config.builds["gemini"]
    print("Cần mạng: chỉ các câu nhắc mẫu được gửi tới Google.")
    pack = VoicePack.load(config.root / name)
    count, failed = build_pack(pack, clips, choice, config, load_engine)
    kept = len(clips) - count - len(failed)
    print(f"Đã tạo {count}, giữ nguyên {kept} đoạn ở {pack.folder}")
    if failed:
        print(f"Chưa tạo được {len(failed)} câu, chạy lại để làm tiếp:")
        print("\n".join(f"  {c.id}: {c.text}" for c in failed))
    return len(failed)


def _readable(exc: Exception) -> str:
    if isinstance(exc, ImportError):
        return f"Cài thêm: pip install -r requirements-voice.txt. {exc}."
    return str(exc)


def main() -> int:
    """Chỉ tạo lại câu mới, câu đã sửa hoặc khi đổi giọng."""
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s | %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--preview",
        nargs="?",
        const=SAMPLE,
        metavar="CÂU",
        help="Lưu một câu bằng nhiều giọng Gemini vào voice_preview.",
    )
    args = parser.parse_args()
    try:
        config = load_settings()
        if args.preview:
            return preview(config.voice, args.preview)
        clips = load_lines(r.name for r in load_alerts().rules).clips()
        return 1 if build(config.voice, clips) else 0
    except KeyboardInterrupt:
        print("Đã dừng. Các đoạn đã tạo vẫn được giữ, lần sau chạy tiếp.")
        return 130
    except SettingsError as exc:
        logging.error("%s", exc)
    except Exception as exc:  # SDK có nhiều kiểu lỗi mạng
        logging.error("Không tạo được voice pack: %s", _readable(exc))
    return 1


if __name__ == "__main__":
    setup_process()
    raise SystemExit(main())
