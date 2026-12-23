"""Điểm khởi chạy FocusCam từ thư mục dự án, không cần cài gói cục bộ."""

import argparse
import logging
import time
from contextlib import ExitStack, suppress
from dataclasses import replace
from functools import partial
from pathlib import Path

import numpy as np
from platformdirs import user_downloads_path
from yaml import YAMLError

from src.focuscam import __version__
from src.focuscam.activity.arbiter import Arbiter
from src.focuscam.activity.monitor import ActivityMonitor
from src.focuscam.activity.recognizer import ActivityRecognizer, BaseActivityRecognizer
from src.focuscam.alerts.config import load_alerts
from src.focuscam.alerts.engine import AlertEngine
from src.focuscam.alerts.notifiers import OverlayNotifier, SoundNotifier
from src.focuscam.analysis import FaceAnalysis
from src.focuscam.app import FocusCamApp
from src.focuscam.behavior.classifier import RuleBasedClassifier
from src.focuscam.behavior.monitor import BehaviorMonitor, ClassifierFactory
from src.focuscam.calibration.session import Calibrator
from src.focuscam.calibration.storage import CalibrationStore
from src.focuscam.camera.latest import LatestCamera
from src.focuscam.camera.stream import CameraStream
from src.focuscam.clock import Clock, MonotonicClock
from src.focuscam.conditions import ConditionMonitor
from src.focuscam.consent import ensure_consent
from src.focuscam.detectors.primary_person import PrimaryFaceDetector, PrimaryTracker
from src.focuscam.detectors.scene import build_scene
from src.focuscam.diagnostics import describe
from src.focuscam.errors import UNKNOWN, code_of, open_log
from src.focuscam.features.extractor import FeatureExtractor
from src.focuscam.fps import FPSCounter
from src.focuscam.model import ModelError
from src.focuscam.platform.factory import PlatformServices, get_platform_services
from src.focuscam.platform.paths import app_folder, managed_config, migrate
from src.focuscam.platform.process import setup_process
from src.focuscam.platform.speak import speak
from src.focuscam.replay import describe_replay, replay
from src.focuscam.resume import ResumeCard
from src.focuscam.scoring.focus_scorer import FocusScorer
from src.focuscam.settings import ROOT, Settings, load_settings, read_config
from src.focuscam.speech.microphone import Microphone
from src.focuscam.speech.pipeline import SpeechPipeline
from src.focuscam.speech.transcriber import load_transcriber
from src.focuscam.speech.vad import CHUNK, SileroVad, VoiceMeter
from src.focuscam.speech.worker import Worker
from src.focuscam.storage.journal import ActivityJournal
from src.focuscam.storage.mydata import UPDATE_CHOICE, MyData
from src.focuscam.storage.recording import read_recording
from src.focuscam.ui.data_screen import DataScreen
from src.focuscam.ui.overlay import Overlay, window_size
from src.focuscam.ui.support_screen import SupportScreen
from src.focuscam.ui.update_screen import UpdateScreen
from src.focuscam.ui.window import PreviewWindow
from src.focuscam.update import Updater
from src.focuscam.utils.advisor import ProfileAdvisor
from src.focuscam.utils.quality import QualityController
from src.focuscam.vision.client import VisionClient
from src.focuscam.vision.companion import Companion
from src.focuscam.vision.observer import VisionUnavailable
from src.focuscam.voice.lines import LinePicker, load_lines
from src.focuscam.voice.pack import VoicePack
from src.focuscam.voice.speaker import VoiceSpeaker

AI_VENV = ROOT / ".venv-ai"


def _analysis(config: Settings, check: bool, monitor: BehaviorMonitor) -> FaceAnalysis:
    logging.info("Đang khởi tạo MediaPipe và YOLO11n trên máy...")
    from src.focuscam.detectors.face import FaceDetector

    with ExitStack() as cleanup:
        primary = config.primary_person
        follower = FaceDetector(config.face)
        cleanup.callback(follower.close)
        scanner = FaceDetector(config.face, primary.max_faces)
        cleanup.callback(scanner.close)
        tracker = PrimaryTracker(primary, config.behavior.absent_s)
        scene = build_scene(config.sensors, primary)
        cleanup.callback(scene.close)
        pipeline = FaceAnalysis(
            detector=PrimaryFaceDetector(follower, scanner, tracker, primary),
            extractor=FeatureExtractor(config.pose),
            calibration=Calibrator(config.calibration),
            store=None if check else CalibrationStore(config.calibration.path),
            show_axes=config.pose.show_axes,
            monitor=monitor,
            scene_detector=scene,
            tracker=tracker,
            conditions=ConditionMonitor(config.conditions),
        )
        cleanup.pop_all()
        return pipeline


def build_monitor(
    config: Settings,
    clock: Clock,
    classifier_factory: ClassifierFactory | None = None,
    recognizer: BaseActivityRecognizer | None = None,
    arbiter: Arbiter | None = None,
) -> BehaviorMonitor:
    """Bộ luật và điểm, dùng chung cho camera thật và phát lại."""
    factory = classifier_factory or (
        lambda base: RuleBasedClassifier(config.behavior, base)
    )
    model = recognizer or ActivityRecognizer(
        config.activity, config.behavior, config.sensors.food_classes
    )
    activity = ActivityMonitor(
        config.activity, model, config.behavior.timeline_s, arbiter
    )
    return BehaviorMonitor(
        config.behavior, factory, FocusScorer(config.scoring, clock), activity
    )


