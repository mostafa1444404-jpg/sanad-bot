"""Offline prototype: tell a network problem from a provider problem.

The bot must be able to answer "is it us, the network, or the model provider?"
without printing message contents or secrets. This module keeps counters and
the last successful reply time, and maps exceptions to a small closed set of
classes. No I/O, no storage.
"""
from __future__ import annotations

import time

NETWORK = "network"
TIMEOUT = "timeout"
PROVIDER_LIMIT = "provider_rate_limit"
PROVIDER_UNAVAILABLE = "provider_unavailable"
PROVIDER_REJECTED = "provider_rejected"
TELEGRAM_API = "telegram_api"
BAD_INPUT = "bad_input"
INTERNAL = "internal"
UNKNOWN = "unknown"

CLASSES = (NETWORK, TIMEOUT, PROVIDER_LIMIT, PROVIDER_UNAVAILABLE, PROVIDER_REJECTED,
           TELEGRAM_API, BAD_INPUT, INTERNAL, UNKNOWN)

_MARKERS = (
    (PROVIDER_LIMIT, ("ratelimited", "rate limit", "429", "quota", "resource_exhausted")),
    (PROVIDER_UNAVAILABLE, ("503", "502", "500", "unavailable", "overloaded", "connection reset by peer")),
    (PROVIDER_REJECTED, ("invalid argument", "400", "safety", "blocked", "permission denied", "401", "403")),
    (TIMEOUT, ("timeout", "timed out", "readtimeout", "connecttimeout")),
    (NETWORK, ("connecterror", "network is unreachable", "name or service not known",
               "temporary failure in name resolution", "ssl", "proxy")),
    (TELEGRAM_API, ("telegram", "conflict: terminated by other getupdates", "unauthorized")),
    (BAD_INPUT, ("valueerror", "unicodedecodeerror", "unsupported", "too large")),
)


def classify(exc: BaseException) -> str:
    name = type(exc).__name__.casefold()
    text = f"{name} {str(exc)[:300]}".casefold()
    for label, markers in _MARKERS:
        if any(marker in text for marker in markers):
            return label
    if isinstance(exc, (TimeoutError,)):
        return TIMEOUT
    if isinstance(exc, (ConnectionError, OSError)):
        return NETWORK
    return INTERNAL if isinstance(exc, Exception) else UNKNOWN


class Health:
    def __init__(self, clock=time.time):
        self.clock = clock
        self.last_ok_at: float | None = None
        self.last_error_at: float | None = None
        self.last_error_class: str | None = None
        self.counts = {label: 0 for label in CLASSES}
        self.consecutive_failures = 0
        self.started_at = clock()

    def record_ok(self) -> None:
        self.last_ok_at = self.clock()
        self.consecutive_failures = 0

    def record_error(self, exc: BaseException) -> str:
        label = classify(exc)
        self.counts[label] += 1
        self.last_error_at = self.clock()
        self.last_error_class = label
        self.consecutive_failures += 1
        return label

    def verdict(self, stale_after: int = 900) -> dict:
        now = self.clock()
        age = None if self.last_ok_at is None else int(now - self.last_ok_at)
        if self.last_ok_at is None:
            state = "never_ok"
        elif age is not None and age > stale_after:
            state = "stale"
        elif self.consecutive_failures:
            state = "degraded"
        else:
            state = "healthy"
        return {"state": state, "last_good_reply_age_s": age,
                "consecutive_failures": self.consecutive_failures,
                "last_error_class": self.last_error_class,
                "counts": {k: v for k, v in self.counts.items() if v}}

    def blame(self) -> str:
        """One plain sentence for the owner: where the problem probably is."""
        label = self.last_error_class
        if label in {NETWORK, TIMEOUT}:
            return "المشكلة في الشبكة أو الاتصال، مش في الموديل."
        if label in {PROVIDER_LIMIT, PROVIDER_UNAVAILABLE}:
            return "المزوّد عليه ضغط أو وصلنا حد الاستخدام، مش خطأ في الكود."
        if label == PROVIDER_REJECTED:
            return "المزوّد رفض الطلب نفسه، فالمشكلة في الإعداد أو المحتوى."
        if label == TELEGRAM_API:
            return "مشكلة في التواصل مع تيليجرام، مش في الموديل."
        if label == BAD_INPUT:
            return "المدخل نفسه غير صالح."
        if label == INTERNAL:
            return "خطأ داخلي في البوت، محتاج مراجعة."
        return "مفيش خطأ مسجل."
