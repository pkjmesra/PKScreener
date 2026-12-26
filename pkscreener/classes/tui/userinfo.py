"""
Who is logged in, on which plan, with what alerts balance - the block shown beside the UPI QR code.

Everything here is optional data: a row is shown only when its value is known. The user id and the
plan come from the login (``PKUserRegistration``); the alerts balance only exists in the alerts
database, which is reached lazily in a background thread (never on the UI thread, never twice
within ``TTL`` seconds, never when the database is not configured), so rendering stays instant.
"""
import threading
import time

from rich.cells import cell_len
from rich.text import Text

UPI_ID = "PKScreener@APL"
TTL = 300.0      # seconds a fetched balance is reused


def rupees(amount):
    """Indian currency with lakh/crore grouping: 1234567.5 -> '₹ 12,34,567.50'. None when not a number."""
    try:
        value = float(amount)
    except (TypeError, ValueError):
        return None
    if value != value:          # NaN
        return None
    sign = "-" if value < 0 else ""
    whole, frac = f"{abs(value):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"{sign}₹ {whole}.{frac}"


def plan_label(plan=None, model=None):
    """Readable plan name: from the claim's own name, else from the plan's rupee value."""
    name = ""
    if isinstance(plan, dict):
        name = str(plan.get("plan") or plan.get("name") or plan.get("p") or "")
        if model is None:
            model = plan.get("m")
    elif plan:
        name = str(plan)
    if not name and model not in (None, ""):
        try:
            from PKDevTools.classes.UserSubscriptions import PKUserSusbscriptions
            name = PKUserSusbscriptions().subscriptionValueKeyPairs.get(str(int(float(str(model)))), "")
        except Exception:
            name = ""
    return name.replace("_", " ").strip()


def logged_in_user():
    """(userid, plan label) of the validated login, or (None, '') - runner/bot runs and guests have none."""
    try:
        from pkscreener.classes.PKUserRegistration import PKUserRegistration
        reg = PKUserRegistration()
        uid = str(getattr(reg, "userID", "") or "").strip()
        if not uid or uid == "0" or not PKUserRegistration.sessionValidated():
            return None, ""
        return uid, plan_label(getattr(reg, "plan", None))
    except Exception:
        return None, ""


def fetch_alerts_account(userid):
    """(balance, plan label) from the alerts database; (None, '') when it is not configured/reachable."""
    try:
        from PKDevTools.classes.DBManager import DBManager
        db = DBManager()
        if db.url is None or db.token is None:
            return None, ""
        balance, label = None, ""
        alert_user = db.alertsForUser(int(userid))
        if alert_user is not None and getattr(alert_user, "balance", None) is not None:
            balance = alert_user.balance
        rows = db.getUserByID(int(userid))
        if rows:
            label = plan_label(model=getattr(rows[0], "subscriptionmodel", None))
        return balance, label
    except Exception:
        return None, ""


class UserInfo:
    """Cached, non-blocking view of the login for the banner. ``fetch`` and ``who`` are injectable (tests)."""

    def __init__(self, who=logged_in_user, fetch=fetch_alerts_account, clock=time.monotonic,
                 on_change=None, background=True):
        self._who, self._fetch, self._clock = who, fetch, clock
        self.on_change = on_change
        self.background = background
        self._lock = threading.Lock()
        self._uid = None
        self._balance = None
        self._plan_db = ""
        self._at = None
        self._busy = False

    def snapshot(self):
        """{'userid', 'plan', 'balance'} (each possibly None/'') - or None when nobody is logged in."""
        uid, plan = self._who()
        if not uid:
            return None
        with self._lock:
            if uid != self._uid:                          # another user: forget the old account
                self._uid, self._balance, self._plan_db, self._at = uid, None, "", None
            stale = self._at is None or self._clock() - self._at > TTL
            start = stale and not self._busy
            if start:
                self._busy = True
        if start:
            if self.background:
                threading.Thread(target=self._refresh, args=(uid,), daemon=True, name="pk-userinfo").start()
            else:
                self._refresh(uid)
        with self._lock:
            return {"userid": uid, "plan": plan or self._plan_db, "balance": self._balance}

    def _refresh(self, uid):
        try:
            balance, plan_db = self._fetch(uid)
        except Exception:
            balance, plan_db = None, ""
        with self._lock:
            changed = (balance, plan_db) != (self._balance, self._plan_db)
            if self._uid == uid:
                self._balance, self._plan_db = balance, plan_db
            self._at = self._clock()
            self._busy = False
        if changed and self.on_change:
            try:
                self.on_change()
            except Exception:
                pass


def rows(snapshot):
    """The label/value pairs shown beside the QR code: the UPI id always, the rest when known."""
    out = [("UPI", UPI_ID)]
    if snapshot:
        out.append(("User", str(snapshot["userid"])))
        if snapshot.get("plan"):
            out.append(("Plan", snapshot["plan"]))
        money = rupees(snapshot.get("balance"))
        if money:
            out.append(("Alerts", money))
    return out


def render_rows(snapshot, max_width=None):
    """``rows`` as aligned rich ``Text`` lines (and their cell width), cropped to ``max_width``."""
    pairs = rows(snapshot)
    label_w = max(len(k) for k, _ in pairs)
    lines = []
    for key, value in pairs:
        line = Text(no_wrap=True, overflow="crop")
        line.append(f"{key.ljust(label_w)} ", style="grey62")
        line.append(value, style="bold green" if key == "UPI" else "bold white")
        lines.append(line)
    width = max(cell_len(l.plain) for l in lines)
    if max_width is not None and width > max_width:
        width = max(1, max_width)
        for l in lines:
            l.truncate(width, overflow="crop")
    return lines, width


def one_line(snapshot):
    """``User 123 · Plan Premium · Alerts ₹ 1,234.00`` for the Banner window's title - the least space. '' when nobody
    is logged in. (The UPI id is not repeated: it is part of the banner art.)"""
    if not snapshot:
        return ""
    return " · ".join(f"{k} {v}" for k, v in rows(snapshot) if k != "UPI")
