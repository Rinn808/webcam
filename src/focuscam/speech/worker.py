"""Chạy model ở tiến trình riêng để video không bị GIL giữ lại."""

import multiprocessing
import signal
from collections.abc import Callable
from concurrent.futures import Future, ProcessPoolExecutor
from functools import lru_cache
from typing import Any, Generic, TypeVar

T = TypeVar("T")


@lru_cache(maxsize=1)
def _loaded(load: Callable[..., Callable[[Any], Any]], args: tuple[Any, ...]) -> Any:
    return load(*args)


def _warm(load: Callable[..., Any], args: tuple[Any, ...]) -> None:
    _loaded(load, args)


def _work(load: Callable[..., Any], args: tuple[Any, ...], item: Any) -> Any:
    return _loaded(load, args)(item)


def _ignore_interrupt() -> None:
    # Ctrl+C đến cả hai tiến trình; tiến trình chính lo việc dọn dẹp.
    signal.signal(signal.SIGINT, signal.SIG_IGN)


class Worker(Generic[T]):
    """load(*args) chạy một lần trong tiến trình con và trả hàm xử lý."""

    def __init__(self, load: Callable[..., Callable[[Any], T]], *args: Any) -> None:
        self._call = (load, args)
        self._pool: ProcessPoolExecutor | None = None

    def start(self) -> Future[None] | None:
        """Nạp model trước lần dùng đầu; None nếu tiến trình đã chạy."""
        if self._pool is not None:
            return None
        self._pool = ProcessPoolExecutor(
            1, multiprocessing.get_context("spawn"), _ignore_interrupt
        )
        return self._pool.submit(_warm, *self._call)

    def submit(self, item: Any) -> Future[T]:
        """Xếp hàng một đoạn cần nhận dạng."""
        assert self._pool is not None, "Cần gọi start trước"
        return self._pool.submit(_work, *self._call, item)

    def close(self) -> None:
        """Bỏ các đoạn chưa xử lý."""
        pool, self._pool = self._pool, None
        if pool is not None:
            pool.shutdown(wait=False, cancel_futures=True)
