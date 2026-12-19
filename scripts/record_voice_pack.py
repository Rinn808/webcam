"""Thu giọng người thật cho từng câu nhắc trong config/voice_lines.yaml."""

import logging
import sys
from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import wrap

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np
from PIL import Image, ImageDraw

from src.focuscam.alerts.config import load_alerts
from src.focuscam.platform.base import AudioPlayer, PlatformError
from src.focuscam.platform.factory import get_platform_services
from src.focuscam.platform.process import setup_process
from src.focuscam.settings import SettingsError, load_settings
from src.focuscam.ui.style import GOLD, MINT, MUTED, PANEL, TEXT, font, to_bgr, use_font
from src.focuscam.voice.config import VoiceSettings
from src.focuscam.voice.lines import Clip, load_lines
from src.focuscam.voice.pack import VoicePack
from src.focuscam.voice.polish import Audio, polish
from src.focuscam.voice.recording import Take

TITLE = "FocusCam"  # HighGUI trên Windows không hiện được dấu trên thanh tiêu đề
PACK = "human"
SIZE = (900, 320)
LINE_CHARS = 48
CONSENT = "Tôi thu giọng của chính mình, hoặc của người đã đồng ý cho dùng giọng."
AGREE = "Y: đồng ý và bắt đầu    Q: thoát"
SKIPPED = np.empty(0, np.float32)
ENTER = "\r"


def show(top: str, text: str, status: str, color: str) -> str:
    """Vẽ bảng hướng dẫn và trả phím vừa bấm, q khi đóng cửa sổ."""
    image = Image.new("RGB", SIZE, PANEL)
    draw = ImageDraw.Draw(image)
    draw.text((30, 36), top, MUTED, font(18), anchor="lm")
    for i, line in enumerate(wrap(text, LINE_CHARS)):
        draw.text((30, 100 + i * 44), line, TEXT, font(30, True), anchor="lm")
    draw.text((30, SIZE[1] - 36), status, color, font(18, True), anchor="lm")
    cv2.imshow(TITLE, to_bgr(image))
    key = chr(cv2.waitKey(30) & 0xFF).lower()
    if cv2.getWindowProperty(TITLE, cv2.WND_PROP_VISIBLE) < 1:
        return "q"
    return ENTER if key == "\n" else key


class Session:
    """Thu, nghe lại và lưu từng đoạn."""

    def __init__(
        self,
        config: VoiceSettings,
        device: int | str | None,
        player: AudioPlayer,
        pack: VoicePack,
        trial: VoicePack,
    ) -> None:
        self._config = config
        self._device = device
        self._player = player
        self._pack = pack
        self._trial = trial  # Bản nghe thử, chưa thay bản đã lưu

    def run(self, todo: Sequence[Clip]) -> int:
        """Số đoạn đã lưu trước khi hết hoặc người dùng thoát."""
        saved = 0
        for i, clip in enumerate(todo, 1):
            samples = self._record(clip, f"Câu {i}/{len(todo)} · {clip.id}")
            if samples is None:
                break
            if len(samples):
                rate = self._config.record_rate
                self._pack.save(clip, samples, rate, "human")
                saved += 1
        return saved

    def _record(self, clip: Clip, top: str) -> Audio | None:
        """Đoạn đã duyệt, rỗng khi bỏ qua, None khi thoát."""
        take: Take | None = None
        samples: Audio | None = None
        note = ""
        try:
            while True:
                if take is not None:
                    key = show(top, clip.text, "ĐANG THU    Phím cách: dừng", GOLD)
                elif samples is None:
                    status = f"{note}Phím cách: thu    N: bỏ qua    Q: thoát"
                    key = show(top, clip.text, status, MINT)
                else:
                    status = "Enter: lưu    Phím cách: thu lại    P: nghe lại"
                    key = show(top, clip.text, f"{status}    N: bỏ qua", MINT)
                if key == "q":
                    return None
                if take is not None and (key == " " or take.full):
                    raw, take = take.finish(), None
                    try:
                        samples = polish(
                            raw, self._config.record_rate, self._config.level_dbfs
                        )
                        note = ""
                        self._listen(clip, samples)
                    except ValueError as exc:
                        note = f"{exc}. "
                elif take is None and key == " ":
                    self._player.stop()
                    samples = None
                    take = Take(self._config.record_rate, self._device)
                elif take is None and key == "n":
                    return SKIPPED
                elif samples is not None and key == "p":
                    self._listen(clip, samples)
                elif samples is not None and key == ENTER:
                    return samples
        finally:
            self._player.stop()
            if take is not None:
                take.finish()

    def _listen(self, clip: Clip, samples: Audio) -> None:
        self._trial.save(clip, samples, self._config.record_rate, "")
        self._player.play(*(self._trial.find([clip]) or ()))


def main() -> int:
    """Thu tiếp những câu chưa có hoặc đã sửa chữ."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    try:
        config = load_settings()
        use_font(config.overlay.font_path, config.overlay.font_bold_path)
        services = get_platform_services(config.platform)
        pack = VoicePack.load(config.voice.root / PACK)
        clips = load_lines(r.name for r in load_alerts().rules).clips()
        todo = [c for c in clips if pack.find([c]) is None]
        if not todo:
            print(f"Đã thu đủ {len(clips)} đoạn. Xóa tệp .wav nào thì thu lại câu đó.")
            return 0
        while (key := show("Trước khi bắt đầu", CONSENT, AGREE, GOLD)) != "y":
            if key == "q":
                return 0
        services.permissions.ensure("micro", config.camera.permission_timeout_s)
        pack.source, pack.voice = "human", "người dùng tự thu, đã xác nhận đồng ý"
        pack.license = "riêng tư, không chia sẻ khi chưa hỏi chủ giọng"
        with TemporaryDirectory() as folder:
            trial = VoicePack(Path(folder))
            device, player = config.speech.device, services.player()
            saved = Session(config.voice, device, player, pack, trial).run(todo)
        print(f"Đã lưu {saved} đoạn vào {pack.folder}. Còn {len(todo) - saved} đoạn.")
    except KeyboardInterrupt:
        print("Đã dừng. Các đoạn đã lưu vẫn được giữ.")
    except (SettingsError, PlatformError, PermissionError) as exc:
        logging.error("%s", exc)
        return 1
    except Exception as exc:  # PortAudio và HighGUI có kiểu lỗi riêng
        logging.error("Không thu được giọng: %s", exc)
        return 1
    finally:
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    setup_process()
    raise SystemExit(main())
