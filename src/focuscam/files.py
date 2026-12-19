"""Ghi tệp an toàn cho model và dữ liệu hiệu chuẩn."""

from pathlib import Path
from tempfile import NamedTemporaryFile


def atomic_write(path: Path, payload: bytes) -> None:
    """Chỉ thay tệp cũ khi toàn bộ dữ liệu mới đã được ghi."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temp = Path(output.name)
        try:
            output.write(payload)
            output.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
