"""Mã lỗi thường gặp kèm nguyên nhân, cách sửa, và nhật ký lỗi trên máy."""

import logging
import sqlite3
import time
from dataclasses import dataclass
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .settings import SupportSettings

UNKNOWN = "SYS-99"
REINSTALL = "Cài lại FocusCam. Dữ liệu của bạn được giữ nguyên."


@dataclass(frozen=True)
class Problem:
    """Một lỗi theo cách người dùng nhìn thấy nó."""

    title: str
    cause: str
    fix: str


PROBLEMS = {
    "CAM-01": Problem(
        "Chưa được dùng camera",
        "Hệ điều hành chưa cho FocusCam quyền dùng camera.",
        "Mở cài đặt quyền riêng tư của máy, mục Camera, bật FocusCam rồi mở lại.",
    ),
    "CAM-02": Problem(
        "Không mở được camera",
        "Camera chưa cắm, đang bị ứng dụng khác giữ, hoặc chọn sai số camera.",
        "Đóng ứng dụng họp hay quay phim, cắm lại camera rồi mở lại FocusCam.",
    ),
    "CAM-03": Problem(
        "Camera ngừng gửi hình",
        "Camera bị rút, máy vừa ngủ dậy, hoặc ứng dụng khác chiếm camera.",
        "Cắm lại camera rồi mở lại FocusCam.",
    ),
    "MIC-01": Problem(
        "Chưa được dùng micro",
        "Hệ điều hành chưa cho FocusCam quyền dùng micro.",
        "Mở cài đặt quyền riêng tư của máy, mục Micro, bật FocusCam rồi bấm M.",
    ),
    "MIC-02": Problem(
        "Thiếu thư viện thu âm",
        "Bộ cài bị thiếu tệp.",
        REINSTALL,
    ),
    "MIC-03": Problem(
        "Không tìm thấy micro",
        "Máy không có micro nào đang bật.",
        "Cắm micro, chọn nó trong cài đặt âm thanh của máy rồi mở lại FocusCam.",
    ),
    "MIC-04": Problem(
        "Micro ngừng gửi âm thanh",
        "Micro bị rút hoặc tai nghe Bluetooth mất kết nối.",
        "Cắm hoặc kết nối lại micro rồi bấm M.",
    ),
    "MIC-05": Problem(
        "Không mở được micro",
        "Ứng dụng khác đang giữ micro.",
        "Tắt ứng dụng đang dùng micro rồi bấm M.",
    ),
    "MDL-01": Problem(
        "Không nạp được model khuôn mặt",
        "Tệp model bị thiếu hoặc hỏng. Đây là phần bắt buộc nên ứng dụng dừng.",
        REINSTALL,
    ),
    "MDL-02": Problem(
        "Một model phụ đã tắt",
        "Model dáng người, bàn tay hoặc đồ vật bị thiếu hoặc gặp lỗi.",
        "Ứng dụng vẫn chạy nhưng nhận ít hành động hơn. Muốn bật lại, hãy cài lại.",
    ),
    "MDL-03": Problem(
        "Không đo được giọng người",
        "Model nhận giọng bị thiếu hoặc gặp lỗi.",
        "Ứng dụng vẫn chạy bằng camera. Muốn bật lại, hãy cài lại.",
    ),
    "CFG-01": Problem(
        "Cấu hình không hợp lệ",
        "Tệp cấu hình có giá trị sai, hoặc đặt mục không được phép đổi.",
        "Sửa đúng mục ghi trong phần chi tiết, hoặc xóa tệp cấu hình của tổ chức.",
    ),
    "DAT-01": Problem(
        "Không ghi được nhật ký",
        "Tệp nhật ký đang bị khóa hoặc bị hỏng.",
        "Đóng các cửa sổ FocusCam khác rồi mở lại. Camera vẫn chạy được.",
    ),
    "DAT-02": Problem(
        "Không đọc hoặc ghi được tệp",
        "Ổ đĩa đầy hoặc thư mục không cho ghi.",
        "Dọn bớt ổ đĩa rồi mở lại FocusCam.",
    ),
    "DAT-03": Problem(
        "Bản ghi không đọc được",
        "Tệp ghi số đo bị hỏng hoặc từ phiên bản khác.",
        "Chọn tệp ghi khác hoặc ghi lại bằng phím R.",
    ),
    "SYS-01": Problem(
        "Thiếu thư viện",
        "Bộ cài bị thiếu tệp hoặc bị phần mềm diệt virus chặn.",
        f"{REINSTALL} Nếu vẫn lỗi, hỏi người quản trị máy.",
    ),
    "SYS-02": Problem(
        "Không mở được cửa sổ hoặc thiết bị",
        "Phiên bản hệ điều hành hoặc cấu hình thiết bị không phù hợp.",
        "Khởi động lại máy. Nếu vẫn lỗi, gửi gói chẩn đoán cho người hỗ trợ.",
    ),
    "UPD-01": Problem(
        "Không hỏi được bản mới",
        "Mất mạng, mạng chặn máy chủ cập nhật, hoặc chữ ký không đúng.",
        "Không cần làm gì, ứng dụng vẫn chạy. Thử lại khi có mạng.",
    ),
    "UPD-02": Problem(
        "Chưa cập nhật được",
        "Gói tải về không đúng chữ ký, bản mới không chạy được, hoặc thiếu quyền ghi.",
        "Bản đang dùng vẫn còn nguyên. Tải bộ cài mới hoặc nhờ người quản trị máy.",
    ),
    UNKNOWN: Problem(
        "Lỗi chưa biết",
        "FocusCam gặp tình huống chưa lường trước.",
        "Mở lại FocusCam. Nếu lặp lại, gửi gói chẩn đoán cho người hỗ trợ.",
    ),
}


def code_of(error: BaseException) -> str:
    """Mã của lỗi; lỗi tự khai mã thì dùng mã đó."""
    own = getattr(error, "code", None)
    if isinstance(own, str) and own in PROBLEMS:
        return own
    if isinstance(error, sqlite3.Error):
        return "DAT-01"
    if isinstance(error, ImportError):
        return "SYS-01"
    if isinstance(error, OSError):
        return "DAT-02"
    # So theo tên để tệp này không phải nạp OpenCV.
    return "SYS-02" if type(error).__module__ == "cv2" else UNKNOWN


def explain(code: str) -> str:
    """Một dòng để hiện đè lên hình."""
    return f"{code}: {PROBLEMS[code].title}. {PROBLEMS[code].fix}"


_handlers: list[logging.Handler] = []


def open_log(config: SupportSettings) -> None:
    """Ghi cảnh báo và lỗi vào tệp theo ngày; chưa có lỗi thì chưa có tệp."""
    config.logs_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        config.logs_dir / time.strftime("loi_%Y%m%d.log"),
        maxBytes=config.log_kb * 1024,
        backupCount=1,
        encoding="utf-8",
        delay=True,
    )
    handler.setLevel(logging.WARNING)
    handler.setFormatter(logging.Formatter("%(asctime)s %(name)s %(message)s"))
    logging.getLogger().addHandler(handler)
    _handlers.append(handler)


def close_log() -> None:
    """Gọi trước khi xóa dữ liệu; Windows không xóa được tệp đang mở."""
    while _handlers:
        handler = _handlers.pop()
        logging.getLogger().removeHandler(handler)
        handler.close()


def log_files(folder: Path) -> list[Path]:
    """Cũ nhất trước."""
    files = folder.glob("loi_*.log*")
    return sorted(files, key=lambda p: p.stat().st_mtime)
