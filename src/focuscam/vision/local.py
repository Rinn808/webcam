"""Model thị giác nhỏ chạy trên máy bằng mlx-vlm, không dùng mạng."""

from io import BytesIO
from pathlib import Path

from .observer import SCHEMA, BaseVisionObserver, VisionUnavailable

MAX_TOKENS = 300  # Đủ cho JSON dài nhất theo schema


class LocalVLMObserver(BaseVisionObserver):
    """Bộ ép JSON của mlx-vlm chặn nhãn ngoài danh sách ngay lúc sinh chữ."""

    def __init__(self, path: Path) -> None:
        if not (path / "config.json").is_file():
            raise VisionUnavailable(
                "Chưa có model AI. Chạy: python3 tasks.py install-ai"
            )
        from mlx_vlm import load

        self._model, self._processor = load(str(path))

    def _ask(self, image: bytes, text: str) -> str:
        from mlx_vlm import generate
        from mlx_vlm.prompt_utils import apply_chat_template
        from mlx_vlm.structured import build_json_schema_logits_processor
        from PIL import Image

        tokenizer = getattr(self._processor, "tokenizer", self._processor)
        reply = generate(
            self._model,
            self._processor,
            apply_chat_template(
                self._processor, self._model.config, text, num_images=1
            ),
            image=[Image.open(BytesIO(image)).convert("RGB")],
            max_tokens=MAX_TOKENS,
            temperature=0.0,
            logits_processors=[build_json_schema_logits_processor(tokenizer, SCHEMA)],
        )
        return str(reply.text)
