"""Offline tests: a new daily data key must reach every still-valid OTP PDF (same OTP, no window change)."""
import datetime

from pkscreener.classes import OTPKeyRefresh as refresh
from pkscreener.classes import OTPMetadata as meta

NOW = datetime.datetime(2027, 1, 4, 10, 0, tzinfo=datetime.timezone.utc)
RING_OLD = {"2026-12-31": "p-1231"}
RING_NEW = {"2026-12-31": "p-1231", "2027-01-01": "p-0101"}
PAID, FREE = "600", "0"     # All_Scans_1_Week / free


def _doc(*uids, model=PAID, valid=True):
    doc = meta.empty_document()
    for uid in uids:
        entry = meta.make_entry(model, "2027-01-20", NOW)
        if not valid:
            entry["otp_valid_until"] = meta.to_iso(NOW - datetime.timedelta(hours=1))
        doc = meta.upsert(doc, uid, entry)
    return doc


def _row(uid, model=PAID, otp="123456"):
    return {"userid": uid, "model": model, "plan_valid_until": "2027-01-20", "otp": otp}


class _Deps:
    """Fake PKDevTools: one PDF per user holding (base, paid, ring); republish rewrites it."""
    def __init__(self, pdfs, base="b-0101", paid="p-0101", ring=None, republish_ok=True):
        self.pdfs, self.base, self.paid, self.ring = pdfs, base, paid, ring if ring is not None else RING_NEW
        self.republished, self.republish_ok = [], republish_ok

    def expected_keys(self, model):
        if meta.is_paid_model(model):
            return self.base, self.paid, dict(self.ring)
        return self.base, None, {}

    def read_keys(self, uid, otp):
        return self.pdfs.get(uid)

    def republish(self, uid, otp, model, plan_end):
        self.republished.append((uid, otp, model))
        if self.republish_ok:
            self.pdfs[uid] = self.expected_keys(model)
        return self.republish_ok

    def as_dict(self):
        return {"expected_keys": self.expected_keys, "read_keys": self.read_keys, "republish": self.republish}


def test_stale_paid_pdf_is_republished_with_the_same_otp():
    deps = _Deps({"1": ("b-1231", "p-1231", RING_OLD)})
    stats = refresh.refresh_stale_pdfs(_doc("1"), [_row("1", otp="777888")], NOW, deps.as_dict())
    assert stats["refreshed"] == ["1"]
    assert deps.republished == [("1", "777888", PAID)]       # same OTP, never a new one


def test_pdf_missing_only_the_new_ring_entry_is_refreshed():
    """Latest pair already current, but the 90-day ring lacks the new day: still stale."""
    deps = _Deps({"1": ("b-0101", "p-0101", RING_OLD)})
    assert refresh.refresh_stale_pdfs(_doc("1"), [_row("1")], NOW, deps.as_dict())["refreshed"] == ["1"]


def test_pdf_without_any_ring_is_refreshed_for_paid_but_free_users_need_no_ring():
    paid = _Deps({"1": ("b-0101", "p-0101", {})})
    assert refresh.refresh_stale_pdfs(_doc("1"), [_row("1")], NOW, paid.as_dict())["refreshed"] == ["1"]
    free = _Deps({"2": ("b-0101", None, {})})
    stats = refresh.refresh_stale_pdfs(_doc("2", model=FREE), [_row("2", model=FREE)], NOW, free.as_dict())
    assert stats["current"] == ["2"] and not free.republished


def test_free_user_with_yesterdays_base_key_is_refreshed_with_base_only():
    deps = _Deps({"2": ("b-1231", None, {})})
    stats = refresh.refresh_stale_pdfs(_doc("2", model=FREE), [_row("2", model=FREE)], NOW, deps.as_dict())
    assert stats["refreshed"] == ["2"]
    assert deps.pdfs["2"] == ("b-0101", None, {})            # no paid key / ring leaks to a free plan


def test_current_pdf_is_left_alone():
    deps = _Deps({"1": ("b-0101", "p-0101", RING_NEW)})
    stats = refresh.refresh_stale_pdfs(_doc("1"), [_row("1")], NOW, deps.as_dict())
    assert stats["current"] == ["1"] and not deps.republished


def test_expired_otp_or_unknown_user_is_never_touched():
    deps = _Deps({"1": ("b-1231", "p-1231", RING_OLD), "3": ("b-1231", "p-1231", RING_OLD)})
    stats = refresh.refresh_stale_pdfs(_doc("1", valid=False), [_row("1"), _row("3")], NOW, deps.as_dict())
    assert sorted(stats["skipped"]) == ["1", "3"] and not deps.republished   # 3 has no metadata record


