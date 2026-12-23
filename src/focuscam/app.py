"""Luồng chính giữ HighGUI và phím bấm, phân tích ở luồng riêng."""

import logging
import sqlite3
import time
from collections.abc import Callable
from concurrent.futures import Executor, ThreadPoolExecutor
from contextlib import ExitStack, suppress
from dataclasses import dataclass, field, replace
from pathlib import Path

import cv2

from .activity.states import Activity, ActivityResult
from .alerts.engine import ActivityObserver, AlertEngine, AlertRecord
from .alerts.notifiers import OverlayNotifier
from .analysis import AnalysisResult, FaceAnalysis
from .camera.latest import LatestCamera
from .camera.stream import CameraStream
from .clock import Clock, MonotonicClock
from .detectors.base import Frame
from .errors import code_of, explain
from .files import atomic_write
from .fps import FPSCounter
from .resume import ResumeCard
from .speech.pipeline import Caption, SpeechPipeline
from .storage.journal import ActivityJournal, Return
from .storage.labels import HINT, KEYS, NAMES, TrueLabel
from .storage.recording import AiLabel, Recorder
from .storage.report import (
    describe,
    describe_alerts,
    describe_company,
    export_csv,
    summarize,
)
from .ui.data_screen import DataScreen
from .ui.window import PreviewWindow
from .utils.advisor import ProfileAdvisor
from .utils.profiler import PROCESSING, PROFILER
from .utils.quality import QualityController
from .vision.companion import Companion
from .vision.observer import Context, Observation

logger = logging.getLogger(__name__)
RECORDING = "Đang ghi số đo, không ghi hình hay tiếng. Bấm R để dừng."
NO_LABEL = f"Đang ghi, bấm nhãn: {HINT}"


