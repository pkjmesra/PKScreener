#!/usr/bin/env python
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

OTP / login-PDF validity metadata.

The console app logs a user in by opening ``results/Data/<userid>.pdf`` (on the SubData branch)
with the OTP as its password. This module keeps ``results/Data/otp_metadata.json`` next to those
PDFs: one record per user saying which plan they have, until when their plan is valid and until
when the OTP (= the PDF) must be kept. Everything that creates, keeps or deletes a PDF - the bot
and the Sub Data workflow - consults it, so that

* paid users keep one OTP for the whole OTP window of their plan (see ``PLAN_SLABS``) instead of
  having the PDF rebuilt/removed every hour or day,
* free users, and users that have no record yet, get a one hour OTP,
* when the database cannot be reached the record is the source of truth and the OTP window is
  extended by the plan's window until the database is back.

The file never contains an OTP, a TOTP token or any other secret.

This module deliberately uses only the standard library (plus ``requests`` for the optional GitHub
API helpers) so that the workflow scripts can load it directly from its path, without installing
the pkscreener package.
"""
import base64
import copy
import datetime
import json
import os
import sys
import time

METADATA_FILE = "otp_metadata.json"
METADATA_DIR = "results/Data"
METADATA_REPO_PATH = f"{METADATA_DIR}/{METADATA_FILE}"
SCHEMA_VERSION = 1

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
UTC = datetime.timezone.utc

FREE_WINDOW = datetime.timedelta(hours=1)
WEEK = datetime.timedelta(days=7)

# PKSubscriptionModel value -> (plan name, OTP window).  A window of None means "until the end
# of the (IST) day".  Weekly, monthly, six-monthly and yearly plans all keep an OTP for a week at
# a time; the OTP never outlives the plan itself (see ``otp_window_end``).
PLAN_SLABS = {
    0: ("free", FREE_WINDOW),
    31: ("daily", None),      # One_Reg_Scan_Alerts_1_Day
    40: ("daily", None),      # One_Piped_Scan_Alerts_1_Day
    130: ("daily", None),     # All_Scans_1_Day
    600: ("weekly", WEEK),    # All_Scans_1_Week
    2000: ("monthly", WEEK),  # All_Scans_1_Month
    11000: ("6months", WEEK),  # All_Scans_6_Months
    22000: ("yearly", WEEK),  # All_Scans_1_Year
}
FREE = "free"


# --------------------------------------------------------------------------- time helpers
def now_utc():
    return datetime.datetime.now(UTC)


def _aware(dt):
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=IST)
    return dt


def to_iso(dt):
    return _aware(dt).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def from_iso(text):
    """Parse an ISO timestamp or a plain YYYY-MM-DD (taken as the END of that IST day)."""
    if text is None:
        return None
    text = str(text).strip()
    if len(text) < 8 or text.lower() in ("none", "null", "nan"):
        return None
    try:
        if len(text) == 10:
            day = datetime.datetime.strptime(text, "%Y-%m-%d")
            return day.replace(hour=23, minute=59, second=59, tzinfo=IST).astimezone(UTC)
        return _aware(datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))).astimezone(UTC)
    except ValueError:
        return None


def end_of_ist_day(now):
    local = _aware(now).astimezone(IST)
    return local.replace(hour=23, minute=59, second=59, microsecond=0).astimezone(UTC)


# --------------------------------------------------------------------------- plan rules
def plan_for_model(model):
    """(plan name, window) for a subscription model value; unknown/empty values are free."""
    try:
        return PLAN_SLABS[int(float(str(model).strip()))]
    except (TypeError, ValueError, KeyError):
        return PLAN_SLABS[0]


def is_paid_model(model):
    return plan_for_model(model)[0] != FREE


def otp_window_end(model, plan_valid_until, now=None):
    """When an OTP issued ``now`` for this plan must stop being honoured.

    Free (or unknown) plans: one hour.  Daily: the end of the day.  Weekly and longer: a week.
    A paid OTP is never kept beyond the end of the plan; a paid plan that is already over gets
    the free one hour window.
    """
    now = _aware(now or now_utc())
    plan, window = plan_for_model(model)
    if plan == FREE:
        return now + FREE_WINDOW
    plan_end = from_iso(plan_valid_until)
    if plan_end is not None and plan_end <= now:
        return now + FREE_WINDOW
    end = end_of_ist_day(now) if window is None else now + window
    return min(end, plan_end) if plan_end is not None else end


# --------------------------------------------------------------------------- the document
def empty_document():
    return {"version": SCHEMA_VERSION, "updated_at": to_iso(now_utc()), "users": {}}


def normalize(doc):
    """Coerce anything loaded from disk/remote into a well formed document."""
    if not isinstance(doc, dict) or not isinstance(doc.get("users"), dict):
        return empty_document()
    users = {str(k): v for k, v in doc["users"].items() if isinstance(v, dict)}
    return {"version": SCHEMA_VERSION, "updated_at": doc.get("updated_at") or to_iso(now_utc()), "users": users}


def _model_str(model):
    try:
        return str(int(float(str(model).strip())))
    except (TypeError, ValueError):
        return "0"


def claims_enforced():
    """True when consoles reject a PDF without a signed plan claim (PKDevTools with PlanClaim and a public key).

    Such a console shows "plan claim MISSING" for a PDF that merely opens with the OTP, so every PDF
    published while this is true must carry a claim (see ``make_entry(claim=True)``)."""
    try:
        from PKDevTools.classes import PlanClaim
        return bool(PlanClaim.publicKey())
    except Exception:
        return False


def make_entry(model, plan_valid_until=None, now=None, source="db", claim=False):
    """A fresh record for an OTP that is being issued right now.

    ``claim`` records that the published PDF carries a signed plan claim; a record without it
    is not trusted while claims are enforced (the PDF is republished with a claim, same OTP)."""
    now = _aware(now or now_utc())
    plan, _ = plan_for_model(model)
    until = otp_window_end(model, plan_valid_until, now)
    if plan != FREE and from_iso(plan_valid_until) is not None and from_iso(plan_valid_until) <= now:
        plan = FREE
    entry = {
        "plan": plan,
        "model": _model_str(model),
        "plan_valid_until": to_iso(from_iso(plan_valid_until)) if from_iso(plan_valid_until) else "",
        "otp_issued_at": to_iso(now),
        "otp_valid_until": to_iso(until),
        "source": source,
        "updated_at": to_iso(now),
    }
    if claim:
        entry["claim"] = "1"
    return entry


def get_entry(doc, userid):
    return normalize(doc)["users"].get(str(userid))


def otp_valid(entry, now=None):
    """True while the user's OTP (and hence the PDF) must be honoured / kept."""
    if not entry:
        return False
    until = from_iso(entry.get("otp_valid_until"))
    return until is not None and until > _aware(now or now_utc())


