"""Factory, đường dẫn và các bộ chọn thiết bị, chạy như nhau trên mọi máy."""

import logging
import multiprocessing
import pickle
import subprocess
import sys
import threading
from base64 import b64decode
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import cv2
import numpy as np
import pytest
from platformdirs.macos import MacOS
from platformdirs.windows import Windows

from focuscam.platform import accelerator, factory, paths, process
from focuscam.platform.base import PlatformError
from focuscam.platform.common import PlyerNotifier, SoundDevicePlayer
from focuscam.platform.config import PlatformSettings
from focuscam.platform.factory import get_platform_services
from focuscam.platform.macos import MacPermissions, OsascriptNotifier, SayVoice
from focuscam.platform.windows import Sapi5Voice, ToastNotifier, WindowsPermissions
from focuscam.settings import SettingsError, load_settings

ROOT = Path(__file__).resolve().parents[1]
AUTO = PlatformSettings("auto", "auto", "auto")
VOICES = {"say": "Linh", "sapi5": "An"}


@pytest.fixture
def system(monkeypatch: pytest.MonkeyPatch):
    """Giả lập hệ điều hành với đủ hoặc thiếu công cụ."""

    def use(name: str, tools: bool = True) -> None:
        monkeypatch.setattr(sys, "platform", name)
        monkeypatch.setattr(factory, "which", lambda _: "x" if tools else None)
        monkeypatch.setattr(factory, "find_spec", lambda _: object() if tools else None)

    return use


@pytest.mark.parametrize(
    ("name", "apis", "permissions", "notifier", "voice", "engines"),
    [
        (
            "darwin",
            (cv2.CAP_AVFOUNDATION,),
            MacPermissions,
            OsascriptNotifier,
            SayVoice,
            ("mlx", "faster"),
        ),
        (
            "win32",
            (cv2.CAP_MSMF, cv2.CAP_DSHOW),
            WindowsPermissions,
            ToastNotifier,
            Sapi5Voice,
            ("faster",),
        ),
    ],
)
def test_factory_picks_adapters(
    system, name, apis, permissions, notifier, voice, engines
) -> None:
    system(name)
    found = get_platform_services(AUTO)
    assert found.camera.apis == apis and found.engines == engines
    assert (found.camera.fourcc == "MJPG") == (name == "win32")
    assert type(found.permissions) is permissions
    assert type(found.notifier("T")) is notifier
    assert type(found.system_voice(VOICES)) is voice
    assert found.system_voice(VOICES).voice == VOICES[found.voice_name]


def test_config_overrides_and_missing_tools(system, caplog) -> None:
    """Config thắng hệ điều hành; thiếu công cụ thì dùng plyer."""
    system("win32")
    found = get_platform_services(PlatformSettings("dshow", "plyer", "auto"))
    assert found.camera.apis == (cv2.CAP_DSHOW,)
    assert type(found.notifier("T")) is PlyerNotifier
    assert caplog.text == ""
    system("win32", tools=False)
    assert type(get_platform_services(AUTO).notifier("T")) is PlyerNotifier
    assert "plyer" in caplog.text and "pyttsx3" in caplog.text
    system("linux")
    with pytest.raises(PlatformError, match="linux"):
        get_platform_services(AUTO)


def test_only_factory_checks_the_system() -> None:
    """Giữ đúng nguyên tắc: không rải kiểm tra hệ điều hành khắp code."""
    files = [ROOT / n for n in ("main.py", "tasks.py", "download_model.py")]
    files += [*(ROOT / "src").rglob("*.py"), *(ROOT / "scripts").glob("*.py")]
    marks = "sys.platform", "platform.system(", "os.name", "import platform"
    found = {
        f.name for f in files if any(m in f.read_text(encoding="utf-8") for m in marks)
    }
    assert found == {"factory.py"}


def test_bad_platform_name_is_a_settings_error(tmp_path: Path) -> None:
    text = (ROOT / "config" / "default.yaml").read_text(encoding="utf-8")
    path = tmp_path / "bad.yaml"
    path.write_text(text.replace("camera: auto", "camera: v4l2"), encoding="utf-8")
    with pytest.raises(SettingsError, match="platform.camera"):
        load_settings(path)


def test_windows_commands_never_expose_text_to_powershell() -> None:
    """Câu nhắc nằm trong base64 hoặc argv, không lẫn vào mã lệnh."""
    tricky = "'; $(Remove-Item x) `\" đừng quên"
    args = ToastNotifier("Tiêu đề").command(tricky)
    assert args[0] == "powershell.exe" and "Remove-Item" not in args[-1]
    encoded = args[-1].split("(Text '")[2].split("'")[0]
    assert b64decode(encoded).decode() == tricky
    voice = Sapi5Voice("An").command(tricky)
    assert voice[-2:] == ["An", tricky] and tricky not in voice[2]
    help_text = WindowsPermissions().help("micro")
    assert "Microphone" in help_text and "desktop apps" in help_text


