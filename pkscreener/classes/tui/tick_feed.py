"""Live ticks for the chart, fetched without any credential.

The trading bot publishes ``results/Data/ticks.json`` to the public ``actions-data-download`` branch, so a console on
any machine can read it anonymously. The feed keeps the cost of that low:

* conditional GETs (``If-None-Match`` with the last ETag): an unchanged file answers ``304`` with no body;
* polling only while the market is open (09:15-15:30 IST, weekdays) and only while a chart is on screen;
* the file is parsed once per change into a {symbol: ohlcv} index, so each chart refresh is a dict lookup;
* after a failure the interval doubles (up to five minutes) and the last good ticks stay in use.
"""
import json
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

TICKS_URL = "https://raw.githubusercontent.com/pkjmesra/PKScreener/actions-data-download/results/Data/ticks.json"
IST = timezone(timedelta(hours=5, minutes=30))
OPEN_MIN, CLOSE_MIN = 9 * 60 + 15, 15 * 60 + 30
BASE_INTERVAL, MAX_INTERVAL = 30, 300


def market_open(now=None):
    """True during NSE cash hours on a weekday. Local clock only: no network call (unlike the NSE status check)."""
    t = (now or datetime.now(timezone.utc)).astimezone(IST)
    return t.weekday() < 5 and OPEN_MIN <= t.hour * 60 + t.minute <= CLOSE_MIN


def index_ticks(body):
    """{trading_symbol: ohlcv} from a ticks.json body (bytes or str); entries without an OHLCV block are skipped."""
    data = json.loads(body)
    out = {}
    if isinstance(data, dict):
        for entry in data.values():
            if isinstance(entry, dict):
                symbol, ohlcv = entry.get("trading_symbol"), entry.get("ohlcv")
                if symbol and isinstance(ohlcv, dict):
                    out[symbol] = ohlcv
    return out


def http_get(url, etag=None, timeout=10):
    """(status, body, etag): 304 with no body when the file has not changed since ``etag``."""
    headers = {"User-Agent": "PKScreener-console", "Accept": "application/json"}
    if etag:
        headers["If-None-Match"] = etag
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as resp:
            return resp.status, resp.read(), resp.headers.get("ETag")
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return 304, None, etag
        raise


class TickFeed:
    def __init__(self, url=TICKS_URL, fetch=None, clock=time.monotonic, now=None,
                 base_interval=BASE_INTERVAL, max_interval=MAX_INTERVAL):
        self.url = url
        self.fetch = fetch or http_get
        self.clock = clock
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.base_interval = base_interval
        self.max_interval = max_interval
        self.interval = base_interval
        self.etag = None
        self.index = {}
        self.version = 0              # bumped on every new payload: the chart redraws only then
        self.error = None
        self._last_try = None
        self._last_ok = None
        self._lock = threading.Lock()

    def poll(self, force=False):
        """One conditional GET when the market is open and a poll is due. True when new ticks were read."""
        if not force and not market_open(self.now()):
            return False
        if not force and self._last_try is not None and self.clock() - self._last_try < self.interval:
            return False
        self._last_try = self.clock()
        try:
            status, body, etag = self.fetch(self.url, self.etag)
        except Exception as e:                           # offline, rate-limited, bad JSON: keep the last ticks
            self.error = str(e)
            self.interval = min(self.interval * 2, self.max_interval)
            return False
        self.error = None
        self.interval = self.base_interval
        if status == 304 or not body:
            self._last_ok = self.clock()
            return False
        try:
            index = index_ticks(body)
        except ValueError as e:
            self.error = f"ticks.json unreadable: {e}"
            return False
        with self._lock:
            self.index = index
            self.etag = etag or self.etag
            self.version += 1
            self._last_ok = self.clock()
        return True

    def ohlcv_for(self, symbol):
        with self._lock:
            return self.index.get(symbol)

    def age(self):
        """Seconds since the last successful check (304 or new data), or None before the first one."""
        return None if self._last_ok is None else self.clock() - self._last_ok