def plan_active(entry, now=None):
    """True for a paid plan that has not ended according to the record."""
    if not entry or entry.get("plan", FREE) == FREE:
        return False
    end = from_iso(entry.get("plan_valid_until"))
    return end is None or end > _aware(now or now_utc())


def upsert(doc, userid, entry):
    doc = normalize(doc)
    doc["users"][str(userid)] = entry
    doc["updated_at"] = to_iso(now_utc())
    return doc


def should_keep_pdf(doc, userid, now=None):
    """Whether ``<userid>.pdf`` may stay: only while the record says its OTP is still valid."""
    return otp_valid(get_entry(doc, userid), now)


def expired_userids(doc, now=None):
    return sorted(u for u, e in normalize(doc)["users"].items() if not otp_valid(e, now))


def expire_entry(entry, now=None):
    """Mark a record as no longer valid (plan over / removed), keeping it for history."""
    now = _aware(now or now_utc())
    entry = dict(entry or {})
    entry.update(plan=FREE, model="0", otp_valid_until=to_iso(now), updated_at=to_iso(now))
    return entry


def refresh_expired_plans(doc, now=None):
    """Downgrade every record whose paid plan has ended; returns (doc, [userids changed])."""
    doc = copy.deepcopy(normalize(doc))
    now = _aware(now or now_utc())
    changed = []
    for uid, entry in doc["users"].items():
        if entry.get("plan", FREE) != FREE and not plan_active(entry, now):
            entry["plan"], entry["model"] = FREE, "0"
            # whatever OTP window was left is cut to the free window at most
            until = from_iso(entry.get("otp_valid_until"))
            if until is None or until > now + FREE_WINDOW:
                entry["otp_valid_until"] = to_iso(now + FREE_WINDOW)
            entry["updated_at"] = to_iso(now)
            changed.append(uid)
    return doc, changed