def _speech(
    config: Settings, clock: Clock, services: PlatformServices
) -> SpeechPipeline:
    cfg = config.speech
    mic = Microphone(
        cfg, clock, services.permissions, config.camera.permission_timeout_s
    )
    return SpeechPipeline(
        cfg,
        mic,
        Worker(load_transcriber, cfg.models_for(services.engines), cfg.language)
        if cfg.captions
        else None,
        VoiceMeter(mic, lambda: SileroVad(cfg.vad.model_path)),
    )


def _connect_ai(config: Settings) -> VisionClient:
    """Thư viện AI cần bản OpenCV và NumPy khác nên nằm trong .venv-ai."""
    cfg = config.ai
    places = (AI_VENV / "bin" / "python", AI_VENV / "Scripts" / "python.exe")
    python = next((p for p in places if p.exists()), None)
    if python is None:
        raise VisionUnavailable("Chưa cài AI. Chạy: python3 tasks.py install-ai")
    command = [str(python), "-m", "src.focuscam.vision.child"]
    setup = {"path": str(cfg.local_path)}
    return VisionClient(command, setup, cfg.load_timeout_s, cfg.timeout_s, ROOT)


def build_window(
    config: Settings, clock: Clock, services: PlatformServices
) -> PreviewWindow:
    """Cửa sổ có trước cả model vì phải hỏi ý người dùng trước."""
    preview = config.preview
    if preview.scale == "auto":
        preview = replace(preview, scale=services.display_scale(*window_size(preview)))
    return PreviewWindow(preview, clock, config.overlay)


def _support(window: PreviewWindow, config: Settings) -> SupportScreen:
    def text() -> str:
        try:
            raw = read_config(managed=managed_config())
        except (OSError, ValueError, YAMLError):  # Tệp của tổ chức hỏng vẫn xuất được
            raw = read_config()
        return describe(raw, config.support)

    return SupportScreen(window, text, user_downloads_path())


def build_app(
    config: Settings,
    check: bool,
    clock: Clock | None = None,
    classifier_factory: ClassifierFactory | None = None,
    recognizer: BaseActivityRecognizer | None = None,
    window: PreviewWindow | None = None,
    updater: Updater | None = None,
) -> FocusCamApp:
    """Lắp ghép các thành phần trước khi bật camera."""
    clock = clock or MonotonicClock()
    services = get_platform_services(config.platform)
    window = window or build_window(config, clock, services)
    use_ai = config.ai.provider != "off" and not check
    arbiter = Arbiter(config.ai, config.activity) if use_ai else None
    monitor = build_monitor(config, clock, classifier_factory, recognizer, arbiter)
    rules = None if check else load_alerts()  # Đọc trước để lỗi YAML dừng sớm
    lines = None if rules is None else load_lines(r.name for r in rules.rules)
    speech = None if check else _speech(config, clock, services)
    analysis = _analysis(config, check, monitor)
    journal, cfg = None, config.journal
    alerts = banner = ai = resume = data = None
    if rules is not None and lines is not None:
        keep = config.privacy.keep_days
        store = MyData(config, ROOT)
        app_path, remove = app_folder(), services.uninstall
        data = DataScreen(
            window,
            store,
            user_downloads_path(),
            keep,
            _support(window, config),
            updater,
            partial(remove, app_path) if app_path and remove else None,
        )
        if old := store.purge(time.time()):
            logging.info("Đã tự xóa %d phiên cũ hơn %d ngày.", old, keep)
        journal = ActivityJournal(cfg, clock, config.activity.level_labels)
        banner = OverlayNotifier(clock, rules.banner_s)
        voice = VoiceSpeaker(
            services.player(),
            services.system_voice(rules.voices),
            [VoicePack.load(config.voice.root / p) for p in config.voice.packs],
            config.voice.pause_s,
        )
        if speech is not None:
            speech.speaking = lambda: voice.speaking
        channels = {
            "overlay": banner,
            "notify": services.notifier(rules.title),
            "sound": SoundNotifier(services.player(), rules.sound),
            "voice": voice,
        }
        alerts = AlertEngine(rules, channels, LinePicker(lines))
        card = OverlayNotifier(clock, config.resume.card_s)
        resume = ResumeCard(config.resume, services.desktop(), card)
        if arbiter is not None:
            ai = Companion(config.ai, lambda: _connect_ai(config), arbiter, banner.send)
    return FocusCamApp(
        LatestCamera(
            CameraStream(config.camera, services.camera, services.permissions)
        ),
        window,
        FPSCounter(config.preview.fps_window),
        clock=clock,
        analysis=analysis,
        journal=journal,
        snapshots=cfg.snapshots_dir if cfg.save_snapshots and not check else None,
        alerts=alerts,
        banner=banner,
        quality=QualityController(config.quality),
        advisor=ProfileAdvisor(config.performance, banner.send) if banner else None,
        recordings=None if check else cfg.recordings_dir,
        speech=speech,
        save_transcripts=config.speech.save_transcripts,
        ai=ai,
        resume=resume,
        data=data,
    )


