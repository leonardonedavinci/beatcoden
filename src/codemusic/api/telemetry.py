"""Bound concurrent renders and expose aggregate render activity."""

from collections.abc import Iterator
from contextlib import contextmanager
from threading import BoundedSemaphore, Lock
from uuid import UUID

MAX_CONCURRENT_RENDERS = 2
_slots = BoundedSemaphore(MAX_CONCURRENT_RENDERS)
_lock = Lock()
_active_generations = 0
_active_browsers: set[UUID] = set()


class RenderCapacityExceeded(Exception):
    pass


class BrowserRenderInProgress(Exception):
    pass


@contextmanager
def track_generation(browser_id: UUID | None = None) -> Iterator[None]:
    global _active_generations
    with _lock:
        if browser_id in _active_browsers:
            raise BrowserRenderInProgress
        if not _slots.acquire(blocking=False):
            raise RenderCapacityExceeded
        if browser_id is not None:
            _active_browsers.add(browser_id)
        _active_generations += 1
    try:
        yield
    finally:
        with _lock:
            _active_generations -= 1
            if browser_id is not None:
                _active_browsers.remove(browser_id)
            _slots.release()


def snapshot_status() -> dict[str, int]:
    with _lock:
        return {
            "active_generations": _active_generations,
            "render_capacity": MAX_CONCURRENT_RENDERS,
        }
