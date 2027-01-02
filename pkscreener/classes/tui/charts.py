"""Candlestick charts for the Final Results window.

* ``symbol_of_row`` - the NSE symbol in the leftmost cell of a result-table row.
* ``load_daily`` - that symbol's daily candles from the downloaded stock-data pickle (no network unless asked).
* ``merge_tick`` - folds today's live OHLCV (from ticks.json) into the day's candle.
* ``resample`` / ``render_candles`` - 1-day, 1-week or 1-month candles drawn with half-block characters.

Pure functions: no terminal, no network, no database. The only file access is ``load_daily``.
"""
import glob
import os
import pickle
import re

import pandas as pd
from rich.text import Text

PERIODS = ("1D", "1W", "1M")          # candle = one day / one week / one month
DEFAULT_PERIOD = "1D"
AXIS_COLS = 11                        # price labels on the right of the chart
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
# a result row: "|SYMBOL |  LTP | ..." - the header ("Stock") has lower-case letters, so it never matches
_SYMBOL_ROW = re.compile(r"^\s*\|\s*([A-Z][A-Z0-9&\-]{0,19})\s*\|")
_FIELDS = ("Open", "High", "Low", "Close", "Volume")


def symbol_of_row(line):
    """The NSE symbol in the leftmost cell of a Final Results table row, or None for any other line."""
    m = _SYMBOL_ROW.match(_ANSI.sub("", line or ""))
    return m.group(1) if m else None


def _normalise(df):
    """Title-cased Open/High/Low/Close/Volume, one column each, a sorted naive DatetimeIndex; None if unusable."""
    if df is None or len(df.columns) == 0:
        return None
    df = df.rename(columns={c: str(c).strip().title() for c in df.columns})
    df = df.loc[:, ~df.columns.duplicated()]
    if not set(_FIELDS[:4]) <= set(df.columns):
        return None
    if "Volume" not in df.columns:
        df = df.assign(Volume=0)
    df = df[list(_FIELDS)].apply(pd.to_numeric, errors="coerce").dropna(subset=list(_FIELDS[:4]))
    df.index = pd.to_datetime(df.index)
    if getattr(df.index, "tz", None) is not None:
        df.index = df.index.tz_localize(None)
    return df.sort_index() if not df.empty else None


def frame_from_pickle(obj, symbol):
    """The symbol's daily candles from a loaded stock-data object (wide MultiIndex frame, dict of frames, or
    dict of {data, columns, index}). None when the symbol is not in it."""
    if isinstance(obj, pd.DataFrame):
        if not isinstance(obj.columns, pd.MultiIndex) or symbol not in obj.columns.get_level_values(0):
            return None
        return _normalise(obj[symbol])
    if isinstance(obj, dict) and symbol in obj:
        value = obj[symbol]
        if isinstance(value, pd.DataFrame):
            return _normalise(value)
        if isinstance(value, dict) and {"data", "columns"} <= set(value):
            return _normalise(pd.DataFrame(value["data"], columns=value["columns"],
                                           index=pd.to_datetime(value.get("index", []))))
    return None


_CACHE = {"path": None, "mtime": None, "obj": None}    # the newest pickle only: they are large


def latest_stock_pickle(data_dir):
    files = glob.glob(os.path.join(data_dir, "stock_data_*.pkl"))
    return max(files, key=os.path.getmtime) if files else None


def _read_pickle(path):
    mtime = os.path.getmtime(path)
    if _CACHE["path"] != path or _CACHE["mtime"] != mtime:
        with open(path, "rb") as f:
            _CACHE.update(path=path, mtime=mtime, obj=pickle.load(f))
    return _CACHE["obj"]


def load_daily(symbol, data_dir, fetch_remote=None):
    """Daily candles of ``symbol`` from the newest local stock-data pickle; ``fetch_remote()`` (optional) returns a
    pickle path to try when the local one does not have the symbol. None when neither has it."""
    path = latest_stock_pickle(data_dir) if data_dir else None
    if path:
        df = frame_from_pickle(_read_pickle(path), symbol)
        if df is not None:
            return df
    if fetch_remote is not None:
        remote = fetch_remote()
        if remote and os.path.isfile(remote):
            return frame_from_pickle(_read_pickle(remote), symbol)
    return None


