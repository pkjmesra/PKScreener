"""Fast, offline tests for the OTP metadata rules, the bot's OTP resolution and the git merge helpers."""
import base64
import datetime
import json
import os

from pkscreener.classes import OTPIssuer as issuer
from pkscreener.classes import OTPMetadata as m

UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 25, 10, 0, 0, tzinfo=UTC)          # 15:30 IST
WEEKLY, DAILY, MONTHLY, YEARLY = 600, 130, 2000, 22000


def _doc(**users):
    return {"version": 1, "updated_at": m.to_iso(NOW), "users": users}


def _hours(h):
    return NOW + datetime.timedelta(hours=h)


# ------------------------------------------------------------------ plan windows
def test_free_and_unknown_plans_get_one_hour():
    assert m.otp_window_end(0, "", NOW) == _hours(1)
    assert m.otp_window_end("garbage", "", NOW) == _hours(1)
    assert m.otp_window_end(None, None, NOW) == _hours(1)


def test_daily_plan_lasts_until_the_end_of_the_day_ist():
    end = m.otp_window_end(DAILY, "2026-12-30", NOW)
    assert end == datetime.datetime(2026, 12, 25, 18, 29, 59, tzinfo=UTC)       # 23:59:59 IST


def test_weekly_and_longer_plans_keep_the_otp_for_a_week():
    for model in (WEEKLY, MONTHLY, 11000, YEARLY):
        assert m.otp_window_end(model, "2027-12-30", NOW) == NOW + datetime.timedelta(days=7)


def test_otp_never_outlives_the_plan_and_an_ended_plan_is_free():
    end = m.otp_window_end(WEEKLY, "2026-12-27", NOW)                   # plan ends after 2 days
    assert end == datetime.datetime(2026, 12, 27, 18, 29, 59, tzinfo=UTC)
    assert m.otp_window_end(WEEKLY, "2026-12-24", NOW) == _hours(1)     # plan over: free window


def test_make_entry_records_plan_and_never_an_otp():
    e = m.make_entry(WEEKLY, "2027-01-30", NOW)
    assert e["plan"] == "weekly" and e["model"] == "600"
    assert m.otp_valid(e, NOW) and not m.otp_valid(e, NOW + datetime.timedelta(days=8))
    assert set(e) == {"plan", "model", "plan_valid_until", "otp_issued_at", "otp_valid_until", "source", "updated_at"}
    assert m.make_entry(WEEKLY, "2020-01-01", NOW)["plan"] == "free"


# ------------------------------------------------------------------ decide / reconcile
def test_decide_keeps_a_valid_paid_otp_and_issues_when_missing_or_plan_changed():
    e = m.make_entry(WEEKLY, "2027-01-30", NOW)
    later = NOW + datetime.timedelta(days=3)
    assert m.decide(e, WEEKLY, "2027-01-30", later) == m.KEEP
    assert m.decide(None, WEEKLY, "2027-01-30", NOW) == m.ISSUE
    assert m.decide(e, WEEKLY, "2027-01-30", NOW + datetime.timedelta(days=8)) == m.ISSUE     # window lapsed
    assert m.decide(e, MONTHLY, "2027-01-30", NOW) == m.ISSUE                                 # upgraded plan


def test_decide_expires_when_the_plan_ended_even_with_window_left():
    e = m.make_entry(WEEKLY, "2027-01-30", NOW)
    assert m.decide(e, WEEKLY, "2026-12-20", NOW) == m.EXPIRE
    assert m.decide(e, 0, "", NOW) == m.EXPIRE


def test_decide_free_users_expire_after_an_hour_or_without_a_record():
    e = m.make_entry(0, "", NOW)
    assert m.decide(e, 0, "", _hours(0.5)) == m.KEEP
    assert m.decide(e, 0, "", _hours(2)) == m.EXPIRE
    assert m.decide(None, 0, "", NOW) == m.EXPIRE


