"""Gemini TTS với client giả. Không test nào gọi API thật hay cần SDK."""

import base64
import json
import runpy
import sys
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
import soundfile

from focuscam.settings import VOICE_PATH, SettingsError, load_voice
from focuscam.voice import engines
from focuscam.voice.builder import build_pack
from focuscam.voice.engines import ClipError, EngineError, load_engine
from focuscam.voice.gemini import GeminiTTSEngine, read_key
from focuscam.voice.lines import Clip, load_lines, spoken
from focuscam.voice.pack import VoicePack

ROOT = Path(__file__).resolve().parents[1]
SECRET = "key-bi-mat"
RATE = 24000


class ApiError(Exception):
    """Giống lỗi của SDK: có status_code, None khi không nối được mạng."""

    def __init__(self, status: int | None, text: str = "") -> None:
        super().__init__(text)
        self.status_code = status


def reply(samples: np.ndarray | None = None) -> SimpleNamespace:
    if samples is None:
        samples = 0.1 * np.sin(np.arange(RATE // 2) / 20)
    wav = BytesIO()
    soundfile.write(wav, samples, RATE, format="WAV", subtype="PCM_16")
    data = base64.b64encode(wav.getvalue()).decode()
    return SimpleNamespace(output_audio=SimpleNamespace(data=data))


@pytest.fixture
def client(monkeypatch):
    """SDK giả; trả về hàm interactions.create để điều khiển."""
    sdk = ModuleType("google.genai")
    sdk.Client = Mock()
    google = ModuleType("google")
    google.genai = sdk
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.genai", sdk)
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    create = sdk.Client.return_value.interactions.create
    create.side_effect = lambda **k: reply()
    create.sdk = sdk
    return create


@pytest.fixture
def voice(tmp_path):
    config = load_voice()
    return replace(config, root=tmp_path / "voices", preview_dir=tmp_path / "preview")


@pytest.fixture
def waits(monkeypatch):
    """Ghi lại thời gian chờ thay vì chờ thật."""
    found: list[float] = []
    _, report = GeminiTTSEngine.__init__.__defaults__
    defaults = (found.append, report)
    monkeypatch.setattr(GeminiTTSEngine.__init__, "__defaults__", defaults)
    return found


def engine(voice):
    return load_engine(voice.builds["gemini"][1], voice)


def run(voice, clips, report=None):
    name, choice = voice.builds["gemini"]
    pack = VoicePack.load(voice.root / name)
    return build_pack(pack, clips, choice, voice, load_engine, report or Mock())


# --- Yêu cầu gửi đi và tệp nhận về


def test_request_keeps_words_and_style_apart(client, voice) -> None:
    samples, rate = engine(voice).synthesize("Dậy thôi! <short pause> Nào.", "to rõ")
    assert client.call_args.kwargs == {
        "model": "gemini-3.8-flash-tts",
        "input": [
            {
                "type": "user_input",
                "content": [
                    {
                        "type": "text",
                        "text": "Dậy thôi! <short pause> Nào.",
                        "annotations": [{"type": "speech_metadata", "style": "to rõ"}],
                    }
                ],
            }
        ],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": "Sulafat"}]},
    }
    options = client.sdk.Client.call_args.kwargs
    assert options["api_key"] == SECRET
    assert options["http_options"]["api_version"] == "v1beta"
    assert rate == RATE and len(samples) == RATE // 2


def test_saved_file_and_manifest(client, voice) -> None:
    clip = Clip("drowsy.firm.1", "Dậy đi", "<sigh> Dậy đi")
    assert run(voice, [clip]) == (1, [])
    info = soundfile.info(voice.root / "gemini" / "drowsy.firm.1.wav")
    assert (info.samplerate, info.channels, info.subtype) == (RATE, 1, "PCM_16")
    text = (voice.root / "gemini" / "manifest.json").read_text(encoding="utf-8")
    manifest = json.loads(text)
    assert (manifest["source"], manifest["voice"]) == ("gemini", "Sulafat")
    assert manifest["clips"][clip.id]["text"] == "Dậy đi" and SECRET not in text
    content = client.call_args.kwargs["input"][0]["content"][0]
    assert content["text"] == "<sigh> Dậy đi"
    assert content["annotations"][0]["style"] == voice.gemini.styles["firm"]


@pytest.mark.parametrize(
    ("clip", "style"),
    [
        ("drowsy.light.1", "light"),
        ("drowsy.firm.2", "firm"),
        ("sleeping.light.1", "sleeping"),
        ("minutes.25", "default"),
        ("Sulafat", "default"),
    ],
)
def test_style_follows_alert_level(voice, clip, style) -> None:
    assert voice.gemini.style(clip) == voice.gemini.styles[style]


def test_cache_follows_text_style_voice_and_model(client, voice) -> None:
    """Đổi một trong bốn thứ mới gọi lại API, và chỉ cho câu bị ảnh hưởng."""
    light, firm = Clip("a.light.1", "Một", "Một"), Clip("a.firm.1", "Hai", "Hai")
    clips = [light, firm]

    def made(config, items=clips) -> int:
        before = client.call_count
        run(config, items)
        return client.call_count - before

    assert made(voice) == 2 and made(voice) == 0
    assert made(voice, [replace(light, script="Một <laugh>"), firm]) == 1
    assert made(voice) == 1
    gemini = voice.gemini
    styled = replace(gemini, styles={**gemini.styles, "firm": "quát to"})
    assert made(replace(voice, gemini=styled)) == 1
    lite = replace(gemini, model="gemini-3.8-flash-lite-tts")
    assert made(replace(voice, gemini=lite)) == 2
    pack, choice = voice.builds["gemini"]
    builds = {**voice.builds, "gemini": (pack, replace(choice, voice="Puck"))}
    assert made(replace(voice, builds=builds)) == 2


# --- Lỗi


def test_waits_longer_each_time_when_rate_limited(client, voice, waits, capsys) -> None:
    client.side_effect = [ApiError(429), ApiError(503), ApiError(429), reply()]
    engine(voice).synthesize("chào")
    assert waits == [5, 10, 20] and "429" in capsys.readouterr().out


def test_quota_stops_the_run_and_keeps_finished_clips(client, voice, waits) -> None:
    clips = [Clip(f"a.light.{i}", "Câu") for i in range(5)]
    client.side_effect = [reply(), *[ApiError(429)] * 6]
    with pytest.raises(EngineError, match="quota"):
        run(voice, clips)
    assert waits == [5, 10, 20, 40, 60] and client.call_count == 7
    assert list(VoicePack.load(voice.root / "gemini").clips) == ["a.light.0"]


@pytest.mark.parametrize(
    ("status", "text"),
    [(400, "API key not valid"), (401, ""), (403, f"api_key:{SECRET} suspended")],
)
def test_wrong_key_is_clear_and_never_printed(client, voice, waits, status, text):
    client.side_effect = ApiError(status, text)
    with pytest.raises(EngineError, match="GEMINI_API_KEY không đúng") as caught:
        engine(voice).synthesize("chào")
    assert not isinstance(caught.value, ClipError) and client.call_count == 1
    assert SECRET not in str(caught.value) and caught.value.__cause__ is None


def test_bad_model_names_the_config(client, voice) -> None:
    client.side_effect = ApiError(404, f"model not found, {SECRET}")
    with pytest.raises(EngineError, match="voice.yaml.*model not found") as caught:
        engine(voice).synthesize("chào")
    assert SECRET not in str(caught.value)


def test_network_error_skips_only_that_line(client, voice) -> None:
    clips = [Clip(f"a.light.{i}", f"Câu {i}") for i in range(4)]
    empty = SimpleNamespace(output_audio=None)
    client.side_effect = [reply(), ApiError(None), empty, reply()]
    report = Mock()
    assert run(voice, clips, report) == (2, clips[1:3])
    assert "Không kết nối" in str(report.call_args_list)
    client.side_effect = ApiError(None)
    more = [*clips, *(Clip(f"b.light.{i}", "Câu") for i in range(9))]
    before = client.call_count
    with pytest.raises(EngineError, match="3 câu liền nhau"):
        run(voice, more)  # Mất mạng hẳn thì không thử hết mọi câu
    assert client.call_count - before == 3


def test_programming_errors_are_not_hidden(client, voice) -> None:
    client.side_effect = TypeError("sai tham số")
    with pytest.raises(TypeError):
        engine(voice).synthesize("chào")


# --- Key


def test_key_sources(monkeypatch, tmp_path) -> None:
    """Biến môi trường trước, .env sau, thiếu cả hai thì chỉ cách lấy key."""
    dotenv = ModuleType("dotenv")
    dotenv.dotenv_values = lambda path, encoding: {"GEMINI_API_KEY": " từ-env \n"}
    monkeypatch.setitem(sys.modules, "dotenv", dotenv)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    env = tmp_path / ".env"
    with pytest.raises(EngineError, match="aistudio"):
        read_key(env)
    env.touch()
    assert read_key(env) == "từ-env"
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    assert read_key(env) == SECRET


def test_env_file_is_ignored_and_example_is_empty() -> None:
    assert ".env" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert example.splitlines()[-1] == "GEMINI_API_KEY="


# --- Script: nghe thử và dự phòng


@pytest.fixture
def script(monkeypatch, voice):
    monkeypatch.syspath_prepend(str(ROOT))
    found = runpy.run_path(str(ROOT / "scripts" / "build_voice_pack.py"))
    return found["main"].__globals__


def test_preview_saves_one_file_per_voice(script, client, voice) -> None:
    assert script["preview"](voice, "Ê, <short pause> chào") == 0
    files = {p.stem for p in voice.preview_dir.glob("*.wav")}
    assert files == set(voice.gemini.preview) and len(files) == 8
    sent = [
        c.kwargs["generation_config"]["speech_config"][0]["voice"]
        for c in client.call_args_list
    ]
    assert sent == list(voice.gemini.preview)
    script["preview"](voice, "Ê, <short pause> chào")
    assert client.call_count == 8  # Nghe lại không tốn lượt gọi


def test_missing_key_falls_back(script, monkeypatch, voice, caplog, tmp_path) -> None:
    """Không có key thì gói dự phòng được tạo và ứng dụng vẫn có tiếng."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    real = script["load_engine"]
    real.__globals__["ENV_FILE"] = tmp_path / "không có"
    korva = Mock(license="Apache-2.0")
    korva.synthesize.side_effect = lambda *a: (np.sin(np.arange(9000) / 20), RATE)

    def load(choice, config):
        return korva if choice.engine == "korva" else real(choice, config)

    script["load_engine"] = load
    clips = [Clip("a.light.1", "Chào bạn", "<laugh> Chào bạn")]
    assert script["build_or_fall_back"](voice, "gemini", clips) == 1
    assert "Chưa có GEMINI_API_KEY" in caplog.text
    korva.synthesize.assert_called_once_with("Chào bạn")  # Engine khác không thấy thẻ
    assert VoicePack.load(voice.root / "neural").find(clips)
    script["load_engine"] = Mock(side_effect=ImportError("korvatts"))
    shorter = [Clip("a.light.1", "Chào")]
    assert script["build_or_fall_back"](voice, "gemini", shorter) == 1
    assert "giọng hệ thống" in caplog.text


# --- Cấu hình và thẻ âm thanh


def test_default_config_prefers_gemini_then_neural() -> None:
    config = load_voice()
    assert config.engine == "gemini" and config.fallback == "korva"
    assert config.packs == ("human", "gemini", "neural")
    assert engines.ENV_FILE == ROOT / ".env"


@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        ("engine: gemini  ", "engine: gemma  ", "engine"),
        ("attempts: 6", "attempts: 0", "attempts"),
        ("      default: >-", "      khac: >-", "default"),
        ("wait_s: 5 ", "wait_s: 90 ", "wait_s"),
        ("voice: khanh_vy, speed: 1.0}  #", "voice: khanh_vy, speed: 9}  #", "speed"),
    ],
)
def test_bad_voice_config(tmp_path, old, new, error) -> None:
    text = VOICE_PATH.read_text(encoding="utf-8")
    assert text.count(old) == 1
    path = tmp_path / "voice.yaml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(SettingsError, match=f"voice.yaml.*{error}"):
        load_voice(path)


def test_tags_are_never_shown_or_read_aloud_by_others(tmp_path) -> None:
    assert spoken("Ê, <short pause> dậy <sigh>, đi <laugh>!") == "Ê, dậy, đi!"
    path = tmp_path / "lines.yaml"
    body = (
        'late: "23:00-05:00"\nminutes: [5]\nlines:\n  x:\n    light:\n'
        "      1: <chuckle> Giỏi, {minutes} rồi!\n      2: Ừ <sigh> thôi.\n"
    )
    path.write_text(body, encoding="utf-8")
    first, second, _ = load_lines(["x"], path).clips()[:3]
    assert (first.text, first.script) == ("Giỏi,", "<chuckle> Giỏi,")
    path.write_text(body.replace("<sigh>", "<sigh"), encoding="utf-8")
    with pytest.raises(SettingsError, match="short pause"):
        load_lines(["x"], path)
