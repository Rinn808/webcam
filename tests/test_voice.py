"""Câu nhắc, voice pack, hàng đợi giọng nói. Không cần loa, micro hay model."""

import json
import runpy
import sys
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from random import Random
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from conftest import FakePlayer

from focuscam.alerts.config import load_alerts
from focuscam.settings import SettingsError, load_voice
from focuscam.speech.microphone import loudness
from focuscam.voice import recording
from focuscam.voice.builder import build_pack
from focuscam.voice.config import CloneSettings, VoiceChoice
from focuscam.voice.engines import EdgeTTSEngine, load_engine
from focuscam.voice.lines import (
    LINES_PATH,
    Clip,
    Line,
    LinePicker,
    load_lines,
    minutes_clip,
    spoken,
)
from focuscam.voice.pack import VoicePack
from focuscam.voice.polish import polish
from focuscam.voice.speaker import VoiceSpeaker

ROOT = Path(__file__).resolve().parents[1]
NOON, NIGHT = datetime(2026, 1, 5, 12), datetime(2026, 1, 5, 23, 30)
KORVA = VoiceChoice("korva", "khanh_vy")
RATE = 16000


@pytest.fixture
def catalog():
    return load_lines(r.name for r in load_alerts().rules)


def tone(seconds: float = 0.5, size: float = 0.1) -> np.ndarray:
    t = np.arange(round(seconds * RATE)) / RATE
    return (size * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


# --- Câu nhắc


def test_every_alert_has_enough_natural_variants(catalog) -> None:
    """Mỗi loại có 3-5 câu nhẹ, mã câu không trùng và ghép được tên tệp."""
    for group, tones in catalog.groups.items():
        assert 3 <= len(tones["light"]) <= 5, group
    clips = catalog.clips()
    assert len({c.id for c in clips}) == len(clips)
    assert {"drowsy.light.1", "minutes.25"} <= {c.id for c in clips}


def test_variants_are_random_but_never_repeat(catalog) -> None:
    picker = LinePicker(catalog, Random(1))
    said = [picker.pick("drowsy", False, NOON, 1).text for _ in range(60)]
    assert all(a != b for a, b in zip(said, said[1:], strict=False))
    lines = catalog.groups["drowsy"]["light"].values()
    assert set(said) == {spoken(text) for text in lines}


@pytest.mark.parametrize(
    ("group", "firm", "now", "tone"),
    [
        ("drowsy", False, NOON, "light"),
        ("drowsy", True, NOON, "firm"),
        ("drowsy", False, NIGHT, "late"),
        ("drowsy", False, datetime(2026, 1, 5, 4, 59), "late"),
        ("drowsy", False, datetime(2026, 1, 5, 5), "light"),
        ("drowsy", True, NIGHT, "firm"),
        ("hydration", True, NOON, "light"),  # Nhóm không có câu nghiêm
        ("absent_pause", False, NIGHT, "light"),  # Nhóm không có câu khuya
    ],
)
def test_tone_follows_escalation_and_time(catalog, group, firm, now, tone) -> None:
    line = LinePicker(catalog).pick(group, firm, now, 1)
    assert line.clips[0].id.startswith(f"{group}.{tone}.")


def test_minutes_are_joined_from_fixed_clips(tmp_path) -> None:
    """Thời lượng ở đầu, giữa câu đều tách thành các đoạn cố định."""
    path = tmp_path / "lines.yaml"
    path.write_text(
        'late: "23:00-05:00"\nminutes: [25]\nlines:\n  x:\n    light:\n'
        '      1: "{minutes} rồi đó."\n      2: "Nghỉ {minutes}."\n',
        encoding="utf-8",
    )
    catalog = load_lines(["x"], path)
    ids = [c.id for c in catalog.clips()]
    assert ids == ["x.light.1.b", "x.light.2.a", "minutes.25"]
    picker = LinePicker(catalog)
    lines = {line.text: line for line in (picker.pick("x", 0, NOON, 25) for _ in "ab")}
    assert [c.id for c in lines["25 phút rồi đó."].clips] == ["minutes.25", ids[0]]
    assert [c.id for c in lines["Nghỉ 25 phút."].clips] == [ids[1], "minutes.25"]


@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        ("  drowsy:\n", "  drowsi:\n", "drowsy"),
        ('late: "23:00-05:00"', 'late: "25:00"', "voice_lines"),
        ("Lấy cốc nước đi nào.", "{minutes} hay {minutes}", "một lần"),
        ("    firm:", "    hard:", "light"),
    ],
)
def test_bad_lines_name_the_problem(tmp_path, old, new, error) -> None:
    path = tmp_path / "voice_lines.yaml"
    text = LINES_PATH.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(SettingsError, match=error):
        load_lines((r.name for r in load_alerts().rules), path)