def merge_tick(daily, ohlcv, today):
    """Fold today's live OHLCV into the day's candle: the open is kept (or taken from the first tick), high and low
    widen, the close is the latest price, volume is the day's total. ``daily`` is returned unchanged when the
    tick is unusable."""
    if daily is None or not ohlcv:
        return daily
    try:
        o, h, l, c = (float(ohlcv.get(k) or 0) for k in ("open", "high", "low", "close"))
        v = float(ohlcv.get("volume") or 0)
    except (TypeError, ValueError, AttributeError):
        return daily
    if c <= 0:
        return daily
    o, h, l = o or c, h or c, l or c
    day = pd.Timestamp(today).normalize()
    df = daily.copy()
    if day in df.index:
        row = df.loc[day]
        df.loc[day, ["High", "Low", "Close"]] = [max(float(row["High"]), h), min(float(row["Low"]), l), c]
        if v:
            df.loc[day, "Volume"] = v
    else:
        df.loc[day] = [o, h, l, c, v]
        df = df.sort_index()
    return df


def resample(daily, period):
    """Candles of ``period``: the daily frame itself for 1D, weekly (ending Friday) or monthly candles otherwise."""
    if daily is None or daily.empty or period == "1D":
        return daily
    rule = "W-FRI" if period == "1W" else "ME"
    agg = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
    try:
        out = daily.resample(rule).agg(agg)
    except ValueError:                          # pandas before 2.2 spells month-end "M"
        out = daily.resample("M" if period == "1M" else rule).agg(agg)
    return out.dropna(subset=["Open", "Close"])


def summary(candles):
    """One-line facts of the last candle: its date, OHLC, volume and change on the candle before it."""
    if candles is None or candles.empty:
        return ""
    last = candles.iloc[-1]
    change = ""
    if len(candles) > 1 and float(candles["Close"].iloc[-2]):
        pct = (float(last["Close"]) / float(candles["Close"].iloc[-2]) - 1) * 100
        change = f"  {pct:+.2f}%"
    return (f"{candles.index[-1]:%d %b %Y}  O {last['Open']:.2f}  H {last['High']:.2f}  "
            f"L {last['Low']:.2f}  C {last['Close']:.2f}  V {int(last['Volume']):,}{change}")


def render_candles(candles, width, height):
    """``height`` rows of rich Text: one column per candle, green when the close is at or above the open, red
    otherwise, with wicks. Two price levels per row (half blocks), price labels on the right."""
    rows = [Text("") for _ in range(max(0, height))]
    cols = width - AXIS_COLS
    if candles is None or candles.empty or cols < 2 or height < 2:
        return rows
    view = candles.tail(cols)
    lo, hi = float(view["Low"].min()), float(view["High"].max())
    if hi <= lo:
        hi = lo + max(abs(lo) * 0.01, 0.01)
    levels = height * 2
    scale = (levels - 1) / (hi - lo)

    def level(price):
        return min(levels - 1, max(0, int(round((price - lo) * scale))))

    grid = [[None] * len(view) for _ in range(levels)]     # style of each filled level and column
    for i, (_, c) in enumerate(view.iterrows()):
        style = "bold green" if c["Close"] >= c["Open"] else "bold red"
        for L in range(level(c["Low"]), level(c["High"]) + 1):         # the wick
            grid[L][i] = style
        for L in range(level(min(c["Open"], c["Close"])), level(max(c["Open"], c["Close"])) + 1):   # the body
            grid[L][i] = style
    pad = cols - len(view)
    labels = {0: hi, height // 2: (hi + lo) / 2, height - 1: lo}
    for r in range(height):
        top, bottom = grid[levels - 1 - 2 * r], grid[levels - 2 - 2 * r]
        rows[r].append(" " * pad)
        for i in range(len(view)):
            t, b = top[i], bottom[i]
            if t and b:
                rows[r].append("█", style=t)
            elif t:
                rows[r].append("▀", style=t)
            elif b:
                rows[r].append("▄", style=b)
            else:
                rows[r].append(" ")
        label = f"{labels[r]:>9.2f}  " if r in labels else " " * AXIS_COLS
        rows[r].append(label, style="grey62")
    return rows