def extend_while_db_unavailable(doc, now=None):
    """The database is down: the record is the source of truth, so extend each OTP window.

    Free records get +1 hour, paid ones the window of their plan slab (a daily plan: to the end of
    the day; weekly and longer: a week), never beyond the plan's own end as recorded.  Only
    records whose OTP would otherwise lapse are touched.  Returns (doc, [userids extended]).
    """
    doc = copy.deepcopy(normalize(doc))
    now = _aware(now or now_utc())
    extended = []
    for uid, entry in doc["users"].items():
        plan = entry.get("plan", FREE)
        model = entry.get("model", "0")
        if plan != FREE and not plan_active(entry, now):
            model = "0"                       # the plan is over; do not extend it as a paid one
            entry["plan"], entry["model"] = FREE, "0"
        new_end = otp_window_end(model, entry.get("plan_valid_until"), now)
        current = from_iso(entry.get("otp_valid_until"))
        if current is None or new_end > current:
            entry["otp_valid_until"] = to_iso(new_end)
            entry["source"] = "metadata"
            entry["updated_at"] = to_iso(now)
            extended.append(uid)
    return doc, extended


KEEP, ISSUE, EXPIRE = "keep", "issue", "expire"


def decide(entry, model, plan_valid_until, now=None, need_claim=False):
    """What to do with a user's OTP/PDF, given their record and what the database says.

    * ``keep``   - leave the PDF (and the OTP behind it) exactly as it is
    * ``issue``  - a new OTP + PDF is needed (nothing valid on record, or the plan changed)
    * ``expire`` - remove the PDF; the user has no valid OTP any more

    A paid plan that the database says is active keeps its OTP for the whole window recorded in
    its metadata; a plan that has ended is expired at once, even if the window had time left.
    With ``need_claim`` a record whose PDF is not known to carry a signed plan claim is not kept:
    it is issued again (the caller republishes the PDF, normally with the same OTP).
    """
    now = _aware(now or now_utc())
    paid_now = is_paid_model(model)
    end = from_iso(plan_valid_until)
    plan_ok = paid_now and (end is None or end > now)
    if plan_ok:
        if otp_valid(entry, now) and plan_active(entry, now) and str((entry or {}).get("model")) == str(_model_str(model)):
            if need_claim and str((entry or {}).get("claim")) != "1":
                return ISSUE
            return KEEP
        return ISSUE
    # free, no plan, or a plan that has ended
    if entry and entry.get("plan", FREE) != FREE:
        return EXPIRE
    return KEEP if otp_valid(entry, now) else EXPIRE


PLAN_DAYS = {130: 1, 600: 6, 2000: 29, 11000: 179, 22000: 364}   # mirrors PKUserSusbscriptions


def default_plan_end(model, now=None):
    """Plan end date (YYYY-MM-DD) for a freshly subscribed user whose validity is not yet set."""
    days = PLAN_DAYS.get(int(_model_str(model)), 1)
    return (_aware(now or now_utc()).astimezone(IST) + datetime.timedelta(days=days)).strftime("%Y-%m-%d")


def reconcile(users, doc, db_up, now=None, need_claim=False):
    """Work out what the Sub Data workflow must do.

    ``users`` is a list of dicts with ``userid``, ``model`` and ``plan_valid_until`` as the database
    has them.  Returns ``(doc, actions)`` where ``actions`` is a list of ``(userid, action, model,
    plan_valid_until)``; the caller performs them (and records ``make_entry`` for every issued or
    adopted user).  Nothing is ever issued or removed for a user whose record is still valid.

    With the database down (``db_up`` false) no user can be (re)issued or expired: the records are
    extended instead (see ``extend_while_db_unavailable``) and no PDF is touched.
    """
    now = _aware(now or now_utc())
    doc = normalize(doc)
    if not db_up:
        doc, _ = extend_while_db_unavailable(doc, now)
        return doc, []
    doc = copy.deepcopy(doc)
    seen, actions = set(), []
    rows = list(users) + [{"userid": u, "model": "0", "plan_valid_until": ""}
                          for u in doc["users"] if u not in {str(x["userid"]) for x in users}]
    for row in rows:
        uid = str(row["userid"])
        if uid in seen:
            continue
        seen.add(uid)
        entry = doc["users"].get(uid)
        action = decide(entry, row.get("model"), row.get("plan_valid_until"), now, need_claim=need_claim)
        if action == EXPIRE:
            if entry is not None and (otp_valid(entry, now) or entry.get("plan", FREE) != FREE):
                doc["users"][uid] = expire_entry(entry, now)
            actions.append((uid, EXPIRE, row.get("model"), row.get("plan_valid_until")))
        elif action == ISSUE:
            actions.append((uid, ISSUE, row.get("model"), row.get("plan_valid_until")))
    doc["updated_at"] = to_iso(now)
    return doc, actions