# --- Voice pack


def make_pack(folder: Path, *clips: Clip) -> VoicePack:
    pack = VoicePack.load(folder)
    for clip in clips:
        pack.save(clip, tone(), RATE, "h")
    return VoicePack.load(folder)


def test_pack_ignores_missing_and_outdated_files(tmp_path, caplog) -> None:
    """Chữ đã sửa thì tiếng cũ không được phát."""
    clip = Clip("a.light.1", "Chào")
    assert VoicePack.load(tmp_path).find([clip]) is None
    pack = make_pack(tmp_path, clip)
    assert pack.find([clip]) == [tmp_path / "a.light.1.wav"]
    assert pack.find([Clip("a.light.1", "Chào bạn")]) is None
    assert pack.find([clip, minutes_clip(5)]) is None and pack.find([]) is None
    (tmp_path / "a.light.1.wav").unlink()
    assert pack.find([clip]) is None
    (tmp_path / "manifest.json").write_text("{hỏng", encoding="utf-8")
    assert VoicePack.load(tmp_path).clips == {} and "Bỏ qua" in caplog.text


def test_build_only_changed_lines(tmp_path) -> None:
    """Lần hai không nạp model; sửa một câu chỉ tạo lại câu đó."""
    engine = Mock(license="Apache-2.0")
    engine.synthesize.side_effect = lambda text: (tone(), RATE)
    load, config = Mock(return_value=engine), load_voice()

    def build(clips, choice=KORVA) -> int:
        pack = VoicePack.load(tmp_path)
        return build_pack(pack, clips, choice, config, load, Mock())[0]

    one, two = Clip("a.light.1", "Một"), Clip("a.light.2", "Hai")
    assert build([one, two]) == 2 and build([one, two]) == 0
    assert load.call_count == 1
    edited = Clip("a.light.2", "Hai nhé")
    assert build([one, edited]) == 1
    assert engine.synthesize.call_args.args == ("Hai nhé",)
    assert build([one, edited], VoiceChoice("korva", "gia_bao")) == 2
    assert build([one], VoiceChoice("korva", "gia_bao")) == 0
    assert not (tmp_path / "a.light.2.wav").exists()
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["voice"] == "gia_bao" and manifest["source"] == "korva"
    assert manifest["license"] == "Apache-2.0" and list(manifest["clips"]) == [one.id]


