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
What a Telegram user may do on the bot, per plan. Pure functions: the DB manager is passed in
(``DBManager`` for Turso or the local SQLite file - both expose the same methods), nothing here
imports a DB driver, so it is the same for both providers and trivial to mock.

Plan            Bot: request a scan          Bot: subscribe to alerts
--------------  ---------------------------  -------------------------------------
No plan         basic scans + the day's      (pays per scan, see AlertSubscriptions)
                free scans (FreeScanOfTheDay)
One regular     basic + the ONE subscribed   exactly one regular (non-piped) scan
One piped       basic + the ONE subscribed   exactly one piped scan
All scans       any scan                     any number of regular / piped scans

"One regular" / "One piped" are the 31 / 40 rupee one-day single-scan subscriptions kept in the
``alertsubscriptions`` table (``scannerJobs``). "All scans" is either the ``ALL`` scan id there
(All_Scans_1_Day ... 1_Year, bought with the alerts balance) or a PKDevTools subscription model
of All_Scans_1_Day or higher whose ``otpvaliduntil`` has not passed (assigned on payment).
Running scans locally on the console is not restricted by this module: any paying user logs in
with the usual Telegram userID + OTP.
"""
from PKDevTools.classes.log import default_logger

from pkscreener.classes.AlertSubscriptions import (
    ALL_SCANS_ID, canonicalScanId, isPipedScan, isAllScansPlan,
)

# A scan request starting with one of these is a "basic" scan: free for everyone.
BASIC_SCAN_PREFIXES = ("X_0", "X_N", "X_1_")

# PKSubscriptionModel values (rupees) at or above this give every scan (All_Scans_*).
ALL_SCANS_MODEL_MIN_VALUE = 130

ALLOWED = "ALLOWED"
NEED_SUBSCRIPTION = "NEED_SUBSCRIPTION"      # nothing paid for this scan
OTHER_SCAN_ONLY = "OTHER_SCAN_ONLY"          # plan covers one scan, this is another one
ONE_SCAN_LIMIT = "ONE_SCAN_LIMIT"            # plan already holds its single scan


def isBasicScan(scanId):
    """True for the free scans. A piped scan is never basic, even if a step of it is."""
    text = canonicalScanId(scanId)
    return not isPipedScan(text) and text.startswith(BASIC_SCAN_PREFIXES)


def _today():
    from PKDevTools.classes.PKDateUtilities import PKDateUtilities
    return PKDateUtilities.currentDateTime().date()


def _modelValue(dbManager, userId, today=None):
    """Rupee value of the user's still-valid PKDevTools subscription model; 0 when none/expired."""
    try:
        rows = dbManager.getUserByID(int(userId))
        if not rows:
            return 0
        user = rows[0]
        model = str(getattr(user, "subscriptionmodel", "") or "").strip()
        valid = str(getattr(user, "otpvaliduntil", "") or "").strip()
        if not model.isdigit() or int(model) <= 0 or len(valid) < 8:
            return 0
        from PKDevTools.classes.PKDateUtilities import PKDateUtilities
        if PKDateUtilities.dateFromYmdString(valid).date() < (today or _today()):
            return 0
        return int(model)
    except Exception as e:  # pragma: no cover
        default_logger().debug(e, exc_info=True)
        return 0


def _subscribedScans(dbManager, userId):
    """Canonical ids of the scans the user is subscribed to today (``ALL`` = an all-scans package)."""
    alertUser = dbManager.alertsForUser(int(userId))
    if alertUser is None:
        return []
    jobs = getattr(alertUser, "scannerJobs", None) or []
    return [s for s in (canonicalScanId(j) for j in jobs) if s]


def hasAllScans(dbManager, userId, today=None):
    """All_Scans_* by package (``ALL`` scan id) or by a valid subscription model of 130 or more."""
    try:
        if _modelValue(dbManager, userId, today) >= ALL_SCANS_MODEL_MIN_VALUE:
            return True
        return ALL_SCANS_ID in _subscribedScans(dbManager, userId)
    except Exception as e:  # pragma: no cover
        default_logger().debug(e, exc_info=True)
        return False


def canRequestScan(dbManager, userId, scanId, today=None):
    """
    May this user ask the bot to run ``scanId`` (what the bot would launch)?
    Returns (allowed, reason) where reason is ALLOWED, NEED_SUBSCRIPTION or OTHER_SCAN_ONLY.
    A DB failure denies the paid scan (fails closed) but never blocks a basic scan.
    """
    scan = canonicalScanId(scanId)
    if isBasicScan(scan):
        return True, ALLOWED
    from pkscreener.classes import FreeScanOfTheDay
    if FreeScanOfTheDay.isFreeScan(scan, today):      # the day's free scans (FreeScanOfTheDay): no plan needed
        return True, ALLOWED
    try:
        if hasAllScans(dbManager, userId, today):
            return True, ALLOWED
        subscribed = [s for s in _subscribedScans(dbManager, userId) if s != ALL_SCANS_ID]
    except Exception as e:  # pragma: no cover
        default_logger().debug(e, exc_info=True)
        return False, NEED_SUBSCRIPTION
    if scan and scan in subscribed:
        return True, ALLOWED
    return False, (OTHER_SCAN_ONLY if subscribed else NEED_SUBSCRIPTION)


def canSubscribeToScan(dbManager, userId, scanId, plan, today=None):
    """
    May this user buy alerts for ``scanId`` under ``plan``? All_Scans_* packages are always
    allowed. A single-scan plan holds exactly ONE scan: it must be regular (31) or piped (40),
    and a user who already holds a different scan (or has no all-scans cover) cannot add a second.
    Re-buying the scan already held is allowed here (the DB reports ALREADY_SUBSCRIBED).
    Returns (allowed, reason) where reason is ALLOWED or ONE_SCAN_LIMIT.
    """
    if isAllScansPlan(plan):
        return True, ALLOWED
    scan = canonicalScanId(scanId)
    try:
        if hasAllScans(dbManager, userId, today):
            return True, ALLOWED
        held = [s for s in _subscribedScans(dbManager, userId) if s != ALL_SCANS_ID]
    except Exception as e:  # pragma: no cover
        default_logger().debug(e, exc_info=True)
        return False, ONE_SCAN_LIMIT
    if held and scan not in held:
        return False, ONE_SCAN_LIMIT
    return True, ALLOWED


def denialText(reason, scanId=""):
    """Plain-English line for the bot explaining a refusal."""
    scan = canonicalScanId(scanId)
    kind = "piped" if isPipedScan(scan) else "regular"
    return {
        NEED_SUBSCRIPTION: f"<b>{scan}</b> is a premium scan. Subscribe to it (or to an All_Scans package) to request it.",
        OTHER_SCAN_ONLY: f"Your plan covers only the single scan you subscribed to today, not <b>{scan}</b>. "
                         "Upgrade to an All_Scans package to request any scan.",
        ONE_SCAN_LIMIT: f"Your single-scan plan already holds one scan today, so a {kind} scan <b>{scan}</b> cannot be added. "
                        "Upgrade to an All_Scans package to subscribe to any number of scans.",
    }.get(reason, "")
