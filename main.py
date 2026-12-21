"""Điểm khởi chạy FocusCam từ thư mục dự án, không cần cài gói cục bộ."""

import argparse
import logging
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path

import cv2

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
from src.focuscam.camera.stream import CameraError, CameraStream
from src.focuscam.clock import Clock, MonotonicClock
from src.focuscam.detectors.primary_person import PrimaryFaceDetector, PrimaryTracker
from src.focuscam.detectors.scene import build_scene
from src.focuscam.features.extractor import FeatureExtractor
from src.focuscam.fps import FPSCounter
from src.focuscam.lipread.commands import load_commands
from src.focuscam.lipread.reader import load_reader, reader_ready
from src.focuscam.model import ModelError
from src.focuscam.platform.base import PlatformError
from src.focuscam.platform.factory import PlatformServices, get_platform_services
from src.focuscam.platform.paths import migrate
from src.focuscam.platform.process import setup_process
from src.focuscam.replay import describe_replay, replay
from src.focuscam.scoring.focus_scorer import FocusScorer
from src.focuscam.settings import ROOT, Settings, SettingsError, load_settings
from src.focuscam.speech.microphone import Microphone
from src.focuscam.speech.pipeline import SpeechPipeline
from src.focuscam.speech.transcriber import load_transcriber
from src.focuscam.speech.vad import SileroVad, VoiceMeter
from src.focuscam.speech.worker import Worker
from src.focuscam.storage.journal import ActivityJournal
from src.focuscam.storage.recording import RecordingError, read_recording
from src.focuscam.ui.overlay import window_size
from src.focuscam.ui.window import PreviewWindow
from src.focuscam.utils.advisor import ProfileAdvisor
from src.focuscam.utils.quality import QualityController
from src.focuscam.voice.lines import LinePicker, load_lines
from src.focuscam.voice.pack import VoicePack
from src.focuscam.voice.speaker import VoiceSpeaker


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
        )
        cleanup.pop_all()
        return pipeline


def build_monitor(
    config: Settings,
    clock: Clock,
    classifier_factory: ClassifierFactory | None = None,
    recognizer: BaseActivityRecognizer | None = None,
) -> BehaviorMonitor:
    """Bộ luật và điểm, dùng chung cho camera thật và phát lại."""
    factory = classifier_factory or (
        lambda base: RuleBasedClassifier(config.behavior, base)
    )
    model = recognizer or ActivityRecognizer(
        config.activity, config.behavior, config.sensors.food_classes
    )
    activity = ActivityMonitor(config.activity, model, config.behavior.timeline_s)
    return BehaviorMonitor(
        config.behavior, factory, FocusScorer(config.scoring, clock), activity
    )


def _speech(
    config: Settings, clock: Clock, services: PlatformServices
) -> SpeechPipeline:
    cfg = config.speech
    models = cfg.models_for(services.engines)
    mic = Microphone(
        cfg, clock, services.permissions, config.camera.permission_timeout_s
    )
    return SpeechPipeline(
        cfg,
        mic,
        Worker(load_transcriber, models, cfg.language),
        Worker(load_reader, cfg.lips) if reader_ready(cfg.lips) else None,
        load_commands(),
        VoiceMeter(mic, lambda: SileroVad(cfg.vad.model_path)),
    )


def build_app(
    config: Settings,
    check: bool,
    clock: Clock | None = None,
    classifier_factory: ClassifierFactory | None = None,
    recognizer: BaseActivityRecognizer | None = None,
) -> FocusCamApp:
    """Lắp ghép các thành phần trước khi bật camera."""
    clock = clock or MonotonicClock()
    services = get_platform_services(config.platform)
    preview = config.preview
    if preview.scale == "auto":
        preview = replace(preview, scale=services.display_scale(*window_size(preview)))
    window = PreviewWindow(preview, clock, config.overlay)
    monitor = build_monitor(config, clock, classifier_factory, recognizer)
    rules = None if check else load_alerts()  # Đọc trước để lỗi YAML dừng sớm
    lines = None if rules is None else load_lines(r.name for r in rules.rules)
    speech = None if check else _speech(config, clock, services)
    analysis = _analysis(config, check, monitor)
    journal, cfg = None, config.journal
    alerts = banner = None
    if rules is not None and lines is not None:
        journal = ActivityJournal(cfg, clock, config.activity.level_labels)
        banner = OverlayNotifier(clock, rules.banner_s)
        channels = {
            "overlay": banner,
            "notify": services.notifier(rules.title),
            "sound": SoundNotifier(services.player(), rules.sound),
            "voice": VoiceSpeaker(
                services.player(),
                services.system_voice(rules.voices),
                [VoicePack.load(config.voice.root / p) for p in config.voice.packs],
                config.voice.pause_s,
            ),
        }
        alerts = AlertEngine(rules, channels, LinePicker(lines))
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
    )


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
    args = parser.parse_args()
    try:
        config = load_settings()
        if args.replay is not None:
            events, company = replay(read_recording(args.replay), config, build_monitor)
            print(describe_replay(events, company, config))
            return 0
        if not args.check:
            migrate(ROOT, config.data_dir)
        app = build_app(config, args.check)
        app.run(config.preview.check_seconds if args.check else None)
    except KeyboardInterrupt:
        logging.info("Đã dừng FocusCam.")
    except (
        CameraError,
        PlatformError,
        SettingsError,
        ModelError,
        RecordingError,
    ) as exc:
        logging.error("%s", exc)
        return 1
    except ImportError as exc:
        logging.error("Kiểm tra .venv và cài lại requirements.txt. %s", exc)
        return 1
    except (cv2.error, OSError) as exc:
        logging.error("Không thể chạy cửa sổ FocusCam: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    setup_process()
    raise SystemExit(main())
