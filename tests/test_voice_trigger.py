"""Mic ghi theo giọng nói, camera chỉ góp thêm độ tin cậy."""

from dataclasses import replace

import numpy as np
import pytest
from test_speech_app import Rig

from focuscam.model import ModelError
from focuscam.speech.microphone import LOST, LOST_S, RATE, MicState
from focuscam.speech.pipeline import LISTENING
from focuscam.speech.transcriber import Transcript

LOUD = 0.1  # Khoảng -20 dBFS


class LoudnessVad:
    """Đoạn đủ to thì coi là giọng người."""

    def probability(self, chunk) -> float:
        return 0.9 if np.sqrt(np.mean(chunk**2)) > 0.01 else 0.1

    def reset(self) -> None:
        """Không giữ trạng thái."""


def rig(config, clock, trigger="vad", confidence=0.8, vad=LoudnessVad) -> Rig:
    """Mic đã bật và phòng yên tĩnh một giây."""
    speech = replace(config.speech, trigger=trigger)
    heard = Transcript("xin chào", confidence)
    made = Rig(replace(config, speech=speech), clock, heard, vad=vad)
    made.pipe.toggle_mic(clock.now())
    made.run(1)
    return made


def test_voice_is_the_default_trigger(config) -> None:
    assert config.speech.trigger == "vad"


def test_voice_alone_makes_a_caption(config, clock) -> None:
    """Lỗi cũ: camera không thấy Nói chuyện thì bật mic cũng vô ích."""
    made = rig(config, clock)
    made.run(2, volume=LOUD)
    assert made.pipe.caption(clock.now()) == LISTENING
    made.run(1.5)
    assert [c.text for c in made.captions] == ["xin chào"]


@pytest.mark.parametrize(
    ("trigger", "volume", "talking", "count"),
    [
        ("vad", LOUD, False, 1),
        ("vad", 0.004, True, 0),  # Đủ to để ghi nhưng không phải giọng người
        ("talking", LOUD, False, 0),
        ("talking", LOUD, True, 1),
        ("both", LOUD, False, 0),
        ("both", 0.004, True, 0),
        ("both", LOUD, True, 1),
    ],
)
def test_trigger_modes(config, clock, trigger, volume, talking, count) -> None:
    made = rig(config, clock, trigger)
    made.run(2, talking=talking, volume=volume)
    made.run(1.5)
    assert len(made.captions) == count


def test_long_loud_speech_is_kept(config, clock) -> None:
    made = rig(config, clock)
    made.run(11, volume=LOUD)
    made.run(1.5)
    (audio,) = made.voice.items
    assert len(audio) / RATE > 10


@pytest.mark.parametrize(("talking", "count"), [(False, 0), (True, 1)])
def test_talking_label_raises_confidence(config, clock, talking, count) -> None:
    """Nhãn chỉ giúp vượt ngưỡng, số hiện ra vẫn là của Whisper."""
    made = rig(config, clock, confidence=0.3)
    made.run(2, talking=talking, volume=LOUD)
    made.run(1.5)
    assert [c.confidence for c in made.captions] == [0.3] * count


def test_app_voice_is_not_transcribed(config, clock) -> None:
    """Câu nhắc phát ra loa không thành phụ đề, cũng không lọt vào câu kế tiếp."""
    made = rig(config, clock)
    made.pipe.speaking = lambda: True
    made.run(2, volume=LOUD)
    assert made.voice.items == [] and made.pipe.caption(clock.now()) is None
    made.pipe.speaking = lambda: False
    made.run(1, volume=LOUD)
    made.run(1.5)
    (audio,) = made.voice.items
    assert len(audio) / RATE < 1.2


@pytest.mark.parametrize("alert", [0.3, 0.7, 1.5])
def test_sentence_survives_an_alert(config, clock, alert) -> None:
    """App chen ngang, dù ngắn hơn hold_s, không được nuốt câu đang nói."""
    made = rig(config, clock)
    made.run(3, volume=LOUD)
    made.pipe.speaking = lambda: True
    made.run(alert, volume=LOUD)
    made.pipe.speaking = lambda: False
    made.run(2, volume=LOUD)
    made.run(1.5)
    before, after = (len(audio) / RATE for audio in made.voice.items)
    assert 3 <= before <= 4.1 and 1.9 <= after <= 2.1


def test_unplugged_mic_closes_the_sentence(config, clock) -> None:
    made = rig(config, clock)
    made.run(1, volume=LOUD)
    made.mic.push = lambda samples, now: None
    made.run(LOST_S + 1)
    assert len(made.voice.items) == 1 and len(made.voice.items[0]) > RATE
    made.run(config.speech.caption_s)
    assert made.pipe.mic_state is MicState.ERROR
    assert made.pipe.caption(clock.now()) == LOST


def test_slow_first_sample_is_not_a_lost_mic(config, clock) -> None:
    """Đếm từ lúc mở, không phải từ lúc app khởi động."""
    clock.advance(100)
    made = rig(config, clock)
    made.run(1)
    assert made.pipe.mic_state is MicState.ON


def test_missing_vad_falls_back_to_talking(config, clock) -> None:
    """Chưa tải model thì vẫn ghi theo camera và nói rõ một lần."""

    def missing():
        raise ModelError("thiếu tệp")

    made = rig(config, clock, vad=missing)
    assert "MDL-03" in made.pipe.caption(clock.now())
    made.run(config.speech.caption_s)
    assert made.pipe.caption(clock.now()) is None
    made.run(1, talking=True, volume=LOUD)
    made.run(1.5)
    assert len(made.captions) == 1
