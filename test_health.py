"""Offline test for error classification and health reporting."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import health
from health import Health, classify

import httpx


class RateLimited(Exception):
    pass


class ProviderError(Exception):
    pass


class TelegramConflict(Exception):
    pass


cases = [
    (httpx.ConnectError("name or service not known"), health.NETWORK),
    (httpx.ReadTimeout("timed out"), health.TIMEOUT),
    (RateLimited("429 Resource exhausted"), health.PROVIDER_LIMIT),
    (ProviderError("503 service unavailable"), health.PROVIDER_UNAVAILABLE),
    (ProviderError("400 invalid argument"), health.PROVIDER_REJECTED),
    (TelegramConflict("Conflict: terminated by other getUpdates"), health.TELEGRAM_API),
    (ValueError("unsupported file"), health.BAD_INPUT),
    (KeyError("missing"), health.INTERNAL),
]
for exc, expected in cases:
    got = classify(exc)
    assert got == expected, (type(exc).__name__, got, expected)
print('classification covers network/timeout/provider/telegram/input/internal (PASS)')

clock = [1000.0]
h = Health(clock=lambda: clock[0])
assert h.verdict()["state"] == "never_ok"
h.record_ok()
clock[0] += 5
assert h.verdict()["state"] == "healthy"
h.record_error(httpx.ConnectError("name or service not known"))
v = h.verdict()
assert v["state"] == "degraded" and v["last_error_class"] == health.NETWORK
assert 'الشبكة' in h.blame()
print('degraded state names the network, not the model (PASS)')

clock[0] += 2000
assert h.verdict()["state"] == "stale"
print('stale when the last good reply is old (PASS)')

h.record_ok()
assert h.verdict()["state"] == "healthy" and h.verdict()["consecutive_failures"] == 0
print('a real success clears the failure streak (PASS)')

h.record_error(ProviderError("503 service unavailable"))
assert 'المزوّد' in h.blame()
counts = h.verdict()["counts"]
assert counts.get(health.NETWORK) == 1 and counts.get(health.PROVIDER_UNAVAILABLE) == 1
print('counts keep each class separately (PASS)')

blob = str(h.verdict())
assert 'token' not in blob.casefold() and '@' not in blob
print('snapshot carries no secrets or addresses (PASS)')
print('PASS: health reporting distinguishes network, provider and bot faults offline')
