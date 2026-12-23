"""Thiết lập tiến trình giống nhau trên mọi hệ điều hành."""

import io
import multiprocessing
import sys


def setup_process() -> None:
    """Gọi một lần dưới if __name__ == "__main__" của mỗi điểm khởi chạy.

    Windows chỉ có spawn. Dùng spawn cả trên Mac để lỗi không pickle được lộ ra
    ngay khi phát triển.
    """
    multiprocessing.freeze_support()  # Bản đóng gói gọi lại chính nó làm tiến trình con
    multiprocessing.set_start_method("spawn", force=True)
    for stream in (sys.stdout, sys.stderr):
        # Windows ghi ra tệp bằng bảng mã cũ, không có đủ chữ tiếng Việt.
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")
