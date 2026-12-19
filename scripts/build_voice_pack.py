"""Tạo voice pack bằng TTS, hoặc nghe thử để chọn giọng."""

import argparse
import logging
import sys
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.focuscam.alerts.config import load_alerts
from src.focuscam.platform.base import PlatformError
from src.focuscam.platform.factory import get_platform_services
from src.focuscam.platform.process import setup_process
from src.focuscam.settings import Settings, SettingsError, load_settings
from src.focuscam.voice.builder import build_pack, fingerprint
from src.focuscam.voice.config import ENGINES, CloneSettings, VoiceSettings
from src.focuscam.voice.engines import ClipError, EngineError, load_engine
from src.focuscam.voice.lines import Clip, load_lines, spoken
from src.focuscam.voice.pack import VoicePack
from src.focuscam.voice.polish import polish

SAMPLE = "Ê, <short pause> mắt díp lại rồi kìa. Đứng dậy rửa mặt cái nhé."


def compare(config: Settings, text: str) -> None:
    """Phát cùng một câu bằng từng engine trong voice.compare."""
    player = get_platform_services(config.platform).player()
    voice = replace(config.voice, clone=CloneSettings(None, False))
    with TemporaryDirectory() as folder:
        pack = VoicePack(Path(folder))
        for i, choice in enumerate(voice.compare, 1):
            name = f"{i}. {choice.engine} · {choice.voice}"
            try:
                engine = load_engine(choice, voice)
                clip = Clip(str(i), spoken(text), text)
                tagged = choice.engine == "gemini"
                samples, rate = engine.synthesize(clip.script if tagged else clip.text)
                pack.save(clip, polish(samples, rate, voice.level_dbfs), rate, "")
                print(name, flush=True)
                player.play(*(pack.find([clip]) or ())).result()
            except Exception as exc:  # Một giọng lỗi vẫn nghe được các giọng còn lại
                print(f"{name}: không tạo được. {exc}")
    print("Ghi engine và voice bạn thích vào config/voice.yaml.")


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


def build(config: VoiceSettings, engine: str, clips: list[Clip]) -> int:
    """Số câu chưa tạo được."""
    name, choice = config.builds[engine]
    if engine in ("gemini", "edge"):
        print(f"{engine} cần mạng: câu nhắc được gửi tới dịch vụ bên ngoài.")
    pack = VoicePack.load(config.root / name)
    count, failed = build_pack(pack, clips, choice, config, load_engine)
    kept = len(clips) - count - len(failed)
    print(f"Đã tạo {count}, giữ nguyên {kept} đoạn ở {pack.folder}")
    if failed:
        print(f"Chưa tạo được {len(failed)} câu, chạy lại để làm tiếp:")
        print("\n".join(f"  {c.id}: {c.text}" for c in failed))
    return len(failed)


def build_or_fall_back(config: VoiceSettings, engine: str, clips: list[Clip]) -> int:
    """Engine chính lỗi thì bảo đảm gói dự phòng vẫn đủ câu."""
    try:
        return 1 if build(config, engine, clips) else 0
    except (EngineError, ImportError) as exc:
        logging.error("%s", _readable(exc))
    print("Các câu đã tạo vẫn được giữ, lần sau chạy tiếp từ đó.")
    if config.fallback and config.fallback != engine:
        print(f"Dùng engine dự phòng {config.fallback}.")
        try:
            build(config, config.fallback, clips)
        except (EngineError, ImportError) as exc:
            logging.error("%s Ứng dụng sẽ dùng giọng hệ thống.", _readable(exc))
    return 1


def _readable(exc: Exception) -> str:
    if isinstance(exc, ImportError):
        return f"Cài thêm: pip install -r requirements-voice.txt. {exc}."
    return str(exc)


def main() -> int:
    """Chỉ tạo lại câu mới, câu đã sửa hoặc khi đổi giọng."""
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s | %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=ENGINES, help="Mặc định theo voice.yaml.")
    listen = parser.add_mutually_exclusive_group()
    listen.add_argument(
        "--preview",
        nargs="?",
        const=SAMPLE,
        metavar="CÂU",
        help="Lưu một câu bằng nhiều giọng Gemini vào voice_preview.",
    )
    listen.add_argument(
        "--compare",
        nargs="?",
        const=SAMPLE,
        metavar="CÂU",
        help="Phát một câu bằng các engine trong voice.compare.",
    )
    args = parser.parse_args()
    try:
        config = load_settings()
        engine = args.engine or config.voice.engine
        if args.compare:
            compare(config, args.compare)
            return 0
        if args.preview:
            if engine != "gemini":
                parser.error("--preview chỉ dùng với --engine gemini")
            return preview(config.voice, args.preview)
        clips = load_lines(r.name for r in load_alerts().rules).clips()
        return build_or_fall_back(config.voice, engine, clips)
    except KeyboardInterrupt:
        print("Đã dừng. Các đoạn đã tạo vẫn được giữ, lần sau chạy tiếp.")
        return 130
    except (SettingsError, PlatformError) as exc:
        logging.error("%s", exc)
    except Exception as exc:  # Mỗi engine có kiểu lỗi mạng và model riêng
        logging.error("Không tạo được voice pack: %s", _readable(exc))
    return 1


if __name__ == "__main__":
    setup_process()
    raise SystemExit(main())
