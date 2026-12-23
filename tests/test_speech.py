"""Cắt câu, chọn chế độ, bộ đệm âm thanh và tiến trình nhận dạng."""

import sys
import time
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from conftest import FakePermissions

from focuscam.model import ModelError
from focuscam.speech.config import SpeechModel
from focuscam.speech.microphone import (
    RATE,
    SILENCE,
    Microphone,
    MicState,
    loudness,
)
from focuscam.speech.segmenter import Segmenter
from focuscam.speech.transcriber import load_transcriber
from focuscam.speech.worker import Worker


def run(segmenter: Segmenter, spans, end: float, step: float = 0.05):
    """Chạy qua các khoảng đang nói [a, b)."""
    out = []
    for now in np.arange(0, end, step):
        found = segmenter.update(any(a <= now < b for a, b in spans), float(now))
        if found is not None:
            out.append((float(now), found))
    return out


def test_segment_waits_for_hold_and_keeps_pre_roll() -> None:
    """Nghỉ 0,5 giây không tách câu; im quá 0,8 giây mới chốt."""
    cuts = run(Segmenter(1.5, 0.8, 0.3, 12), [(3, 4), (4.5, 6)], 8)
    assert len(cuts) == 1
    at, segment = cuts[0]
    assert at == pytest.approx(6.8, abs=0.06)
    assert segment.start == pytest.approx(1.5) and not segment.cut
    assert segment.end == pytest.approx(5.95, abs=0.06)


def test_segment_drops_blips_and_never_repeats_audio() -> None:
    """Tiếng động ngắn bị bỏ, phần đệm không lấn sang câu trước."""
    assert run(Segmenter(1.5, 0.8, 0.3, 12), [(1, 1.1)], 4) == []
    first, second = run(Segmenter(1.5, 0.8, 0.3, 12), [(2, 4), (5, 6)], 8)
    assert second[1].start == first[1].end


def test_long_speech_is_cut_without_losing_the_tail() -> None:
    """Câu dài được chia liền mạch, phần đuôi ngắn vẫn được giữ."""
    cuts = [s for _, s in run(Segmenter(0.5, 0.4, 0.3, 2), [(1, 5.25)], 7)]
    assert [s.cut for s in cuts] == [True, True, True]
    assert all(a.end == b.start for a, b in zip(cuts, cuts[1:], strict=False))
    assert cuts[-1].end == pytest.approx(5.2, abs=0.06)


def test_segment_reset() -> None:
    """Tạm dừng giữa câu không tạo đoạn ma khi chạy lại."""
    cutter = Segmenter(1, 0.5, 0.3, 10)
    cutter.update(True, 0)
    assert cutter.active
    cutter.reset()
    assert not cutter.active and cutter.update(False, 100) is None


def test_loudness_scale() -> None:
    """Biên độ 0,1 là −20 dBFS; không có mẫu là im lặng."""
    assert loudness(np.full(RATE, 0.1, np.float32)) == pytest.approx(-20)
    assert loudness(np.empty(0, np.float32)) == SILENCE


@pytest.fixture
def mic(config, clock) -> Microphone:
    return Microphone(config.speech, clock, FakePermissions(), 1)


def test_ring_keeps_latest_samples_in_order(mic) -> None:
    """Đọc đúng khoảng thời gian cả khi bộ đệm đã quay vòng."""
    total = 40
    signal = np.arange(total * RATE, dtype=np.float32)
    for i in range(0, len(signal), 1600):
        mic.push(signal[i : i + 1600], (i + 1600) / RATE)
    assert np.array_equal(mic.read(38, 39), signal[38 * RATE : 39 * RATE])
    assert mic.read(0, total)[-1] == signal[-1]
    assert len(mic.read(0, total)) == len(mic._ring)
    assert len(mic.read(total + 5, total + 6)) == 0
    assert mic.level(39, total + 5) == SILENCE  # Thiết bị ngừng gửi mẫu


def wait_for(mic: Microphone, state: MicState) -> None:
    end = time.monotonic() + 5
    while mic.state is not state and time.monotonic() < end:
        time.sleep(0.005)
    assert mic.state is state


def test_mic_opens_in_background_and_wipes_audio(mic, monkeypatch) -> None:
    """Bật không chặn video; tắt thì nhả thiết bị và xóa âm thanh."""
    device = Mock()
    monkeypatch.setitem(sys.modules, "sounddevice", device)
    mic.open()
    mic.open()
    wait_for(mic, MicState.ON)
    assert mic._permissions.asked == [("micro", 1)]
    device.InputStream.call_args.kwargs["callback"](np.ones((800, 1)), 800, None, None)
    assert mic._ring.any()
    mic.close()
    device.InputStream.return_value.close.assert_called_once()
    assert mic.state is MicState.OFF and not mic._ring.any()


def test_denied_mic_reports_error(mic) -> None:
    """Từ chối quyền chỉ làm mic lỗi, ứng dụng vẫn chạy."""
    mic._permissions.error = PermissionError("không")
    mic.open()
    wait_for(mic, MicState.ERROR)
    assert mic.problem == "MIC-01: không Privacy micro"
    mic.close()
    assert mic.problem is None


