#!/usr/bin/python3
"""
    The MIT License (MIT)

    Copyright (c) 2023 pkjmesra

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.

"""
"""
The free scans of the day: every calendar day (weekends and market holidays included) one regular scan
from the X:12 / X:14 series and one predefined piped scan from the P:1 series are free for every
free-plan user of the bot, so each day they get to try a different kind of scan.

The pick is a pure function of the date (a seeded random choice), so every process and every restart
agrees on it with no state to store, and it never repeats the previous day's pick. Nothing else about
plans changes: ScanEntitlements.canRequestScan only asks ``isFreeScan`` before refusing a premium scan.
"""
import datetime
import html
import random
import re

# The series the free regular scan is drawn from (X:<index>:<scan>). X:1 is left out: its scans are
# already free for everyone (basic scans), so picking one would give free users nothing new.
FREE_X_INDICES = ("12", "14")
# Scans that open a sub-menu first (reversal signals, chart patterns, ...): a bare "X_12_6" is not a
# complete request, so they are not offered as the free scan.
SUBMENU_SCANS = ("6", "7", "21", "22", "30", "32", "33", "40", "51")
# P:1 scans are requested as P_1_<n>_<index>; the day's pick is shown for the full-universe index.
P_DEFAULT_INDEX = "12"


def _today():
    from PKDevTools.classes.PKDateUtilities import PKDateUtilities
    return PKDateUtilities.currentDateTime().date()


def _as_date(today):
    if today is None:
        return _today()
    return today.date() if isinstance(today, datetime.datetime) else today


def regular_pool():
    """Every free-able regular scan id (X_<index>_<scan>), in a fixed order."""
    from pkscreener.classes.MenuOptions import level2_X_MenuDict
    scans = sorted((int(k) for k in level2_X_MenuDict if str(k).isdigit() and k not in SUBMENU_SCANS))
    return [f"X_{index}_{scan}" for index in FREE_X_INDICES for scan in scans]


def piped_pool():
    """Every free-able predefined piped scan id (P_1_<n>_12), in a fixed order."""
    from pkscreener.classes.MenuOptions import PREDEFINED_SCAN_MENU_VALUES
    return [f"P_1_{n}_{P_DEFAULT_INDEX}" for n in range(1, len(PREDEFINED_SCAN_MENU_VALUES) + 1)]


def _pick(pool, day, kind):
    """The day's pick from ``pool``; differs from the day before's whenever the pool has more than one."""
    def draw(d):
        return random.Random(f"pkscreener-free-{kind}-{d.isoformat()}").randrange(len(pool))
    index = draw(day)
    if len(pool) > 1 and index == draw(day - datetime.timedelta(days=1)):
        index = (index + 1) % len(pool)
    return pool[index]


def todays(today=None):
    """(regular scan id, piped scan id) that are free on ``today`` (default: today in India)."""
    day = _as_date(today)
    return _pick(regular_pool(), day, "regular"), _pick(piped_pool(), day, "piped")


def _canonical(scan_id):
    from pkscreener.classes.AlertSubscriptions import canonicalScanId
    return canonicalScanId(scan_id)


def isFreeScan(scan_id, today=None):
    """Is this request (``X_12_5``, ``X_12_5_30_70``, ``P_1_3_12`` ...) one of today's free scans?"""
    scan = _canonical(scan_id)
    if not scan:
        return False
    for free in todays(today):
        base = free if not free.startswith("P_") else "_".join(free.split("_")[:3])   # any index for the P pick
        if scan == free or scan.startswith(free + "_") or (free.startswith("P_") and (
                scan == base or scan.startswith(base + "_"))):
            return True
    return False


def _squash(text):
    return re.sub(r"\s+", " ", str(text)).strip()


def label(scan_id):
    """Short human name of a scan id, e.g. 'Nifty (All Stocks) · Probable Breakouts'."""
    from pkscreener.classes.MenuOptions import (
        INDICES_MAP, PREDEFINED_SCAN_MENU_TEXTS, level2_X_MenuDict)
    scan = _canonical(scan_id)
    p = re.fullmatch(r"P_1_(\d+)_(\d+)", scan)
    if p:
        n, index = int(p.group(1)), p.group(2)
        text = PREDEFINED_SCAN_MENU_TEXTS[n - 1] if 1 <= n <= len(PREDEFINED_SCAN_MENU_TEXTS) else scan
        return f"{_squash(text)} · {INDICES_MAP.get(index, index)}"
    x = re.fullmatch(r"X_(\d+)_(\d+)", scan)
    if x:
        return f"{INDICES_MAP.get(x.group(1), x.group(1))} · {_squash(level2_X_MenuDict.get(x.group(2), x.group(2)))}"
    return scan


def message_html(today=None):
    """The announcement shown to free-plan users (Telegram HTML)."""
    regular, piped = todays(today)
    day = _as_date(today)
    prev_str = "the previous trading session"
    latest_str = day.strftime("%d %b %Y")
    try:
        from PKDevTools.classes.PKDateUtilities import PKDateUtilities
        latest = PKDateUtilities.tradingDate()
        latest_str = latest.strftime("%d %b %Y") if hasattr(latest, "strftime") else str(latest)
        if hasattr(PKDateUtilities, "previousTradingDate"):
            prev = PKDateUtilities.previousTradingDate(latest)
            if hasattr(prev, "strftime"):
                prev_str = prev.strftime("%d %b %Y")
    except Exception:
        pass
    return (
        f"🎁 <b>Free scans of the day</b> ({day.strftime('%d %b %Y')}) - new every day, no plan needed:\n"
        f"• /{regular} - {html.escape(label(regular))}\n"
        f"• /{piped} - {html.escape(label(piped))}\n"
        f"ℹ️ <i>Free plan console users see results only up to the previous trading session "
        f"(<b>{prev_str}</b>). Today's (<b>{latest_str}</b>) scan results &amp; intraday data are for Premium/Paid users only.</i>"
    )
