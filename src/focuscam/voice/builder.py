"""Tạo các đoạn còn thiếu hoặc đã đổi của một voice pack."""

from collections.abc import Callable, Sequence
from hashlib import sha256

from .config import VoiceChoice, VoiceSettings
from .engines import BaseTTSEngine, ClipError, EngineError
from .lines import Clip
from .pack import VoicePack
from .polish import polish

MAX_FAILURES = 3  # Chừng này câu hỏng liên tiếp thì coi như mất mạng


def _direction(clip: Clip, choice: VoiceChoice, config: VoiceSettings) -> list[str]:
    """Lời và style. Chỉ gemini hiểu thẻ như <laugh>, engine khác sẽ đọc to lên."""
    if choice.engine == "gemini":
        return [clip.script or clip.text, config.gemini.style(clip.id)]
    return [clip.text]


def fingerprint(clip: Clip, choice: VoiceChoice, config: VoiceSettings) -> str:
    """Đổi chữ, engine, giọng, model, style, mẫu giọng hay âm lượng đều ra mã mới."""
    text, *style = _direction(clip, choice, config)
    if choice.engine == "gemini":
        style.append(config.gemini.model)
    sample = config.clone.sample
    voice = sha256(sample.read_bytes() if sample else b"").hexdigest()
    key = (text, choice, config.level_dbfs, voice, *style)
    return sha256(repr(key).encode("utf-8")).hexdigest()


def build_pack(
    pack: VoicePack,
    clips: Sequence[Clip],
    choice: VoiceChoice,
    config: VoiceSettings,
    load: Callable[[VoiceChoice, VoiceSettings], BaseTTSEngine],
    report: Callable[[str], None] = print,
) -> tuple[int, list[Clip]]:
    """Số đoạn đã tạo và các đoạn lỗi; không nạp engine khi mọi đoạn vẫn đúng."""
    for name in pack.prune(clips):
        report(f"Đã xóa {name}, câu không còn trong danh sách")
    marks = {c: fingerprint(c, choice, config) for c in clips}
    todo = [c for c in clips if not pack.current(c, marks[c])]
    if not todo:
        return 0, []
    engine = load(choice, config)
    cloned = choice.engine == "vieneu" and config.clone.sample
    failed: list[Clip] = []
    streak = 0
    for i, clip in enumerate(todo, 1):
        step = f"[{i}/{len(todo)}] {clip.id}"
        try:
            samples, rate = engine.synthesize(*_direction(clip, choice, config))
            audio = polish(samples, rate, config.level_dbfs)
        except (ClipError, ValueError) as exc:  # ValueError: không nghe thấy tiếng
            report(f"{step}: bỏ qua. {exc}")
            failed.append(clip)
            streak += 1
            if streak == MAX_FAILURES:
                raise EngineError(f"{streak} câu liền nhau đều lỗi. {exc}") from exc
            continue
        streak = 0
        pack.source = choice.engine
        pack.voice = "nhân bản, chủ giọng đã đồng ý" if cloned else choice.voice
        pack.license = engine.license
        pack.save(clip, audio, rate, marks[clip])
        report(f"{step}: {clip.text}")
    return len(todo) - len(failed), failed
