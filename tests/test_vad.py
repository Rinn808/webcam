"""Đo giọng người: chỉ khi mic bật, không bỏ sót mẫu, không lưu âm thanh."""

import numpy as np
import pytest
from conftest import FakePermissions
from test_replay import _app, read_recording
from test_speech_app import FakeMic, FakeWorker

from focuscam.app import RECORDING
from focuscam.model import ModelError
from focuscam.settings import SettingsError, load_settings
from focuscam.speech.microphone import RATE, STALE_S, MicState
from focuscam.speech.pipeline import SpeechPipeline
from focuscam.speech.vad import CHUNK, SileroVad, VoiceMeter


class FakeVad:
    """Coi mẫu đầu tiên của đoạn là xác suất."""

    def __init__(self) -> None:
        self.heard: list[np.ndarray] = []
        self.resets = 0

    def probability(self, chunk) -> float:
        self.heard.append(chunk.copy())
        return float(chunk[0])

    def reset(self) -> None:
        self.resets += 1


@pytest.fixture
def mic(config, clock) -> FakeMic:
    return FakeMic(config.speech, clock, FakePermissions(), 1)


def test_meter_hears_every_sample_once(mic) -> None:
    """Khối mẫu lệch với 512 vẫn được nghe liền mạch; khung không có mẫu giữ số cũ."""
    vad = FakeVad()
    meter = VoiceMeter(mic, lambda: vad)
    mic.open()
    audio = np.arange(5000, dtype=np.float32) / 5000
    for i, part in enumerate(np.split(audio, range(700, 5000, 700))):
        mic.push(part, i / 30)
        meter.update(i / 30)
    assert np.array_equal(np.concatenate(vad.heard), audio[: 5000 // CHUNK * CHUNK])
    last = meter.value
    assert last == pytest.approx(vad.heard[-1][0])
    meter.update(0.5)
    assert meter.value == last
    meter.update(10 + STALE_S)  # Thiết bị ngừng gửi mẫu
    assert meter.value is None


def test_meter_skips_what_the_ring_overwrote(mic) -> None:
    """Máy đứng lâu thì nghe tiếp từ mẫu cũ nhất còn lại, không lỗi."""
    vad = FakeVad()
    meter = VoiceMeter(mic, lambda: vad)
    mic.open()
    mic.push(np.zeros(CHUNK, np.float32), 0)
    meter.update(0)
    for i in range(40):
        mic.push(np.full(RATE, i / 40, np.float32), i)
    meter.update(40)
    assert vad.heard[-1][0] == pytest.approx(39 / 40)
    assert len(vad.heard) * CHUNK < 40 * RATE


def test_nothing_runs_while_the_mic_is_off(mic) -> None:
    """Mic tắt thì không nạp model và không có giá trị."""
    loads = []
    meter = VoiceMeter(mic, lambda: loads.append(1) or FakeVad())
    mic.push(np.ones(RATE, np.float32), 0)
    meter.update(0)
    assert meter.value is None and not loads
    mic.open()
    meter.update(0)
    assert meter.value == 1 and loads == [1]
    mic.close()
    meter.update(0)
    assert meter.value is None


def test_missing_model_only_disables_the_meter(mic, caplog) -> None:
    """Chưa tải model thì báo một lần, ứng dụng vẫn chạy."""
    tries = []

    def load():
        tries.append(1)
        raise ModelError("thiếu tệp")

    meter = VoiceMeter(mic, load)
    mic.open()
    for _ in range(3):
        mic.push(np.ones(CHUNK, np.float32), 0)
        meter.update(0)
    assert meter.value is None and len(tries) == 1
    assert "thiếu tệp" in caplog.text


def test_recording_keeps_only_the_number(config, clock, tmp_path, result, mic) -> None:
    """Dòng chữ cho biết mic có thu được giọng; tệp chỉ có xác suất."""
    vad = FakeVad()
    speech = SpeechPipeline(
        config.speech, mic, FakeWorker(None), None, None, VoiceMeter(mic, lambda: vad)
    )
    update = speech.update

    def feed(found, now) -> None:
        mic.push(np.full(CHUNK, 0.87654, np.float32), now)
        update(found, now)

    speech.update = feed
    app = _app(clock, ["r", "1", "", "m", "", "", "m", "", "q"], result, tmp_path)
    app.recordings, app.speech = tmp_path / "rec", speech
    app.run()
    (path,) = (tmp_path / "rec").iterdir()
    voices = [e.voice for e in read_recording(path).entries]
    assert voices[0] is None and voices[-1] is None and 0.877 in voices
    assert set(voices) == {None, 0.877}
    banners = [c.kwargs["banner"] for c in app.window.show.call_args_list]
    assert f"{RECORDING} Nhãn: Nói chuyện. Mic tắt, bấm M." in banners
    assert f"{RECORDING} Nhãn: Nói chuyện. Có giọng." in banners
    assert mic.state is MicState.OFF and vad.resets


def test_threshold_is_checked(tmp_path) -> None:
    text = (load_settings.__globals__["DEFAULT_PATH"]).read_text(encoding="utf-8")
    path = tmp_path / "x.yaml"
    path.write_text(text.replace("threshold: 0.5 ", "threshold: 1.5 "), "utf-8")
    with pytest.raises(SettingsError, match=r"speech\.vad\.threshold"):
        load_settings(path)


def test_real_model_ignores_noise(config) -> None:
    """Ồn trắng và tiếng ù không phải giọng; cần model đã tải."""
    if not config.speech.vad.model_path.exists():
        pytest.skip("chưa tải model")
    vad = SileroVad(config.speech.vad.model_path)
    time = np.arange(CHUNK * 60) / RATE
    noise = np.random.default_rng(0).normal(0, 0.03, len(time))
    for sound in (noise, 0.05 * np.sin(2 * np.pi * 120 * time)):
        vad.reset()
        chunks = sound.astype(np.float32).reshape(-1, CHUNK)
        assert max(vad.probability(c) for c in chunks) < 0.5
