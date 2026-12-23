"""Quản lý cửa sổ HighGUI trên luồng chính."""

from collections.abc import Sequence
from contextlib import suppress

import cv2

from ..analysis import AnalysisResult
from ..clock import Clock, MonotonicClock
from ..detectors.base import Frame
from ..settings import OverlaySettings, PreviewSettings
from ..speech.microphone import MicMeter, MicState
from ..storage.journal import Event
from ..utils.profiler import PROFILER
from .overlay import Overlay, menu_page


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
        meter: MicMeter | None = None,
        ai: str | None = None,
    ) -> str:
        """Trả về phím nhấn hoặc q khi người dùng đóng cửa sổ."""
        with PROFILER.stage("overlay"):
            view = self._overlay.render(
                frame, fps, analysis, events, banner, caption, mic, meter, ai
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

    def notice(self, title: str, lines: Sequence[str]) -> None:
        """Vẽ một trang rồi trả về ngay, cho việc lâu không cần chọn gì."""
        cv2.imshow(self._TITLE, menu_page(self._config, title, lines, ())[0])
        cv2.waitKey(1)

    def menu(
        self, title: str, lines: Sequence[str], options: Sequence[tuple[str, str]]
    ) -> str:
        """Chờ một phím hoặc một cú bấm chuột; đóng cửa sổ hay Esc trả chuỗi rỗng."""
        page, spots = menu_page(self._config, title, lines, options)
        clicked: list[str] = []

        def on_mouse(event: int, x: int, y: int, *_: object) -> None:
            if event == cv2.EVENT_LBUTTONUP:
                clicked.extend(
                    key
                    for key, (x1, y1, x2, y2) in spots.items()
                    if x1 <= x <= x2 and y1 <= y <= y2
                )

        cv2.imshow(self._TITLE, page)
        cv2.setMouseCallback(self._TITLE, on_mouse)
        try:
            while True:
                code = cv2.waitKey(self._config.paused_poll_ms)
                if clicked:
                    return clicked[0]
                key = chr(code).lower() if 0 <= code <= 127 else ""
                if key in spots:
                    return key
                if code == 27:
                    return ""
                if cv2.getWindowProperty(self._TITLE, cv2.WND_PROP_VISIBLE) < 1:
                    return ""
        except cv2.error:
            return ""
        finally:
            with suppress(cv2.error):  # Cửa sổ có thể vừa bị đóng
                cv2.setMouseCallback(self._TITLE, lambda *_: None)

    def confirm(self, title: str, lines: Sequence[str], yes: str, no: str) -> bool:
        """Chỉ Y hoặc nút đồng ý là có; mọi cách thoát khác đều là không."""
        return self.menu(title, lines, (("y", yes), ("n", no))) == "y"

    def _ignore_repeat(self, paused: bool) -> bool:
        # Luôn nhận phím tắt camera. Chỉ lọc lặp khi bật trở lại.
        previous, self._last_pause = self._last_pause, self._clock.now()
        if not paused or previous is None:
            return False
        return self._last_pause - previous < self._config.resume_delay_ms / 1000

    def close(self) -> None:
        """Đóng cửa sổ khi kết thúc hoặc gặp lỗi."""
        cv2.destroyAllWindows()
