#!/bin/zsh
# Finder có thể khởi chạy từ thư mục khác, kể cả khi đường dẫn có dấu.
cd -- "${0:A:h}" || exit 1
if [[ ! -x .venv/bin/python ]]; then
    echo "Chưa có Python trong .venv. Xem mục Cài mới ở README.md." >&2
    exit 1
fi
exec .venv/bin/python main.py "$@"
