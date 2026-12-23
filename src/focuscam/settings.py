"""Đọc và kiểm tra cấu hình trước khi mở thiết bị."""

from dataclasses import dataclass, fields
from math import isfinite
from pathlib import Path
from typing import Any

import yaml

from .activity.config import ActivitySettings, SensorSettings, activity_settings
from .behavior.config import BehaviorSettings, ScoreSettings
from .platform.config import PlatformSettings
from .platform.paths import user_data_dir
from .speech.config import SpeechModel, SpeechSettings, VadSettings
from .utils.one_euro import OneEuroSettings
from .vision.config import AiSettings
from .voice.config import GeminiSettings, VoiceChoice, VoiceSettings

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PATH = ROOT / "config" / "default.yaml"
VOICE_PATH = ROOT / "config" / "voice.yaml"
# Những gì tổ chức được đặt sẵn. Mục liên quan tới quyền riêng tư cố ý không có ở đây:
# lưu ảnh, lưu lời nói, bật sẵn mic, đổi chỗ dữ liệu, màn hình đồng ý, khóa cập nhật.
MANAGED_KEYS = {
    "camera": {"index", "width", "height", "fps", "mirror", "permission_timeout_s"},
    "preview": {"scale"},
    "platform": {"camera", "notifier", "voice"},
    "performance": {"profile"},
    "speech": {"device"},
    "resume": {"track_apps"},
    "privacy": {"keep_days"},
    "update": {"enabled"},
}
MAX_PANEL_EVENTS = 5
BOX_STYLES = ("rect", "rotated", "cube3d")


class SettingsError(ValueError):
    """Không thể đọc hoặc sử dụng cấu hình."""

    code = "CFG-01"


def _check_int(key: str, value: int, minimum: int = 1) -> None:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{key} phải là số nguyên từ {minimum} trở lên")


@dataclass(frozen=True)
class CameraSettings:
    """Thiết bị và định dạng hình ảnh yêu cầu từ camera."""

    index: int
    width: int
    height: int
    fps: int
    mirror: bool
    permission_timeout_s: int

    def __post_init__(self) -> None:
        _check_int("camera.index", self.index, minimum=0)
        _check_int("camera.width", self.width)
        _check_int("camera.height", self.height)
        _check_int("camera.fps", self.fps)
        _check_int("camera.permission_timeout_s", self.permission_timeout_s)
        if not isinstance(self.mirror, bool):
            raise ValueError("camera.mirror phải là true hoặc false")


@dataclass(frozen=True)
class PreviewSettings:
    """Kích thước vùng hình, cửa sổ tính FPS và thời gian đợi phím."""

    width: int
    height: int
    fps_window: int
    poll_ms: int
    paused_poll_ms: int
    resume_delay_ms: int
    check_seconds: int
    scale: float | str = "auto"

    def __post_init__(self) -> None:
        # Chừa đủ chỗ cho hướng dẫn và chỉ báo camera.
        _check_int("preview.width", self.width, minimum=640)
        _check_int("preview.height", self.height, minimum=240)
        _check_int("preview.fps_window", self.fps_window, minimum=2)
        _check_int("preview.poll_ms", self.poll_ms)
        _check_int("preview.paused_poll_ms", self.paused_poll_ms)
        _check_int("preview.resume_delay_ms", self.resume_delay_ms)
        _check_int("preview.check_seconds", self.check_seconds)
        if self.scale != "auto" and not (
            type(self.scale) in (int, float) and 0.5 <= float(self.scale) <= 3
        ):
            raise ValueError("preview.scale phải là auto hoặc số từ 0.5 đến 3")


def _positive(key: str, value: float) -> None:
    if type(value) not in (int, float) or not isfinite(value) or value <= 0:
        raise ValueError(f"{key} phải là số dương hữu hạn")


@dataclass(frozen=True)
class FaceSettings:
    """Tham số của Face Landmarker."""

    model_path: Path
    download_timeout_s: int
    input_width: int
    min_detection_confidence: float
    min_presence_confidence: float
    min_tracking_confidence: float

    def __post_init__(self) -> None:
        _check_int("face.input_width", self.input_width)
        _check_int("face.download_timeout_s", self.download_timeout_s)
        for key in (
            "min_detection_confidence",
            "min_presence_confidence",
            "min_tracking_confidence",
        ):
            value = getattr(self, key)
            if type(value) not in (int, float) or not 0 <= value <= 1:
                raise ValueError(f"face.{key} phải nằm trong [0, 1]")