def pdfs_to_remove(doc, pdf_commit_times, now=None):
    """User ids whose ``<userid>.pdf`` may be deleted.

    ``pdf_commit_times`` maps user id -> datetime of the commit that last touched the PDF (None
    when unknown).  A PDF is kept while its record says the OTP is valid.  Without any record it
    is kept for the free one hour window, counted from its commit; an unknown commit time is
    never a reason to delete.
    """
    now = _aware(now or now_utc())
    doc = normalize(doc)
    remove = []
    for uid, committed in pdf_commit_times.items():
        entry = doc["users"].get(str(uid))
        if entry is not None:
            if not otp_valid(entry, now):
                remove.append(str(uid))
        elif committed is not None and _aware(committed) + FREE_WINDOW <= now:
            remove.append(str(uid))
    return sorted(remove)


def merge_documents(local, remote):
    """Merge two copies, per user, newest ``updated_at`` wins; the union of users is kept.

    The operation is commutative and idempotent, so concurrent writers converge whatever order
    their pushes land in.
    """
    local, remote = normalize(local), normalize(remote)
    users = {}
    for uid in set(local["users"]) | set(remote["users"]):
        a, b = local["users"].get(uid), remote["users"].get(uid)
        if a is None or b is None:
            users[uid] = a or b
            continue
        ka = (from_iso(a.get("updated_at")) or datetime.datetime.min.replace(tzinfo=UTC), json.dumps(a, sort_keys=True))
        kb = (from_iso(b.get("updated_at")) or datetime.datetime.min.replace(tzinfo=UTC), json.dumps(b, sort_keys=True))
        users[uid] = a if ka >= kb else b
    stamps = [from_iso(d.get("updated_at")) for d in (local, remote)]
    stamp = max([s for s in stamps if s] or [now_utc()])
    return {"version": SCHEMA_VERSION, "updated_at": to_iso(stamp), "users": dict(sorted(users.items()))}


# --------------------------------------------------------------------------- local file
def default_path(base_dir=None):
    return os.path.join(base_dir or os.getcwd(), *METADATA_REPO_PATH.split("/"))


def load(path=None):
    path = path or default_path()
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return normalize(json.load(fh))
    except (OSError, ValueError):
        return empty_document()


def dumps(doc):
    return json.dumps(normalize(doc), indent=1, sort_keys=True) + "\n"


def save(doc, path=None):
    """Atomically write the document (never leaves a half written file behind)."""
    path = path or default_path()
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(dumps(doc))
    os.replace(tmp, path)
    return path


# --------------------------------------------------------------------------- GitHub API sync
def _api_url(owner, repo, path=METADATA_REPO_PATH):
    return f"https://api.github.com/repos/{owner}/{repo}/contents/{path}"


