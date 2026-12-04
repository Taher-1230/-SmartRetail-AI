"""Thread-safe in-memory sliding-window rate limiter for local login & recovery endpoints."""

from collections import defaultdict, deque
import threading
import time


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._attempts: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record_failure(self, key: str, *, max_attempts: int, window_seconds: int) -> tuple[bool, int]:
        """Record a failed attempt; returns (allowed_after_or_within_limit, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._attempts[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= max_attempts:
                retry_after = max(1, int(q[0] + window_seconds - now) + 1)
                return False, retry_after
            q.append(now)
            return True, 0

    def is_blocked(self, key: str, *, max_attempts: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._attempts[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= max_attempts:
                retry_after = max(1, int(q[0] + window_seconds - now) + 1)
                return True, retry_after
            return False, 0

    def reset_key(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)

    def clear_all(self) -> None:
        with self._lock:
            self._attempts.clear()


auth_rate_limiter = SlidingWindowRateLimiter()
