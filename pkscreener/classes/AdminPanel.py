"""Owner-only admin panel (Phase 1): owner gate, audit log, read-only dashboard and intraday report.

Everything here is read-only for users' data except two append-style tables:

* ``admin_audit``          - one row per admin view/action (who, what, when).
* ``intraday_scan_summary`` - one row per scan per analysed day, written by the intraday analysis
  run, so that the report can compare scans across days.

All DB access goes through the injected ``db`` (a DBManager-like object with ``execute_query``),
so the module can be unit-tested with an in-memory SQLite fake and no network.
"""
import datetime
import re
import secrets
import threading
from collections import Counter

from PKDevTools.classes.log import default_logger

DDL_AUDIT = (
    "CREATE TABLE IF NOT EXISTS admin_audit("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, actor TEXT, action TEXT, target TEXT, detail TEXT)"
)
DDL_SCAN_SUMMARY = (
    "CREATE TABLE IF NOT EXISTS intraday_scan_summary("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, runDate TEXT, scanName TEXT, stocks INTEGER, "
    "eodPct REAL, dayHighPct REAL, workedEoD TEXT, workedHigh TEXT, outcome TEXT, recordedAt TEXT)"
)
REPORT_DEFAULT_DAYS = 30
REPORT_MAX_SCANS = 15
_lock = threading.RLock()
_schemaReady = False


# --------------------------------------------------------------------------- owner gate
def isOwner(user, ownerUser) -> bool:
    """True when the Telegram user is the bot owner (username comparison, case-insensitive).

    Username based on purpose: the rest of the bot already gates owner features this way.
    """
    username = getattr(user, "username", None)
    if not username or not ownerUser:
        return False
    return str(username).lower() == str(ownerUser).lower()


# --------------------------------------------------------------------------- schema + audit
def ensureSchema(db) -> None:
    """Create the admin tables once per process (no-op for repeat calls)."""
    global _schemaReady
    with _lock:
        if _schemaReady:
            return
        db.execute_query(DDL_AUDIT, commit=True)
        db.execute_query(DDL_SCAN_SUMMARY, commit=True)
        _schemaReady = True


def recordAudit(db, actor, action: str, target="", detail="", now=None) -> bool:
    """Append one audit row. Never raises: an audit failure must not break the admin screen."""
    try:
        ensureSchema(db)
        stamp = (now or datetime.datetime.now(datetime.timezone.utc)).isoformat()
        db.execute_query(
            "INSERT INTO admin_audit(at, actor, action, target, detail) VALUES (?, ?, ?, ?, ?)",
            (stamp, str(actor), str(action), str(target), str(detail)),
            commit=True,
        )
        return True
    except Exception as exc:
        default_logger().debug(f"AdminPanel.recordAudit failed: {exc}", exc_info=True)
        return False


def recentAudit(db, limit: int = 20) -> list:
    """Most recent audit rows, newest first, as dicts."""
    try:
        ensureSchema(db)
        cur = db.execute_query(
            "SELECT at, actor, action, target, detail FROM admin_audit ORDER BY id DESC LIMIT ?",
            (int(limit),),
        )
        rows = cur.fetchall() if cur else []
        cols = ("at", "actor", "action", "target", "detail")
        return [dict(zip(cols, r)) for r in rows]
    except Exception as exc:
        default_logger().debug(f"AdminPanel.recentAudit failed: {exc}", exc_info=True)
        return []


# --------------------------------------------------------------------------- dashboard (item 9)
def dashboard(db, users, payingUsers, scannerJobs, alertsToday) -> dict:
    """Summary numbers across users, subscriptions and alerts.

    ``users``/``payingUsers``/``scannerJobs`` are the lists DBManager already returns; ``alertsToday``
    is the list from ``AlertLog.alerts_for_day``. Nothing is written.
    """
    users = list(users or [])
    payingUsers = list(payingUsers or [])
    scannerJobs = list(scannerJobs or [])
    byModel = Counter(str(getattr(u, "subscriptionmodel", "") or "0") for u in payingUsers)
    balance = 0.0
    for u in payingUsers:
        try:
            balance += float(getattr(u, "balance", 0) or 0)
        except (TypeError, ValueError):
            pass
    alertUserIds = set()
    for job in scannerJobs:
        for uid in getattr(job, "userIds", []) or []:
            alertUserIds.add(str(uid))
    return {
        "totalUsers": len(users),
        "payingUsers": len(payingUsers),
        "paidByModel": dict(byModel),
        "totalAlertBalance": round(balance, 2),
        "scanJobs": len(scannerJobs),
        "alertSubscribers": len(alertUserIds),
        "alertsSentToday": len(alertsToday or []),
    }