def test_reconcile_issues_only_what_is_needed_and_leaves_valid_users_alone():
    doc = _doc(**{"1": m.make_entry(WEEKLY, "2027-01-30", NOW),
                  "2": m.make_entry(WEEKLY, "2027-01-30", NOW - datetime.timedelta(days=9))})
    users = [{"userid": 1, "model": WEEKLY, "plan_valid_until": "2027-01-30"},
             {"userid": 2, "model": WEEKLY, "plan_valid_until": "2027-01-30"},
             {"userid": 3, "model": MONTHLY, "plan_valid_until": "2027-02-20"},
             {"userid": 4, "model": 0, "plan_valid_until": ""}]
    later = NOW + datetime.timedelta(days=2)
    _, actions = m.reconcile(users, doc, True, later)
    assert [(a[0], a[1]) for a in actions] == [("2", m.ISSUE), ("3", m.ISSUE), ("4", m.EXPIRE)]


def test_reconcile_expires_an_ended_plan_in_the_metadata():
    doc = _doc(**{"1": m.make_entry(WEEKLY, "2027-01-30", NOW)})
    out, actions = m.reconcile([{"userid": 1, "model": 0, "plan_valid_until": ""}], doc, True, _hours(1))
    assert actions[0][:2] == ("1", m.EXPIRE)
    assert out["users"]["1"]["plan"] == "free" and not m.otp_valid(out["users"]["1"], _hours(1))


def test_reconcile_with_database_down_extends_and_touches_no_pdf():
    doc = _doc(**{"paid": m.make_entry(WEEKLY, "2027-01-30", NOW), "free": m.make_entry(0, "", NOW),
                  "gone": m.make_entry(WEEKLY, "2026-12-26", NOW)})
    later = NOW + datetime.timedelta(days=6, hours=23)           # paid + free windows are about to lapse
    out, actions = m.reconcile([], doc, False, later)
    assert actions == []
    assert out["users"]["free"]["otp_valid_until"] == m.to_iso(later + datetime.timedelta(hours=1))
    assert out["users"]["paid"]["otp_valid_until"] == m.to_iso(later + datetime.timedelta(days=7))
    # the plan ended on 26 Dec: it is no longer extended as a paid plan
    assert out["users"]["gone"]["plan"] == "free"
    assert out["users"]["gone"]["otp_valid_until"] == m.to_iso(later + datetime.timedelta(hours=1))


def test_extension_is_capped_by_the_recorded_plan_end():
    doc = _doc(**{"1": m.make_entry(WEEKLY, "2027-01-02", NOW)})
    later = NOW + datetime.timedelta(days=6)
    out, _ = m.extend_while_db_unavailable(doc, later)
    assert out["users"]["1"]["otp_valid_until"] == "2027-01-02T18:29:59Z"


def test_default_plan_end_mirrors_the_pkdevtools_slabs():
    assert m.default_plan_end(DAILY, NOW) == "2026-12-26"
    assert m.default_plan_end(WEEKLY, NOW) == "2026-12-31"
    assert m.default_plan_end(YEARLY, NOW) == "2027-12-24"


# ------------------------------------------------------------------ PDF cleanup
def test_pdfs_are_kept_while_the_record_is_valid_and_after_one_hour_without_one():
    doc = _doc(**{"paid": m.make_entry(WEEKLY, "2027-01-30", NOW), "old": m.make_entry(0, "", NOW)})
    later = NOW + datetime.timedelta(days=2)
    times = {"paid": None, "old": None, "norecord_new": later - datetime.timedelta(minutes=30),
             "norecord_old": later - datetime.timedelta(hours=3), "norecord_unknown": None}
    assert m.pdfs_to_remove(doc, times, later) == ["norecord_old", "old"]
    assert m.should_keep_pdf(doc, "paid", later) and not m.should_keep_pdf(doc, "old", later)