def self_test(config: Settings) -> int:
    """Nạp mọi model và thư viện với một ảnh đen; không mở camera, mic hay dữ liệu."""
    import sounddevice  # noqa: F401 - thiếu PortAudio thì lỗi ngay ở đây

    clock = MonotonicClock()
    get_platform_services(config.platform)
    load_lines(rule.name for rule in load_alerts().rules)
    frame = np.zeros((config.camera.height, config.camera.width, 3), np.uint8)
    analysis = _analysis(config, True, build_monitor(config, clock))
    try:
        for i in range(2):  # Dáng và tay chạy xen kẽ ở hai khung
            result = analysis.process(frame, i / 30)
    finally:
        analysis.close()
    scene = analysis.scene_detector
    if scene is None or scene.disabled:
        raise ModelError(f"Thiếu phần nhận: {scene.disabled if scene else 'tất cả'}")
    vad = SileroVad(config.speech.vad.model_path)
    vad.probability(np.zeros(CHUNK, np.float32))
    Overlay(config.preview, config.overlay).render(frame, 30.0, result)
    print(f"FocusCam {__version__} chạy tốt.")
    return 0


def _update(window: PreviewWindow, updater: Updater, config: Settings) -> None:
    app = app_folder()
    if app is None:
        return  # Từ mã nguồn thì cập nhật bằng Git
    install = get_platform_services(config.platform).install_update
    limit = config.update.test_timeout_s
    UpdateScreen(window, updater, lambda path: install(path, app, limit)).offer()


def _show_problem(
    window: PreviewWindow | None,
    config: Settings | None,
    updater: Updater | None,
    code: str,
    error: Exception,
) -> None:
    config = config or load_settings()  # Tệp của tổ chức hỏng thì dùng mặc định
    if window is None:
        services = get_platform_services(config.platform)
        window = build_window(config, MonotonicClock(), services)
    _support(window, config).problem(code, str(error) or type(error).__name__)
    if updater is not None:  # Bản mới có thể đã sửa chính lỗi này
        _update(window, updater, config)
    window.close()


def main() -> int:
    """Khởi tạo các thành phần và trả mã thoát cho Terminal."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    parser = argparse.ArgumentParser(description="FocusCam • Theo dõi tập trung")
    parser.add_argument(
        "--check", action="store_true", help="Thử camera và model, không lưu mốc."
    )
    parser.add_argument(
        "--replay", type=Path, metavar="TỆP", help="Phát lại tệp ghi bằng phím R."
    )
    parser.add_argument(
        "--self-test", action="store_true", help="Thử model và thư viện, không camera."
    )
    # Hai cờ dưới do bộ gỡ của Windows và giọng SAPI5 gọi.
    parser.add_argument("--delete-data", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--speak", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.delete_data and app_folder() is None:
        parser.error("--delete-data chỉ dùng cho bản cài. Hãy bấm T trong ứng dụng.")
    if args.speak:
        speak(*args.speak)
        return 0
    window: PreviewWindow | None = None
    updater: Updater | None = None
    config: Settings | None = None
    clock = MonotonicClock()
    try:
        config = load_settings(managed=managed_config())
        if args.self_test:
            return self_test(config)
        if args.delete_data:
            MyData(config, ROOT).delete_all()
            with suppress(OSError):  # Còn tệp lạ của người dùng thì giữ thư mục
                config.data_dir.rmdir()
            return 0
        if args.replay is not None:
            events, company = replay(read_recording(args.replay), config, build_monitor)
            print(describe_replay(events, company, config))
            return 0
        if not args.check:
            migrate(ROOT, config.data_dir)
        window = build_window(config, clock, get_platform_services(config.platform))
        privacy = config.privacy
        if not ensure_consent(privacy.consent_path, window, privacy.keep_days):
            window.close()
            logging.info("Bạn chưa đồng ý nên camera không được mở.")
            return 0
        open_log(config.support)
        if not args.check:
            services = get_platform_services(config.platform)
            choice = config.data_dir / UPDATE_CHOICE
            updater = Updater(config.update, services.package, choice)
            updater.start()
        app = build_app(config, args.check, clock, window=window, updater=updater)
        app.run(config.preview.check_seconds if args.check else None)
        if updater is not None:
            _update(window, updater, config)
    except KeyboardInterrupt:
        logging.info("Đã dừng FocusCam.")
    except Exception as exc:  # Bản cài không có Terminal, lỗi nào cũng phải hiện ra
        code = code_of(exc)
        logging.error("[%s] %s", code, exc, exc_info=code == UNKNOWN)
        quiet = args.check or args.replay or args.self_test or args.delete_data
        if not quiet:
            with suppress(Exception):  # Không vẽ được cửa sổ thì còn dòng log ở trên
                _show_problem(window, config, updater, code, exc)
        return 1
    return 0


if __name__ == "__main__":
    setup_process()
    raise SystemExit(main())