def test_sapi5_script_selects_the_voice(tmp_path: Path) -> None:
    """Chạy thật đoạn mã của tiến trình con với pyttsx3 giả."""
    (tmp_path / "pyttsx3.py").write_text(
        "class V: name='Microsoft An'; id='an'\n"
        "class E:\n"
        " def getProperty(s, k): return [V]\n"
        " def setProperty(s, k, v): print(k, v)\n"
        " def say(s, t): print(ascii(t))\n"
        " def runAndWait(s): print('xong')\n"
        "init = lambda name: E()\n",
        encoding="utf-8",
    )
    args = Sapi5Voice("an").command("nghỉ nhé")
    out = subprocess.run(
        args, cwd=tmp_path, capture_output=True, text=True, timeout=20, check=True
    )
    assert out.stdout.split("\n")[:3] == ["voice an", ascii("nghỉ nhé"), "xong"]


def test_player_joins_files_and_reports_the_end(monkeypatch, caplog) -> None:
    """Loa mở chậm không chặn; hết tiếng, bị dừng hay lỗi đều báo về."""

    class Stop(Exception):
        pass

    gate, device, files = threading.Event(), Mock(CallbackStop=Stop), Mock()
    parts = iter([np.ones((3, 1)), np.full((2, 1), 2.0)])
    files.read.side_effect = lambda *a, **k: (gate.wait(5) and next(parts), 48000)
    monkeypatch.setitem(sys.modules, "sounddevice", device)
    monkeypatch.setitem(sys.modules, "soundfile", files)
    player = SoundDevicePlayer()
    done = player.play(Path("a.wav"), Path("b.wav"))
    device.OutputStream.assert_not_called()  # play đã trả về dù chưa đọc xong tệp
    gate.set()
    player._worker.submit(int).result(5)
    options = device.OutputStream.call_args.kwargs
    out = np.zeros((4, 1))
    options["callback"](out, 4, None, None)
    assert out[:, 0].tolist() == [1, 1, 1, 2] and not done.done()
    with pytest.raises(Stop):
        options["callback"](out, 4, None, None)
    assert out[:, 0].tolist() == [2, 0, 0, 0]
    options["finished_callback"]()
    options["finished_callback"]()
    assert done.result(1) is None
    player.stop()
    player._worker.submit(int).result(5)
    stream = device.OutputStream.return_value
    assert [c[0] for c in stream.method_calls] == ["start", "abort", "close"]
    files.read.side_effect = OSError("hỏng")
    with pytest.raises(OSError, match="hỏng"):
        player.play(Path("b.wav")).result(5)
    assert "b.wav" in caplog.text


def test_plyer_failure_is_logged(monkeypatch, caplog) -> None:
    library = Mock()
    monkeypatch.setitem(sys.modules, "plyer", library)
    PlyerNotifier("T")._notify("chào")
    assert library.notification.notify.call_args.kwargs["message"] == "chào"
    monkeypatch.setitem(sys.modules, "plyer", None)
    PlyerNotifier("T")._notify("chào")
    assert "Không hiện được thông báo" in caplog.text


@pytest.mark.parametrize(
    ("device", "available", "first"),
    [
        ("auto", ["CoreMLExecutionProvider"], "CoreMLExecutionProvider"),
        (
            "auto",
            ["OpenVINOExecutionProvider", "CUDAExecutionProvider"],
            "CUDAExecutionProvider",
        ),
        ("auto", ["OpenVINOExecutionProvider"], "OpenVINOExecutionProvider"),
        ("auto", [], accelerator.CPU),
        ("cpu", ["CoreMLExecutionProvider"], accelerator.CPU),
        ("cuda", ["CoreMLExecutionProvider"], accelerator.CPU),
    ],
)
def test_yolo_provider(device: str, available: list[str], first: str, caplog) -> None:
    found = accelerator.onnx_providers(device, [*available, accelerator.CPU])
    assert (found[0] if isinstance(found[0], str) else found[0][0]) == first
    assert found[-1] == accelerator.CPU
    assert ("chuyển sang CPU" in caplog.text) == (device == "cuda")


@pytest.mark.parametrize(
    ("mps", "cuda", "asked", "found"),
    [
        (True, True, "auto", "mps"),
        (False, True, "auto", "cuda"),
        (False, False, "auto", "cpu"),
        (True, False, "cpu", "cpu"),
        (False, False, "cuda", "cpu"),
    ],
)
def test_torch_device(monkeypatch, mps, cuda, asked, found) -> None:
    torch = Mock()
    torch.backends.mps.is_available.return_value = mps
    torch.cuda.is_available.return_value = cuda
    monkeypatch.setitem(sys.modules, "torch", torch)
    assert accelerator.torch_device(asked) == found