@dataclass
class FocusCamApp:
    """Nhận camera, giao diện và bộ đo tốc độ từ bên ngoài."""

    camera: CameraStream | LatestCamera
    window: PreviewWindow
    fps: FPSCounter
    clock: Clock = field(default_factory=MonotonicClock)
    analysis: FaceAnalysis | None = None
    journal: ActivityJournal | None = None
    snapshots: Path | None = None  # Chỉ có giá trị khi bật save_snapshots
    alerts: AlertEngine | None = None
    banner: OverlayNotifier | None = None
    observers: list[ActivityObserver] = field(default_factory=list)
    quality: QualityController | None = None
    advisor: ProfileAdvisor | None = None
    recordings: Path | None = None  # Thư mục cho phím R
    speech: SpeechPipeline | None = None
    save_transcripts: bool = False
    ai: Companion | None = None
    resume: ResumeCard | None = None
    data: DataScreen | None = None  # Phím T
    _recorder: Recorder | None = field(default=None, init=False)
    _label: TrueLabel | None = field(default=None, init=False)
    _ai_label: AiLabel | None = field(default=None, init=False)
    _disabled: tuple[str, ...] = field(default=(), init=False)

    def __post_init__(self) -> None:
        if self.alerts is not None:
            self.observers.append(self.alerts)
            self.alerts.on_record = self._save_alert
        if self.resume is not None:
            self.observers.append(self.resume)
            self.resume.on_return = self._save_return
        if self.speech is not None and self.save_transcripts:
            self.speech.on_caption = self._save_caption
        if self.ai is not None:
            self.ai.on_observation = self._save_observation

    def run(self, check_seconds: float | None = None) -> None:
        """Chạy đến khi thoát hoặc hết thời gian kiểm tra nhanh."""
        with ExitStack() as cleanup:
            cleanup.callback(self._finish)
            if self.analysis is not None:
                cleanup.callback(self.analysis.close)
            if self.speech is not None:
                cleanup.callback(self.speech.close)
            if self.ai is not None:
                cleanup.callback(self.ai.close)
            if self.resume is not None:
                cleanup.callback(self.resume.close)
            cleanup.callback(self.window.close)
            cleanup.callback(self.camera.close)
            self.camera.open()
            self.fps.reset()
            if self.speech is not None:
                self.speech.start(self.clock.now())
            end = None if check_seconds is None else self.clock.now() + check_seconds
            with ThreadPoolExecutor(1, "focuscam-analysis") as worker:
                self._preview(end, worker)

    def _preview(self, end: float | None, worker: Executor) -> None:
        paused = False
        # Ảnh luôn đi cùng kết quả của chính nó nên khung mặt không bị lệch.
        ready: tuple[int, Frame, AnalysisResult] | None = None
        frame_id = 0
        while True:
            frame = None if paused else self._read()
            now = self.clock.now()
            rate = None if paused else self.fps.tick(now)
            if self.analysis is not None and frame is not None:
                # Phân tích khung này trong lúc vẽ khung trước.
                frame_id += 1
                job = worker.submit(self._analyze, frame, now, frame_id)
                shown_id, image, result = ready or (frame_id, frame, job.result())
                PROFILER.frame_ids = shown_id, result.frame_id
                key = self._show(image, result, rate, now)
                # Từ đây luồng phân tích đã nghỉ nên đổi trạng thái không cần khóa.
                result = job.result()
                ready = frame_id, frame, result
                with PROFILER.stage("db"):
                    self._record(frame, result, now)
                self._adapt(rate, now)
                if self.speech is not None:
                    with PROFILER.stage("speech"):
                        self.speech.update(result, now)
                if self.ai is not None:
                    with PROFILER.stage("ai"):
                        self.ai.update(frame, result, now, self._context(now))
                self._control(key, now)
            elif self.speech is not None:
                key = self.window.show(frame, rate, mic=self.speech.mic_state)
                if key == "m":
                    self.speech.toggle_mic(now)
            else:
                key = self.window.show(frame, rate)
            if key == "f":
                PROFILER.visible = not PROFILER.visible
            if key == "q":
                return
            if end is not None and now >= end:
                if rate is not None:
                    logger.info("Tốc độ cuối lần kiểm tra: %.1f FPS.", rate)
                else:
                    logger.info("Chưa đủ khung hình để đo FPS.")
                return
            wants_data = key == "t" and self.data is not None
            if key == "p" or (wants_data and not paused):
                paused = not paused
                if paused:
                    ready = None  # Không giữ ảnh khi camera đã tắt
                    self._notify(None, now)
                    self._guard(ActivityJournal.interrupt)
                    self._write(Recorder.gap)
                    if self.speech is not None:
                        self.speech.pause()
                    if self.ai is not None:
                        self.ai.interrupt()
                    self.camera.close()
                else:
                    self.camera.open()
                    if self.speech is not None:
                        self.speech.resume(now)
                    self.fps.reset()
                    PROFILER.reset()  # Bỏ các khung vẽ lúc tạm dừng
                    if self.quality is not None:
                        self.quality.reset()
                    if self.advisor is not None:
                        self.advisor.reset()
            if wants_data and self._show_data(now):
                return

    def _show_data(self, now: float) -> bool:
        """Camera đã tắt. True khi người dùng xóa hết hoặc gỡ, lúc đó app đóng lại."""
        assert self.data is not None
        current = self.journal.session if self.journal is not None else None
        if not self.data.open(current):
            return False
        # Đóng mọi tệp đang ghi rồi mới xóa, và không ghi thêm báo cáo cuối phiên.
        self._stop_recording()
        journal, self.journal = self.journal, None
        if journal is not None:
            with suppress(sqlite3.Error):
                journal.close(now)
        self.data.finish()
        return True

    def _read(self) -> Frame:
        with PROFILER.stage("camera"):
            return self.camera.read()

    def _analyze(self, frame: Frame, now: float, frame_id: int) -> AnalysisResult:
        assert self.analysis is not None
        with PROFILER.stage(PROCESSING):
            return replace(self.analysis.process(frame, now), frame_id=frame_id)

    def _show(
        self, frame: Frame, result: AnalysisResult, rate: float | None, now: float
    ) -> str:
        events = self.journal.recent() if self.journal else ()
        banner = self.banner.text(now) if self.banner else None
        if banner is None and self._recorder is not None:
            name = NAMES[self._label] if self._label else None
            banner = f"{RECORDING} Nhãn: {name}." if name else NO_LABEL
            if name and self.speech is not None:
                banner = f"{banner} {self.speech.voice_text}."
        # Thẻ có chỗ riêng: AlertEngine xóa banner của nó đúng lúc bạn quay lại.
        if self.resume is not None:
            banner = self.resume.text(now) or banner
        return self.window.show(
            frame,
            rate,
            result,
            events=events,
            banner=banner,
            caption=self.speech.caption(now) if self.speech else None,
            mic=self.speech.mic_state if self.speech else None,
            meter=self.speech.meter(now) if self.speech else None,
            ai=self.ai.text(now) if self.ai else None,
        )

    def _context(self, now: float) -> Context:
        if self.speech is None:
            return Context()
        meter = self.speech.meter(now)
        return Context(meter.voice if meter else None, self.speech.heard(now))

    def _control(self, key: str, now: float) -> None:
        if self.analysis is not None and key in ("c", "l", "p", "k"):
            self.analysis.handle_key(key)
        if self.alerts is not None and key == "s":
            self.alerts.snooze(now)
        if self.alerts is not None and key == "d":
            self.alerts.toggle_dnd()
        if key == "r":
            self._toggle_recording()
        if self._recorder is not None and key in KEYS:
            self._label = KEYS[key]
        if self.speech is not None and key == "m":
            self.speech.toggle_mic(now)
        if self.ai is not None and key == "a":
            self.ai.ask()
        if self.ai is not None and key == "c":
            self.ai.interrupt()

    def _toggle_recording(self) -> None:
        if self._recorder is not None:
            self._stop_recording()
        elif self.recordings is not None:
            self._label = None
            try:
                offset = time.time() - self.clock.now()
                self._recorder = Recorder(self.recordings, offset)
            except OSError as exc:
                self._report("Không tạo được tệp ghi", exc)

    def _write(self, action: Callable[[Recorder], None]) -> None:
        if self._recorder is None:
            return
        try:
            action(self._recorder)
        except OSError as exc:
            self._report("Ngừng ghi số đo", exc)
            self._stop_recording()

    def _stop_recording(self) -> None:
        recorder, self._recorder = self._recorder, None
        if recorder is None:
            return
        try:
            recorder.close()
            logger.info("Đã ghi số đo (không có video): %s", recorder.path)
        except OSError as exc:
            logger.error("Tệp ghi %s có thể thiếu phần cuối: %s", recorder.path, exc)

    def _adapt(self, rate: float | None, now: float) -> None:
        if self.quality is None:
            return
        self.quality.update(rate, PROFILER.fps("camera"), now)
        PROFILER.quality = self.quality.label
        if self.advisor is not None:
            self.advisor.update(
                PROFILER.fps("camera"),
                PROFILER.processing_fps(),
                self.quality.reduced,
                now,
            )
        if self.analysis is not None and self.analysis.scene_detector is not None:
            self.analysis.scene_detector.scale = self.quality.scale
            disabled = self.analysis.scene_detector.disabled
            if disabled != self._disabled and self.banner is not None:
                self._disabled = disabled
                self.banner.send(
                    f"MDL-02: không nhận được {', '.join(disabled)}. "
                    "Phần còn lại vẫn chạy, kết quả có thể kém hơn."
                )

    def _report(self, text: str, error: Exception) -> None:
        """Lỗi không dừng ứng dụng: ghi lại và cho người dùng thấy mã."""
        code = code_of(error)
        logger.error("[%s] %s: %s", code, text, error)
        if self.banner is not None:
            self.banner.send(explain(code))

    def _guard(self, action: Callable[[ActivityJournal], object]) -> bool:
        # Lỗi ổ đĩa chỉ dừng nhật ký, không dừng camera.
        if self.journal is None:
            return False
        try:
            return bool(action(self.journal))
        except (sqlite3.Error, OSError) as exc:
            self._report("Ngừng ghi nhật ký", exc)
            self.journal = None
            return False

    def _record(self, frame: Frame, result: AnalysisResult, now: float) -> None:
        voice = self.speech.voice if self.speech is not None else None
        ai, self._ai_label = self._ai_label, None
        self._write(
            lambda recorder: recorder.write(result, now, self._label, voice, ai)
        )
        focus = result.focus
        activity = focus.activity if focus else None
        if focus is None or activity is None or result.baseline is None:
            self._notify(None, now)
            self._guard(ActivityJournal.interrupt)
            return
        # Quá tối thì không cảnh báo gì; nhật ký vẫn ghi Chưa xác định.
        self._notify(None if result.conditions.dark else activity.result, now)
        if self.alerts is not None and self.alerts.paused:
            # Vắng quá lâu: không ghi phiên, camera vẫn chạy để biết khi nào quay lại.
            self._guard(ActivityJournal.interrupt)
            return
        started = self._guard(
            lambda j: j.update(activity.result, focus.score, now, result.others)
        )
        if started and self.snapshots is not None:
            self._snapshot(frame, str(activity.result.activity))

    def _notify(self, result: ActivityResult | None, now: float) -> None:
        for observer in self.observers:
            observer.update(result, now)

    def _save_alert(self, record: AlertRecord) -> None:
        self._guard(lambda j: j.save_alert(record))

    def _save_return(self, back: Return) -> None:
        self._guard(lambda j: j.save_return(back))

    def _save_caption(self, caption: Caption) -> None:
        self._guard(
            lambda j: j.save_transcript(
                caption.ts, "mic", caption.text, caption.confidence
            )
        )

    def _save_observation(
        self, seen: Observation, taken_at: float, rule: Activity | None
    ) -> None:
        self._ai_label = AiLabel(taken_at, seen.activity, seen.confidence)
        if self.ai is not None and self.ai.hears and not self.save_transcripts:
            seen = replace(seen, description="", evidence=())
        self._guard(lambda j: j.save_suggestion(seen, taken_at, rule))

    def _snapshot(self, frame: Frame, activity: str) -> None:
        assert self.snapshots is not None
        path = self.snapshots / f"{time.strftime('%Y%m%d_%H%M%S')}_{activity}.jpg"
        try:
            # cv2.imwrite trên Windows không ghi được vào đường dẫn có dấu.
            saved, data = cv2.imencode(".jpg", frame)
            if saved:
                atomic_write(path, data.tobytes())
        except (OSError, cv2.error):
            saved = False
        if not saved:
            logger.warning("Không lưu được ảnh %s", path)

    def _finish(self) -> None:
        self._stop_recording()
        table = PROFILER.table() if PROFILER.stats() else None  # Chưa có khung nào
        if table:
            logger.info("Hiệu năng (trung bình trượt):\n%s", table)
        journal, self.journal = self.journal, None
        if journal is None:
            return
        try:
            session = journal.close(self.clock.now())
            if table:
                journal.reports_dir.mkdir(parents=True, exist_ok=True)
                path = journal.reports_dir / f"phien_{session}_hieu_nang.txt"
                path.write_text(table + "\n", encoding="utf-8")
            if self.alerts is not None:
                text = describe_alerts(self.alerts.records, self.alerts.labels)
                logger.info("%s", text)
            if not journal.events:
                return
            report = summarize(journal.events)
            logger.info("%s", describe(report, f"phiên #{session}", journal.levels))
            if company := describe_company(journal.company):
                logger.info("%s", company)
            path = export_csv(journal.events, journal.reports_dir, session)
            logger.info("Đã xuất CSV: %s", path)
        except (sqlite3.Error, OSError) as exc:
            logger.error("Không hoàn tất báo cáo phiên: %s", exc)