@dataclass(frozen=True)
class PoseSettings:
    """Tham số hình học và kiểm tra chất lượng phép chiếu."""

    focal_scale: float
    min_eye_span_px: float
    max_error_ratio: float
    axis_length_cm: float
    cube_min_cm: tuple[float, float, float]
    cube_max_cm: tuple[float, float, float]
    show_axes: bool

    def __post_init__(self) -> None:
        for key in (
            "focal_scale",
            "min_eye_span_px",
            "max_error_ratio",
            "axis_length_cm",
        ):
            _positive(f"pose.{key}", getattr(self, key))
        if not isinstance(self.show_axes, bool):
            raise ValueError("pose.show_axes phải là true hoặc false")
        corners = self.cube_min_cm, self.cube_max_cm
        if any(len(c) != 3 for c in corners) or not all(
            low < high for low, high in zip(*corners, strict=True)
        ):
            raise ValueError("pose.cube_min_cm phải nhỏ hơn cube_max_cm ở cả ba chiều")


@dataclass(frozen=True)
class CalibrationSettings:
    """Điều kiện hoàn tất một lần hiệu chuẩn."""

    duration_s: float
    max_gap_s: float
    max_yaw_deg: float
    max_pitch_deg: float
    path: Path

    def __post_init__(self) -> None:
        _positive("calibration.duration_s", self.duration_s)
        _positive("calibration.max_gap_s", self.max_gap_s)
        _positive("calibration.max_yaw_deg", self.max_yaw_deg)
        _positive("calibration.max_pitch_deg", self.max_pitch_deg)


@dataclass(frozen=True)
class BoxFilterSettings:
    """Tâm cần nhạy, kích thước cần mượt nên lọc riêng."""

    position: OneEuroSettings
    size: OneEuroSettings


@dataclass(frozen=True)
class PrimarySettings:
    """Cách chọn và bám người chính khi có nhiều mặt trong khung."""

    max_faces: int
    scan_every_n: int
    min_iou: float
    max_shift: float
    max_size_ratio: float
    mask_margin: float
    max_poses: int
    max_hands: int
    hand_wrist_distance: float
    filter: BoxFilterSettings

    def __post_init__(self) -> None:
        _check_int("primary_person.max_faces", self.max_faces, minimum=2)
        _check_int("primary_person.max_poses", self.max_poses)
        _check_int("primary_person.max_hands", self.max_hands)
        _positive("primary_person.hand_wrist_distance", self.hand_wrist_distance)
        _check_int("primary_person.scan_every_n", self.scan_every_n)
        if type(self.min_iou) not in (int, float) or not 0 < self.min_iou <= 1:
            raise ValueError("primary_person.min_iou phải nằm trong (0, 1]")
        for key in ("max_shift", "mask_margin"):
            _positive(f"primary_person.{key}", getattr(self, key))
        _positive("primary_person.max_size_ratio", self.max_size_ratio)
        if self.max_size_ratio <= 1:
            raise ValueError("primary_person.max_size_ratio phải lớn hơn 1")


@dataclass(frozen=True)
class OverlaySettings:
    """Phông chữ và khung màu quanh người dùng."""

    font_path: Path
    font_bold_path: Path
    box_padding: float
    box_style: str
    box_corners: bool
    box_filter: BoxFilterSettings
    blink_hz: float
    panel_refresh_s: float

    def __post_init__(self) -> None:
        for path in (self.font_path, self.font_bold_path):
            if not path.is_file():
                raise ValueError(f"Không thấy phông chữ {path}")
        _positive("overlay.panel_refresh_s", self.panel_refresh_s)
        if self.box_style not in BOX_STYLES:
            raise ValueError(f"overlay.box_style phải là một trong {BOX_STYLES}")
        if not isinstance(self.box_corners, bool):
            raise ValueError("overlay.box_corners phải là true hoặc false")
        _positive("overlay.blink_hz", self.blink_hz)
        if type(self.box_padding) not in (int, float) or not 0 <= self.box_padding <= 1:
            raise ValueError("overlay.box_padding phải nằm trong [0, 1]")


