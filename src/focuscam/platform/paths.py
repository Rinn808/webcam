"""Thư mục dữ liệu người dùng theo chuẩn của từng hệ điều hành."""

import logging
from pathlib import Path
from shutil import copytree
from tempfile import mkdtemp

from platformdirs import user_data_path

logger = logging.getLogger(__name__)


def user_data_dir() -> Path:
    """~/Library/Application Support/FocusCam hoặc %LOCALAPPDATA%/FocusCam."""
    return user_data_path("FocusCam", appauthor=False)


def migrate(project: Path, target: Path) -> None:
    """Chép dữ liệu của bản cũ một lần; bản gốc trong dự án được giữ nguyên."""
    old = [p for p in (project / "data", project / "reports") if p.is_dir()]
    if target.exists() or not old:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    # Chép sang thư mục tạm rồi đổi tên để lần chạy bị ngắt không để lại nửa dữ liệu.
    temp = Path(mkdtemp(prefix=f".{target.name}-", dir=target.parent))
    for folder in old:
        place = temp / "reports" if folder.name == "reports" else temp
        copytree(folder, place, dirs_exist_ok=True)
    temp.rename(target)
    logger.info("Đã chép lịch sử cũ sang %s. Bản gốc vẫn còn.", target)
