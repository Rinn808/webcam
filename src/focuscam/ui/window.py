"""Quản lý cửa sổ HighGUI trên luồng chính."""

from collections.abc import Sequence

import cv2

from ..analysis import AnalysisResult
from ..clock import Clock, MonotonicClock
from ..detectors.base import Frame
from ..settings import OverlaySettings, PreviewSettings
from ..speech.microphone import MicState
from ..storage.journal import Event
from ..utils.profiler import PROFILER
from .overlay import Overlay


class PreviewWindow:
    """Hiển thị hình ảnh và trả phím điều khiển cho ứng dụng."""

    _TITLE = "FocusCam"

    def __init__(
        self,
        config: PreviewSettings,
        clock: Clock | None = None,
        style: OverlaySettings | None = None,
    ) -> None:
        self._clock = clock or MonotonicClock()
        self._config = config
        self._overlay = Overlay(config, style)
        self._last_pause: float | None = None

    def show(
        self,
        frame: Frame | None,
        fps: float | None,
        analysis: AnalysisResult | None = None,
        events: Sequence[Event] = (),
        banner: str | None = None,
        caption: str | None = None,
        mic: MicState | None = None,
    ) -> str:
        """Trả về phím nhấn hoặc q khi người dùng đóng cửa sổ."""
        with PROFILER.stage("overlay"):
            view = self._overlay.render(
                frame, fps, analysis, events, banner, caption, mic
            )
        delay = (
            self._config.poll_ms if frame is not None else self._config.paused_poll_ms
        )
        with PROFILER.stage("display"):
            cv2.imshow(self._TITLE, view)
            key = cv2.waitKey(delay)
        PROFILER.tick("display")
        try:
            visible = cv2.getWindowProperty(self._TITLE, cv2.WND_PROP_VISIBLE)
        except cv2.error:
            return "q"
        if visible < 1:
            return "q"
        action = chr(key).lower() if 0 <= key <= 127 else ""
        if action == "p" and self._ignore_repeat(paused=frame is None):
            return ""
        return action

    def _ignore_repeat(self, paused: bool) -> bool:
        # Luôn nhận phím tắt camera. Chỉ lọc lặp khi bật trở lại.
        previous, self._last_pause = self._last_pause, self._clock.now()
        if not paused or previous is None:
            return False
        return self._last_pause - previous < self._config.resume_delay_ms / 1000

    def close(self) -> None:
        """Đóng cửa sổ khi kết thúc hoặc gặp lỗi."""
        cv2.destroyAllWindows()