@dataclass(frozen=True)
class JournalSettings:
    """Nơi ghi nhật ký, báo cáo và tùy chọn lưu ảnh."""

    path: Path
    reports_dir: Path
    recordings_dir: Path
    sample_s: float
    panel_events: int
    save_snapshots: bool
    snapshots_dir: Path

    def __post_init__(self) -> None:
        _positive("journal.sample_s", self.sample_s)
        _check_int("journal.panel_events", self.panel_events)
        if self.panel_events > MAX_PANEL_EVENTS:
            raise ValueError(
                f"journal.panel_events tối đa {MAX_PANEL_EVENTS} để vừa bảng bên phải"
            )
        if not isinstance(self.save_snapshots, bool):
            raise ValueError("journal.save_snapshots phải là true hoặc false")


@dataclass(frozen=True)
class QualitySettings:
    """Ngưỡng FPS để tự giãn hoặc tăng lại nhịp của các detector phụ."""

    target_fps: float
    recover_fps: float
    hold_s: float
    scales: list[int]

    def __post_init__(self) -> None:
        _positive("quality.target_fps", self.target_fps)
        _positive("quality.recover_fps", self.recover_fps)
        _positive("quality.hold_s", self.hold_s)
        if self.recover_fps <= self.target_fps:
            raise ValueError("quality.recover_fps phải lớn hơn quality.target_fps")
        if not isinstance(self.scales, list) or not self.scales:
            raise ValueError("quality.scales cần ít nhất một hệ số")
        for scale in self.scales:
            _check_int("quality.scales", scale)


@dataclass(frozen=True)
class PerformanceSettings:
    """Profile đang dùng và cách đo để gợi ý."""

    profile: str
    names: tuple[str, ...]  # Từ nhẹ đến nặng
    path: Path
    measure_s: float
    headroom: float

    def __post_init__(self) -> None:
        _positive("performance.measure_s", self.measure_s)
        _positive("performance.headroom", self.headroom)


@dataclass(frozen=True)
class MouthSettings:
    """Cửa sổ đo nhịp hàm và khẩu hình."""

    window_s: float
    gap_s: float
    rate_hz: float
    lips_closed_delta: float
    jaw_std_min: float
    rhythm_min_hz: float
    rhythm_max_hz: float

    def __post_init__(self) -> None:
        for field in fields(self):
            _positive(f"mouth.{field.name}", getattr(self, field.name))
        # Độ trễ dài nhất là nửa cửa sổ, nên cần thấy ít nhất hai nhịp chậm nhất.
        if not 2 / self.window_s <= self.rhythm_min_hz < self.rhythm_max_hz:
            raise ValueError("mouth cần 2 / window_s <= rhythm_min_hz < rhythm_max_hz")
        if self.rate_hz < 4 * self.rhythm_max_hz:
            raise ValueError("mouth.rate_hz phải từ 4 lần rhythm_max_hz")


@dataclass(frozen=True)
class EvaluationSettings:
    """Cách chấm bộ nhận diện trên bản ghi có nhãn."""

    settle_s: float
    max_confusion: float
    tuning_people: tuple[str, ...]
    min_people: int
    min_class_s: int
    alert_tolerance_s: float

    def __post_init__(self) -> None:
        for key in ("settle_s", "max_confusion", "alert_tolerance_s"):
            _positive(f"evaluation.{key}", getattr(self, key))
        for key in ("min_people", "min_class_s"):
            _check_int(f"evaluation.{key}", getattr(self, key))


@dataclass(frozen=True)
class PrivacySettings:
    """Thời hạn giữ dữ liệu và nơi nhớ lựa chọn đồng ý."""

    keep_days: int
    consent_path: Path

    def __post_init__(self) -> None:
        _check_int("privacy.keep_days", self.keep_days)


@dataclass(frozen=True)
class UpdateSettings:
    """Nơi hỏi bản mới; trống thì không bao giờ ra mạng."""

    enabled: bool
    url: str
    public_key: str
    timeout_s: float
    max_mb: int
    test_timeout_s: float

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise ValueError("update.enabled phải là true hoặc false.")
        _positive("update.timeout_s", self.timeout_s)
        _positive("update.test_timeout_s", self.test_timeout_s)
        _check_int("update.max_mb", self.max_mb)


@dataclass(frozen=True)
class SupportSettings:
    """Nhật ký lỗi trên máy, dùng cho gói chẩn đoán."""

    logs_dir: Path
    log_kb: int

    def __post_init__(self) -> None:
        _check_int("support.log_kb", self.log_kb)