# --------------------------------------------------------------------------- intraday report (item 10)
def recordScanSummary(db, summaryDf, runDate: str) -> int:
    """Store one row per scan from an intraday run's cross-scan summary. Returns rows written.

    Re-running the same day replaces that day's row for the scan (no duplicates). Never raises.
    """
    written = 0
    try:
        if summaryDf is None or len(summaryDf) == 0:
            return 0
        ensureSchema(db)
        stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
        for _, row in summaryDf.iterrows():
            scanName = str(row.get("Scan Name", "") or "").strip()
            if not scanName:
                continue
            db.execute_query(
                "DELETE FROM intraday_scan_summary WHERE runDate = ? AND scanName = ?",
                (str(runDate), scanName), commit=True,
            )
            db.execute_query(
                "INSERT INTO intraday_scan_summary(runDate, scanName, stocks, eodPct, dayHighPct, "
                "workedEoD, workedHigh, outcome, recordedAt) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (str(runDate), scanName, _toInt(row.get("Stocks")), _toFloat(row.get("EoD %")),
                 _toFloat(row.get("DayHigh %")), str(row.get("Worked@EoD", "") or ""),
                 str(row.get("Worked@High", "") or ""), str(row.get("Outcome", "") or ""), stamp),
                commit=True,
            )
            written += 1
    except Exception as exc:
        default_logger().debug(f"AdminPanel.recordScanSummary failed: {exc}", exc_info=True)
    return written


def intradayReport(db, days: int = REPORT_DEFAULT_DAYS, today=None) -> list:
    """Per-scan aggregate over the last ``days`` calendar days, best average EoD % first.

    Each dict: scanName, runs, avgEodPct, avgDayHighPct, workedEoDRuns (runs whose outcome was
    WORKED), winRate (WORKED share of runs, 0-100), totalStocks.
    """
    try:
        ensureSchema(db)
        today = today or datetime.date.today()
        since = (today - datetime.timedelta(days=int(days))).strftime("%Y-%m-%d")
        cur = db.execute_query(
            "SELECT scanName, COUNT(*), AVG(eodPct), AVG(dayHighPct), "
            "SUM(CASE WHEN outcome = 'WORKED' THEN 1 ELSE 0 END), SUM(COALESCE(stocks, 0)) "
            "FROM intraday_scan_summary WHERE runDate >= ? GROUP BY scanName",
            (since,),
        )
        rows = cur.fetchall() if cur else []
    except Exception as exc:
        default_logger().debug(f"AdminPanel.intradayReport failed: {exc}", exc_info=True)
        return []
    report = []
    for scanName, runs, avgEod, avgHigh, workedRuns, stocks in rows:
        runs = int(runs or 0)
        report.append({
            "scanName": scanName,
            "runs": runs,
            "avgEodPct": round(float(avgEod), 2) if avgEod is not None else None,
            "avgDayHighPct": round(float(avgHigh), 2) if avgHigh is not None else None,
            "workedEoDRuns": int(workedRuns or 0),
            "winRate": round(100.0 * int(workedRuns or 0) / runs, 1) if runs else None,
            "totalStocks": int(stocks or 0),
        })
    report.sort(key=lambda r: (r["avgEodPct"] is None, -(r["avgEodPct"] or 0)))
    return report


def reportCaveat() -> str:
    return ("Small samples: a few runs per scan are not evidence of profitability. "
            "EoD % is before brokerage, slippage and taxes, and ignores fills at the alert price.")


# --------------------------------------------------------------------------- helpers
def _toFloat(value):
    try:
        if value is None or str(value).strip() == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _toInt(value):
    try:
        if value is None or str(value).strip() == "":
            return 0
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def reset() -> None:  # tests
    global _schemaReady
    with _lock:
        _schemaReady = False


# =========================================================================== phase 2
# User lookup, entitlements and alert scans, plus two-step confirmation for every write.
#
# Privacy: the snapshot deliberately carries only userid, username, plan model, OTP validity and
# alert balance. Email, mobile, TOTP secret and last OTP are never read into the admin views.
CONFIRM_TTL_SECONDS = 600
# Callback data is parsed by the bot with ``.replace("C", "")``, so tokens must never contain C.
TOKEN_ALPHABET = "0123456789ABDEFGHJKLMNPQRSTUVWXYZ"
TOKEN_LENGTH = 8
PLAN_DAYS_MIN, PLAN_DAYS_MAX = 1, 365
_SCAN_ID_RE = re.compile(r"^[A-Z0-9_:.\-]{1,64}$")
_pending = {}  # token -> {"action", "uid", "args", "actor", "expires"}
_pendingLock = threading.RLock()


