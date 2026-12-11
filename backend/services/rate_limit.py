"""Lightweight in-memory sliding-window rate limiter for auth and feedback endpoints."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from backend.security import ApiError


class SlidingWindowLimiter:
    """Thread-safe in-memory per-key sliding-window counter."""

    def __init__(self, *, max_attempts: int, window_seconds: int) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def is_limited(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits[key]
            while q and q[0] < cutoff:
                q.popleft()
            return len(q) >= self.max_attempts

    def record(self, key: str) -> int:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits[key]
            while q and q[0] < cutoff:
                q.popleft()
            q.append(now)
            return len(q)

    def reset_key(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


# Failed login throttle: blocks repeated password guesses per (ip, username)
login_failure_limiter = SlidingWindowLimiter(max_attempts=10, window_seconds=300)
# Registration throttle per client IP to block automated account floods
register_ip_limiter = SlidingWindowLimiter(max_attempts=25, window_seconds=60)
# Bug report submission throttle
bug_report_limiter = SlidingWindowLimiter(max_attempts=8, window_seconds=60)


def check_login_allowed(client_ip: str, username_lower: str) -> None:
    key = f"{client_ip}:{username_lower}"
    if login_failure_limiter.is_limited(key):
        raise ApiError(429, "Too many failed sign-in attempts. Please wait a few minutes and try again.")


def record_login_failure(client_ip: str, username_lower: str) -> None:
    login_failure_limiter.record(f"{client_ip}:{username_lower}")


def clear_login_failures(client_ip: str, username_lower: str) -> None:
    login_failure_limiter.reset_key(f"{client_ip}:{username_lower}")


def check_and_record_register(client_ip: str) -> None:
    if register_ip_limiter.is_limited(client_ip):
        raise ApiError(429, "Too many registration requests. Please wait a minute and try again.")
    register_ip_limiter.record(client_ip)


def check_and_record_bug_report(key: str) -> None:
    if bug_report_limiter.is_limited(key):
        raise ApiError(429, "Too many bug reports submitted recently. Please wait a minute.")
    bug_report_limiter.record(key)


def reset_all_rate_limits() -> None:
    login_failure_limiter.clear()
    register_ip_limiter.clear()
    bug_report_limiter.clear()
