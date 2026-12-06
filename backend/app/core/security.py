"""Authentication, password hashing, CSRF protection, and rate limiting."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import re
import secrets
import threading
import time
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException, Request, status

_PBKDF2_ROUNDS = 200_000
_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,32}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(password: str) -> str:
    """Hash password with PBKDF2-HMAC-SHA256 and a 16-byte random salt."""
    if not password:
        raise ValueError("Password must not be empty.")
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ROUNDS)
    return f"pbkdf2:sha256:{_PBKDF2_ROUNDS}${salt.hex()}${derived.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify password against stored PBKDF2 hash in constant time."""
    if not plain_password or not stored_hash:
        return False
    try:
        scheme, salt_hex, hash_hex = stored_hash.split("$", 2)
        parts = scheme.split(":")
        if len(parts) != 3 or parts[0] != "pbkdf2" or parts[1] != "sha256":
            return False
        rounds = int(parts[2])
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except (ValueError, TypeError):
        return False

    candidate = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, rounds)
    return hmac.compare_digest(candidate, expected)


def validate_username(username: str) -> Tuple[bool, str]:
    clean = (username or "").strip()
    if not _USERNAME_RE.match(clean):
        return False, "Username must be 3-32 characters using letters, numbers, '.', '_', or '-'."
    return True, ""


def validate_email_format(email: str) -> Tuple[bool, str]:
    clean = (email or "").strip()
    if not _EMAIL_RE.match(clean) or len(clean) > 254:
        return False, "Enter a valid email address."
    return True, ""


def validate_password_strength(password: str) -> Tuple[bool, str]:
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not any(c.isupper() for c in password):
        return False, "Password must contain at least one uppercase letter."
    if not any(c.islower() for c in password):
        return False, "Password must contain at least one lowercase letter."
    if not any(c.isdigit() for c in password):
        return False, "Password must contain at least one number."
    return True, ""


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def validate_csrf_token(expected_token: Optional[str], submitted_token: Optional[str]) -> bool:
    if not expected_token or not submitted_token:
        return False
    return hmac.compare_digest(expected_token, submitted_token)


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter."""

    def __init__(self, max_tracked_keys: int = 2048) -> None:
        self._lock = threading.Lock()
        self._hits: Dict[str, List[float]] = defaultdict(list)
        self._max_tracked_keys = max_tracked_keys

    def check(self, key: str, max_requests: int, window_seconds: int = 60) -> Tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            if len(self._hits) >= self._max_tracked_keys:
                stale_keys = [
                    k for k, ts_list in self._hits.items() if not ts_list or ts_list[-1] <= cutoff
                ]
                for stale_k in stale_keys:
                    del self._hits[stale_k]

            entries = [ts for ts in self._hits[key] if ts > cutoff]
            if len(entries) >= max_requests:
                self._hits[key] = entries
                retry_after = max(1, int(window_seconds - (now - entries[0])) + 1)
                return False, retry_after
            entries.append(now)
            self._hits[key] = entries
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


class LoginLockoutTracker:
    """Tracks consecutive failed logins and applies temporary lockouts."""

    def __init__(
        self, max_failures: int = 5, lockout_seconds: int = 300, max_tracked_keys: int = 2048
    ) -> None:
        self.max_failures = max_failures
        self.lockout_seconds = lockout_seconds
        self._max_tracked_keys = max_tracked_keys
        self._lock = threading.Lock()
        self._failures: Dict[str, int] = defaultdict(int)
        self._locked_until: Dict[str, float] = {}

    def is_locked(self, identifier: str) -> Tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            until = self._locked_until.get(identifier, 0.0)
            if until > now:
                return True, max(1, int(until - now) + 1)
            if identifier in self._locked_until:
                del self._locked_until[identifier]
                self._failures.pop(identifier, None)
            return False, 0

    def record_failure(self, identifier: str) -> Tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            if len(self._locked_until) >= self._max_tracked_keys:
                expired = [k for k, u in self._locked_until.items() if u <= now]
                for k in expired:
                    del self._locked_until[k]
                    self._failures.pop(k, None)
            self._failures[identifier] += 1
            if self._failures[identifier] >= self.max_failures:
                self._locked_until[identifier] = now + self.lockout_seconds
                return True, self.lockout_seconds
            return False, 0

    def record_success(self, identifier: str) -> None:
        with self._lock:
            self._failures.pop(identifier, None)
            self._locked_until.pop(identifier, None)

    def unlock(self, identifier: str) -> bool:
        with self._lock:
            had_state = identifier in self._locked_until or identifier in self._failures
            self._failures.pop(identifier, None)
            self._locked_until.pop(identifier, None)
            return had_state

    def active_lockouts(self) -> Dict[str, int]:
        now = time.monotonic()
        with self._lock:
            active: Dict[str, int] = {}
            expired = []
            for k, until in self._locked_until.items():
                if until > now:
                    active[k] = max(1, int(until - now) + 1)
                else:
                    expired.append(k)
            for k in expired:
                del self._locked_until[k]
                self._failures.pop(k, None)
            return active

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()
            self._locked_until.clear()


rate_limiter = SlidingWindowRateLimiter()
login_lockout = LoginLockoutTracker()


def get_client_ip(request: Request) -> str:
    host = request.client.host if request.client and request.client.host else ""
    if host:
        try:
            ip_obj = ipaddress.ip_address(host)
            if ip_obj.is_private or ip_obj.is_loopback:
                real_ip = (request.headers.get("X-Real-IP") or "").strip()
                if real_ip:
                    return real_ip[:64]
        except ValueError:
            pass
        return host
    return "unknown"


def enforce_rate_limit(
    request: Request,
    *,
    scope: str,
    max_requests: int,
    enabled: bool = True,
) -> None:
    if not enabled:
        return
    ip = get_client_ip(request)
    allowed, retry_after = rate_limiter.check(f"{scope}:{ip}", max_requests=max_requests)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please try again shortly.",
            headers={"Retry-After": str(retry_after)},
        )
