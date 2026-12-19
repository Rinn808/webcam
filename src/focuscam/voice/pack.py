"""Voice pack: thư mục gồm <id>.wav và manifest.json."""

import json
import logging
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from io import BytesIO
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from ..files import atomic_write
from .lines import Clip

logger = logging.getLogger(__name__)
MANIFEST = "manifest.json"


@dataclass
class VoicePack:
    """Chữ đi kèm từng tệp để không bao giờ phát tiếng của câu đã sửa."""

    folder: Path
    voice: str = ""
    source: str = ""  # human hoặc tên engine TTS
    license: str = ""
    clips: dict[str, dict[str, str]] = field(default_factory=dict)

    @classmethod
    def load(cls, folder: Path) -> "VoicePack":
        """Gói rỗng khi chưa có hoặc manifest hỏng."""
        path = folder / MANIFEST
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return cls(folder, **data)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError) as exc:
            logger.warning("Bỏ qua voice pack %s: %s", folder, exc)
        return cls(folder)

    def find(self, clips: Iterable[Clip]) -> list[Path] | None:
        """Đủ mọi đoạn với đúng chữ hiện tại, nếu không thì None."""
        paths = []
        for clip in clips:
            path = self.folder / f"{clip.id}.wav"
            saved = self.clips.get(clip.id, {})
            if saved.get("text") != clip.text or not path.is_file():
                return None
            paths.append(path)
        return paths or None

    def current(self, clip: Clip, digest: str) -> bool:
        """Đoạn đã có và không cần tạo lại."""
        same = self.clips.get(clip.id, {}).get("hash") == digest
        return same and self.find([clip]) is not None

    def save(
        self, clip: Clip, samples: NDArray[np.float32], rate: int, digest: str
    ) -> None:
        """Ghi tệp rồi manifest, nên dừng giữa chừng vẫn chạy tiếp được."""
        import soundfile

        payload = BytesIO()
        soundfile.write(payload, samples, rate, format="WAV", subtype="PCM_16")
        atomic_write(self.folder / f"{clip.id}.wav", payload.getvalue())
        self.clips[clip.id] = {"text": clip.text, "hash": digest}
        self._write()

    def prune(self, clips: Iterable[Clip]) -> list[str]:
        """Xóa đoạn không còn trong voice_lines.yaml."""
        stale = sorted(set(self.clips) - {c.id for c in clips})
        for name in stale:
            (self.folder / f"{name}.wav").unlink(missing_ok=True)
            del self.clips[name]
        if stale:
            self._write()
        return stale

    def _write(self) -> None:
        data = asdict(self)
        del data["folder"]
        text = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
        atomic_write(self.folder / MANIFEST, (text + "\n").encode("utf-8"))
