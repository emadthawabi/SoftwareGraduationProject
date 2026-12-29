"""Failed logins per client address, to slow down password guessing over many accounts.

Kept in memory, so it is per process: with several server processes each one counts on its own,
and a restart forgets everything.
"""
import threading
import time
from collections import OrderedDict, deque

from app.core.config import settings

WINDOW_SECONDS = 5 * 60
MAX_ADDRESSES = 10_000  # bounds the memory; the address unused for longest is forgotten first

_failures: "OrderedDict[str, deque[float]]" = OrderedDict()
_lock = threading.Lock()


def take(address: str, limit: int | None = None) -> int:
    """Count one attempt as failed until give_back() says otherwise, so that attempts sent all at
    once are counted too. Returns 0, or how many seconds to wait when the address is over the limit."""
    now = time.monotonic()
    with _lock:
        times = _failures.setdefault(address, deque())
        _failures.move_to_end(address)
        while times and times[0] <= now - WINDOW_SECONDS:
            times.popleft()
        if len(times) >= (limit or settings.login_failures_per_ip):
            return int(times[0] + WINDOW_SECONDS - now) + 1
        times.append(now)
        while len(_failures) > MAX_ADDRESSES:
            _failures.popitem(last=False)
    return 0


def give_back(address: str) -> None:
    """The attempt succeeded: it does not count."""
    with _lock:
        times = _failures.get(address)
        if times:
            times.pop()
        if times is not None and not times:
            del _failures[address]


def reset() -> None:
    with _lock:
        _failures.clear()