def test_cleanup_directory_deletes_only_what_the_metadata_allows(tmp_path):
    data = tmp_path
    doc = _doc(**{"1": m.make_entry(WEEKLY, "2027-01-30", NOW), "2": m.make_entry(0, "", NOW)})
    m.save(doc, str(data / m.METADATA_FILE))
    for name in ("1", "2", "3", "4"):
        (data / f"{name}.pdf").write_bytes(b"x")
    removed = []
    commit_times = {"3": NOW - datetime.timedelta(hours=5), "4": None}
    clock = NOW + datetime.timedelta(days=1)
    m.cleanup_directory(str(data), now=clock, remove=lambda p: removed.append(os.path.basename(p)),
                        commit_time=lambda uid: commit_times.get(uid))
    assert sorted(removed) == ["2.pdf", "3.pdf"]       # 1: paid & valid; 4: unknown age is never deleted


# ------------------------------------------------------------------ merging
def test_merge_keeps_the_union_and_the_newest_record_per_user():
    old, new = m.make_entry(0, "", NOW), m.make_entry(WEEKLY, "2027-01-30", _hours(1))
    a = _doc(**{"1": old, "2": old})
    b = _doc(**{"1": new, "3": old})
    out = m.merge_documents(a, b)
    assert set(out["users"]) == {"1", "2", "3"} and out["users"]["1"]["plan"] == "weekly"
    assert m.merge_documents(a, b) == m.merge_documents(b, a)                 # order never matters
    assert m.merge_documents(out, out) == out                                 # idempotent


def test_git_merge_driver_merges_both_sides_into_ours(tmp_path):
    ours, theirs, base = (str(tmp_path / n) for n in ("ours", "theirs", "base"))
    m.save(_doc(**{"1": m.make_entry(0, "", NOW)}), ours)
    m.save(_doc(**{"2": m.make_entry(WEEKLY, "2027-01-30", NOW)}), theirs)
    m.save(_doc(), base)
    assert m.merge_driver(base, ours, theirs) == 0
    assert set(m.load(ours)["users"]) == {"1", "2"}


def test_load_survives_a_missing_or_corrupt_file(tmp_path):
    assert m.load(str(tmp_path / "nope.json"))["users"] == {}
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert m.load(str(bad))["users"] == {}
    bad.write_text(json.dumps({"users": [1, 2]}))
    assert m.load(str(bad))["users"] == {}


def test_metadata_never_carries_secrets():
    text = m.dumps(_doc(**{"1": m.make_entry(WEEKLY, "2027-01-30", NOW)})).lower()
    assert "otp\"" not in text and "token" not in text and "password" not in text


# ------------------------------------------------------------------ GitHub API commit with conflict handling
class _Resp:
    def __init__(self, status, body=None, text=""):
        self.status_code, self._body, self.text = status, body or {}, text

    def json(self):
        return self._body


class _FakeGitHub:
    """A tiny contents-API fake: PUT must carry the sha of the current file, like the real one."""

    def __init__(self, doc, conflicts=0, concurrent=None):
        self.doc, self.version, self.conflicts, self.concurrent = doc, 1, conflicts, concurrent
        self.puts = 0

    def get(self, url, **kw):
        if self.doc is None:
            return _Resp(404)
        content = base64.b64encode(m.dumps(self.doc).encode()).decode()
        return _Resp(200, {"content": content, "sha": f"v{self.version}"})

    def put(self, url, json=None, **kw):
        self.puts += 1
        if self.conflicts > 0:
            self.conflicts -= 1
            if self.concurrent:                      # somebody else pushed in between
                self.doc = m.merge_documents(self.doc, self.concurrent)
                self.version += 1
            return _Resp(409)
        if json.get("sha") not in (None if self.doc is None else f"v{self.version}",):
            return _Resp(409)
        self.doc = m.normalize(__import__("json").loads(base64.b64decode(json["content"]).decode()))
        self.version += 1
        return _Resp(200)


def test_commit_remote_merges_with_remote_and_retries_on_conflict():
    other = _doc(**{"9": m.make_entry(MONTHLY, "2027-02-20", NOW)})
    gh = _FakeGitHub(_doc(**{"1": m.make_entry(0, "", NOW)}), conflicts=2, concurrent=other)
    entry = m.make_entry(WEEKLY, "2027-01-30", NOW)
    ok, merged = m.commit_remote(lambda d: m.upsert(d, 5, entry), "tok", http=gh, sleep=lambda s: None)
    assert ok and gh.puts == 3
    assert set(gh.doc["users"]) == {"1", "5", "9"}                     # nobody's record was lost


