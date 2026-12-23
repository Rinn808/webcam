"""Lệnh mic-check với thiết bị giả, không thu âm thật."""

import runpy
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from conftest import FakePermissions

from focuscam.speech.microphone import RATE

ROOT = Path(__file__).resolve().parents[1]
DEVICES = [
    {"name": "Loa", "max_input_channels": 0},
    {"name": "iPhone Microphone", "max_input_channels": 1},
    {"name": "MacBook Pro Microphone", "max_input_channels": 1},
]


@pytest.fixture
def check(monkeypatch, config):
    """Chạy script với micro mặc định là iPhone; trả mã thoát và mức âm lượng giả."""
    script = runpy.run_path(str(ROOT / "scripts" / "mic_check.py"))
    space = script["main"].__globals__

    def run(volume=0.1, voice=0.9, error=None, devices=DEVICES, found=True):
        inputs = [d for d in devices if d["max_input_channels"]]

        def query(name=None, kind=None):
            if kind is None:
                return devices
            if not inputs or not found:
                raise ValueError("No input device")
            return inputs[0]

        device = Mock(query_devices=query)
        monkeypatch.setitem(sys.modules, "sounddevice", device)
        take = Mock()
        take.return_value.finish.return_value = np.full(3 * RATE, volume, np.float32)
        services = SimpleNamespace(permissions=FakePermissions(error))
        vad = Mock(side_effect=voice if isinstance(voice, Exception) else None)
        vad.return_value.probability.return_value = voice
        monkeypatch.setitem(space, "Take", take)
        monkeypatch.setitem(space, "SileroVad", vad)
        monkeypatch.setitem(space, "get_platform_services", lambda _: services)
        monkeypatch.setitem(space, "sleep", lambda _: None)
        return space["main"](), take

    return run


def test_lists_microphones_and_measures(check, capsys) -> None:
    code, take = check()
    out = capsys.readouterr().out
    assert code == 0 and "Micro hoạt động tốt" in out
    assert "* iPhone Microphone" in out and "  MacBook Pro Microphone" in out
    assert "Loa" not in out and "đã cho phép" in out
    assert "-20 dBFS" in out and "90%" in out
    take.return_value.finish.assert_called_once()


def test_silent_default_suggests_another_microphone(check, capsys) -> None:
    """Micro mặc định hay nhảy sang iPhone đang để trong túi."""
    code, _ = check(volume=0.0)
    out = capsys.readouterr().out
    assert code == 1 and 'speech.device: "MacBook Pro Microphone"' in out


def test_silent_only_microphone(check, capsys) -> None:
    code, _ = check(volume=0.0, devices=DEVICES[1:2])
    out = capsys.readouterr().out
    assert code == 1 and "âm lượng đầu vào" in out and "speech.device" not in out


def test_sound_without_voice(check, capsys) -> None:
    code, _ = check(voice=0.1)
    assert code == 1 and "không giống giọng nói" in capsys.readouterr().out


def test_refused_permission_records_nothing(check, capsys) -> None:
    code, take = check(error=PermissionError("Chưa cấp quyền"))
    out = capsys.readouterr().out
    assert code == 1 and "Chưa cấp quyền" in out and "Privacy micro" in out
    take.assert_not_called()


def test_no_microphone_at_all(check, capsys) -> None:
    code, take = check(devices=DEVICES[:1])
    assert code == 1 and "Không tìm thấy micro" in capsys.readouterr().out
    take.assert_not_called()


def test_mistyped_device_lists_valid_names(check, capsys) -> None:
    """Không khuyên chạy lại chính lệnh này."""
    code, take = check(found=False)
    out = capsys.readouterr().out
    assert code == 1 and "speech.device" in out and "mic-check" not in out
    assert "iPhone Microphone" in out
    take.assert_not_called()


def test_missing_vad_still_reports_loudness(check, capsys) -> None:
    from src.focuscam.model import ModelError

    code, _ = check(voice=ModelError("thiếu tệp"))
    out = capsys.readouterr().out
    assert code == 0 and "-20 dBFS" in out and "thiếu tệp" in out
