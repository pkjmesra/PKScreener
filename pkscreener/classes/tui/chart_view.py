"""The chart that takes the Progress window's place after a Final Results row is chosen.

``ChartPane`` holds the symbol, the selected period and the loaded daily candles (loaded on a worker thread, so the
screen never waits for a large pickle). ``ChartView`` is the renderable the window draws.
"""
import os
import urllib.request
from datetime import datetime

from rich.text import Text

from pkscreener.classes.tui import charts, tick_feed

PERIOD_NAMES = {"1D": "1 day", "1W": "1 week", "1M": "1 month"}
KEY_HINT = " 1 / D day · 2 / W week · 3 / M month · Esc close"
REMOTE_PICKLE_BASE = ("https://raw.githubusercontent.com/pkjmesra/PKScreener/actions-data-download/"
                      "actions-data-download/")


def remote_pickle_path(data_dir, timeout=60):
    """Path of today's stock-data pickle: the local copy, else downloaded from the public data branch once and
    kept in the data directory. None when it cannot be had (offline, not published yet)."""
    from PKDevTools.classes import Archiver
    _, name = Archiver.afterMarketStockDataExists()
    path = os.path.join(data_dir, name)
    if os.path.isfile(path):
        return path
    try:
        with urllib.request.urlopen(REMOTE_PICKLE_BASE + name, timeout=timeout) as resp:
            data = resp.read()
    except Exception:
        return None
    try:
        os.makedirs(data_dir, exist_ok=True)
        with open(path + ".part", "wb") as f:
            f.write(data)
        os.replace(path + ".part", path)
    except OSError:
        return None
    return path


class ChartPane:
    def __init__(self, symbol, data_dir, feed, on_change=None, fetch_remote=None, now=None):
        self.symbol = symbol
        self.data_dir = data_dir
        self.feed = feed
        self.on_change = on_change or (lambda: None)
        self.fetch_remote = fetch_remote
        self.now = now or (lambda: datetime.now(tick_feed.IST))
        self.period = charts.DEFAULT_PERIOD
        self.daily = None
        self.status = "loading"                 # loading | ready | missing
        self._key = None
        self._candles = None

    def load(self):
        """Runs on a worker thread: the symbol's daily candles from the local pickle (then the public copy)."""
        remote = (lambda: remote_pickle_path(self.data_dir)) if self.fetch_remote is None else self.fetch_remote
        try:
            self.daily = charts.load_daily(self.symbol, self.data_dir, remote)
        except Exception:
            self.daily = None
        self.status = "ready" if self.daily is not None else "missing"
        self.on_change()

    def set_period(self, period):
        if period in charts.PERIODS and period != self.period:
            self.period = period
            self._key = None
            self.on_change()

    def candles(self):
        """Candles for the selected period with today's live ticks folded in. Recomputed only when the ticks, the
        period, the date or the load state change."""
        today = self.now().date()
        key = (self.feed.version, self.period, today, self.status)
        if key != self._key:
            merged = charts.merge_tick(self.daily, self.feed.ohlcv_for(self.symbol), today)
            self._candles = charts.resample(merged, self.period)
            self._key = key
        return self._candles

    def live_label(self):
        if self.status == "loading":
            return "loading…"
        if self.status == "missing":
            return "no daily data for this symbol"
        if self.feed.error:
            return "ticks offline · last ticks kept"
        if not tick_feed.market_open(self.now()):
            return "market closed"
        age = self.feed.age()
        return "● live" if age is None else f"● live · checked {int(age)}s ago"


class ChartView:
    """Draws a ChartPane in exactly the window's size: facts, the candles, the keys."""

    def __init__(self, pane):
        self.pane = pane

    def __rich_console__(self, console, options):
        width = options.max_width
        height = options.height or options.max_height or 10
        pane = self.pane
        header = Text(f" {pane.symbol} · {PERIOD_NAMES.get(pane.period, pane.period)}   ", style="bold white")
        header.append(pane.live_label(), style="bold green" if pane.feed.age() is not None else "grey62")
        lines = [header]
        if pane.status == "ready":
            candles = pane.candles()
            lines.append(Text(" " + charts.summary(candles), style="grey62", no_wrap=True, overflow="crop"))
            room = height - 3
            lines += charts.render_candles(candles, width, room) if room >= 2 else []
        else:
            lines.append(Text(f" {pane.live_label()}", style="grey62"))
        lines.append(Text(KEY_HINT, style="grey42", no_wrap=True, overflow="crop"))
        for line in lines[:height]:
            yield line
        for _ in range(height - len(lines)):
            yield Text("")
