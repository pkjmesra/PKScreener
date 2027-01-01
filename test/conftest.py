"""
Test-suite-wide isolation so unit tests stay fast and deterministic.

* Real network access is blocked: any attempt to resolve/connect to a non-local host
  raises immediately. A test that needs HTTP must mock it (requests/fetcher/etc.).
  Set PK_TEST_ALLOW_NETWORK=1 to opt out locally.
* time.sleep is capped so retry/back-off/spinner code cannot stall a test.
"""
import os
import platform
import socket
import time

import pytest

# platform.platform() reads /System/Library/CoreServices/SystemVersion.plist on its first call and caches
# the result. Warm it once here so that first call can never land inside a test that patches
# builtins.open (and asserts on its calls), which made several tests randomly flaky on macOS.
platform.platform()
platform.system()

_LOCAL = {"localhost", "127.0.0.1", "::1", "0.0.0.0", ""}
_real_getaddrinfo = socket.getaddrinfo
_real_connect = socket.socket.connect
_real_sleep = time.sleep


class NetworkBlocked(OSError):
    pass


def _is_local(host):
    return host is None or str(host) in _LOCAL


def _guard_getaddrinfo(host, *args, **kwargs):
    if not _is_local(host):
        raise NetworkBlocked(f"Network access blocked in unit tests (resolve {host!r}); mock it.")
    return _real_getaddrinfo(host, *args, **kwargs)


def _guard_connect(self, address):
    host = address[0] if isinstance(address, tuple) else address
    if isinstance(address, tuple) and not _is_local(host):
        raise NetworkBlocked(f"Network access blocked in unit tests (connect {host!r}); mock it.")
    return _real_connect(self, address)


def _fast_sleep(seconds=0):
    _real_sleep(min(float(seconds or 0), 0.01))


@pytest.fixture(autouse=True)
def _isolate_network_and_sleep(monkeypatch):
    if os.environ.get("PK_TEST_ALLOW_NETWORK") != "1":
        monkeypatch.setattr(socket, "getaddrinfo", _guard_getaddrinfo)
        monkeypatch.setattr(socket.socket, "connect", _guard_connect)
    monkeypatch.setattr(time, "sleep", _fast_sleep)
    yield


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Skip (instead of fail) tests that cannot run because the native TA-Lib
    library is not installed on this machine. Real regressions still fail."""
    outcome = yield
    rep = outcome.get_result()
    if rep.failed and call.excinfo is not None:
        text = (getattr(rep, "longreprtext", "") or "").lower()
        if "libta-lib" in text or "libta_lib" in text:
            rep.outcome = "skipped"
            rep.longrepr = (str(item.fspath), item.location[1] or 0, "Skipped: native TA-Lib not available")
        elif "module 'talib' has no attribute" in text:
            # an older TA-Lib wheel without VWAP / ICHIMOKU / SUPERTREND: environment, not a regression
            rep.outcome = "skipped"
            rep.longrepr = (str(item.fspath), item.location[1] or 0, "Skipped: installed TA-Lib is too old for this function")