def test_no_recorded_otp_or_unreadable_pdf_is_skipped_not_overwritten():
    deps = _Deps({})                                           # PDF missing / OTP does not open it
    stats = refresh.refresh_stale_pdfs(_doc("1", "2"), [_row("1", otp="0"), _row("2")], NOW, deps.as_dict())
    assert sorted(stats["skipped"]) == ["1", "2"] and not deps.republished


def test_unavailable_keys_never_trigger_a_blind_republish():
    deps = _Deps({"1": ("b-1231", "p-1231", RING_OLD)}, base=None, paid=None, ring={})
    stats = refresh.refresh_stale_pdfs(_doc("1"), [_row("1")], NOW, deps.as_dict())
    assert stats["skipped"] == ["1"] and not deps.republished


def test_failed_or_raising_republish_is_reported_and_does_not_stop_the_others():
    deps = _Deps({"1": ("b-1231", "p-1231", RING_OLD), "2": ("b-1231", "p-1231", RING_OLD)})
    original = deps.republish

    def flaky(uid, otp, model, plan_end):
        if uid == "1":
            raise RuntimeError("github down")
        return original(uid, otp, model, plan_end)
    d = deps.as_dict(); d["republish"] = flaky
    stats = refresh.refresh_stale_pdfs(_doc("1", "2"), [_row("1"), _row("2")], NOW, d)
    assert stats["failed"] == ["1"] and stats["refreshed"] == ["2"]


def test_refresh_never_changes_the_otp_window_in_the_metadata():
    doc = _doc("1")
    before = dict(meta.get_entry(doc, "1"))
    refresh.refresh_stale_pdfs(doc, [_row("1")], NOW, _Deps({"1": ("b-1231", "p-1231", RING_OLD)}).as_dict())
    assert meta.get_entry(doc, "1") == before


def test_pdf_is_current_compares_ring_exactly():
    exp = ("b", "p", RING_NEW)
    assert refresh.pdf_is_current(PAID, exp, ("b", "p", dict(RING_NEW)))
    assert not refresh.pdf_is_current(PAID, exp, ("b", "p", {**RING_NEW, "2026-12-30": "old"}))
    assert not refresh.pdf_is_current(PAID, exp, ("b", "p", None))


# --------------------------------------------------------------------------- publish guard (fail closed)
def test_paid_pdf_without_paid_key_or_ring_is_refused():
    assert refresh.paid_keys_problem(PAID, "b", None, RING_NEW) is not None
    assert refresh.paid_keys_problem(PAID, "b", "p", {}) is not None
    assert refresh.paid_keys_problem(PAID, "b", "p", None) is not None


def test_paid_pdf_with_paid_key_and_ring_may_publish():
    assert refresh.paid_keys_problem(PAID, "b", "p", RING_NEW) is None


def test_free_pdf_is_never_blocked_by_the_paid_key_rule():
    assert refresh.paid_keys_problem(FREE, "b", None, {}) is None
    assert refresh.paid_keys_problem(FREE, None, None, None) is None


def test_read_back_must_match_what_was_written():
    written = ("b-0101", "p-0101", RING_NEW)
    assert refresh.verify_created(PAID, written, ("b-0101", "p-0101", RING_NEW)) is None
    # a PDF created without the key ring (older PKDevTools) must not be published as a paid PDF
    assert refresh.verify_created(PAID, written, ("b-0101", "p-0101", {})) is not None
    assert refresh.verify_created(PAID, written, ("b-0101", None, {})) is not None


def test_free_read_back_only_checks_the_base_key():
    assert refresh.verify_created(FREE, ("b-0101", None, {}), ("b-0101", None, {})) is None
    assert refresh.verify_created(FREE, ("b-0101", None, {}), ("b-old", None, {})) is not None


# --------------------------------------------------------------------------- skip reasons (visible, not silent)
def test_every_skip_carries_a_reason():
    doc = _doc("1", "2", "3")
    users = [_row("1", otp="0"), _row("2"), _row("3")]
    deps = _Deps({"2": ("b-0101", None, {})}, base="b-0101", paid=None, ring={})
    deps_dict = {"expected_keys": lambda m: (None, None, {}),
                 "read_keys": lambda uid, otp: None, "republish": lambda *a: True}
    stats = refresh.refresh_stale_pdfs(doc, users, NOW, deps_dict)
    assert set(stats["skipped"]) == {"1", "2", "3"}
    assert set(stats["reasons"]) == {"1", "2", "3"}
    assert all(stats["reasons"].values())
