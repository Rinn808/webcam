"""Hàng đợi giọng nói: không nói chồng, câu khẩn được ngắt câu đang phát."""

import logging
from collections import deque
from collections.abc import Sequence
from threading import Condition, Event, Thread

from ..alerts.notifiers import BaseNotifier, CommandNotifier
from ..platform.base import AudioPlayer
from .lines import Line
from .pack import VoicePack

logger = logging.getLogger(__name__)
QUEUE = 3  # Câu chờ lâu hơn thì đã hết đúng lúc


class VoiceSpeaker(BaseNotifier):
    """Thử lần lượt các voice pack, không có thì dùng giọng hệ thống."""

    def __init__(
        self,
        player: AudioPlayer,
        system: CommandNotifier,
        packs: Sequence[VoicePack],
        pause_s: float,
    ) -> None:
        self._player = player
        self._system = system
        self._packs = packs
        self._pause_s = pause_s  # Nhường tiếng chuông phát cùng lúc
        self._lines: deque[Line] = deque(maxlen=QUEUE)
        self._changed = Condition()
        self._stop = Event()
        self.speaking = False  # Micro bỏ qua tiếng của chính app
        Thread(target=self._run, name="focuscam-voice", daemon=True).start()

    def send(self, message: str) -> None:
        """Câu không có trong voice pack."""
        self.send_line(Line(message))

    def send_line(self, line: Line) -> None:
        """Xếp hàng rồi trả về ngay."""
        with self._changed:
            if line.urgent:
                self._silence()
            self._lines.append(line)
            self._changed.notify()

    def cancel(self) -> None:
        """Bỏ các câu đang chờ và dừng câu đang nói."""
        with self._changed:
            self._silence()

    def _silence(self) -> None:
        self._lines.clear()
        self._stop.set()
        self._player.stop()
        self._system.cancel()

    def _run(self) -> None:
        while True:
            with self._changed:
                self._changed.wait_for(lambda: self._lines)
                line = self._lines.popleft()
                stop = self._stop = Event()
            if stop.wait(self._pause_s):
                continue
            self.speaking = True
            try:
                self._speak(line, stop)
            except Exception:  # Luồng nền: một câu lỗi không được làm mất giọng
                logger.exception("Không đọc được câu nhắc")
            finally:
                self.speaking = False

    def _speak(self, line: Line, stop: Event) -> None:
        paths = next(filter(None, (p.find(line.clips) for p in self._packs)), None)
        if paths is not None:
            done = self._player.play(*paths)
            if stop.is_set():  # Lệnh dừng có thể đến ngay trước play
                self._player.stop()
            if (error := done.exception()) is None:
                return
            logger.warning("Không phát được voice pack: %s", error)
        if stop.is_set():
            return
        self._system.send(line.text)
        if stop.is_set():
            self._system.cancel()
        self._system.wait()
