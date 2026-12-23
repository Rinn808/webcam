"""Thẻ "Đang làm dở": nhắc lại việc đang làm khi bạn quay lại sau lúc rời đi lâu."""

from collections import defaultdict
from collections.abc import Callable

from .activity.states import Activity, ActivityResult, AttentionLevel
from .alerts.notifiers import OverlayNotifier
from .platform.base import Desktop
from .settings import ResumeSettings
from .storage.journal import Return
from .storage.report import duration_text

QUESTION = "Bạn định làm gì?"
GOAL_LENGTH = 80  # Vừa hai dòng trên thẻ


def _goal(text: str) -> str:
    line = " ".join(text.split())
    if len(line) > GOAL_LENGTH:
        return line[:GOAL_LENGTH] + "…"
    return line if line[-1] in ".?!…" else f"{line}."


class ResumeCard:
    """Observer của vòng lặp. Mục tiêu và ứng dụng đang mở chỉ nằm trong RAM."""

    def __init__(
        self, config: ResumeSettings, desktop: Desktop, card: OverlayNotifier
    ) -> None:
        self._cfg = config
        self._desktop = desktop
        self._card = card
        self.on_return: Callable[[Return], None] = lambda record: None
        self._asked = False
        self._goal: str | None = None
        self._next_poll = 0.0
        self._front: str | None = None  # None khi FocusCam đang ở phía trước
        self._work: dict[str, float] = defaultdict(
            float
        )  # Giây tập trung từng ứng dụng
        self._current: str | None = None  # Ứng dụng gần nhất lúc còn tập trung
        self._last: float | None = None
        self._left: float | None = None  # Lúc bắt đầu rời đi
        self._steady: float | None = None  # Đầu đợt tập trung liên tục
        self._pending: Return | None = None  # Đã quay lại nhưng chưa ổn định

    def text(self, now: float) -> str | None:
        """Nội dung thẻ, None khi đã hết giờ hiện."""
        return self._card.text(now)

    def close(self) -> None:
        """Đóng hộp thoại còn mở."""
        self._desktop.close()

    def update(self, result: ActivityResult | None, now: float) -> None:
        """Gọi mỗi khung hình; thời lượng tính theo đồng hồ, không theo FPS."""
        if result is None:
            # Tạm dừng hoặc đang lấy mốc: không biết bạn có rời đi hay không.
            self._last = self._left = self._steady = self._pending = None
            return
        if now >= self._next_poll:
            self._next_poll = now + self._cfg.poll_s
            self._poll()
        if result.attention == AttentionLevel.FOCUSED:
            self._focused(now)
            return
        self._last = self._steady = None
        # "Chưa xác định" chung mức với Vắng mặt nhưng không có nghĩa là đã rời đi.
        if self._left is None and result.activity != Activity.UNKNOWN:
            self._left = now

    def _poll(self) -> None:
        # Hỏi ở đây vì kết quả đầu tiên chỉ có sau khi lấy xong mốc cá nhân.
        if not self._asked:
            self._asked = True
            self._desktop.ask(QUESTION)
        if typed := self._desktop.answer():
            self._goal = _goal(typed)
        if self._cfg.track_apps:
            self._front = self._desktop.front_app()

    def _focused(self, now: float) -> None:
        if self._left is not None:
            away, self._left = now - self._left, None
            if away > self._cfg.away_s:
                self._returned(now, away)
        if self._front is not None:
            self._current = self._front
            self._work[self._front] += 0.0 if self._last is None else now - self._last
        self._last = now
        if self._steady is None:
            self._steady = now
        if self._pending is not None and now - self._steady >= self._cfg.steady_s:
            self._pending.refocus_s = now - self._pending.at
            self.on_return(self._pending)
            self._pending = None

    def _returned(self, now: float, away: float) -> None:
        app = self._current
        worked = None if app is None else self._work[app]
        self._pending = Return(now, away, app, worked)
        self.on_return(self._pending)
        lines = [f"Bạn rời đi {duration_text(away)}."]
        if app is not None and worked is not None:
            lines.append(f"Trước đó: {app}, {duration_text(worked)}.")
        if self._goal is not None:
            lines.append(f"Mục tiêu: {self._goal}")
        self._card.send(" ".join(lines))
        self._work.clear()
        self._current = None