def test_commit_remote_creates_the_file_when_it_does_not_exist_yet():
    gh = _FakeGitHub(None)
    ok, _ = m.commit_remote(lambda d: m.upsert(d, 5, m.make_entry(0, "", NOW)), "tok", http=gh, sleep=lambda s: None)
    assert ok and set(gh.doc["users"]) == {"5"}


def test_commit_remote_gives_up_without_overwriting_when_the_remote_is_unreadable():
    class Down:
        def get(self, *a, **k): return _Resp(500)
        def put(self, *a, **k): raise AssertionError("must not write when the remote could not be read")
    ok, _ = m.commit_remote(lambda d: d, "tok", http=Down(), retries=2, sleep=lambda s: None)
    assert not ok


# ------------------------------------------------------------------ the bot's OTP resolution
class _Deps:
    def __init__(self, doc=None, publish=True, save=True, free_otp=111111, enforced=False):
        self.doc, self.publish, self.save, self.free_otp = doc or m.empty_document(), publish, save, free_otp
        self.enforced = enforced
        self.saved, self.published, self.free_calls = [], [], 0

    def as_dict(self):
        def save(uid, entry):
            self.saved.append((uid, entry))
            return self.save

        def pub(uid, otp, model=None, plan_valid_until=None):
            self.published.append((uid, otp))
            return self.publish

        def free():
            self.free_calls += 1
            return self.free_otp
        return {"load_metadata": lambda: self.doc, "save_metadata": save, "publish_pdf": pub, "issue_free_otp": free,
                "claims_enforced": lambda: self.enforced}


def test_paid_user_with_a_valid_record_gets_the_same_otp_and_nothing_is_published():
    d = _Deps(_doc(**{"7": m.make_entry(WEEKLY, "2027-01-30", NOW)}))
    otp, action = issuer.resolve_otp(7, WEEKLY, "2027-01-30", "424242", True, d.as_dict(), now=NOW + datetime.timedelta(days=3))
    assert (otp, action) == ("424242", issuer.REUSED) and not d.published and not d.saved


def test_paid_user_without_a_record_gets_pdf_and_metadata_published():
    d = _Deps()
    otp, action = issuer.resolve_otp(7, WEEKLY, "2027-01-30", "424242", True, d.as_dict(), now=NOW)
    assert (otp, action) == ("424242", issuer.ISSUED)
    assert d.published == [(7, "424242")] and d.saved[0][1]["plan"] == "weekly"


def test_paid_otp_is_withheld_when_pdf_or_metadata_cannot_be_published():
    assert issuer.resolve_otp(7, WEEKLY, "2027-01-30", "424242", True, _Deps(publish=False).as_dict(), now=NOW) == (0, issuer.FAILED)
    assert issuer.resolve_otp(7, WEEKLY, "2027-01-30", "424242", True, _Deps(save=False).as_dict(), now=NOW) == (0, issuer.FAILED)
    assert issuer.resolve_otp(7, WEEKLY, "2027-01-30", 0, True, _Deps().as_dict(), now=NOW) == (0, issuer.FAILED)


def test_free_user_gets_an_hour_long_emergency_otp_and_a_free_record():
    d = _Deps()
    otp, action = issuer.resolve_otp(8, 0, "", "0", True, d.as_dict(), now=NOW)
    assert (otp, action) == (111111, issuer.FREE_ISSUED)
    assert d.saved[0][1]["plan"] == "free" and d.saved[0][1]["otp_valid_until"] == m.to_iso(_hours(1))
    assert issuer.resolve_otp(8, 0, "", "0", True, _Deps(free_otp=0).as_dict(), now=NOW) == (0, issuer.FAILED)


