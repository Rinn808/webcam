"""Đo lần chạy đầu rồi gợi ý profile hiệu năng; không bao giờ tự đổi."""

import json
import logging
from collections.abc import Callable

from ..files import atomic_write
from ..settings import PerformanceSettings

logger = logging.getLogger(__name__)


class ProfileAdvisor:
    """Chỉ đo một lần; xóa tệp kết quả để đo lại."""

    def __init__(
        self, config: PerformanceSettings, notify: Callable[[str], None]
    ) -> None:
        self._cfg = config
        self._notify = notify
        self._since: float | None = None
        self._done = config.path.exists()

    def reset(self) -> None:
        """Đo lại từ đầu sau khi tạm dừng."""
        self._since = None

    def update(
        self,
        camera_fps: float | None,
        processing_fps: float | None,
        reduced: bool,
        now: float,
    ) -> None:
        """reduced là adaptive quality đang phải giãn nhịp."""
        if self._done:
            return
        if self._since is None:
            self._since = now
        if now - self._since < self._cfg.measure_s or not camera_fps:
            return
        if processing_fps is None:
            return
        self._done = True
        names = self._cfg.names
        step = 0
        if reduced:
            step = -1
        elif processing_fps >= self._cfg.headroom * camera_fps:
            step = 1
        place = min(max(names.index(self._cfg.profile) + step, 0), len(names) - 1)
        self._report(names[place], camera_fps, processing_fps)

    def _report(self, name: str, camera_fps: float, processing_fps: float) -> None:
        current = self._cfg.profile
        speed = f"camera {camera_fps:.0f} FPS, xử lý được {processing_fps:.0f} FPS"
        if name == current:
            logger.info("Profile %s hợp với máy này (%s).", current, speed)
        else:
            text = f"Gợi ý: đổi performance.profile từ {current} sang {name}"
            logger.info("%s trong config/default.yaml (%s).", text, speed)
            self._notify(text)
        result = {
            "profile": current,
            "suggested": name,
            "camera_fps": round(camera_fps, 1),
            "processing_fps": round(processing_fps, 1),
        }
        try:
            atomic_write(self._cfg.path, json.dumps(result, indent=2).encode())
        except OSError as exc:
            logger.warning("Chưa lưu được kết quả đo, lần sau đo lại: %s", exc)
