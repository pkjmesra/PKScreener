"""
MorningstarGuard - a per-process circuit breaker for Morningstar look-ups.

Fair-value / MF-FII ownership look-ups call Morningstar once per stock. When the host
is unreachable (offline, DNS failure, blocked), every call burns the full HTTP retry
budget and logs a multi-page traceback, which turned one scan of ~300 stocks into a
4+ minute stall. After the first failure we stop calling Morningstar for a cool-down.
"""
import socket
import time

MORNINGSTAR_HOST = "tools.morningstar.co.in"
COOL_DOWN_SECONDS = 300

_unavailable_until = 0.0
_reachable_until = 0.0  # positive DNS results are cached briefly to avoid a lookup per stock


def is_available(now=None):
    """Return False while the breaker is open; otherwise do a cheap DNS pre-check."""
    global _unavailable_until, _reachable_until
    now = time.monotonic() if now is None else now
    if now < _unavailable_until:
        return False
    if now < _reachable_until:
        return True
    try:
        socket.getaddrinfo(MORNINGSTAR_HOST, 443)
    except OSError:
        mark_unavailable(now)
        return False
    _reachable_until = now + 60
    return True


def mark_unavailable(now=None):
    """Open the breaker (called on the first connectivity failure)."""
    global _unavailable_until, _reachable_until
    now = time.monotonic() if now is None else now
    _unavailable_until = now + COOL_DOWN_SECONDS
    _reachable_until = 0.0


def reset():
    """Close the breaker (used by tests)."""
    global _unavailable_until, _reachable_until
    _unavailable_until = 0.0
    _reachable_until = 0.0