def parseUserId(text):
    """Telegram numeric user id from owner text, or None."""
    value = str(text or "").strip()
    return int(value) if value.isdigit() and 0 < len(value) <= 20 else None


def requestConfirm(action: str, uid: int, args: dict, actor, now=None) -> str:
    """Park a write until its owner confirms. Returns the token for the confirm button."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    with _pendingLock:
        for _ in range(100):
            token = "".join(secrets.choice(TOKEN_ALPHABET) for _ in range(TOKEN_LENGTH))
            if token not in _pending:
                break
        for stale in [t for t, v in _pending.items() if v["expires"] <= now]:
            _pending.pop(stale, None)
        _pending[token] = {
            "action": str(action), "uid": int(uid), "args": dict(args or {}),
            "actor": str(actor), "expires": now + datetime.timedelta(seconds=CONFIRM_TTL_SECONDS),
        }
    return token


def takeConfirm(token: str, actor, now=None):
    """Remove and return a pending write, or None if missing, expired or confirmed by someone else."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    with _pendingLock:
        entry = _pending.pop(str(token or "").upper(), None)
    if entry is None or entry["expires"] <= now or entry["actor"] != str(actor):
        return None
    return entry


def planNames() -> list:
    """Plans the owner can grant: the all-scans plans from PKDevTools' catalogue.

    Complimentary grants cover ALL scans (DBManager.grantComplimentaryPlan), so the per-scan plans
    (DAILY, CREDITS) are excluded.
    """
    from PKDevTools.classes.DBManager import SubscriptionPlan
    return list(SubscriptionPlan.ALL_SCANS_PLANS)


def validatePlanRequest(plan: str, days) -> tuple:
    """(plan, days) for a complimentary grant. Raises ValueError with a user-facing reason."""
    planName = str(plan or "").strip().upper()
    valid = planNames()
    if planName not in valid:
        raise ValueError(f"Unknown plan '{plan}'. Valid plans: {', '.join(valid)}")
    try:
        dayCount = int(str(days).strip())
    except (TypeError, ValueError):
        raise ValueError("Validity must be a whole number of days")
    if not PLAN_DAYS_MIN <= dayCount <= PLAN_DAYS_MAX:
        raise ValueError(f"Validity must be between {PLAN_DAYS_MIN} and {PLAN_DAYS_MAX} days")
    return planName, dayCount


def validateScanId(scanId: str) -> str:
    value = str(scanId or "").strip().upper()
    if not _SCAN_ID_RE.match(value):
        raise ValueError("Scan id must look like X_12_9_2.5 or ALL (letters, digits, _ : . -)")
    return value


def userSnapshot(db, uid: int):
    """Read-only view of one user across users, alert balance and standing subscriptions, or None."""
    users = db.getUserByID(int(uid)) or []
    if not users:
        return None
    user = users[0]
    alertRow = db.alertsForUser(int(uid))
    standing = db.standingSubscriptions(int(uid)) or []
    return {
        "userid": int(uid),
        "username": getattr(user, "username", "") or "",
        "subscriptionmodel": str(getattr(user, "subscriptionmodel", "") or "0"),
        "otpvaliduntil": getattr(user, "otpvaliduntil", "") or "",
        "alertBalance": getattr(alertRow, "balance", 0) if alertRow is not None else 0,
        "standing": [
            {"scannerId": s.get("scannerId", ""), "plan": s.get("plan", ""), "validUntil": s.get("validUntil", ""),
             "autoRenew": bool(s.get("autoRenew"))} for s in standing
        ],
    }


def executeGrantPlan(db, uid: int, plan: str, days: int, actor, now=None) -> tuple:
    """Grant a complimentary plan (₹0) and audit it. Returns (ok, validUntil)."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    ok, validUntil = db.grantComplimentaryPlan(int(uid), plan, validityDays=int(days))
    recordAudit(db, actor, "GRANT_PLAN", target=uid, detail=f"plan={plan} days={days} ok={ok} until={validUntil}", now=now)
    return bool(ok), validUntil


def executeCancelScan(db, uid: int, scanId: str, actor, now=None) -> dict:
    """Unsubscribe a user from one scan (DBManager reverses the charge when no alert was sent) and audit it."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    result = db.cancelScanSubscription(int(uid), scanId) or {}
    recordAudit(db, actor, "CANCEL_SCAN", target=uid,
                detail=f"scan={scanId} removed={result.get('removed')} refunded={result.get('refunded', 0)}", now=now)
    return result


def auditAdminWrite(db, actor, action: str, target="", detail="") -> bool:
    """Audit a write that is performed by existing bot flows (balance, subscriptions, plan prices)."""
    return recordAudit(db, actor, action, target=target, detail=detail)


def reset_pending() -> None:  # tests
    with _pendingLock:
        _pending.clear()