def test_whisper_uses_int8_without_nvidia(monkeypatch) -> None:
    library = Mock(get_cuda_device_count=Mock(return_value=0))
    monkeypatch.setitem(sys.modules, "ctranslate2", library)
    assert accelerator.whisper_device() == ("cpu", "int8")


def test_speech_models_follow_the_system(config) -> None:
    """Mỗi bộ nhận dạng tải đúng định dạng model của mình."""
    speech = config.speech
    (faster,) = speech.models_for(("faster",))
    assert faster.repo.startswith("Systran/")
    assert [m.engine for m in speech.models_for(("mlx", "faster"))] == ["mlx", "faster"]
    forced = replace(speech, engine="faster")
    assert forced.models_for(("mlx", "faster")) == (faster,)
    pickle.dumps(speech.models)  # Đi sang tiến trình spawn


def test_user_data_follows_system_convention(
    tmp_path: Path, config, monkeypatch
) -> None:
    folder = "platformdirs.windows.get_win_folder"
    monkeypatch.setattr(folder, lambda name: f"LocalAppData/{name}")
    assert config.data_dir == paths.user_data_dir()
    for path in (config.journal.path, config.speech.lips.data_dir):
        assert path.is_relative_to(config.data_dir)
    options = {"appname": "FocusCam", "appauthor": False}
    assert MacOS(**options).user_data_path.parts[-2:] == (
        "Application Support",
        "FocusCam",
    )
    assert Windows(**options).user_data_path.parts[-2:] == (
        "CSIDL_LOCAL_APPDATA",
        "FocusCam",
    )
    text = (ROOT / "config" / "default.yaml").read_text(encoding="utf-8")
    custom = tmp_path / "custom.yaml"
    place = (tmp_path / "riêng").as_posix()
    text = text.replace("data_dir: null", f"data_dir: {place}")
    custom.write_text(text, encoding="utf-8")
    assert load_settings(custom).journal.path == tmp_path / "riêng" / "focuscam.sqlite"


def test_old_data_is_copied_once(tmp_path: Path, caplog) -> None:
    """Bản gốc còn nguyên, dữ liệu mới không bao giờ bị ghi đè."""
    project, target = tmp_path / "dự án", tmp_path / "App Support" / "FocusCam"
    paths.migrate(project, target)
    assert not target.exists()
    (project / "data" / "lips").mkdir(parents=True)
    (project / "reports").mkdir()
    (project / "data" / "calibration.json").write_text("cũ", encoding="utf-8")
    (project / "data" / "lips" / "a.npz").write_bytes(b"1")
    (project / "reports" / "phien_1.csv").write_text("x", encoding="utf-8")
    with caplog.at_level(logging.INFO):
        paths.migrate(project, target)
    copied = {p.relative_to(target).as_posix() for p in target.rglob("*.*")}
    assert copied == {"calibration.json", "lips/a.npz", "reports/phien_1.csv"}
    assert (project / "data" / "calibration.json").is_file()
    (target / "calibration.json").write_text("mới", encoding="utf-8")
    paths.migrate(project, target)
    assert (target / "calibration.json").read_text(encoding="utf-8") == "mới"
    assert [p.name for p in target.parent.iterdir()] == ["FocusCam"]


def test_spawn_everywhere(monkeypatch) -> None:
    start = Mock()
    monkeypatch.setattr(multiprocessing, "set_start_method", start)
    process.setup_process()
    start.assert_called_once_with("spawn", force=True)
    for name in ("main.py", "download_model.py"):
        assert "    setup_process()\n" in (ROOT / name).read_text(encoding="utf-8")
    for script in (ROOT / "scripts").glob("*.py"):
        text = script.read_text(encoding="utf-8")
        assert '__name__ == "__main__":\n    setup_process()\n' in text, script.name


def test_bundled_font_draws_vietnamese() -> None:
    """Không chữ có dấu nào rơi vào ô vuông thiếu nét."""
    from focuscam.ui.style import font

    for bold in (False, True):
        face = font(40, bold)
        missing = bytes(face.getmask("\uffff"))
        # Phông có hinting làm mỗi lần vẽ chữ chậm gấp bốn.
        assert b"fpgm" not in Path(str(face.path)).read_bytes()[:512]
        for char in "ăâđêôơưẢạấẫệịớợứữựỳỹ—−·×…":
            assert bytes(face.getmask(char)) != missing, char
    assert (
        "OPEN FONT LICENSE"
        in (ROOT / "assets" / "fonts" / "OFL.txt").read_text(encoding="utf-8").upper()
    )