@dataclass(frozen=True)
class ConditionSettings:
    """Ngưỡng ánh sáng và khẩu trang."""

    dark_luma: float
    light_luma: float
    dark_s: float
    backlight_ratio: float
    mask_color: float
    bare_color: float
    mask_lips: float
    bare_lips: float
    mask_s: float
    mask_interval_s: float

    def __post_init__(self) -> None:
        for field in fields(self):
            _positive(f"conditions.{field.name}", getattr(self, field.name))
        for low, high in (
            ("dark_luma", "light_luma"),
            ("bare_color", "mask_color"),
            ("mask_lips", "bare_lips"),
        ):
            if getattr(self, low) >= getattr(self, high):
                raise ValueError(f"conditions.{low} phải nhỏ hơn conditions.{high}")


@dataclass(frozen=True)
class ResumeSettings:
    """Thẻ "Đang làm dở" khi quay lại sau lúc rời đi lâu."""

    track_apps: bool
    poll_s: float
    away_s: float
    card_s: float
    steady_s: float

    def __post_init__(self) -> None:
        # "false" trong dấu nháy vẫn là đúng với Python và sẽ ghi tên ứng dụng.
        if type(self.track_apps) is not bool:
            raise ValueError("resume.track_apps phải là true hoặc false")
        for key in ("poll_s", "away_s", "card_s", "steady_s"):
            _positive(f"resume.{key}", getattr(self, key))


@dataclass(frozen=True)
class Settings:
    """Cấu hình của một phiên chạy."""

    data_dir: Path  # Gốc của mọi tệp ứng dụng tự ghi
    platform: PlatformSettings
    camera: CameraSettings
    preview: PreviewSettings
    face: FaceSettings
    primary_person: PrimarySettings
    pose: PoseSettings
    calibration: CalibrationSettings
    behavior: BehaviorSettings
    scoring: ScoreSettings
    activity: ActivitySettings
    sensors: SensorSettings
    overlay: OverlaySettings
    journal: JournalSettings
    quality: QualitySettings
    performance: PerformanceSettings
    speech: SpeechSettings
    voice: VoiceSettings
    evaluation: EvaluationSettings
    mouth: MouthSettings
    ai: AiSettings
    resume: ResumeSettings
    conditions: ConditionSettings
    privacy: PrivacySettings
    support: SupportSettings
    update: UpdateSettings


