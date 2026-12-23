# Đóng gói bằng PyInstaller. Chạy qua: python tasks.py package
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT / "src"))
from focuscam import __version__

# Kể tên từng thứ: .env, dữ liệu, giọng người thu và model tùy chọn không bao giờ lọt vào.
MODELS = (
    "face_landmarker.task",
    "pose_landmarker_lite.task",
    "hand_landmarker.task",
    "yolo11n.onnx",
    "silero_vad.onnx",
)
datas = [(str(ROOT / "models" / name), "models") for name in MODELS]
datas += [(str(p), "config") for p in (ROOT / "config").glob("*.yaml")]
datas += [(str(ROOT / name), ".") for name in ("LICENSE", "LICENSES.md")]
for path in (ROOT / "assets").rglob("*"):
    inside = path.relative_to(ROOT)
    if path.is_file() and inside.parts[:3] != ("assets", "voices", "human"):
        if not path.name.startswith("."):
            datas.append((str(path), str(inside.parent)))

MAC = sys.platform == "darwin"
analysis = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    datas=datas + collect_data_files("mediapipe", includes=["**/*.binarypb"]),
    binaries=collect_dynamic_libs("mediapipe"),
    hiddenimports=["plyer.platforms.macosx.notification"]
    if MAC
    else ["plyer.platforms.win.notification", "pyttsx3.drivers.sapi5"],
    # Phần tùy chọn không nằm trong bộ cài, kể cả khi máy đóng gói có cài chúng.
    runtime_hooks=[str(ROOT / "packaging" / "no_matplotlib.py")],
    excludes=["matplotlib", "torch", "mlx", "mlx_whisper", "faster_whisper", "transformers"]
    + ["huggingface_hub", "google.genai", "tkinter", "pytest", "IPython"],
)
exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name="FocusCam",
    console=False,
    target_arch="arm64" if MAC else None,
    entitlements_file=str(ROOT / "packaging" / "entitlements.plist") if MAC else None,
)
folder = COLLECT(exe, analysis.binaries, analysis.datas, name="FocusCam")
if MAC:
    BUNDLE(
        folder,
        name="FocusCam.app",
        bundle_identifier="com.focuscam.app",
        version=__version__,
        info_plist={
            "CFBundleDisplayName": "FocusCam",
            "LSMinimumSystemVersion": "13.0",
            "NSHighResolutionCapable": True,
            "NSCameraUsageDescription": "FocusCam xem hình từ camera ngay trên máy "
            "để giúp bạn tự theo dõi sự tập trung. Hình không được lưu hay gửi đi.",
            "NSMicrophoneUsageDescription": "Chỉ khi bạn bấm M, FocusCam đo xem có "
            "giọng người hay không. Âm thanh không được lưu hay gửi đi.",
        },
    )
