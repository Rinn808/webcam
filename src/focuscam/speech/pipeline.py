"""Ghép micro, bộ nhận giọng và bộ nhận dạng thành phụ đề."""

import logging
from collections.abc import Callable
from concurrent.futures import BrokenExecutor, Future
from dataclasses import dataclass
from typing import Any, NamedTuple

from ..analysis import AnalysisResult
from ..behavior.states import BehaviorState
from ..errors import explain
from .config import SpeechSettings
from .microphone import METER_BARS, Audio, MicMeter, Microphone, MicState
from .segmenter import Segmenter
from .transcriber import Transcript
from .vad import VoiceMeter
from .worker import Worker

logger = logging.getLogger(__name__)
MAX_PENDING = 3  # Máy không theo kịp thì bỏ câu mới thay vì trễ dần
LISTENING = "[mic] đang nghe…"
NO_VAD = explain("MDL-03")
CAPTIONS_OFF = "Phụ đề gặp lỗi, đã tắt. Tắt và bật lại mic để thử lại."


class Job(NamedTuple):
    """Một đoạn đang chờ nhận dạng."""

    ts: float
    future: Future[Any]
    bonus: float = 0.0  # Điểm cộng khi so với min_confidence


@dataclass(frozen=True)
class Caption:
    """Một câu đã nhận ra, ts là lúc bắt đầu nói."""

    text: str
    confidence: float
    ts: float


