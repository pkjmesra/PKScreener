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
Alert subscriptions for bot users: which scans a user subscribes to, how a subscription is
charged, which monitor options the subscribed scans map to, and the fan-out of an alert
to every subscriber.

All state lives in the remote DB (tables ``alertsubscriptions``, ``scannerjobs`` and
``alertssummary`` managed by PKDevTools' ``DBManager``), so it survives a bot restart.
Every function takes the ``dbManager`` so it can be mocked; nothing here touches the
tick/instrument/stock-data path (``DB_TICKS`` / ``DB_TYPE`` belong to PKBrokers).
"""
import re

from PKDevTools.classes.Environment import PKEnvironment
from PKDevTools.classes.log import default_logger

PRICE_SINGLE_SCAN = 31
PRICE_PIPED_SCAN = 40

# Packages. DAILY = one scan for today; CREDITS = one scan with no end date, one day's price is
# taken from the balance on every trading day until it runs out. ALL_* = every alert the monitor
# sends, for 1 day / 1 week (7) / 1 month (30) / 6 months (182) / 1 year (365 days), at a fixed price.
DAILY, CREDITS = "DAILY", "CREDITS"
ALL_1D, ALL_1W, ALL_1M, ALL_6M, ALL_1Y = "ALL_1D", "ALL_1W", "ALL_1M", "ALL_6M", "ALL_1Y"
ALL_SCANS_PLANS = (ALL_1D, ALL_1W, ALL_1M, ALL_6M, ALL_1Y)
PLANS = (DAILY, CREDITS) + ALL_SCANS_PLANS
ALL_SCANS_ID = "ALL"  # the scan id all-scans packages are stored under in the DB
PRICE_ALL_SCANS = {ALL_1D: 130, ALL_1W: 600, ALL_1M: 2000, ALL_6M: 11000, ALL_1Y: 22000}
PLAN_LABELS = {
    DAILY: "One scan - 1 day",
    CREDITS: "One scan - auto-renew daily while balance lasts",
    ALL_1D: "All scans - 1 day",
    ALL_1W: "All scans - 1 week",
    ALL_1M: "All scans - 1 month",
    ALL_6M: "All scans - 6 months",
    ALL_1Y: "All scans - 1 year",
}
# The names the packages are sold under (shown in the bot and on payment confirmations).
PACKAGE_NAMES = {
    ALL_1D: "All_Scans_1_Day", ALL_1W: "All_Scans_1_Week", ALL_1M: "All_Scans_1_Month",
    ALL_6M: "All_Scans_6_Months", ALL_1Y: "All_Scans_1_Year",
}
# Telegram callback_data prefixes. "SUB_" must stay the daily plan: existing buttons still work.
PLAN_CALLBACK_PREFIX = (
    ("SUBA1D_", ALL_1D), ("SUBA1W_", ALL_1W), ("SUBA1M_", ALL_1M), ("SUBA6M_", ALL_6M), ("SUBA1Y_", ALL_1Y),
    ("SUBC_", CREDITS), ("SUB_", DAILY),
)
# The same buttons with auto-renew: "SUBR" + the package code (SUBRA1M_ALL). One scan + auto-renew is CREDITS.
AUTO_RENEW_CALLBACK_PREFIX = tuple((f"SUBR{prefix[3:]}", plan) for prefix, plan in PLAN_CALLBACK_PREFIX[:5])
STOP_AUTO_RENEW_PREFIX = "NAR_"
# SUBQ + package code (SUBQA1M_ALL) asks "one-time or auto-renew?" for that All_Scans package
CALLBACK_PATTERN = "^SUB(C|Q|[RQ]?A1D|[RQ]?A1W|[RQ]?A1M|[RQ]?A6M|[RQ]?A1Y)?_"   # SUBQ_<scan>: one scan, ask once-or-renew


def autoRenewText():
    """Lines for the plans list in the bot's OTP reply explaining auto-renew (prices follow planconfig)."""
    return (f"\n\nAuto-renew : one scan renewed daily (₹ {priceForScan('X_1', DAILY):g} / ₹ {priceForScan('P_1', DAILY):g} a day) "
            "for as long as your alerts balance lasts."
            "\nAny All_Scans package can also be bought with auto-renew: when its validity ends, the same price is "
            "deducted from your alerts balance and the package continues; if the balance is short it stops and you are told.\n")


# The plan keys the owner can price (CREDITS follows DAILY/PIPED per day) and their built-in defaults.
PLAN_KEYS = ("DAILY", "PIPED") + ALL_SCANS_PLANS
DEFAULT_PLAN_DAYS = {"DAILY": 1, "PIPED": 1, ALL_1D: 1, ALL_1W: 7, ALL_1M: 30, ALL_6M: 182, ALL_1Y: 365}


def planConfigTable(cfg=None):
    """[(planKey, price, validityDays, isOverridden)] with the owner's planconfig applied (read now)."""
    cfg = getDynamicPlanConfig(force_refresh=True) if cfg is None else cfg
    rows = []
    for key in PLAN_KEYS:
        default_price = PRICE_PIPED_SCAN if key == "PIPED" else PRICE_SINGLE_SCAN if key == "DAILY" else PRICE_ALL_SCANS[key]
        entry = cfg.get(key) or {}
        price = entry.get("price")
        days = entry.get("validityDays")
        rows.append((key, price if price is not None else default_price,
                     int(days) if days else DEFAULT_PLAN_DAYS[key], price is not None or bool(days)))
    return rows


def planConfigText(cfg=None):
    """HTML listing of every plan's live price and validity for the owner's plan-price screen."""
    lines = ["<b>Plan prices</b> (live - changes apply to every notice at once)", "<pre>"]
    for key, price, days, overridden in planConfigTable(cfg):
        lines.append(f"{key.ljust(7)} ₹ {price:g}".ljust(22) + f"{days}d" + ("  *" if overridden else ""))
    lines.append("</pre>* = owner override; others use the built-in default.")
    return "\n".join(lines)


def parsePlanEdit(text):
    """(price, days) from the owner's reply ``600``, ``600 7`` or ``- 10`` (days only); 'RESET' -> ('RESET', None).

    Raises ValueError with a readable message when the text is not usable.
    """
    parts = str(text or "").replace(",", " ").split()
    if not parts:
        raise ValueError("Send a price, or price and days, e.g. 600 or 600 7 (or - 10 for days only, RESET for default).")
    if parts[0].upper() in ("RESET", "DEFAULT"):
        return "RESET", None
    price = None if parts[0] == "-" else float(parts[0])
    days = int(parts[1]) if len(parts) > 1 else None
    if price is None and days is None:
        raise ValueError("Nothing to change.")
    if (price is not None and price < 0) or (days is not None and days < 1):
        raise ValueError("Price must be 0 or more and days at least 1.")
    return price, days


def isAllScansPlan(plan):
    return normalizePlan(plan) in ALL_SCANS_PLANS


def allScansCatalog():
    """
    The scans the alert monitor runs for all-scans subscribers (in addition to every scan someone
    subscribed to individually). ``allScansCatalog`` in pkscreener.ini lists scan ids separated by
    commas; empty means every predefined piped scan on index 12 (``P_1_<n>_12``).
    """
    configured = ""
    try:
        from pkscreener.classes.ConfigManager import tools
        configured = str(tools().allScansCatalog or "")
    except Exception:  # pragma: no cover
        pass
    ids = [canonicalScanId(x) for x in configured.split(",") if x.strip()]
    if not ids:
        from pkscreener.classes.MenuOptions import PREDEFINED_SCAN_MENU_VALUES
        ids = [f"P_1_{n}_12" for n in range(1, len(PREDEFINED_SCAN_MENU_VALUES) + 1)]
    return ids


SUBSCRIBED = "SUBSCRIBED"
ALREADY_SUBSCRIBED = "ALREADY_SUBSCRIBED"
INSUFFICIENT_BALANCE = "INSUFFICIENT_BALANCE"
ERROR = "ERROR"


def isSubscriptionEnabled():
    """SUBSCRIPTION_ENABLED is a '0'/'1' flag; anything unparsable means disabled."""
    try:
        return bool(int(PKEnvironment().SUBSCRIPTION_ENABLED))
    except (TypeError, ValueError):
        return False


def subscriptionsOwnerOnly():
    """
    True while alert subscriptions are in test mode (only the bot owner sees them).
    Controlled by ``subscriptionsOwnerOnly`` in pkscreener.ini (ConfigManager); default y.
    """
    try:
        from pkscreener.classes.ConfigManager import tools
        return bool(tools().subscriptionsOwnerOnly)
    except Exception:  # pragma: no cover
        return True  # fail closed: stay owner-only if the config cannot be read


def subscriptionsAvailableTo(user, ownerUser, ownerOnly=None):
    """
    Whether the bot's alert-subscription features (plans, subscribe/stop buttons, standing
    plans) are offered to this Telegram user: SUBSCRIPTION_ENABLED, and - while in test mode -
    the user must be the owner (case-insensitive username match).
    """
    if not isSubscriptionEnabled():
        return False
    ownerOnly = subscriptionsOwnerOnly() if ownerOnly is None else ownerOnly
    if not ownerOnly:
        return True
    username = str(getattr(user, "username", "") or "").strip().lower()
    return len(username) > 0 and username == str(ownerUser or "").strip().lower()


def otpPlanDetails(user, ownerUser, subscriptionModelName, balance, scannerJobsSubscribed="",
                   planList="", ownerOnly=None):
    """
    The plan part of the bot's /OTP reply: current subscription (with its expiry), alerts balance,
    subscribed scans and the plan list. Empty for everyone except the owner while subscriptions are
    in test mode (``subscriptionsOwnerOnly``), and for everyone when SUBSCRIPTION_ENABLED is off.
    """
    if not subscriptionsAvailableTo(user, ownerUser, ownerOnly=ownerOnly):
        return ""
    from pkscreener.classes import TelegramUI
    return TelegramUI.plan_details_html(subscriptionModelName, balance, scannerJobsSubscribed, planList)


def canonicalScanId(scanId):
    """
    One spelling for a scan in the DB, whether it came from a bot button (``X_12_9_2.5``),
    a monitor option (``X:12:9:2.5:D:D``) or a piped scan: upper case, ``_`` separated,
    no trailing ``D`` placeholders or separators.
    """
    text = str(scanId or "").strip().upper().replace(":", "_")
    text = re.sub(r"_+", "_", text)
    text = re.sub(r"(_D)+$", "", text)
    return text.strip("_")


def isPipedScan(scanId):
    text = canonicalScanId(scanId)
    return text.startswith("P_") or ">|" in text


def normalizePlan(plan):
    plan = str(plan or DAILY).strip().upper()
    return plan if plan in PLANS else DAILY

_PLAN_CONFIG_TTL = 5   # seconds: another process's owner change shows up within this window
_planConfigCache = {"at": 0.0, "cfg": {}}


def getDynamicPlanConfig(force_refresh=False):
    """Read owner plan overrides from DBManager.planconfig (cached for a few seconds; the owner's own edit refreshes at once)."""
    import time as _time
    now = _time.time()
    if force_refresh or (now - _planConfigCache["at"] >= _PLAN_CONFIG_TTL):
        try:
            from PKDevTools.classes.DBManager import DBManager
            db = DBManager()
            if hasattr(db, "getPlanConfig"):
                _planConfigCache["cfg"] = db.getPlanConfig() or {}
                _planConfigCache["at"] = now
        except Exception:
            pass
    return _planConfigCache["cfg"]


def priceForScan(scanId, plan=DAILY):
    """
    What a plan costs up front. One scan (DAILY, and the first day of CREDITS, which renews at the
    same price per day): 31, or 40 for a piped scan (or owner festive override in planconfig).
    """
    plan = normalizePlan(plan)
    cfg = getDynamicPlanConfig()
    if plan in PRICE_ALL_SCANS:
        ov = (cfg.get(plan) or {}).get("price")
        return int(ov) if ov is not None else PRICE_ALL_SCANS[plan]
    key = "PIPED" if isPipedScan(scanId) else "DAILY"
    ov = (cfg.get(key) or {}).get("price")
    if ov is not None:
        return int(ov)
    return PRICE_PIPED_SCAN if isPipedScan(scanId) else PRICE_SINGLE_SCAN


def parseSubscribeRequest(data):
    """(plan, scanId, autoRenew) from a button's callback_data such as ``SUBRA1M_ALL``; None if not one."""
    text = str(data or "").strip().upper()
    for autoRenew, prefixes in ((True, AUTO_RENEW_CALLBACK_PREFIX), (False, PLAN_CALLBACK_PREFIX)):
        for prefix, plan in prefixes:
            if text.startswith(prefix):
                scanId = ALL_SCANS_ID if plan in ALL_SCANS_PLANS else canonicalScanId(text[len(prefix):])
                return plan, scanId, autoRenew or plan == CREDITS
    return None


def parseSubscribeCallback(data):
    """(plan, scanId) from a button's callback_data such as ``SUBA1M_ALL``; None if it is not one."""
    request = parseSubscribeRequest(data)
    return None if request is None else request[:2]


def parseRenewChoiceRequest(data):
    """(plan, scanId) from ``SUBQA1M_ALL`` (an All_Scans package was tapped, renewal not chosen yet); else None."""
    text = str(data or "").strip().upper()
    if not text.startswith("SUBQ"):
        return None
    return parseSubscribeCallback(f"SUB{text[4:]}")


def planButtons(scanId):
    """
    Inline keyboard rows offering every package, with its price (one-scan prices follow the scan).
    An All_Scans package opens a short follow-up (``renewChoiceButtons``) instead of a second row.
    """
    prefixes = {plan: prefix for prefix, plan in PLAN_CALLBACK_PREFIX}
    scanId = canonicalScanId(scanId)
    rows = []
    for plan in PLANS:
        price = priceForScan(scanId, plan)
        label = PACKAGE_NAMES.get(plan) or PLAN_LABELS[plan]
        suffix = "/day" if plan == CREDITS else ""
        callback = f"{prefixes[plan]}{ALL_SCANS_ID if plan in ALL_SCANS_PLANS else scanId}"
        if plan in ALL_SCANS_PLANS:
            callback = f"SUBQ{callback[3:]}"
        rows.append([{"text": f"{label} - ₹ {price}{suffix}", "callback_data": callback}])
    return rows


def quickSubscribeButtons(scanId):
    """
    The button under an alert message: "Yes! Subscribe". It opens the same follow-up the All_Scans
    packages have - buy this scan once, or let it renew itself - instead of creating a one-day plan
    straight away (that used to leave no way to pick auto-renew).
    """
    return [[{"text": "Yes! Subscribe", "callback_data": f"SUBQ_{canonicalScanId(scanId)}"}]]


def renewChoiceButtons(plan, scanId):
    """The follow-up rows for an All_Scans package: buy it once, or let it renew itself."""
    prefixes = {p: prefix for prefix, p in PLAN_CALLBACK_PREFIX}
    if plan == DAILY:   # one scan: a single day now, or CREDITS = the same scan renewed every market day
        return [
            [{"text": f"Just today - ₹ {priceForScan(scanId, DAILY):g}", "callback_data": f"SUB_{scanId}"}],
            [{"text": f"Renew automatically - ₹ {priceForScan(scanId, CREDITS):g}/day",
              "callback_data": f"SUBC_{scanId}"}],
        ]
    price = priceForScan(scanId, plan)
    code = f"{prefixes[plan]}{ALL_SCANS_ID}"
    return [
        [{"text": f"Just this once - ₹ {price}", "callback_data": code}],
        [{"text": f"Renew automatically - ₹ {price}", "callback_data": f"SUBR{code[3:]}"}],
    ]


def renewChoiceText(plan, scanId):
    from pkscreener.classes import TelegramUI
    price = priceForScan(scanId, plan)
    name = PACKAGE_NAMES.get(plan) or PLAN_LABELS[plan]
    return TelegramUI.renew_choice_card(name, price)


def firstChargeDay():
    """
    YYYY-MM-DD of the trading day a CREDITS subscription's first charge pays for: today while
    the market can still trade today, otherwise the next trading day (so a Saturday purchase
    is not charged again on Monday morning for the same first day).
    """
    from PKDevTools.classes.MarketHours import MarketHours
    from PKDevTools.classes.PKDateUtilities import PKDateUtilities
    now = PKDateUtilities.currentDateTime()
    close = PKDateUtilities.currentDateTime(simulate=True, hour=MarketHours().closeHour, minute=MarketHours().closeMinute)
    if not PKDateUtilities.isTodayHoliday()[0] and PKDateUtilities.isTradingWeekday() and now <= close:
        return PKDateUtilities.YmdStringFromDate(now)
    return PKDateUtilities.YmdStringFromDate(PKDateUtilities.nextTradingDate())


def describePlan(sub):
    """One line for a standing subscription dict: ``All scans - until 2027-01-23``."""
    plan = normalizePlan(sub.get("plan"))
    scanId = sub.get("scannerId")
    name = "All scans" if plan in ALL_SCANS_PLANS else scanId
    if plan == CREDITS:
        detail = f"auto-renews daily at ₹ {sub.get('price') or 0:g} while your balance lasts"
    else:
        detail = "today only" if plan in (DAILY, ALL_1D) else f"{PLAN_LABELS[plan]}, until {sub.get('validUntil')}"
        if sub.get("autoRenew"):
            detail = f"{detail}; renews itself for ₹ {sub.get('price') or 0:g} while your balance lasts"
    return f"{name} - {detail}"


def _scanName(scanId):
    return "all scans" if scanId == ALL_SCANS_ID else scanId


def _subscriptionsLine(scanIds):
    names = [_scanName(x) for x in scanIds]
    if not names:
        return "🔔 You have no active scan subscriptions right now."
    from pkscreener.classes.TelegramUI import esc
    return "🔔 Your remaining scan subscriptions: " + ", ".join(f"<b>{esc(n)}</b>" for n in names) + "."


def reversalText(reason, scanId, amount, balance, remaining, day=None):
    """
    The message a user gets when a charge is reversed: why, what was returned, the current total
    alerts balance and the subscriptions that remain. ``reason`` is "cancelled" (the user stopped
    the subscription before any alert was sent) or "no_alert_day" (no alert at all on ``day``).
    """
    from pkscreener.classes import TelegramUI
    return TelegramUI.reversal_card(reason, _scanName(scanId), amount, balance, _subscriptionsLine(remaining), day=day)


def cancelSubscription(dbManager, userId, scanId):
    """
    Unsubscribe a user from a scan. If the charge bought no alert (none sent since it was taken, and
    it was the user's only subscription) it is reversed, once. Returns the DBManager result dict
    {"removed", "refunded", "balance", "remaining"} plus "text" (the reversal message, or "").
    """
    scanId = canonicalScanId(scanId) if scanId != ALL_SCANS_ID else ALL_SCANS_ID
    if hasattr(dbManager, "cancelScanSubscription"):
        result = dict(dbManager.cancelScanSubscription(int(userId), scanId))
    else:  # PKDevTools without refunds: unsubscribe only
        result = {"removed": bool(dbManager.removeScannerJob(int(userId), scanId)), "refunded": 0,
                  "balance": 0, "remaining": []}
    result["text"] = (reversalText("cancelled", scanId, result["refunded"], result["balance"], result["remaining"])
                      if result.get("refunded") else "")
    return result


def settleDayRefunds(dbManager, today=None):
    """
    End of the trading day: reverse the one-day charges of users who were sent no alert all day
    (each charge once - already reversed ones are skipped by the DB). Returns [(userId, text)] with
    one message per user: the reason, the total returned, their balance and what remains.
    """
    if not hasattr(dbManager, "refundUnalertedCharges"):
        return []
    reversals = dbManager.refundUnalertedCharges(today=today) if today else dbManager.refundUnalertedCharges()
    byUser = {}
    for r in reversals:
        byUser.setdefault(r["userId"], []).append(r)
    notices = []
    for userId, items in byUser.items():
        day = items[0]["day"]
        total = sum(i["amount"] for i in items)
        names = ", ".join(_scanName(i['scannerId']) for i in items)
        user = dbManager.alertsForUser(userId)
        balance = (user.balance or 0) if user is not None else 0
        # What continues after today: standing plans that are still valid tomorrow or that renew.
        keeps = [x["scannerId"] for x in dbManager.standingSubscriptions(userId)
                 if x["plan"] == CREDITS or x.get("autoRenew") or (x.get("validUntil") or "") > day]
        from pkscreener.classes import TelegramUI
        text = TelegramUI.reversal_card("no_alert_day", names, total, balance,
                                        _subscriptionsLine(list(dict.fromkeys(keeps))), day=day)
        notices.append((userId, text))
    return notices


def activateStandingSubscriptions(dbManager):
    """
    At market open: rebuild today's subscribed scans from the multi-day plans (weekly, monthly,
    credits), charging each credits subscription its one day. Idempotent within a day.
    Returns {"restored": [...], "expired": [...], "lapsed": [...]} of (userId, scanId).
    """
    empty = {"restored": [], "expired": [], "lapsed": [], "renewed": [], "failed": []}
    if not hasattr(dbManager, "restoreStandingSubscriptions"):
        return empty  # PKDevTools older than the plans feature: daily subscriptions only
    try:
        return dbManager.restoreStandingSubscriptions(charge=True)
    except Exception as e:  # pragma: no cover
        default_logger().debug(e, exc_info=True)
        return empty


def endOfSubscriptionNotices(outcome):
    """(userId, text) for every user whose multi-day subscription just ended."""
    from pkscreener.classes import TelegramUI
    notices = []
    for userId, scanId in outcome.get("lapsed", []):
        notices.append((userId, TelegramUI.plan_lapsed_card(_scanName(scanId))))
    for userId, scanId, price in outcome.get("renewed", []):
        notices.append((userId, TelegramUI.plan_renewed_card(_scanName(scanId), price)))
    for userId, scanId in outcome.get("expired", []):
        notices.append((userId, TelegramUI.plan_expired_card(_scanName(scanId))))
    return notices


def monitorOptionForScanId(scanId):
    """
    The ``-m`` monitor option that produces the results of a subscribed scan, or None.

    ``X_12_9_2.5`` -> ``X:12:9:2.5``; the predefined piped scan ``P_1_<n>_<index>`` -> its
    ``X:<index>:...:>|X:0:...`` pipeline; a custom pipeline keeps its ``>|`` steps.
    """
    text = canonicalScanId(scanId)
    if not text:
        return None
    predefined = re.fullmatch(r"P_1_(\d+)_(\d+)", text)
    if predefined:
        from pkscreener.classes.MenuOptions import PREDEFINED_SCAN_MENU_VALUES
        position, index = int(predefined.group(1)), predefined.group(2)
        if not 1 <= position <= len(PREDEFINED_SCAN_MENU_VALUES):
            return None
        quoted = re.search(r"'([^']+)'", PREDEFINED_SCAN_MENU_VALUES[position - 1])
        if quoted is None:
            return None
        return quoted.group(1).replace("X:12:", f"X:{index}:", 1)
    if not re.match(r"^[XCFBG]_", text):
        return None
    return text.replace("_", ":")


def activeScanOptions(dbManager):
    """
    {scanId: monitor option} for every scan the alert monitor must run right now:
    ONLY scans that at least one user has explicitly subscribed to.
    """
    options = {}
    for job in dbManager.scannerJobsWithActiveUsers() or []:
        subscribers = [u for u in job.userIds if str(u).strip()]
        scanId = canonicalScanId(job.scannerId)
        if scanId == ALL_SCANS_ID:
            continue
        option = monitorOptionForScanId(scanId) if subscribers else None
        if option is not None:
            options[scanId] = option
    return options


def telegramProfile(user):
    """(username, full name) from a Telegram user, without the literal 'None' of a missing field."""
    username = str(getattr(user, "username", "") or "").strip()
    name = " ".join(part.strip() for part in (getattr(user, "first_name", None), getattr(user, "last_name", None))
                    if part and str(part).strip())
    return username, name


def syncUserProfile(dbManager, user):
    """
    Keep the stored username/name in step with Telegram. ``getOTP`` only writes them when it
    first creates the user, so a later change (or a missing last name) would never be captured.
    Returns True when a row was updated.
    """
    username, name = telegramProfile(user)
    try:
        rows = dbManager.getUserByID(int(user.id))
        if not rows:
            return False
        stored = rows[0]
        if (str(stored.username or "").lower() == username.lower()
                and str(stored.name or "") == name):
            return False
        stored.username = username
        stored.name = name
        return bool(dbManager.updateUser(stored))
    except Exception as e:  # pragma: no cover
        default_logger().debug(e, exc_info=True)
        return False


def subscribeUser(dbManager, userId, scanId, price=None, plan=DAILY, chargedFor=None, autoRenew=False):
    """
    Subscribe a user to a scan under a plan and charge for it.

    With a current PKDevTools the balance check, charge, registration and the record of the
    plan are one DB transaction (``DBManager.subscribeToScan``): a user is never charged
    without being subscribed, never overdrawn, never charged twice. With an older PKDevTools
    only the DAILY plan is available, done as a single conditional UPDATE.
    Returns (status, balance); status is SUBSCRIBED, ALREADY_SUBSCRIBED,
    INSUFFICIENT_BALANCE or ERROR.
    """
    plan = normalizePlan(plan)
    scanId = ALL_SCANS_ID if plan in ALL_SCANS_PLANS else canonicalScanId(scanId)
    price = priceForScan(scanId, plan) if price is None else price
    if not scanId:
        return ERROR, 0
    if hasattr(dbManager, "subscribeToScan"):
        try:
            extra = {"autoRenew": True} if autoRenew else {}  # older PKDevTools has no auto-renew
            return dbManager.subscribeToScan(int(userId), scanId, price, plan, chargedFor=chargedFor, **extra)
        except Exception as e:  # pragma: no cover
            default_logger().debug(e, exc_info=True)
            return ERROR, 0
    if plan != DAILY or autoRenew:
        return ERROR, 0  # packages and auto-renew need the newer PKDevTools
    return _subscribeDailyLegacy(dbManager, userId, scanId, price)


def _subscribeDailyLegacy(dbManager, userId, scanId, price):
    """DAILY subscription for a PKDevTools without ``subscribeToScan``."""
    alertUser = dbManager.alertsForUser(int(userId))
    balance = (alertUser.balance or 0) if alertUser is not None else 0
    if alertUser is not None and scanId in alertUser.scannerJobs:
        return ALREADY_SUBSCRIBED, balance
    if alertUser is None or balance < price:
        return INSUFFICIENT_BALANCE, balance
    try:
        charged = dbManager.execute_query(
            """
            UPDATE alertsubscriptions
            SET balance = balance - ?,
                scannerJobs = CASE WHEN scannerJobs IS NULL OR scannerJobs = '' THEN ?
                                   ELSE scannerJobs || ';' || ? END
            WHERE userId = ? AND balance >= ?
              AND instr(';' || COALESCE(scannerJobs, '') || ';', ';' || ? || ';') = 0
            """,
            (price, scanId, scanId, int(userId), price, scanId), commit=True)
    except Exception as e:  # pragma: no cover
        default_logger().debug(e, exc_info=True)
        return ERROR, balance
    if charged is None or charged.rowcount != 1:
        latest = dbManager.alertsForUser(int(userId))
        if latest is not None and scanId in latest.scannerJobs:
            return ALREADY_SUBSCRIBED, latest.balance
        return INSUFFICIENT_BALANCE, (latest.balance if latest is not None else balance)
    if not dbManager.topUpScannerJobs(scanId, userId):
        dbManager.removeScannerJob(userId, scanId)
        dbManager.topUpAlertSubscriptionBalance(userId, price)
        return ERROR, balance
    return SUBSCRIBED, balance - price


def notifySubscribers(dbManager, scanId, message, sender=None):
    """
    Send an alert ONLY to users who explicitly subscribed to ``scanId``
    (holding an All_Scans plan does not auto-broadcast unsubscribed scans).
    Returns the list of user ids it was sent to.
    """
    scanId = canonicalScanId(scanId)
    if sender is None:
        from PKDevTools.classes.Telegram import send_message as sender
    sent = []
    recipients = {str(u).strip() for u in (dbManager.usersForScannerJobId(scanId) or [])}
    try:
        from pkscreener.classes.AlertLog import AlertLog
        AlertLog.mark_generated(scanId, category=scanId)  # the alert content is final now
    except Exception as e:  # pragma: no cover
        AlertLog = None
        default_logger().debug(e, exc_info=True)
    for userId in sorted(recipients):
        if not userId.lstrip("-").isdigit():
            continue  # blank / malformed entries left by the ';' separated column
        try:
            sender(message=message, userID=int(userId), parse_type="HTML")
            dbManager.addAlertSummary(user_id=int(userId), scanner_id=scanId)  # one row per subscriber, IST time
            if AlertLog is not None:
                AlertLog.mark_sent(scanId, recipient=userId, db=dbManager)  # when it went out, for EoD analysis
            sent.append(userId)
        except Exception as e:  # pragma: no cover
            default_logger().debug(e, exc_info=True)
    return sent


def isUserSubscribedToScan(dbManager, userId, scanId):
    """
    True if this user explicitly subscribed to alerts for ``scanId`` today.
    A DB failure answers False (the user is then simply offered the plans).
    """
    try:
        uid = str(int(userId))
        scanId = canonicalScanId(scanId)
        if uid in {str(u).strip() for u in (dbManager.usersForScannerJobId(scanId) or [])}:
            return True
    except Exception as e:  # pragma: no cover
        default_logger().debug(e, exc_info=True)
    return False


_ACTIVE_USERS_TTL_SECONDS = 60
_activeUsersCache = {"at": 0.0, "users": set()}


def hasActiveSubscription(dbManager, userId, now=None):
    """
    True if this user has an alert subscription valid today (one scan or an all-scans package).
    The DB is asked at most once a minute for everyone, since the bot's main menu is drawn on
    every tap. A DB failure answers False.
    """
    import time as _time
    now = _time.time() if now is None else now
    try:
        if now - _activeUsersCache["at"] >= _ACTIVE_USERS_TTL_SECONDS:
            _activeUsersCache["users"] = set(subscriptionsByUser(dbManager).keys())
            _activeUsersCache["at"] = now
        return str(int(userId)) in _activeUsersCache["users"]
    except Exception as e:  # pragma: no cover
        default_logger().debug(e, exc_info=True)
        return False


def alreadySubscribedText(scanId):
    from pkscreener.classes import TelegramUI
    return TelegramUI.already_subscribed_card(canonicalScanId(scanId))


def subscriptionsByUser(dbManager):
    """{userId: [scanId, ...]} of everyone with an active subscription; "ALL" means an all-scans package."""
    byUser = {}
    for job in dbManager.scannerJobsWithActiveUsers() or []:
        scanId = canonicalScanId(job.scannerId)
        for u in job.userIds:
            u = str(u).strip()
            if u.lstrip("-").isdigit() and scanId:
                byUser.setdefault(u, [])
                if scanId not in byUser[u]:
                    byUser[u].append(scanId)
    return byUser


def marketOpenNoticeText(scanIds):
    from pkscreener.classes import TelegramUI
    return TelegramUI.market_open_card([_scanName(x) for x in scanIds])


class OpenNoticeLedger:
    """
    Remembers which users were told at today's open which alerts they have, so a bot restart (or a
    second bot instance) does not tell them twice. Kept in the DB (table ``opennotices``) so it
    survives a restart on a new runner; a local file is the fallback if the DB is unreachable.
    A user who subscribes while the market is already open is marked too: they were just told.
    """
    TABLE = "opennotices"

    def __init__(self, dbManager, day, localDir=None):
        self.db, self.day, self.localDir = dbManager, str(day), localDir
        self._tableReady = False

    def _localFile(self):
        import os
        return os.path.join(self.localDir, f"open_notices_{self.day}.txt") if self.localDir else None

    def _ensureTable(self):
        if not self._tableReady:
            self.db.execute_query(
                f"CREATE TABLE IF NOT EXISTS {self.TABLE} (userId INTEGER, day TEXT, PRIMARY KEY (userId, day))",
                commit=True)
            self._tableReady = True

    def _localIds(self):
        path = self._localFile()
        try:
            with open(path) as f:
                return {x.strip() for x in f if x.strip()}
        except Exception:
            return set()

    def notified(self):
        """Set of user id strings already told today."""
        ids = self._localIds() if self._localFile() else set()
        try:
            self._ensureTable()
            result = self.db.execute_query(f"SELECT userId FROM {self.TABLE} WHERE day = ?", (self.day,))
            ids |= {str(r[0]) for r in (result.fetchall() if result else [])}
        except Exception as e:
            default_logger().debug(e, exc_info=True)
        return ids

    def mark(self, userId):
        """Record the user as told; returns True if this call recorded it (False if it already was)."""
        uid = str(int(userId))
        if uid in self.notified():
            return False
        try:
            self._ensureTable()
            self.db.execute_query(f"INSERT OR IGNORE INTO {self.TABLE} (userId, day) VALUES (?, ?)",
                                  (int(uid), self.day), commit=True)
        except Exception as e:
            default_logger().debug(e, exc_info=True)
        path = self._localFile()
        if path:
            try:
                with open(path, "a") as f:
                    f.write(uid + "\n")
            except Exception as e:  # pragma: no cover
                default_logger().debug(e, exc_info=True)
        return True


def sendMarketOpenNotices(dbManager, ledger, sender=None):
    """
    Tell every subscribed user, once today, which alerts they have. Each user is marked BEFORE the
    message is sent: if the process dies in between they miss one notice rather than get two.
    Returns the user ids notified.
    """
    if sender is None:
        from PKDevTools.classes.Telegram import send_message as sender
    sent = []
    done = ledger.notified()
    for userId, scanIds in sorted(subscriptionsByUser(dbManager).items()):
        if userId in done or not ledger.mark(userId):
            continue
        try:
            sender(message=marketOpenNoticeText(scanIds), userID=int(userId), parse_type="HTML")
            sent.append(userId)
        except Exception as e:  # pragma: no cover
            default_logger().debug(e, exc_info=True)
    return sent
