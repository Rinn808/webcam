"""Nhãn thật do người dùng bấm phím số trong lúc ghi số đo."""

from enum import StrEnum


class TrueLabel(StrEnum):
    """Giá trị lưu trong tệp ghi, đừng đổi tên khi đã có dữ liệu."""

    OTHER = "OTHER"
    TALKING = "TALKING"
    EATING = "EATING"
    EATING_TALKING = "EATING_TALKING"
    DRINKING = "DRINKING"
    HAND_ON_FACE = "HAND_ON_FACE"
    CHEWING_GUM = "CHEWING_GUM"
    ABSENT = "ABSENT"  # Từ đây trở xuống lưu là OTHER kèm khóa riêng, xem recording.py
    USING_PHONE = "USING_PHONE"
    SLEEPING = "SLEEPING"


NAMES = {
    TrueLabel.OTHER: "Khác, làm việc",
    TrueLabel.TALKING: "Nói chuyện",
    TrueLabel.EATING: "Ăn",
    TrueLabel.EATING_TALKING: "Vừa ăn vừa nói",
    TrueLabel.DRINKING: "Uống",
    TrueLabel.HAND_ON_FACE: "Chống cằm",
    TrueLabel.CHEWING_GUM: "Nhai kẹo cao su",
    TrueLabel.ABSENT: "Vắng mặt",
    TrueLabel.USING_PHONE: "Dùng điện thoại",
    TrueLabel.SLEEPING: "Nhắm mắt, ngủ",
}
KEYS = {str(i): label for i, label in enumerate(TrueLabel)}  # Phím 0 đến 9
HINT = " · ".join(f"{key} {NAMES[label]}" for key, label in KEYS.items())