class SpeechPipeline:
    """Gọi từ luồng chính sau mỗi khung; không bước nào chờ nhận dạng."""

    def __init__(
        self,
        config: SpeechSettings,
        mic: Microphone,
        captions: Worker[Transcript] | None,  # None: mic chỉ dùng để nhận giọng
        meter: VoiceMeter | None = None,
    ) -> None:
        self._config = config
        self._mic = mic
        self._captions = captions
        self._ready = False  # Bộ nhận dạng đã được khởi động và chưa hỏng
        self._meter = meter
        self._voice = Segmenter(
            config.pre_roll_s, config.hold_s, config.min_s, config.max_s
        )
        self._pending: list[Job] = []
        self._text: str | None = None
        self._said: Caption | None = None
        self._until = 0.0
        self._paused = False
        self._resume_mic = False
        self._talked = False  # Đoạn đang mở có nhãn TALKING
        self._warned = False
        self.speaking: Callable[[], bool] = lambda: False  # App đang đọc câu nhắc
        self.on_caption: Callable[[Caption], None] | None = None

    @property
    def mic_state(self) -> MicState:
        """Biểu tượng micro trên thanh tiêu đề."""
        if self._paused and self._resume_mic:
            return MicState.WAITING
        return self._mic.state

    def meter(self, now: float) -> MicMeter | None:
        """Vạch âm lượng từ quiet_dbfs đến 0 dBFS; None khi mic không bật."""
        if not self._mic.on:
            return None
        bars = round(METER_BARS * (1 - self._level(now) / self._config.quiet_dbfs))
        return MicMeter(min(METER_BARS, max(0, bars)), self._voiced)

    def _level(self, now: float) -> float:
        return self._mic.level(now - self._config.level_s, now)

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
        return "Có giọng" if self._voiced else "Không giọng"

    @property
    def _voiced(self) -> bool:
        return self.voice is not None and self.voice >= self._config.vad.threshold

    def start(self, now: float) -> None:
        """Bật micro nếu cấu hình yêu cầu."""
        if self._config.mic_on_start:
            self.toggle_mic(now)

    def toggle_mic(self, now: float) -> None:
        """Phím M; lúc tạm dừng thì chỉ hẹn cho lần chạy lại."""
        if self._paused:
            self._resume_mic = not self._resume_mic
            return
        self._voice.reset()
        if self._meter is not None:
            self._meter.reset()
        if self._mic.state in (MicState.ON, MicState.OPENING):
            self._mic.close()
            return
        if self._captions is not None:
            loading = self._captions.start()
            if loading is not None:
                self._pending.append(Job(now, loading))
            self._ready = True
        self._mic.open()

    def update(self, result: AnalysisResult, now: float) -> None:
        """Nhận số đo của khung vừa phân tích."""
        talking = (
            result.baseline is not None
            and result.focus is not None
            and result.focus.result.state == BehaviorState.TALKING
        )
        self._mic.check(now)
        if self._meter is not None:
            self._meter.update(now)
            if self._ready and self._meter.failed and not self._warned:
                self._warned = True
                self._show(NO_VAD, now)
        self._listen(talking, now)
        self._collect(now)

    def _listen(self, talking: bool, now: float) -> None:
        if not (self._mic.on and self._ready):
            self._voice.reset()
            return
        speaking = self.speaking()
        # Nhãn TALKING tắt trễ vài giây, nên chốt câu theo cả độ lớn âm thanh.
        heard = self._level(now) >= self._config.quiet_dbfs
        active = heard and not speaking and self._triggered(talking)
        segment = self._voice.update(active, now, stop=speaking)
        if speaking:
            self._voice.skip_before(now)
        talked = self._talked or talking
        self._talked = talked and self._voice.active
        if segment is None:
            return
        audio = self._mic.read(segment.start, segment.end)
        bonus = self._config.talking_bonus if talked else 0.0
        self._submit(segment.start, audio, bonus, now)

    def _triggered(self, talking: bool) -> bool:
        trigger = self._config.trigger
        if trigger == "talking" or self._meter is None or self._meter.failed:
            return talking
        return self._voiced and (talking or trigger == "vad")

    def _submit(self, ts: float, audio: Audio, bonus: float, now: float) -> None:
        assert self._captions is not None
        if len(self._pending) >= MAX_PENDING:
            logger.warning("Phụ đề không theo kịp, bỏ một câu.")
            return
        try:
            self._pending.append(Job(ts, self._captions.submit(audio), bonus))
        except BrokenExecutor as exc:  # Tiến trình con đã chết
            self._fail(exc, now)

    def _collect(self, now: float) -> None:
        for job in [j for j in self._pending if j.future.done()]:
            if job not in self._pending:
                continue  # _fail đã bỏ mọi đoạn
            self._pending.remove(job)
            try:
                found = job.future.result()
            except Exception as exc:  # Lỗi của tiến trình nền không được dừng camera
                self._fail(exc, now)
                continue
            if found is None or not found.text:  # None: nạp model xong
                continue
            if found.confidence + job.bonus >= self._config.min_confidence:
                self._emit(Caption(found.text, found.confidence, job.ts), now)

    def _fail(self, exc: Exception, now: float) -> None:
        """Chỉ tắt phụ đề; mic vẫn chạy để nhận giọng."""
        logger.error("Dừng phụ đề: %s", exc)
        self._ready = False
        if self._captions is not None:
            self._captions.close()
        self._pending.clear()
        self._voice.reset()
        self._show(CAPTIONS_OFF, now)

    def _show(self, text: str, now: float) -> None:
        self._text, self._until = text, now + self._config.caption_s

    def _emit(self, caption: Caption, now: float) -> None:
        self._show(f"[mic] {caption.text}", now)
        self._said = caption
        if self.on_caption is not None:
            self.on_caption(caption)

    def caption(self, now: float) -> str | None:
        """Dòng phụ đề đang hiện, tự ẩn sau caption_s giây."""
        if now < self._until:
            return self._text
        if self._mic.problem is not None:
            return self._mic.problem
        return LISTENING if self._voice.active else None

    def heard(self, now: float) -> str | None:
        """Câu micro vừa nghe, chỉ trong lúc phụ đề còn hiện."""
        return self._said.text if self._said and now < self._until else None

    def pause(self) -> None:
        """Tạm dừng thì tắt cả micro."""
        self._paused = True
        self._resume_mic = self._mic.state in (MicState.ON, MicState.OPENING)
        if self._resume_mic:  # Mic đang lỗi thì giữ lý do trên màn hình
            self._mic.close()
        self._voice.reset()
        if self._meter is not None:
            self._meter.reset()

    def resume(self, now: float) -> None:
        """Bật lại micro nếu trước lúc tạm dừng đang bật, hoặc đã hẹn bằng phím M."""
        self._paused = False
        if self._resume_mic:
            self.toggle_mic(now)

    def close(self) -> None:
        """Nhả micro và dừng tiến trình nhận dạng."""
        self._mic.close()
        if self._captions is not None:
            self._captions.close()
