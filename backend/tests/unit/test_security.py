"""Unit tests for password hashing, input validation, CSRF, and rate limiting."""

from __future__ import annotations

from app.core.security import (
    LoginLockoutTracker,
    SlidingWindowRateLimiter,
    generate_csrf_token,
    hash_password,
    validate_csrf_token,
    validate_email_format,
    validate_password_strength,
    validate_username,
    verify_password,
)


def test_password_hashing_and_verification() -> None:
    hashed = hash_password("Kirana@2026")
    assert hashed.startswith("pbkdf2:sha256:200000$")
    assert verify_password("Kirana@2026", hashed) is True
    assert verify_password("WrongPassword1", hashed) is False
    assert verify_password("", hashed) is False
    assert verify_password("Kirana@2026", "invalid-format") is False


def test_validation_helpers() -> None:
    assert validate_username("owner_01")[0] is True
    assert validate_username("ab")[0] is False
    assert validate_username("bad user!")[0] is False

    assert validate_email_format("owner@kiranaiq.in")[0] is True
    assert validate_email_format("not-an-email")[0] is False

    assert validate_password_strength("StrongPass1")[0] is True
    assert validate_password_strength("short1A")[0] is False
    assert validate_password_strength("lowercase1")[0] is False
    assert validate_password_strength("NoDigitsHere")[0] is False


def test_csrf_and_rate_limiter() -> None:
    token = generate_csrf_token()
    assert len(token) >= 32
    assert validate_csrf_token(token, token) is True
    assert validate_csrf_token(token, "tampered") is False
    assert validate_csrf_token(None, token) is False

    limiter = SlidingWindowRateLimiter()
    assert limiter.check("ip1", max_requests=2)[0] is True
    assert limiter.check("ip1", max_requests=2)[0] is True
    allowed, retry = limiter.check("ip1", max_requests=2)
    assert allowed is False
    assert retry >= 1


def test_login_lockout_tracker() -> None:
    tracker = LoginLockoutTracker(max_failures=3, lockout_seconds=60)
    assert tracker.is_locked("admin")[0] is False
    assert tracker.record_failure("admin")[0] is False
    assert tracker.record_failure("admin")[0] is False
    locked, seconds = tracker.record_failure("admin")
    assert locked is True
    assert seconds > 0
    assert tracker.is_locked("admin")[0] is True
    tracker.record_success("admin")
    assert tracker.is_locked("admin")[0] is False