def _headers(token):
    return {"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}


def fetch_remote(token, owner="pkjmesra", repo="PKScreener", branch="SubData", http=None):
    """(document, sha) of the metadata on the remote branch; (empty, None) if there is none yet.

    Raises ``RuntimeError`` when the remote cannot be read at all, so that callers never mistake an
    outage for an empty file and overwrite real data.
    """
    http = http or _requests()
    resp = http.get(_api_url(owner, repo), headers=_headers(token), params={"ref": branch}, timeout=30)
    if resp.status_code == 404:
        return empty_document(), None
    if resp.status_code != 200:
        raise RuntimeError(f"Could not read {METADATA_REPO_PATH}: HTTP {resp.status_code}")
    body = resp.json()
    raw = base64.b64decode(body.get("content", "") or b"").decode("utf-8") if body.get("content") else ""
    if not raw and body.get("download_url"):
        raw = http.get(body["download_url"], timeout=30).text
    try:
        return normalize(json.loads(raw or "{}")), body.get("sha")
    except ValueError:
        return empty_document(), body.get("sha")


def commit_remote(update, token, owner="pkjmesra", repo="PKScreener", branch="SubData",
                  message=None, retries=5, http=None, sleep=time.sleep):
    """Apply ``update(doc) -> doc`` to the remote metadata and push it, merging on conflict.

    Every attempt re-reads the remote file, applies ``update`` to that fresh copy, merges and
    pushes with the file's sha.  If somebody else pushed meanwhile GitHub answers 409/422, and the
    whole read-merge-write is simply repeated, so no concurrent change is lost.
    Returns (success, merged document).
    """
    http = http or _requests()
    merged = None
    for attempt in range(max(1, retries)):
        try:
            remote, sha = fetch_remote(token, owner, repo, branch, http=http)
        except RuntimeError:
            sleep(min(2 ** attempt, 10))
            continue
        merged = merge_documents(remote, update(copy.deepcopy(remote)))
        payload = {
            "message": message or "[OTP-Metadata] update",
            "content": base64.b64encode(dumps(merged).encode("utf-8")).decode("ascii"),
            "branch": branch,
        }
        if sha:
            payload["sha"] = sha
        resp = http.put(_api_url(owner, repo), headers=_headers(token), json=payload, timeout=60)
        if resp.status_code in (200, 201):
            return True, merged
        if resp.status_code in (409, 422, 502, 503):
            sleep(min(2 ** attempt, 10))
            continue
        break
    return False, merged


def _requests():
    import requests
    return requests


# --------------------------------------------------------------------------- git merge driver
def merge_driver(ancestor, ours, theirs):
    """``git`` custom merge driver: merge both sides' records into ``ours`` and exit 0.

    Registered by the workflow so that ``git pull --rebase`` never stops on this file.
    """
    merged = merge_documents(load(ours), load(theirs))
    save(merged, ours)
    return 0


def _api_commit_time(userid, token, owner="pkjmesra", repo="PKScreener", branch="SubData", http=None):
    """Commit time of <userid>.pdf on the remote branch (the checkout is shallow, so git log cannot say)."""
    try:
        http = http or _requests()
        resp = http.get(f"https://api.github.com/repos/{owner}/{repo}/commits", headers=_headers(token), timeout=30,
                        params={"path": f"{METADATA_DIR}/{userid}.pdf", "sha": branch, "per_page": 1})
        if resp.status_code != 200 or not resp.json():
            return None
        return from_iso(resp.json()[0]["commit"]["committer"]["date"])
    except Exception:
        return None


def cleanup_directory(data_dir, now=None, remove=os.remove, commit_time=None):
    """Delete the PDFs in ``data_dir`` that the metadata no longer justifies keeping.

    The commit time (only needed for PDFs that have no record) comes from ``commit_time(userid)``;
    by default the GitHub API is asked when ``GH_TOKEN``/``GITHUB_TOKEN`` is set.  When it cannot be
    determined the PDF is kept.
    """
    doc = load(os.path.join(data_dir, METADATA_FILE))
    doc, _ = refresh_expired_plans(doc, now)
    if commit_time is None:
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        commit_time = (lambda uid: _api_commit_time(uid, token)) if token else (lambda uid: None)
    times = {}
    for name in sorted(os.listdir(data_dir)):
        if name.lower().endswith(".pdf"):
            uid = name[:-4]
            times[uid] = commit_time(uid) if uid not in doc["users"] else None
    gone = pdfs_to_remove(doc, times, now)
    for uid in gone:
        remove(os.path.join(data_dir, f"{uid}.pdf"))
        print(f"Removed {uid}.pdf (OTP no longer valid)")
    print(f"Kept {len(times) - len(gone)} PDF files, removed {len(gone)}")
    if doc["users"]:
        save(doc, os.path.join(data_dir, METADATA_FILE))
    return 0


GITATTRIBUTES_LINE = f"{METADATA_REPO_PATH} merge=otpmeta"


def ensure_git_merge_driver(repo_root=None, driver_script=None):
    """Make git merge the metadata file itself (``.gitattributes`` + local git config)."""
    import subprocess
    root = repo_root or os.getcwd()
    attrs = os.path.join(root, ".gitattributes")
    existing = ""
    if os.path.exists(attrs):
        with open(attrs, "r", encoding="utf-8") as fh:
            existing = fh.read()
    if GITATTRIBUTES_LINE not in existing:
        with open(attrs, "a", encoding="utf-8") as fh:
            fh.write(("" if existing.endswith("\n") or not existing else "\n") + GITATTRIBUTES_LINE + "\n")
    script = driver_script or os.path.abspath(__file__)
    subprocess.run(["git", "config", "merge.otpmeta.name", "OTP metadata merge"], cwd=root, check=False)
    subprocess.run(["git", "config", "merge.otpmeta.driver",
                    f'"{sys.executable}" "{script}" merge-driver %O %A %B'], cwd=root, check=False)
    return attrs


if __name__ == "__main__":  # pragma: no cover - thin CLI used by git / the workflow
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "merge-driver" and len(sys.argv) == 5:
        sys.exit(merge_driver(*sys.argv[2:5]))
    if cmd == "cleanup" and len(sys.argv) >= 3:
        sys.exit(cleanup_directory(sys.argv[2]))
    if cmd == "setup-git" and len(sys.argv) >= 2:
        ensure_git_merge_driver(sys.argv[2] if len(sys.argv) > 2 else None)
        sys.exit(0)
    print("usage: OTPMetadata.py merge-driver <ancestor> <ours> <theirs> | setup-git [repo_root]")
    sys.exit(2)
