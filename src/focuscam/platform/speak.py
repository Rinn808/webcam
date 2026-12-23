"""Đọc một câu bằng SAPI5 rồi thoát. Chạy riêng để dừng được ngay và mở nhanh."""

import sys


def speak(name: str, message: str) -> None:
    """Không thấy giọng đã chọn thì Windows dùng giọng mặc định."""
    import pyttsx3

    engine = pyttsx3.init("sapi5")
    for voice in engine.getProperty("voices"):
        if name.lower() in voice.name.lower():
            engine.setProperty("voice", voice.id)
            break
    engine.say(message)
    engine.runAndWait()


if __name__ == "__main__":
    speak(*sys.argv[1:])
