"""Ghép micro, môi và bộ nhận dạng thành phụ đề."""

import logging
from collections import deque
from collections.abc import Callable
from concurrent.futures import BrokenExecutor, Future
from dataclasses import dataclass
from math import exp
from typing import Any

from numpy.typing import NDArray

from ..analysis import AnalysisResult
from ..behavior.states import BehaviorState
from ..lipread.commands import LipCommands
from ..lipread.features import LipFrame, LipVector, motion, resample
from ..lipread.reader import LipWord
from .config import SpeechSettings
from .microphone import SILENCE, Microphone, MicState
from .mode_selector import Mode, select_mode
from .segmenter import Segment, Segmenter
from .transcriber import Transcript
from .vad import VoiceMeter
from .worker import Worker

logger = logging.getLogger(__name__)
MAX_PENDING = 3  # Máy không theo kịp thì bỏ câu mới thay vì trễ dần
LISTENING = "[mic] đang nghe…"


@dataclass(frozen=True)
class Caption:
    """Một câu hoặc một từ đã nhận ra, ts là lúc bắt đầu nói."""

    mode: Mode
    text: str
    confidence: float
    ts: float

    @property
    def label(self) -> str:
        """Dòng phụ đề có nhãn nguồn."""
        source = f" {self.confidence:.0%}" if self.mode is Mode.LIPS else ""
        return f"[{self.mode}{source}] {self.text}"


