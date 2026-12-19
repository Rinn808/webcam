"""Gemini TTS qua Interactions API. Cần mạng, chỉ dùng khi tạo voice pack."""

import base64
import os
import time
from collections.abc import Callable
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np

from .config import GeminiSettings, VoiceChoice
from .engines import Audio, BaseTTSEngine, ClipError, EngineError

KEY = "GEMINI_API_KEY"
BUSY = 429
SERVER_ERROR = 500  # Từ mã này trở lên là lỗi phía Google, thử lại có thể được


def read_key(env_file: Path) -> str:
    """Biến môi trường được ưu tiên hơn .env. Không bao giờ ghi key ra log."""
    key = os.environ.get(KEY)
    if not key and env_file.is_file():
        from dotenv import dotenv_values

        key = dotenv_values(env_file, encoding="utf-8").get(KEY)
    if not key or not key.strip():
        raise EngineError(
            f"Chưa có {KEY}. Chép .env.example thành .env rồi dán key lấy từ "
            "https://aistudio.google.com/apikey"
        )
    return key.strip()


class GeminiTTSEngine(BaseTTSEngine):
    """Giữ nguyên lời trong text, giọng điệu nằm riêng trong style."""

    license = (
        "Tạo bằng Gemini API của Google; xem điều khoản tại "
        "ai.google.dev/gemini-api/terms trước khi chia sẻ"
    )

    def __init__(
        self,
        choice: VoiceChoice,
        config: GeminiSettings,
        key: str,
        sleep: Callable[[float], None] = time.sleep,
        report: Callable[[str], None] = print,
    ) -> None:
        from google import genai

        self._voice = choice.voice
        self._cfg = config
        self._key = key
        self._sleep = sleep
        self._report = report
        self._client: Any = genai.Client(
            api_key=key,
            http_options={
                "api_version": "v1beta",  # SDK 3 mặc định v1, chưa có TTS
                "timeout": round(config.timeout_s * 1000),
                # Tự thử lại bên dưới để người dùng thấy đang chờ bao lâu.
                "retry_options": {"attempts": 1},
            },
        )

    def synthesize(self, text: str, style: str = "") -> tuple[Audio, int]:
        """Bản 3.8 trả về tệp WAV hoàn chỉnh, 24 kHz một kênh."""
        import soundfile

        content: dict[str, Any] = {"type": "text", "text": text}
        if style:
            content["annotations"] = [{"type": "speech_metadata", "style": style}]
        reply = self._create(
            model=self._cfg.model,
            input=[{"type": "user_input", "content": [content]}],
            response_format={"type": "audio"},
            generation_config={"speech_config": [{"voice": self._voice}]},
        )
        audio = reply.output_audio
        if audio is None or not audio.data:
            raise ClipError("Gemini không trả về âm thanh cho câu này")
        try:
            samples, rate = soundfile.read(
                BytesIO(base64.b64decode(audio.data)), dtype="float32"
            )
        except (ValueError, soundfile.LibsndfileError) as exc:
            raise ClipError(f"âm thanh nhận được bị hỏng: {exc}") from exc
        return np.asarray(samples, np.float32), rate

    def _create(self, **request: Any) -> Any:
        wait = self._cfg.wait_s
        for left in reversed(range(self._cfg.attempts)):
            try:
                return self._client.interactions.create(**request)
            except Exception as exc:
                if not hasattr(exc, "status_code"):
                    raise  # Không phải lỗi của API, đừng che đi
                error = self._explain(exc)
                status = exc.status_code or 0
                if left == 0 or (status != BUSY and status < SERVER_ERROR):
                    # from None: lỗi gốc có thể chứa key trong nội dung phản hồi.
                    raise error from None
            self._report(f"{error} Chờ {wait:g} giây rồi thử lại, còn {left} lần.")
            self._sleep(wait)
            wait = min(wait * 2, self._cfg.max_wait_s)
        raise AssertionError("attempts phải từ 1")

    def _explain(self, exc: Any) -> EngineError:
        """Đổi mã HTTP thành câu tiếng Việt; chỉ lỗi của riêng một câu là ClipError."""
        detail = str(exc).replace(self._key, "***")
        status = exc.status_code
        if status is None:
            return ClipError("Không kết nối được tới Gemini, kiểm tra mạng.")
        if status == BUSY:
            return EngineError("Gemini báo hết quota hoặc gọi quá nhanh (429).")
        if status >= SERVER_ERROR:
            return ClipError(f"Máy chủ Gemini đang lỗi ({status}).")
        if status in (401, 403) or "API_KEY" in detail or "API key" in detail:
            return EngineError(
                f"{KEY} không đúng hoặc không có quyền dùng Gemini TTS ({status}). "
                "Kiểm tra lại key trong .env."
            )
        return EngineError(
            "Gemini từ chối yêu cầu, kiểm tra model và voice trong "
            f"config/voice.yaml. {detail}"
        )
