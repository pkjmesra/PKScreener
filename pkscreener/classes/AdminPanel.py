"""Owner-only admin panel (Phase 1): owner gate, audit log, read-only dashboard and intraday report.

Everything here is read-only for users' data except two append-style tables:

* ``admin_audit``          - one row per admin view/action (who, what, when).
* ``intraday_scan_summary`` - one row per scan per analysed day, written by the intraday analysis
  run, so that the report can compare scans across days.

All DB access goes through the injected ``db`` (a DBManager-like object with ``execute_query``),
so the module can be unit-tested with an in-memory SQLite fake and no network.
"""
import datetime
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