class SpeechPipeline:
    """Gọi từ luồng chính sau mỗi khung; không bước nào chờ nhận dạng."""

    def __init__(
        self,
        config: SpeechSettings,
        mic: Microphone,
        voice: Worker[Transcript],
        lips: Worker[LipWord | None] | None,
        commands: LipCommands | None,
        meter: VoiceMeter | None = None,
    ) -> None:
        self._config = config
        self._mic = mic
        self._workers = {Mode.MIC: voice, Mode.LIPS: lips}
        self._commands = commands
        self._meter = meter
        word = config.lips
        self._voice = Segmenter(
            config.pre_roll_s, config.hold_s, config.min_s, config.max_s
        )
        self._words = Segmenter(word.pad_s, word.hold_s, word.min_s, word.max_s)
        self._frames: deque[LipFrame] = deque()
        self._pending: list[tuple[Mode, float, Future[Any]]] = []
        self._ambient = SILENCE
        self._last: float | None = None
        self._text: str | None = None
        self._until = 0.0
        self._key = ""
        self._resume_mic = False
        self.on_caption: Callable[[Caption], None] | None = None

    @property
    def mic_state(self) -> MicState:
        """Biểu tượng micro trên thanh tiêu đề."""
        return self._mic.state

    @property
    def voice(self) -> float | None:
        """Xác suất có giọng người ngay lúc này; None khi mic tắt."""
        return self._meter.value if self._meter is not None else None

    @property
    def voice_text(self) -> str:
        """Để người dùng thấy mic có thu được giọng hay không khi đang ghi."""
        if not self._mic.on:
            return "Mic tắt, bấm M"
        if self.voice is None:
            return "Chưa đo được giọng"
        return "Có giọng" if self.voice >= self._config.vad.threshold else "Không giọng"

    def start(self, now: float) -> None:
        """Nạp bộ đọc môi, bật micro nếu cấu hình yêu cầu."""
        self._load(Mode.LIPS, now)
        if self._config.mic_on_start:
            self.toggle_mic(now)

    def toggle_mic(self, now: float) -> None:
        """Phím M."""
        self._voice.reset()
        if self._meter is not None:
            self._meter.reset()
        if self._mic.state in (MicState.ON, MicState.OPENING):
            self._mic.close()
            return
        self._load(Mode.MIC, now)
        self._ambient = SILENCE
        self._mic.open()

    def _load(self, mode: Mode, now: float) -> None:
        worker = self._workers[mode]
        loading = worker.start() if worker is not None else None
        if loading is not None:
            self._pending.append((mode, now, loading))

    def update(self, result: AnalysisResult, now: float) -> None:
        """Nhận số đo của khung vừa phân tích."""
        ready = result.baseline is not None and result.focus is not None
        talking = (
            ready
            and result.focus is not None
            and result.focus.result.state == BehaviorState.TALKING
        )
        if self._meter is not None:
            self._meter.update(now)
        self._listen(talking, now)
        self._read_lips(result.lips if ready else None, now)
        self._collect(now)
        self._last = now

    def _listen(self, talking: bool, now: float) -> None:
        if not self._mic.on:
            self._voice.reset()
            return
        level = self._mic.level(now - self._config.level_s, now)
        if not talking and self._last is not None:
            weight = exp(-(now - self._last) / self._config.ambient_s)
            self._ambient = weight * self._ambient + (1 - weight) * level
        mode = select_mode(True, level, self._ambient, self._config)
        # Nhãn TALKING tắt trễ vài giây, nên chốt câu theo cả độ lớn âm thanh.
        segment = self._voice.update(talking and mode is Mode.MIC, now)
        if segment is None:
            return
        audio = self._mic.read(segment.start, segment.end)
        self._submit(Mode.MIC, segment.start, audio, now)

    def _submit(self, mode: Mode, ts: float, item: NDArray[Any], now: float) -> None:
        worker = self._workers[mode]
        if worker is None:
            return
        if sum(m is mode for m, _, _ in self._pending) >= MAX_PENDING:
            logger.warning("Nhận dạng [%s] không theo kịp, bỏ một đoạn.", mode)
            return
        try:
            self._pending.append((mode, ts, worker.submit(item)))
        except BrokenExecutor as exc:  # Tiến trình con đã chết
            self._fail(mode, exc, now)

    def _read_lips(self, vector: LipVector | None, now: float) -> None:
        lips = self._config.lips
        if vector is None:
            self._words.reset()
            self._frames.clear()
            return
        self._frames.append(LipFrame(now, vector))
        oldest = now - lips.max_s - lips.pad_s - lips.hold_s
        while self._frames[0].time < oldest:
            self._frames.popleft()
        moving = motion(self._frames, lips.motion_window_s) >= lips.motion_speed
        segment = self._words.update(moving, now)
        # Đoạn bị cắt là câu dài, không phải một từ trong bộ từ cố định.
        if segment is None or segment.cut or self._heard(segment):
            return
        frames = [f for f in self._frames if segment.start <= f.time <= segment.end]
        self._submit(Mode.LIPS, segment.start, resample(frames, lips.frames), now)

    def _heard(self, segment: Segment) -> bool:
        on = self._mic.on
        level = self._mic.level(segment.start, segment.end) if on else SILENCE
        return select_mode(on, level, self._ambient, self._config) is Mode.MIC

    def _collect(self, now: float) -> None:
        for job in [j for j in self._pending if j[2].done()]:
            if job not in self._pending:
                continue  # _fail đã bỏ các đoạn cùng chế độ
            self._pending.remove(job)
            mode, ts, future = job
            try:
                found = future.result()
            except Exception as exc:  # Lỗi của tiến trình nền không được dừng camera
                self._fail(mode, exc, now)
                continue
            if found is not None:  # None: nạp model xong hoặc từ bị từ chối
                self._accept(Caption(mode, found.text, found.confidence, ts), now)

    def _accept(self, caption: Caption, now: float) -> None:
        if caption.mode is Mode.MIC:
            if caption.text and caption.confidence >= self._config.min_confidence:
                self._emit(caption, now)
            return
        self._emit(caption, now)
        if self._commands is not None:
            self._key = self._commands.key(caption.text, now)

    def _fail(self, mode: Mode, exc: Exception, now: float) -> None:
        logger.error("Dừng nhận dạng [%s]: %s", mode, exc)
        worker = self._workers[mode]
        if worker is not None:
            worker.close()
        if mode is Mode.MIC:
            self._mic.close()
        else:
            self._workers[mode] = None
        self._pending = [j for j in self._pending if j[0] is not mode]
        self._show(f"[{mode}] gặp lỗi, đã tắt. Xem chi tiết ở Terminal.", now)

    def _show(self, text: str, now: float) -> None:
        self._text, self._until = text, now + self._config.caption_s

    def _emit(self, caption: Caption, now: float) -> None:
        self._show(caption.label, now)
        if self.on_caption is not None:
            self.on_caption(caption)

    def caption(self, now: float) -> str | None:
        """Dòng phụ đề đang hiện, tự ẩn sau caption_s giây."""
        if now < self._until:
            return self._text
        return LISTENING if self._voice.active else None

    def take_key(self) -> str:
        """Phím tương ứng lệnh môi vừa nhận, mỗi lệnh trả đúng một lần."""
        key, self._key = self._key, ""
        return key

    def pause(self) -> None:
        """Tạm dừng thì tắt cả micro."""
        self._resume_mic = self._mic.state in (MicState.ON, MicState.OPENING)
        self._mic.close()
        self._voice.reset()
        if self._meter is not None:
            self._meter.reset()
        self._words.reset()
        self._frames.clear()
        self._last = None

    def resume(self, now: float) -> None:
        """Bật lại micro nếu trước lúc tạm dừng đang bật."""
        if self._resume_mic:
            self.toggle_mic(now)

    def close(self) -> None:
        """Nhả micro và dừng tiến trình nhận dạng."""
        self._mic.close()
        for worker in self._workers.values():
            if worker is not None:
                worker.close()
