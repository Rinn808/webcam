"""Phụ đề từ đầu đến cuối với micro và tiến trình nhận dạng giả."""

from concurrent.futures import Future
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from conftest import FakePermissions
from test_lipread import speak

from focuscam.analysis import AnalysisResult
from focuscam.app import FocusCamApp
from focuscam.behavior.states import BehaviorState as S
from focuscam.fps import FPSCounter
from focuscam.lipread.commands import LipCommands
from focuscam.lipread.reader import LipWord
from focuscam.speech.microphone import RATE, Microphone, MicState
from focuscam.speech.pipeline import LISTENING, Caption, SpeechPipeline
from focuscam.speech.transcriber import Transcript
from focuscam.storage.journal import ActivityJournal
from focuscam.ui.overlay import Overlay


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
        self.state = MicState.ON


class Rig:
    """Đưa từng khung 30 FPS vào pipeline."""

    def __init__(self, config, clock, heard=None, read=None, commands=None) -> None:
        self.clock = clock
        self.mic = FakeMic(config.speech, clock, FakePermissions(), 1)
        self.voice = FakeWorker(heard)
        self.lips = FakeWorker(read)
        self.pipe = SpeechPipeline(
            config.speech, self.mic, self.voice, self.lips, commands
        )
        self.captions: list[Caption] = []
        self.pipe.on_caption = self.captions.append
        self.pipe.start(clock.now())

    def run(self, seconds, talking=False, volume=0.0005, lips=None) -> None:
        """volume là biên độ âm thanh, lips là chuỗi khung môi."""
        rng = np.random.default_rng(0)
        for i in range(round(seconds * 30)):
            now = self.clock.advance(1 / 30)
            noise = rng.normal(size=RATE // 30).astype(np.float32)
            self.mic.push(noise * volume, now)
            vector = lips[i].vector if lips and i < len(lips) else None
            state = S.TALKING if talking else S.FOCUSED
            focus = SimpleNamespace(result=SimpleNamespace(state=state))
            self.pipe.update(SimpleNamespace(baseline=1, focus=focus, lips=vector), now)


def test_sentence_from_mic(config, clock) -> None:
    """Câu chốt theo âm thanh, có phần đầu trước khi nhãn kịp bật, rồi tự ẩn."""
    rig = Rig(config, clock, Transcript("xin chào", 0.8))
    rig.pipe.toggle_mic(clock.now())
    rig.run(3)
    rig.run(1, volume=0.05)  # Đã nói nhưng nhãn TALKING chưa bật
    rig.run(1, talking=True, volume=0.05)
    assert rig.pipe.caption(clock.now()) == LISTENING
    rig.run(1.5, talking=True)  # Đã im nhưng nhãn chưa tắt
    assert [c.label for c in rig.captions] == ["[mic] xin chào"]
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


@pytest.mark.parametrize(("volume", "expected"), [(0.0005, 1), (0.05, 0)])
def test_lips_only_when_not_heard(config, clock, volume, expected) -> None:
    """Mấp máy không tiếng thì đọc môi, nói thành tiếng thì để micro."""
    rig = Rig(config, clock, None, LipWord("hai", 0.87))
    rig.pipe.toggle_mic(clock.now())
    rig.run(1)
    rig.run(2.5, volume=volume, lips=speak("hai", np.random.default_rng(0)))
    labels = [c.label for c in rig.captions]
    assert labels == ["[môi 87%] hai"] * expected
    assert len(rig.lips.items) == expected
    if expected:
        assert rig.lips.items[0].shape[0] == config.speech.lips.frames


def test_noisy_room_uses_lips(config, clock) -> None:
    """Tiếng nền lớn kéo dài thì không gửi cho Whisper."""
    rig = Rig(config, clock, Transcript("ồn", 0.9), LipWord("hai", 0.9))
    rig.pipe.toggle_mic(clock.now())
    rig.run(20, volume=0.1)
    lips = speak("hai", np.random.default_rng(0))
    rig.run(2.5, talking=True, volume=0.1, lips=lips)
    assert rig.voice.items == [] and [c.text for c in rig.captions] == ["hai"]


def test_lip_command_fires_once(config, clock) -> None:
    """Từ lệnh trả về phím tắt đúng một lần; từ bị từ chối thì không."""
    commands = LipCommands({"dừng": "p"}, 3)
    rig = Rig(config, clock, None, LipWord("dừng", 0.9), commands)
    rig.run(2.5, lips=speak("hai", np.random.default_rng(0)))
    assert (rig.pipe.take_key(), rig.pipe.take_key()) == ("p", "")
    quiet = Rig(config, clock, None, None, commands)
    quiet.run(2.5, lips=speak("hai", np.random.default_rng(0)))
    assert len(quiet.lips.items) == 1 and quiet.captions == []


def test_failures_stay_inside_captions(config, clock) -> None:
    """Một chế độ hỏng chỉ tắt chế độ đó, bật lại mic thì nạp lại."""
    rig = Rig(config, clock, RuntimeError("hết bộ nhớ"), RuntimeError("hỏng"))
    rig.run(2.5, lips=speak("hai", np.random.default_rng(0)))
    assert rig.lips.closed == 1 and "[môi] gặp lỗi" in rig.pipe.caption(clock.now())
    rig.pipe.toggle_mic(clock.now())
    rig.run(1, talking=True, volume=0.05)
    rig.run(2)
    assert rig.voice.closed == 1 and rig.pipe.mic_state is MicState.OFF
    rig.voice.reply = Transcript("ổn", 0.9)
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
    assert rig.pipe.mic_state is MicState.OFF
    rig.pipe.resume(0)
    assert rig.pipe.mic_state is MicState.ON
    rig.pipe.close()
    assert rig.pipe.mic_state is MicState.OFF
    assert rig.voice.closed == rig.lips.closed == 1


@pytest.mark.parametrize("save", [False, True])
def test_app_keys_and_transcripts(config, clock, tmp_path, save) -> None:
    """Phím M, lệnh môi và tạm dừng đi qua app; văn bản chỉ lưu khi được bật."""
    cfg = replace(config.journal, path=tmp_path / "log.sqlite", reports_dir=tmp_path)
    journal = ActivityJournal(cfg, clock, config.activity.level_labels)
    speech = Mock(spec=SpeechPipeline, mic_state=MicState.ON, on_caption=None)
    speech.take_key.side_effect = ["", "p", ""]
    speech.caption.return_value = "[mic] chào"
    camera, window, analysis = Mock(), Mock(), Mock()
    analysis.process.return_value = AnalysisResult(None, None, 0, False, False, False)
    camera.read.return_value = np.zeros((20, 30, 3), np.uint8)
    window.show.side_effect = ["m", "", "", "p", "q"]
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
    assert window.show.call_args_list[0].kwargs["caption"] == "[mic] chào"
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
    short = overlay.render(frame, 20.0, None, (), None, "[mic] chào").copy()
    long = overlay.render(frame, 20.0, None, (), None, "[mic] " + "chào " * 80)
    for view in (short, long):
        rows = np.flatnonzero((view[60:] != plain[60:]).any(axis=(1, 2))) + 60
        assert rows.min() > 60 + config.preview.height - 100
