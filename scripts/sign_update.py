"""Tạo khóa và ký bản kê cập nhật. Khóa bí mật không bao giờ nằm trong dự án."""

import argparse
import base64
import json
import os
import sys
from hashlib import sha256
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.focuscam.platform.process import setup_process

SECRET = "FOCUSCAM_UPDATE_KEY"


def _keygen(path: Path) -> None:
    key = Ed25519PrivateKey.generate()
    raw = key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    # O_EXCL: mất khóa đang dùng thì mọi máy đã cài không cập nhật được nữa.
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    with os.fdopen(os.open(path, flags, 0o600), "wb") as out:
        out.write(base64.b64encode(raw))
    public = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    print(f"Khóa bí mật: {path}. Cất nơi an toàn, không đưa vào Git.")
    print("Chép dòng dưới vào update.public_key trong config/default.yaml:")
    print(base64.b64encode(public).decode())


def _sign(version: str, folder: Path, packages: list[Path]) -> None:
    raw = base64.b64decode(os.environ[SECRET].strip(), validate=True)
    key = Ed25519PrivateKey.from_private_bytes(raw)
    files = {}
    for path in packages:
        # FocusCam-1.0.0-macos-arm64.zip → macos-arm64
        kind = path.stem.removeprefix(f"FocusCam-{version}-")
        data = path.read_bytes()
        files[kind] = {
            "name": path.name,
            "size": len(data),
            "sha256": sha256(data).hexdigest(),
        }
    manifest = json.dumps({"version": version, "files": files}, indent=1).encode()
    (folder / "update.json").write_bytes(manifest)
    (folder / "update.json.sig").write_bytes(base64.b64encode(key.sign(manifest)))
    print(f"Đã ký bản {version}: {', '.join(files)}")


def main(argv: list[str] | None = None) -> int:
    """Hai việc: keygen (một lần duy nhất) và sign (mỗi bản phát hành)."""
    parser = argparse.ArgumentParser(description=__doc__)
    tasks = parser.add_subparsers(dest="task", required=True)
    keygen = tasks.add_parser("keygen", help="Tạo khóa, chỉ làm một lần")
    keygen.add_argument("path", type=Path, help="Nơi lưu khóa bí mật, ngoài dự án")
    sign = tasks.add_parser("sign", help=f"Ký, đọc khóa từ biến {SECRET}")
    sign.add_argument("version")
    sign.add_argument("folder", type=Path, help="Nơi ghi update.json")
    sign.add_argument("packages", type=Path, nargs="+")
    args = parser.parse_args(argv)
    if args.task == "keygen":
        if args.path.exists():
            parser.error(f"{args.path} đã có. Không ghi đè khóa đang dùng.")
        _keygen(args.path)
    else:
        if SECRET not in os.environ:
            parser.error(f"Thiếu biến môi trường {SECRET}.")
        _sign(args.version, args.folder, args.packages)
    return 0


if __name__ == "__main__":
    setup_process()
    raise SystemExit(main())