def test_polish_trims_and_levels() -> None:
    """Câu thu nhỏ và câu thu to ra cùng âm lượng, hết khoảng lặng hai đầu."""
    quiet = np.zeros(RATE, np.float32)
    found = [
        polish(np.concatenate([quiet, tone(1, size), quiet]), RATE, -20)
        for size in (0.01, 0.8)
    ]
    for samples in found:
        assert 1 <= len(samples) / RATE < 1.25 and np.abs(samples).max() <= 0.9
        middle = samples[RATE // 2 : RATE // 2 + 1600]
        assert loudness(middle) == pytest.approx(-20, abs=0.5)
    with pytest.raises(ValueError, match="tiếng nói"):
        polish(quiet, RATE, -20)
    with pytest.raises(ValueError, match="quá ngắn"):
        polish(quiet[:10], RATE, -20)


def test_shipped_pack_matches_the_lines(catalog) -> None:
    """Gói đi kèm dự án có đủ mọi câu hiện tại."""
    voice = load_voice()
    name, choice = voice.builds[voice.fallback]
    assert name in voice.packs
    pack = VoicePack.load(voice.root / name)
    assert [c.id for c in catalog.clips() if pack.find([c]) is None] == []
    assert pack.license and pack.source == choice.engine


# --- Cấu hình và engine


def test_cloning_requires_consent(tmp_path) -> None:
    with pytest.raises(ValueError, match="đồng ý"):
        CloneSettings(tmp_path / "a.wav", False)
    clone = CloneSettings(tmp_path / "a.wav", True)
    with pytest.raises(ValueError, match="vieneu"):
        load_engine(KORVA, replace(load_voice(), clone=clone))


def test_engines_receive_choice(monkeypatch, tmp_path) -> None:
    """Đúng giọng, tốc độ và mẫu giọng được chuyển tới từng thư viện."""
    vieneu, korva, hub = Mock(), Mock(), Mock()
    vieneu.Vieneu.return_value.sample_rate = 48000
    vieneu.Vieneu.return_value.infer.return_value = tone()
    korva.TTS.return_value.sample_rate = 44100
    korva.TTS.return_value.synthesize.return_value = (tone(), 0.5)
    for name, module in (
        ("vieneu", vieneu),
        ("korvatts", korva),
        ("huggingface_hub", hub),
    ):
        monkeypatch.setitem(sys.modules, name, module)
    plain = load_voice()
    voice = VoiceChoice("vieneu", "Mai Anh")
    assert load_engine(voice, plain).synthesize("chào")[1] == 48000
    infer = vieneu.Vieneu.return_value.infer
    infer.assert_called_with("chào", voice="Mai Anh")
    clone = CloneSettings(tmp_path / "toi.wav", True)
    load_engine(voice, replace(plain, clone=clone)).synthesize("chào")
    infer.assert_called_with("chào", ref_audio=str(tmp_path / "toi.wav"))
    with pytest.raises(ValueError, match="tốc độ"):
        load_engine(VoiceChoice("vieneu", "Mai Anh", 1.2), plain)
    load_engine(VoiceChoice("korva", "gia_bao", 1.1), plain).synthesize("chào")
    options = korva.TTS.return_value.synthesize.call_args.kwargs
    assert (options["voice"], options["speed"]) == ("gia_bao", 1.1)
    edge = load_engine(VoiceChoice("edge", "vi-VN-HoaiMyNeural", 0.9), plain)
    assert isinstance(edge, EdgeTTSEngine) and edge._rate == "-10%"


# --- Hàng đợi


class FakeSystem:
    """Giọng hệ thống giả, đọc xong ngay."""

    def __init__(self) -> None:
        self.sent: list[str] = []
        self.cancel = Mock()
        self.wait = Mock()

    def send(self, message: str) -> None:
        self.sent.append(message)


def until(check) -> None:
    end = time.monotonic() + 5
    while not check():
        assert time.monotonic() < end, "quá thời gian chờ"
        time.sleep(0.002)


@pytest.fixture
def rig(tmp_path):
    """Người thật chỉ có câu 1, gói neural có câu 1 và 2."""
    clips = {n: Clip(f"a.light.{n}", f"câu {n}") for n in (1, 2, 3)}
    packs = [
        make_pack(tmp_path / "human", clips[1]),
        make_pack(tmp_path / "neural", clips[1], clips[2]),
    ]
    player, system = FakePlayer(), FakeSystem()
    speaker = VoiceSpeaker(player, system, packs, 0)

    def say(n: int, urgent: bool = False) -> None:
        speaker.send_line(Line(clips[n].text, (clips[n],), urgent))

    def names() -> list[str]:
        return [f"{p[0].parent.name}/{p[0].stem[-1]}" for p in player.played]

    return SimpleNamespace(
        say=say, names=names, player=player, system=system, speaker=speaker
    )


def test_source_priority_and_queue(rig) -> None:
    """Người thật → neural → giọng hệ thống, câu sau chờ câu trước."""
    rig.say(1)
    rig.say(2)
    rig.say(3)
    until(lambda: rig.names() == ["human/1"])
    time.sleep(0.03)
    assert rig.names() == ["human/1"] and rig.system.sent == []
    rig.player.finish()
    until(lambda: rig.names() == ["human/1", "neural/2"])
    assert rig.system.sent == []
    rig.player.finish()
    until(lambda: rig.system.sent == ["câu 3"])


def test_urgent_line_interrupts_and_clears_queue(rig) -> None:
    rig.say(1)
    until(lambda: len(rig.player.played) == 1)
    rig.say(3)
    rig.say(2, urgent=True)
    until(lambda: rig.names() == ["human/1", "neural/2"])
    rig.player.finish()
    time.sleep(0.03)
    assert rig.system.sent == [] and rig.player.stopped == 1


def test_cancel_stops_and_broken_file_uses_system_voice(rig, caplog) -> None:
    rig.say(1)
    rig.say(2)
    until(lambda: len(rig.player.played) == 1)
    rig.speaker.cancel()
    time.sleep(0.03)
    assert len(rig.player.played) == 1 and rig.system.sent == []
    rig.say(2)
    until(lambda: len(rig.player.played) == 2)
    rig.player.finish(OSError("tệp hỏng"))
    until(lambda: rig.system.sent == ["câu 2"])
    assert "tệp hỏng" in caplog.text
    rig.speaker.send("không có tiếng sẵn")
    until(lambda: rig.system.sent[-1] == "không có tiếng sẵn")


def test_cancel_during_chime_pause(tmp_path) -> None:
    """Quay lại trong lúc đang chờ tiếng chuông thì không đọc nữa."""
    system = FakeSystem()
    speaker = VoiceSpeaker(FakePlayer(), system, [], 0.05)
    speaker.send("một")
    time.sleep(0.01)
    speaker.cancel()
    time.sleep(0.1)
    assert system.sent == []


# --- Thu giọng người thật


def test_take_collects_until_limit(monkeypatch) -> None:
    device = Mock()
    monkeypatch.setitem(sys.modules, "sounddevice", device)
    monkeypatch.setattr(recording, "MAX_S", 0.1)
    take = recording.Take(RATE, None)
    receive = device.InputStream.call_args.kwargs["callback"]
    for _ in range(3):
        receive(np.ones((800, 1), np.float32), 800, None, None)
    assert take.full and len(take.finish()) == 1600
    device.InputStream.return_value.close.assert_called_once()


def test_record_retake_skip_and_quit(monkeypatch, tmp_path, config) -> None:
    """Thu, thu lại, nghe lại, lưu, bỏ qua rồi thoát; chỉ câu đã duyệt được lưu."""
    monkeypatch.syspath_prepend(str(ROOT))
    script = runpy.run_path(str(ROOT / "scripts" / "record_voice_pack.py"))
    scope = script["Session"].run.__globals__
    keys = iter([" ", " ", " ", " ", "p", "\r", "n", " ", " ", "q"])
    shown: list[str] = []

    def show(top: str, text: str, status: str, color: str) -> str:
        shown.append(status)
        return next(keys)

    sounds = iter([np.zeros(RATE, np.float32), tone(), np.zeros(RATE, np.float32)])
    scope["show"] = show
    scope["Take"] = lambda rate, device: Mock(full=False, finish=lambda: next(sounds))
    # Script nạp gói src.focuscam nên dùng đúng lớp của nó.
    pack, trial = (scope["VoicePack"](tmp_path / n) for n in ("human", "thử"))
    clips = [Clip(f"a.light.{n}", f"câu {n}") for n in (1, 2, 3)]
    player = FakePlayer()
    session = script["Session"](config.voice, None, player, pack, trial)
    assert session.run(clips) == 1
    assert list(pack.clips) == ["a.light.1"]
    assert (tmp_path / "human" / "a.light.1.wav").is_file()
    assert len(player.played) == 2  # Tự phát sau khi thu, rồi phím P
    assert any("Không nghe thấy tiếng nói" in s for s in shown)
