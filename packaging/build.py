"""Tạo bộ cài cho hệ điều hành đang chạy. Kết quả nằm trong dist/."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
HERE = ROOT / "packaging"


def run(*command: str | Path) -> None:
    """In lệnh rồi chạy; lệnh lỗi thì dừng."""
    print("$", *command, flush=True)
    subprocess.run([str(part) for part in command], cwd=ROOT, check=True)


def _mac(version: str) -> None:
    app = DIST / "FocusCam.app"
    # CẦN TÔI LÀM: chứng chỉ "Developer ID Application". Chưa có thì ký tạm bằng "-",
    # người dùng phải tự cho phép mở trong System Settings.
    identity = os.environ.get("MACOS_SIGN_IDENTITY") or "-"
    options = ["--force", "--deep", "--sign", identity]
    if identity != "-":
        options += ["--options", "runtime", "--timestamp"]
    options += ["--entitlements", str(HERE / "entitlements.plist")]
    run("codesign", *options, app)
    run("codesign", "--verify", "--deep", "--strict", app)
    name = f"FocusCam-{version}-macos-arm64"
    # CẦN TÔI LÀM: hồ sơ notarytool, tạo bằng "xcrun notarytool store-credentials".
    profile = os.environ.get("MACOS_NOTARY_PROFILE")
    package = DIST / f"{name}.zip"  # Gói cho cập nhật tự động
    zipped = ["ditto", "-c", "-k", "--keepParent", app, package]
    run(*zipped)
    if profile:
        submit = ["--keychain-profile", profile, "--wait"]
        run("xcrun", "notarytool", "submit", package, *submit)
        run("xcrun", "stapler", "staple", app)
        run(*zipped)  # Nén lại để gói có cả dấu xác nhận của Apple
    stage = DIST / "dmg"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir()
    run("ditto", app, stage / "FocusCam.app")
    (stage / "Applications").symlink_to("/Applications")
    image = DIST / f"{name}.dmg"
    flags = ["-volname", "FocusCam", "-format", "UDZO", "-ov"]
    run("hdiutil", "create", *flags, "-srcfolder", stage, image)
    shutil.rmtree(stage)
    if profile:
        run("codesign", "--sign", identity, "--timestamp", image)
        run("xcrun", "notarytool", "submit", image, *submit)
        run("xcrun", "stapler", "staple", image)


def _windows(version: str) -> None:
    # CẦN TÔI LÀM: chứng chỉ ký mã. WINDOWS_SIGN_COMMAND là lệnh signtool đầy đủ với
    # $f ở chỗ tên tệp, đúng cú pháp SignTool của Inno Setup.
    command = os.environ.get("WINDOWS_SIGN_COMMAND")
    options = [f"/DAppVersion={version}"]
    if command:
        subprocess.run(
            command.replace("$f", f'"{DIST / "FocusCam" / "FocusCam.exe"}"'), check=True
        )
        options += [f"/Sfocuscam={command}", "/DSigned"]
    default = Path(os.environ["ProgramFiles(x86)"], "Inno Setup 6", "ISCC.exe")
    run(shutil.which("iscc") or default, *options, HERE / "windows.iss")


def main() -> int:
    """PyInstaller, ký, rồi tạo .dmg và .zip, hoặc .exe."""
    sys.path.insert(0, str(ROOT / "src"))
    from focuscam import __version__

    build = ["--noconfirm", "--clean", "--distpath", DIST, "--workpath", ROOT / "build"]
    run(sys.executable, "-m", "PyInstaller", *build, HERE / "focuscam.spec")
    (_mac if shutil.which("codesign") else _windows)(__version__)
    for path in sorted(DIST.glob(f"FocusCam-{__version__}-*")):
        print(f"{path.name}: {path.stat().st_size / 1024**2:.0f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