def test_paid_user_whose_plan_ended_is_treated_as_free():
    d = _Deps(_doc(**{"7": m.make_entry(WEEKLY, "2027-01-30", NOW)}))
    otp, action = issuer.resolve_otp(7, WEEKLY, "2026-12-20", "424242", True, d.as_dict(), now=NOW)
    assert action == issuer.FREE_ISSUED and d.free_calls == 1 and not d.published


def test_database_down_reuses_the_cached_otp_and_extends_the_window():
    entry = m.make_entry(WEEKLY, "2027-01-30", NOW)
    d = _Deps(_doc(**{"7": entry}))
    later = NOW + datetime.timedelta(days=6, hours=23)
    otp, action = issuer.resolve_otp(7, None, None, "999999", False, d.as_dict(), cached_otp="424242", now=later)
    assert (otp, action) == ("424242", issuer.EXTENDED) and not d.published and d.free_calls == 0
    assert d.saved[0][1]["otp_valid_until"] == m.to_iso(later + datetime.timedelta(days=7))


def test_database_down_without_a_record_falls_back_to_the_free_hour():
    d = _Deps()
    otp, action = issuer.resolve_otp(8, None, None, "0", False, d.as_dict(), cached_otp=None, now=NOW)
    assert (otp, action) == (111111, issuer.FREE_ISSUED)
    assert d.saved[0][1]["otp_valid_until"] == m.to_iso(_hours(1)) and d.saved[0][1]["source"] == "metadata"


def test_database_down_paid_record_without_cached_otp_keeps_the_paid_window():
    d = _Deps(_doc(**{"7": m.make_entry(WEEKLY, "2027-01-30", NOW)}))
    otp, action = issuer.resolve_otp(7, None, None, "0", False, d.as_dict(), cached_otp=None, now=NOW)
    assert action == issuer.ISSUED and d.saved[0][1]["plan"] == "weekly"


def test_real_git_rebase_merges_concurrent_metadata_changes_automatically(tmp_path):
    import shutil
    import subprocess
    if shutil.which("git") is None:
        return

    def git(*args, cwd):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True,
                              capture_output=True, text=True)
    origin, a, b = tmp_path / "origin.git", tmp_path / "a", tmp_path / "b"
    subprocess.run(["git", "init", "--bare", str(origin)], check=True, capture_output=True)
    subprocess.run(["git", "symbolic-ref", "HEAD", "refs/heads/SubData"], cwd=origin, check=True)
    for clone in (a, b):
        subprocess.run(["git", "clone", str(origin), str(clone)], check=True, capture_output=True)
    path = os.path.join("results", "Data", m.METADATA_FILE)
    git("checkout", "-B", "SubData", cwd=a)
    m.save(_doc(**{"1": m.make_entry(0, "", NOW)}), str(a / path))
    m.ensure_git_merge_driver(str(a))
    git("add", "-A", cwd=a)
    git("commit", "-m", "base", cwd=a)
    git("push", "origin", "SubData", cwd=a)
    git("pull", "origin", "SubData", cwd=b)
    git("checkout", "SubData", cwd=b)
    m.ensure_git_merge_driver(str(b))
    # both sides add a different user at the same place, which would conflict as plain text
    m.save(m.upsert(m.load(str(a / path)), 2, m.make_entry(WEEKLY, "2027-01-30", NOW)), str(a / path))
    m.save(m.upsert(m.load(str(b / path)), 3, m.make_entry(MONTHLY, "2027-02-20", NOW)), str(b / path))
    git("commit", "-am", "a", cwd=a)
    git("push", "origin", "SubData", cwd=a)
    git("commit", "-am", "b", cwd=b)
    git("pull", "--rebase", "origin", "SubData", cwd=b)
    assert set(m.load(str(b / path))["users"]) == {"1", "2", "3"}


