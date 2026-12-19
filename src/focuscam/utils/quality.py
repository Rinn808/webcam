"""Tự giãn nhịp pose, tay và YOLO khi máy không theo kịp camera."""

from math import inf

from ..settings import QualitySettings

# FPS hiển thị đạt 90% FPS camera thì coi như đã theo kịp camera.
CAMERA_SLACK = 0.9


class QualityController:
    """Đổi một mức sau mỗi hold_s giây liên tục quá chậm hoặc dư sức."""

    def __init__(self, config: QualitySettings) -> None:
        self._cfg = config
        self._level = 0  # 0 là chất lượng cao nhất
        self.reset()

    def reset(self) -> None:
        """Bỏ thời gian đang đếm, ví dụ khi tạm dừng; giữ nguyên mức."""
        self._trend = 0
        self._since = 0.0

    @property
    def scale(self) -> int:
        """Hệ số nhân khoảng cách giữa hai lần chạy detector phụ."""
        return self._cfg.scales[self._level]

    @property
    def label(self) -> str:
        """Dòng chữ cho panel hiệu năng."""
        return f"{self._level + 1}/{len(self._cfg.scales)} (thưa ×{self.scale})"

    @property
    def reduced(self) -> bool:
        """Đang chạy thưa hơn mức gốc."""
        return self._level > 0

    def update(self, fps: float | None, camera_fps: float | None, now: float) -> None:
        """Camera chậm vì thiếu sáng không phải lý do để hạ chất lượng."""
        # shortcut: có thể dao động giữa hai mức nếu FPS nhảy qua cả hai ngưỡng,
        # thêm thời gian chờ tăng dần khi gặp thực tế.
        limit = inf if camera_fps is None else camera_fps * CAMERA_SLACK
        trend = 0
        if fps is not None and fps < min(self._cfg.target_fps, limit):
            trend = 1
        elif fps is not None and fps >= min(self._cfg.recover_fps, limit):
            trend = -1
        if trend != self._trend:
            self._trend, self._since = trend, now
        if trend and now - self._since >= self._cfg.hold_s:
            last = len(self._cfg.scales) - 1
            self._level = min(max(self._level + trend, 0), last)
            self._since = now
