"""Phụ đề từ đầu đến cuối với micro và tiến trình nhận dạng giả."""

from concurrent.futures import Future
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from conftest import FakePermissions

from focuscam.analysis import AnalysisResult
from focuscam.app import FocusCamApp
from focuscam.behavior.states import BehaviorState as S
from focuscam.fps import FPSCounter
from focuscam.model import ModelError
from focuscam.platform import macos
from focuscam.platform.base import Access
from focuscam.platform.macos import MacPermissions
from focuscam.platform.windows import WindowsPermissions
from focuscam.speech.microphone import (
    BUSY,
    LOST,
    NO_DEVICE,
    NO_LIBRARY,
    RATE,
    MicMeter,
    Microphone,
    MicState,
)
from focuscam.speech.pipeline import (
    CAPTIONS_OFF,
    LISTENING,
    NO_VAD,
    Caption,
    SpeechPipeline,
)
from focuscam.speech.transcriber import Transcript
from focuscam.speech.vad import VoiceMeter
from focuscam.storage.journal import ActivityJournal
from focuscam.ui.metrics import SIDEBAR
from focuscam.ui.overlay import Overlay, _wrap
from focuscam.ui.style import font


class FakeWorker:
    """Trả kết quả ngay và giữ lại dữ liệu đã nhận."""

    def __init__(self, reply) -> None:
        self.reply = reply
        self.items = []
        self.closed = 0
        self._running = False

    def start(self):
        if self._running:
            return None
        self._running = True
        done = Future()
        done.set_result(None)
        return done

    def submit(self, item):
        self.items.append(item)
        answer = Future()
        if isinstance(self.reply, Exception):
            answer.set_exception(self.reply)
        elif self.reply is not ...:
            answer.set_result(self.reply)
        return answer

    def close(self) -> None:
        self.closed += 1
        self._running = False


class FakeMic(Microphone):
    """Mở ngay, không đụng đến thiết bị."""

    def open(self) -> None:
        self.problem = None
        self._last = self._clock.now()
        self.state = MicState.ON