@pytest.mark.parametrize(
    ("device", "message"),
    [
        (None, "MIC-02: Thiếu thư viện thu âm."),
        (
            Mock(query_devices=Mock(side_effect=ValueError("No input device"))),
            "MIC-03: Không tìm thấy micro.",
        ),
        (
            Mock(InputStream=Mock(side_effect=RuntimeError("busy"))),
            "MIC-05: Không mở được micro.",
        ),
    ],
)
def test_problem_explains_each_failure(mic, monkeypatch, device, message) -> None:
    """Lý do nằm ở câu tiếng Việt trên màn hình, chi tiết gốc ở Terminal."""
    monkeypatch.setitem(sys.modules, "sounddevice", device)
    mic.open()
    wait_for(mic, MicState.ERROR)
    assert mic.problem is not None and mic.problem.startswith(message)
    monkeypatch.setitem(sys.modules, "sounddevice", Mock())
    mic.open()
    wait_for(mic, MicState.ON)
    assert mic.problem is None


def test_mic_turned_off_while_opening(mic, monkeypatch) -> None:
    """Tắt trong lúc chờ hộp thoại quyền thì thiết bị không được bật sau đó."""
    device = Mock()
    device.InputStream.return_value.start.side_effect = mic.close
    monkeypatch.setitem(sys.modules, "sounddevice", device)
    mic.state = MicState.OPENING
    mic._request = 1
    mic._open(1)
    assert mic.state is MicState.OFF
    device.InputStream.return_value.close.assert_called_once()


def model(engine: str, path) -> SpeechModel:
    return SpeechModel(engine, "repo", "rev", path)


def test_auto_engine_falls_back_and_drops_invented_text(tmp_path, monkeypatch) -> None:
    """Thiếu MLX thì dùng faster-whisper; câu bịa từ tiếng ồn bị bỏ."""
    both = model("mlx", tmp_path), model("faster", tmp_path)
    with pytest.raises(ModelError, match="Chưa có model"):
        load_transcriber(both, "vi")
    (tmp_path / "config.json").touch()
    part = SimpleNamespace(text=" xin  chào ", avg_logprob=0.0, no_speech_prob=0.1)
    noise = SimpleNamespace(text="bịa", avg_logprob=0.0, no_speech_prob=0.9)
    library = Mock()
    library.WhisperModel.return_value.transcribe.return_value = ([part, noise], None)
    monkeypatch.setitem(sys.modules, "mlx_whisper", None)
    monkeypatch.setitem(sys.modules, "faster_whisper", library)
    cuda = Mock(get_cuda_device_count=Mock(return_value=1))
    monkeypatch.setitem(sys.modules, "ctranslate2", cuda)
    found = load_transcriber(both, "vi")(np.zeros(RATE, np.float32))
    assert (found.text, found.confidence) == ("xin chào", 1.0)
    options = library.WhisperModel.call_args.kwargs
    assert (options["device"], options["compute_type"]) == ("cuda", "float16")
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    with pytest.raises(ModelError, match="Chưa cài"):
        load_transcriber(both, "vi")


def test_mlx_engine_uses_local_model(tmp_path, monkeypatch) -> None:
    """Truyền đường dẫn trên máy nên không có yêu cầu mạng."""
    (tmp_path / "config.json").touch()
    segment = {"text": "hai", "avg_logprob": 0.0, "no_speech_prob": 0.0}
    library = Mock()
    library.transcribe.return_value = {"segments": [segment]}
    monkeypatch.setitem(sys.modules, "mlx_whisper", library)
    found = load_transcriber((model("mlx", tmp_path),), "vi")(
        np.zeros(RATE, np.float32)
    )
    assert found.text == "hai"
    assert library.transcribe.call_args.kwargs["path_or_hf_repo"] == str(tmp_path)


def _scale(factor: int):
    if factor < 0:
        raise ModelError("hỏng")
    return factor.__mul__


def test_worker_runs_in_another_process() -> None:
    """Nạp một lần, trả kết quả và chuyển lỗi về tiến trình chính."""
    good, bad = Worker(_scale, 3), Worker(_scale, -1)
    try:
        loading, failing = good.start(), bad.start()
        assert good.start() is None
        assert good.submit(5).result(30) == 15
        assert loading is not None and loading.done()
        with pytest.raises(ModelError, match="hỏng"):
            failing.result(30)
    finally:
        good.close()
        bad.close()


@pytest.mark.parametrize(
    "change",
    [
        {"engine": "gpt"},
        {"quiet_dbfs": 0},
        {"captions": "yes"},
        {"hold_s": 0},
        {"mic_on_start": "yes"},
        {"trigger": "abc"},
        {"talking_bonus": 0},
    ],
)
def test_bad_speech_settings(config, change) -> None:
    """Cấu hình sai bị từ chối khi khởi động."""
    with pytest.raises(ValueError):
        replace(config.speech, **change)
