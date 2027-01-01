"""
Alert log: *when* each scan's alert was generated and *when* it was actually sent to Telegram.

End-of-day, the log lets us judge alerts fairly: the price of every alerted symbol at alert time
(``symbols`` = JSON ``{symbol: LTP}``) can be compared with the close, and the delay between
generation and delivery is explicit. Rows live in the ``alertlog`` table of the primary database
(Turso, or the GitHub-hosted SQLite through the write queue). Logging NEVER raises: a database
problem must not stop an alert from being sent.

Flow: ``mark_generated`` when a scan's results are ready; ``mark_sent`` when the notification layer
really dispatches to Telegram (one row per title/recipient burst).
"""
import json
import re
import threading

from PKDevTools.classes.log import default_logger
from PKDevTools.classes.PKDateUtilities import PKDateUtilities

DDL = (
    "CREATE TABLE IF NOT EXISTS alertlog("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, runDate TEXT, category TEXT, title TEXT, "
    "generatedAt TEXT, sentAt TEXT, recipient TEXT, symbolCount INTEGER, symbols TEXT)"
)
DEDUPE_SECONDS = 120  # a media group is several sends: log one row per (title, recipient) burst
MAX_SYMBOLS = 200


class AlertLog:
    _lock = threading.RLock()
    _pending = {}  # title -> {"category", "generatedAt", "symbolCount", "symbols"}
    _lastSent = {}  # (title, recipient) -> datetime
    _db = None
    _schemaReady = False

    # ---- helpers -----------------------------------------------------------------------------
    @classmethod
    def _now(cls):
        return PKDateUtilities.currentDateTime()

    @classmethod
    def _database(cls):
        if cls._db is None:
            from PKDevTools.classes.DBManager import DBManager
            cls._db = DBManager()
        db = cls._db
        if not cls._schemaReady and not getattr(db, "sqlitePath", None):
            # Turso: create on demand. The SQLite provider creates it (writer only) in its schema.
            db.execute_query(DDL, commit=True)
        cls._schemaReady = True
        return db

    @staticmethod
    def symbol_prices(results):
        """``{symbol: LTP}`` (LTP None if absent) from a results DataFrame; empty dict if unusable."""
        try:
            if results is None or len(results) == 0:
                return {}
            df = results.reset_index() if "Stock" not in results.columns else results
            if "Stock" not in df.columns:
                return {}
            ltp = df["LTP"] if "LTP" in df.columns else None
            out = {}
            for n, symbol in enumerate(df["Stock"].tolist()[:MAX_SYMBOLS]):
                price = None
                if ltp is not None:
                    try:
                        price = float(str(ltp.iloc[n]).replace(",", "").strip())
                    except (TypeError, ValueError):
                        price = None
                out[str(symbol)] = price
            return out
        except Exception as e:  # pragma: no cover
            default_logger().debug(e, exc_info=True)
            return {}

    # ---- API ---------------------------------------------------------------------------------
    @classmethod
    def mark_generated(cls, title, category=None, results=None, now=None):
        """The scan produced its results now (alert content is final)."""
        try:
            prices = cls.symbol_prices(results)
            with cls._lock:
                cls._pending[str(title)] = {
                    "category": str(category if category is not None else title),
                    "generatedAt": (now or cls._now()).isoformat(),
                    "symbolCount": len(prices),
                    "symbols": json.dumps(prices, sort_keys=True),
                }
        except Exception as e:  # pragma: no cover
            default_logger().debug(e, exc_info=True)

    @classmethod
    def mark_sent(cls, title, recipient=None, now=None, db=None):
        """A Telegram message for ``title`` is being dispatched now. Returns True if a row was written."""
        try:
            now = now or cls._now()
            key = (str(title), str(recipient))
            with cls._lock:
                last = cls._lastSent.get(key)
                if last is not None and 0 <= (now - last).total_seconds() < DEDUPE_SECONDS:
                    return False
                cls._lastSent[key] = now
                info = cls._pending.get(str(title)) or {}
            database = db or cls._database()
            database.execute_query(
                "INSERT INTO alertlog(runDate, category, title, generatedAt, sentAt, recipient, symbolCount, symbols) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (now.strftime("%Y-%m-%d"), info.get("category", str(title)), str(title),
                 info.get("generatedAt"), now.isoformat(), None if recipient is None else str(recipient),
                 info.get("symbolCount", 0), info.get("symbols", "{}")),
                commit=True,
            )
            return True
        except Exception as e:
            default_logger().debug(f"AlertLog.mark_sent failed: {e}", exc_info=True)
            return False

    @classmethod
    def alerts_for_day(cls, ymd, db=None):
        """Rows logged for trading day ``ymd`` ("YYYY-MM-DD"), oldest first, as dicts."""
        try:
            database = db or cls._database()
            cur = database.execute_query(
                "SELECT category, title, generatedAt, sentAt, recipient, symbolCount, symbols "
                "FROM alertlog WHERE runDate = ? ORDER BY sentAt", (str(ymd),))
            rows = cur.fetchall() if cur else []
            cols = ("category", "title", "generatedAt", "sentAt", "recipient", "symbolCount", "symbols")
            result = []
            for r in rows:
                d = dict(zip(cols, r))
                try:
                    d["symbols"] = json.loads(d["symbols"] or "{}")
                except ValueError:
                    d["symbols"] = {}
                result.append(d)
            return result
        except Exception as e:
            default_logger().debug(f"AlertLog.alerts_for_day failed: {e}", exc_info=True)
            return []

    @staticmethod
    def normalize_category(name):
        """Comparable scan id: the alert run and the analysis run spell the same scan differently
        ("X:12:9:2.5", "X_12_9_2.5_0", "C:12:9:2.5", "P_1_5" ...)."""
        text = str(name or "").strip().upper().replace(":", "_")
        predefined = re.search(r"P_1_\d+", text)
        if predefined:
            return predefined.group(0)
        parts = [p for p in text.split("_") if p != ""]
        if parts and parts[0] in ("C", "X"):
            parts[0] = "X"
        while parts and parts[-1] in ("0", "D"):
            parts.pop()
        return "_".join(parts)

    @classmethod
    def alert_time_for(cls, category, ymd, db=None, rows=None):
        """IST datetime when the first alert of scan ``category`` was generated on ``ymd`` (else None).

        Uses ``generatedAt`` (the alert content's time; ``sentAt`` only if generation was not logged).
        """
        try:
            wanted = cls.normalize_category(category)
            if not wanted:
                return None
            candidates = []
            for row in (rows if rows is not None else cls.alerts_for_day(ymd, db=db)):
                if cls.normalize_category(row.get("category") or row.get("title")) != wanted:
                    continue
                stamp = row.get("generatedAt") or row.get("sentAt")
                if stamp:
                    candidates.append(str(stamp))
            if not candidates:
                return None
            import datetime as _dt
            times = [_dt.datetime.fromisoformat(c) for c in candidates]
            times = [t if t.tzinfo else t.replace(tzinfo=PKDateUtilities.currentDateTime().tzinfo) for t in times]
            return min(times)
        except Exception as e:
            default_logger().debug(f"AlertLog.alert_time_for failed: {e}", exc_info=True)
            return None

    @classmethod
    def reset(cls):  # tests
        with cls._lock:
            cls._pending.clear()
            cls._lastSent.clear()
            cls._db = None
            cls._schemaReady = False