class Rig:
    """Đưa từng khung 30 FPS vào pipeline."""

    def __init__(self, config, clock, heard=None, vad=None, captions=True) -> None:
        self.clock = clock
        self.mic = FakeMic(config.speech, clock, FakePermissions(), 1)
        self.voice = FakeWorker(heard)
        meter = VoiceMeter(self.mic, vad) if vad else None
        self.pipe = SpeechPipeline(
            config.speech, self.mic, self.voice if captions else None, meter
        )
        self.captions: list[Caption] = []
        self.pipe.on_caption = self.captions.append
        self.pipe.start(clock.now())

    def run(self, seconds, talking=False, volume=0.0005) -> None:
        """volume là biên độ âm thanh."""
        rng = np.random.default_rng(0)
        for _ in range(round(seconds * 30)):
            now = self.clock.advance(1 / 30)
            noise = rng.normal(size=RATE // 30).astype(np.float32)
            self.mic.push(noise * volume, now)
            state = S.TALKING if talking else S.FOCUSED
            focus = SimpleNamespace(result=SimpleNamespace(state=state))
            self.pipe.update(SimpleNamespace(baseline=1, focus=focus), now)


def test_sentence_from_mic(config, clock) -> None:
    """Câu chốt theo âm thanh, có phần đầu trước khi nhãn kịp bật, rồi tự ẩn."""
    rig = Rig(config, clock, Transcript("xin chào", 0.8))
    rig.pipe.toggle_mic(clock.now())
    rig.run(3)
    rig.run(1, volume=0.05)  # Đã nói nhưng nhãn TALKING chưa bật
    rig.run(1, talking=True, volume=0.05)
    assert rig.pipe.caption(clock.now()) == LISTENING
    rig.run(1.5, talking=True)  # Đã im nhưng nhãn chưa tắt
    assert [c.text for c in rig.captions] == ["xin chào"]
    (audio,) = rig.voice.items
    assert 2.3 < len(audio) / RATE < 3.2
    assert np.abs(audio[-RATE // 2 - RATE :]).max() > 0.05
    assert rig.pipe.caption(clock.now()) == "[mic] xin chào"
    assert rig.pipe.caption(clock.now() + config.speech.caption_s) is None


def test_mic_ignores_silence_and_doubtful_text(config, clock) -> None:
    """Không gửi khi nói không thành tiếng, không hiện câu thiếu tin cậy."""
    rig = Rig(config, clock, Transcript("nhiễu", 0.1))
    rig.run(3, talking=True, volume=0.05)
    assert rig.voice.items == []  # Micro đang tắt
    rig.pipe.toggle_mic(clock.now())
    rig.run(3, talking=True)
    assert rig.voice.items == []
    rig.run(1, talking=True, volume=0.05)
    rig.run(2)
    assert len(rig.voice.items) == 1 and rig.captions == []


def test_failures_stay_inside_captions(config, clock) -> None:
    """Phụ đề hỏng thì mic vẫn chạy để nhận giọng, bật lại mic thì nạp lại."""
    rig = Rig(config, clock, RuntimeError("hết bộ nhớ"))
    rig.pipe.toggle_mic(clock.now())
    rig.run(1, talking=True, volume=0.05)
    rig.run(2)
    assert rig.voice.closed == 1 and rig.pipe.mic_state is MicState.ON
    assert rig.pipe.caption(clock.now()) == CAPTIONS_OFF
    rig.voice.reply = Transcript("ổn", 0.9)
    rig.pipe.toggle_mic(clock.now())
    rig.pipe.toggle_mic(clock.now())
    rig.run(1, talking=True, volume=0.05)
    rig.run(2)
    assert rig.captions[-1].text == "ổn"


def test_slow_recognizer_drops_instead_of_queueing(config, clock, caplog) -> None:
    """Chỉ giữ ba câu chờ để phụ đề không trễ dần."""
    rig = Rig(config, clock, ...)
    rig.pipe.toggle_mic(clock.now())
    for _ in range(5):
        rig.run(1, talking=True, volume=0.05)
        rig.run(1.5)
    assert len(rig.voice.items) == 3 and "không theo kịp" in caplog.text


def test_pause_silences_mic(config, clock) -> None:
    """Tạm dừng tắt mic, chạy tiếp thì chỉ bật lại nếu trước đó đang bật."""
    rig = Rig(config, clock)
    rig.pipe.pause()
    rig.pipe.resume(0)
    assert rig.pipe.mic_state is MicState.OFF
    rig.pipe.toggle_mic(0)
    rig.pipe.pause()
    assert rig.mic.state is MicState.OFF
    assert rig.pipe.mic_state is MicState.WAITING
    rig.pipe.resume(0)
    assert rig.pipe.mic_state is MicState.ON
    rig.pipe.close()
    assert rig.pipe.mic_state is MicState.OFF
    assert rig.voice.closed == 1


@pytest.mark.parametrize(
    ("on", "presses", "shown", "after"),
    [
        (False, 1, MicState.WAITING, MicState.ON),
        (True, 1, MicState.OFF, MicState.OFF),
        (False, 2, MicState.OFF, MicState.OFF),
        (True, 2, MicState.WAITING, MicState.ON),
    ],
)
def test_mic_key_while_paused(config, clock, on, presses, shown, after) -> None:
    """M lúc tạm dừng chỉ hẹn trạng thái, thiết bị vẫn tắt đến khi chạy lại."""
    rig = Rig(config, clock)
    if on:
        rig.pipe.toggle_mic(0)
    rig.pipe.pause()
    for _ in range(presses):
        rig.pipe.toggle_mic(0)
        assert rig.mic.state is MicState.OFF
    assert rig.pipe.mic_state is shown
    rig.pipe.resume(0)
    assert rig.pipe.mic_state is after


def test_app_passes_mic_key_while_paused(config, clock) -> None:
    speech = Mock(spec=SpeechPipeline, mic_state=MicState.OFF)
    window = Mock()
    window.show.side_effect = ["p", "m", "p", "q"]
    camera = Mock()
    camera.read.return_value = np.zeros((20, 30, 3), np.uint8)
    FocusCamApp(camera, window, FPSCounter(3), clock, speech=speech).run()
    names = [c[0] for c in speech.method_calls]
    assert names == ["start", "pause", "toggle_mic", "resume", "close"]


@pytest.mark.parametrize(
    ("volume", "bars"), [(None, 0), (0.0005, 0), (0.0562, 3), (1.0, 6)]
)
def test_meter_bars(config, clock, volume, bars) -> None:
    """Từ quiet_dbfs (0 vạch) đến 0 dBFS (đủ 6 vạch); 0.0562 là -25 dBFS."""
    rig = Rig(config, clock)
    assert rig.pipe.meter(clock.now()) is None
    rig.pipe.toggle_mic(clock.now())
    if volume is not None:
        rig.mic.push(np.full(RATE, volume, np.float32), clock.now())
    assert rig.pipe.meter(clock.now()) == MicMeter(bars, voice=False)


def test_mic_error_stays_until_pressed_again(config, clock) -> None:
    rig = Rig(config, clock)
    rig.mic.state, rig.mic.problem = MicState.ERROR, NO_DEVICE
    rig.run(config.speech.caption_s + 1)
    assert rig.pipe.caption(clock.now()) == NO_DEVICE
    rig.pipe.pause()
    rig.pipe.resume(clock.now())
    assert rig.pipe.caption(clock.now()) == NO_DEVICE
    rig.pipe.toggle_mic(clock.now())
    assert rig.pipe.caption(clock.now()) is None


def test_heard_is_the_fresh_mic_sentence(config, clock) -> None:
    """AI chỉ được nghe câu mic đang hiện, không nghe câu cũ."""
    pipe = Rig(config, clock).pipe
    assert pipe.heard(0) is None
    pipe._emit(Caption("xin chào", 0.9, 0), 0)
    assert pipe.heard(1) == "xin chào"
    assert pipe.heard(config.speech.caption_s) is None


@pytest.mark.parametrize("save", [False, True])
def test_app_keys_and_transcripts(config, clock, tmp_path, save) -> None:
    """Phím M và tạm dừng đi qua app; văn bản chỉ lưu khi được bật."""
    cfg = replace(config.journal, path=tmp_path / "log.sqlite", reports_dir=tmp_path)
    journal = ActivityJournal(cfg, clock, config.activity.level_labels)
    speech = Mock(spec=SpeechPipeline, mic_state=MicState.ON, on_caption=None)
    speech.caption.return_value = "[mic] chào"
    speech.meter.return_value = MicMeter(2, True)
    camera, window, analysis = Mock(), Mock(), Mock()
    analysis.process.return_value = AnalysisResult(None, None, 0, False, False, False)
    camera.read.return_value = np.zeros((20, 30, 3), np.uint8)
    window.show.side_effect = ["m", "p", "p", "q"]
    FocusCamApp(
        camera,
        window,
        FPSCounter(3),
        clock,
        analysis,
        journal=journal,
        speech=speech,
        save_transcripts=save,
    ).run()
    speech.toggle_mic.assert_called_once()
    speech.pause.assert_called_once()
    speech.resume.assert_called_once()
    speech.close.assert_called_once()
    paused = [c for c in window.show.call_args_list if c.args[0] is None]
    assert paused and all(c.kwargs == {"mic": MicState.ON} for c in paused)
    first = window.show.call_args_list[0].kwargs
    assert (first["caption"], first["meter"]) == ("[mic] chào", MicMeter(2, True))
    assert (speech.on_caption is not None) is save


def test_transcript_row(config, clock, tmp_path) -> None:
    """Một dòng có thời gian thật, chế độ, văn bản và độ tin cậy."""
    cfg = replace(config.journal, path=tmp_path / "log.sqlite", reports_dir=tmp_path)
    journal = ActivityJournal(
        cfg, clock, config.activity.level_labels, wall=lambda: 1000.0
    )
    journal.save_transcript(5.0, "mic", "xin chào", 0.8)
    row = journal._db.execute("SELECT * FROM transcripts").fetchone()
    assert row == (journal.session, 1005.0, "mic", "xin chào", 0.8)


def test_overlay_caption_and_mic(config) -> None:
    """Phụ đề ở cạnh dưới video, biểu tượng mic đổi theo trạng thái."""
    overlay = Overlay(config.preview, config.overlay)
    frame = np.zeros((360, 640, 3), np.uint8)
    plain = overlay.render(frame, 20.0, mic=MicState.OFF).copy()
    on = overlay.render(frame, 20.0, mic=MicState.ON).copy()
    paused = overlay.render(None, None).copy()
    assert not np.array_equal(paused, overlay.render(None, None, mic=MicState.OFF))
    assert np.array_equal(paused, overlay.render(None, None))
    rows = np.flatnonzero((plain != on).any(axis=(1, 2)))
    assert rows.max() < 60
    views = [
        overlay.render(frame, 20.0, mic=MicState.ON, meter=meter)[:60].tobytes()
        for meter in (None, MicMeter(0, False), MicMeter(4, False), MicMeter(4, True))
    ]
    assert len(set(views)) == 4
    short = overlay.render(frame, 20.0, None, (), None, "[mic] chào").copy()
    long = overlay.render(frame, 20.0, None, (), None, "[mic] " + "chào " * 80)
    for view in (short, long):
        rows = np.flatnonzero((view[60:] != plain[60:]).any(axis=(1, 2))) + 60
        assert rows.min() > 60 + config.preview.height - 100


@pytest.mark.parametrize(
    "app", [None, "IntelliJ IDEA Community Edition", "Visual Studio Code - Insiders"]
)
def test_mic_messages_fit_on_screen(config, monkeypatch, app) -> None:
    """Phụ đề hai dòng giữ phần cuối, nên câu quá dài sẽ mất chính lý do lỗi."""
    monkeypatch.setattr(macos, "_host", lambda: app)
    monkeypatch.setattr(MacPermissions, "status", lambda self, device: Access.DENIED)
    permissions = MacPermissions()
    with pytest.raises(PermissionError) as error:
        permissions.ensure("micro", 1)
    denied = f"{error.value} {permissions.help('micro')}"
    Overlay(config.preview, config.overlay)
    windows = WindowsPermissions().help("micro")
    for text in (denied, windows, LOST, NO_DEVICE, NO_LIBRARY, BUSY, NO_VAD):
        blank = {c for c in text if font(21, True).getmask(c).getbbox() is None}
        assert blank <= {" "}, text  # Ví dụ phông này không có mũi tên
        lines = _wrap(text, config.preview.width - SIDEBAR - 84)
        assert not lines[0].startswith("…"), text


def test_mic_measures_voice_without_captions(config, clock) -> None:
    """Mặc định không cài Whisper: mic vẫn cho biết có giọng, không hiện gì thêm."""
    assert config.speech.captions is False
    vad = Mock(**{"return_value.probability.return_value": 0.9})
    rig = Rig(config, clock, vad=vad, captions=False)
    rig.pipe.toggle_mic(clock.now())
    rig.run(2, talking=True, volume=0.05)
    assert rig.pipe.voice == 0.9 and rig.pipe.meter(clock.now()).voice
    assert rig.pipe.caption(clock.now()) is None and rig.captions == []
    rig.pipe.close()


def test_missing_vad_is_not_a_caption_problem(config, clock) -> None:
    """Không có phụ đề thì đừng báo rằng phụ đề đang dựa vào camera."""
    vad = Mock(side_effect=ModelError("thiếu tệp"))
    rig = Rig(config, clock, vad=vad, captions=False)
    rig.pipe.toggle_mic(clock.now())
    rig.run(1)
    assert rig.pipe.caption(clock.now()) is None
    assert rig.pipe.voice_text == "Chưa đo được giọng"