# ------------------------------------------------------------------ signed plan claims
def test_record_without_a_claim_is_not_kept_while_claims_are_enforced():
    entry = m.make_entry(WEEKLY, "2027-01-30", NOW)                         # published before claims existed
    assert m.decide(entry, WEEKLY, "2027-01-30", NOW) == m.KEEP
    assert m.decide(entry, WEEKLY, "2027-01-30", NOW, need_claim=True) == m.ISSUE
    with_claim = m.make_entry(WEEKLY, "2027-01-30", NOW, claim=True)
    assert with_claim["claim"] == "1" and m.decide(with_claim, WEEKLY, "2027-01-30", NOW, need_claim=True) == m.KEEP


def test_reconcile_reissues_claimless_records_only_when_claims_are_enforced():
    doc = _doc(**{"7": m.make_entry(WEEKLY, "2027-01-30", NOW)})
    rows = [{"userid": "7", "model": WEEKLY, "plan_valid_until": "2027-01-30"}]
    assert m.reconcile(rows, doc, True, NOW)[1] == []
    assert [a[:2] for a in m.reconcile(rows, doc, True, NOW, need_claim=True)[1]] == [("7", m.ISSUE)]


def test_bot_republishes_a_claimless_pdf_with_the_same_otp_and_records_the_claim():
    d = _Deps(_doc(**{"7": m.make_entry(WEEKLY, "2027-01-30", NOW)}), enforced=True)
    assert issuer.resolve_otp(7, WEEKLY, "2027-01-30", "424242", True, d.as_dict(), now=NOW) == ("424242", issuer.ISSUED)
    assert d.published == [(7, "424242")] and d.saved[0][1]["claim"] == "1"
    d2 = _Deps(_doc(**{"7": m.make_entry(WEEKLY, "2027-01-30", NOW, claim=True)}), enforced=True)
    assert issuer.resolve_otp(7, WEEKLY, "2027-01-30", "424242", True, d2.as_dict(), now=NOW) == ("424242", issuer.REUSED)
    assert d2.published == []


def test_default_publish_refuses_a_claimless_pdf_while_claims_are_enforced(monkeypatch):
    import sys, types
    created, written = [], {}

    def _create(*a, **k):
        created.append((a, k))
        written.clear()
        written.update(k)          # what the PDF carries, as the read-back will see it
        return True

    fake_pk = types.SimpleNamespace(PKPikey=types.SimpleNamespace(
        createFile=_create, savedFilePath=lambda u: "/nonexistent",
        readDataKeys=lambda f, k: (written.get("baseDataKey"), written.get("paidDataKey")),
        readPaidKeyring=lambda f, k: written.get("paidKeyring") or {},
        removeSavedFile=lambda f: None))
    monkeypatch.setitem(sys.modules, "PKDevTools.classes.Pikey", fake_pk)
    monkeypatch.setitem(sys.modules, "PKDevTools.classes.Committer", types.SimpleNamespace(
        SafeGitHubCommitter=lambda *a, **k: types.SimpleNamespace(commit_large_binary_file=lambda **kw: {"success": True})))
    monkeypatch.setattr(m, "claims_enforced", lambda: True)
    keys = lambda model: ("base-key", "paid-key")
    ring = lambda model: {"2027-01-01": "paid-key"}
    publish = issuer.default_deps("tok", lambda: 1, claim_for=lambda *a: None,
                                  data_keys_for=keys, keyring_for=ring)["publish_pdf"]
    assert publish(7, "424242", WEEKLY, "2027-01-30") is False and created == []      # no claim -> nothing published
    publish = issuer.default_deps("tok", lambda: 1, claim_for=lambda *a: "TOKEN",
                                  data_keys_for=keys, keyring_for=ring)["publish_pdf"]
    assert publish(7, "424242", WEEKLY, "2027-01-30") is True
    assert created[0][1]["claim"] == "TOKEN"                                            # the claim is embedded
    # a paid PDF without its paid key or ring is never created, whatever the claim says
    created.clear()
    no_keys = issuer.default_deps("tok", lambda: 1, claim_for=lambda *a: "TOKEN",
                                  data_keys_for=lambda model: ("base-key", None), keyring_for=lambda model: {})["publish_pdf"]
    assert no_keys(7, "424242", WEEKLY, "2027-01-30") is False and created == []                                            # the claim is embedded