def load_voice(path: Path = VOICE_PATH) -> VoiceSettings:
    """Đọc voice.yaml; mục riêng của gemini nằm cạnh giọng của nó cho dễ sửa."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        gemini = data["engines"]["gemini"]
        options = {k: gemini.pop(k) for k in GeminiSettings.__annotations__}
        options["preview"] = tuple(options["preview"])
        return VoiceSettings(
            root=ROOT / data.pop("root"),
            packs=tuple(data.pop("packs")),
            builds={
                name: (choice.pop("pack"), VoiceChoice(name, **choice))
                for name, choice in data.pop("engines").items()
            },
            gemini=GeminiSettings(**options),
            preview_dir=ROOT / data.pop("preview_dir"),
            **data,
        )
    except (
        OSError,
        yaml.YAMLError,
        AttributeError,
        TypeError,
        KeyError,
        ValueError,
    ) as exc:
        raise SettingsError(f"Kiểm tra cấu hình {path}: {exc}") from exc


def _performance(data: dict[str, Any], storage: Path) -> PerformanceSettings:
    """Đè giá trị của profile đã chọn lên các mục chung."""
    section = data["performance"]
    profiles = section.pop("profiles")
    if section["profile"] not in profiles:
        raise ValueError(f"performance.profile phải là một trong {list(profiles)}")
    for name, values in profiles[section["profile"]].items():
        data[name] |= values
    section["path"] = storage / section["path"]
    return PerformanceSettings(**section, names=tuple(profiles))


def _apply_managed(data: dict[str, Any], path: Path) -> None:
    """Chồng cấu hình của tổ chức lên mặc định; mục ngoài danh sách là lỗi."""
    preset = yaml.safe_load(path.read_text(encoding="utf-8"))
    if preset is None:
        return
    if not isinstance(preset, dict):
        raise ValueError("Tệp phải gồm các mục, ví dụ camera: {index: 1}.")
    longest = data["privacy"]["keep_days"]
    for section, values in preset.items():
        if not isinstance(values, dict):
            raise ValueError(f"{section} phải gồm các mục con.")
        if extra := values.keys() - MANAGED_KEYS.get(section, frozenset()):
            names = ", ".join(f"{section}.{key}" for key in sorted(map(str, extra)))
            raise ValueError(f"Tổ chức không được đặt {names}.")
        data[section].update(values)
    _check_int("privacy.keep_days", data["privacy"]["keep_days"])
    if data["privacy"]["keep_days"] > longest:
        raise ValueError(f"privacy.keep_days không được quá {longest}.")
    if not isinstance(data["resume"]["track_apps"], bool):
        raise ValueError("resume.track_apps phải là true hoặc false.")


def read_config(
    path: Path = DEFAULT_PATH, managed: Path | None = None
) -> dict[str, Any]:
    """Nội dung cấu hình chưa đổi đường dẫn."""
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    if managed is not None and managed.exists():
        _apply_managed(data, managed)
    return data


def load_settings(path: Path = DEFAULT_PATH, managed: Path | None = None) -> Settings:
    """Báo tên tệp khi YAML bị thiếu, sai cú pháp hoặc không hợp lệ."""
    voice = load_voice()
    try:
        data = read_config(path, managed)
        custom = data["storage"]["data_dir"]
        storage = ROOT / custom if custom else user_data_dir()
        performance = _performance(data, storage)
        data["face"]["model_path"] = ROOT / data["face"]["model_path"]
        consent = storage / data["privacy"]["consent_path"]
        data["privacy"]["consent_path"] = consent
        data["support"]["logs_dir"] = storage / data["support"]["logs_dir"]
        data["calibration"]["path"] = storage / data["calibration"]["path"]
        for key in ("pose_path", "hand_path", "object_path"):
            data["sensors"][key] = ROOT / data["sensors"][key]
        for key in ("path", "reports_dir", "recordings_dir", "snapshots_dir"):
            data["journal"][key] = storage / data["journal"][key]
        for key in ("font_path", "font_bold_path"):
            data["overlay"][key] = ROOT / data["overlay"][key]
        data["overlay"]["box_filter"] = BoxFilterSettings(
            **{
                part: OneEuroSettings(**values)
                for part, values in data["overlay"]["box_filter"].items()
            }
        )
        data["primary_person"]["filter"] = BoxFilterSettings(
            **{
                part: OneEuroSettings(**values)
                for part, values in data["primary_person"]["filter"].items()
            }
        )
        speech = data["speech"]
        speech["models"] = tuple(
            SpeechModel(**{**model, "path": ROOT / model["path"]})
            for model in speech["models"]
        )
        if data["ai"]["provider"] is False:  # YAML đọc off không có nháy là false
            data["ai"]["provider"] = "off"
        data["ai"]["local_path"] = ROOT / data["ai"]["local_path"]
        vad = speech.pop("vad")
        vad["model_path"] = ROOT / vad["model_path"]
        return Settings(
            data_dir=storage,
            platform=PlatformSettings(**data["platform"]),
            camera=CameraSettings(**data["camera"]),
            preview=PreviewSettings(**data["preview"]),
            face=FaceSettings(**data["face"]),
            primary_person=PrimarySettings(**data["primary_person"]),
            pose=PoseSettings(**data["pose"]),
            calibration=CalibrationSettings(**data["calibration"]),
            behavior=BehaviorSettings(**data["behavior"]),
            scoring=ScoreSettings(**data["scoring"]),
            activity=activity_settings(data["activity"]),
            sensors=SensorSettings(**data["sensors"]),
            overlay=OverlaySettings(**data["overlay"]),
            journal=JournalSettings(**data["journal"]),
            quality=QualitySettings(**data["quality"]),
            performance=performance,
            speech=SpeechSettings(**speech, vad=VadSettings(**vad)),
            voice=voice,
            evaluation=EvaluationSettings(
                **{
                    **data["evaluation"],
                    "tuning_people": tuple(data["evaluation"]["tuning_people"]),
                }
            ),
            mouth=MouthSettings(**data["mouth"]),
            ai=AiSettings(**data["ai"]),
            resume=ResumeSettings(**data["resume"]),
            conditions=ConditionSettings(**data["conditions"]),
            privacy=PrivacySettings(**data["privacy"]),
            support=SupportSettings(**data["support"]),
            update=UpdateSettings(**data["update"]),
        )
    except (OSError, yaml.YAMLError, TypeError, KeyError, ValueError) as exc:
        files = str(path)
        if managed is not None and managed.exists():
            files = f"{managed} (của tổ chức) rồi {path}"
        raise SettingsError(f"Kiểm tra cấu hình {files}: {exc}") from exc
