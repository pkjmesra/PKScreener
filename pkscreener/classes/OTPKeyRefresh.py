"""
Keeps every still-valid ``<userid>.pdf`` (on the SubData branch) in step with the daily data keys.

A plan PDF carries the data keys its user needs: the base key (everybody), the paid key and - for paid
plans - the key ring of the last ~90 days that lets historical intraday analysis decrypt past days.
A new trading day creates a new key, so every PDF built before that is missing it.  Without this pass
a paid user kept the same PDF for their whole OTP window (up to a week) and could not open the new day.

``refresh_stale_pdfs`` finds those PDFs and republishes them with the SAME OTP.  It never issues,
extends or expires an OTP (that is ``OTPMetadata.reconcile``'s job) and never republishes blindly:
with no keys available, or a PDF that the recorded OTP does not open, it leaves the file alone.

All side effects are injected, so the decision logic runs without a network or database.
"""
import importlib.util
import os

try:  # normal package import
    from pkscreener.classes import OTPMetadata as meta
except Exception:  # workflow scripts load the file straight from its path
    _path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "OTPMetadata.py")
    _spec = importlib.util.spec_from_file_location("OTPMetadata", _path)
    meta = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(meta)


def pdf_is_current(model, expected, found):
    """True when the keys found in a PDF are exactly what a PDF for ``model`` must carry today.

    ``expected`` and ``found`` are ``(base_key, paid_key, keyring)``.  Free models carry the base key
    only; paid models also carry the latest paid key and the whole ring."""
    exp_base, exp_paid, exp_ring = expected
    found_base, found_paid, found_ring = found
    if exp_base and found_base != exp_base:
        return False
    if meta.is_paid_model(model):
        if exp_paid and found_paid != exp_paid:
            return False
        if exp_ring and dict(found_ring or {}) != dict(exp_ring):
            return False
    return True


def paid_keys_problem(model, base_key, paid_key, keyring):
    """Why a PDF for ``model`` must NOT be published with these keys, or None when it may be.

    Paid PDFs are the only ones that open historical intraday data, so a paid PDF without its paid key
    or its 90-day key ring is refused (the caller keeps the previous PDF and retries). Free PDFs are
    unaffected: they never carry a paid key and keep their existing behaviour.
    """
    if not meta.is_paid_model(model):
        return None
    if not paid_key:
        return "no paid data key available from the database"
    if not keyring:
        return "no 90-day paid key ring available from the database"
    return None


def verify_created(model, expected, read_back):
    """None when a PDF, read back with its OTP, carries what was written; otherwise the reason.

    ``expected`` and ``read_back`` are ``(base_key, paid_key, keyring)``. Uses the same rule as
    ``pdf_is_current``, so a file is only accepted if it really holds today's keys."""
    if pdf_is_current(model, expected, read_back):
        return None
    return "the keys read back from the PDF differ from the keys written"


def _usable_otp(otp):
    return otp is not None and str(otp).strip() not in ("", "0", "None", "none")


def refresh_stale_pdfs(doc, users, now, deps):
    """Republish (same OTP) every valid PDF that lacks today's keys.

    ``users``: dicts with ``userid``, ``model``, ``plan_valid_until`` and ``otp`` (the OTP on record).
    ``deps`` supplies:
      ``expected_keys(model)``  -> ``(base_key, paid_key, keyring)`` a current PDF must carry
      ``read_keys(userid, otp)``-> ``(base_key, paid_key, keyring)`` found in the PDF, or ``None`` when
                                   the PDF is missing or the OTP does not open it
      ``republish(userid, otp, model, plan_valid_until)`` -> True once the PDF is rebuilt

    Returns ``{"refreshed": [...], "current": [...], "skipped": [...], "failed": [...], "reasons": {uid: why}}``.
    """
    stats = {"refreshed": [], "current": [], "skipped": [], "failed": [], "reasons": {}}
    for row in users:
        uid = str(row["userid"])
        entry = meta.get_entry(doc, uid)
        otp = row.get("otp")
        if entry is None or not meta.otp_valid(entry, now) or not _usable_otp(otp):
            stats["skipped"].append(uid)       # nothing valid to refresh; reconcile() owns issue/expire
            stats["reasons"][uid] = "no valid OTP on record"
            continue
        model = row.get("model") or entry.get("model", "0")
        expected = deps["expected_keys"](model)
        if not expected or not (expected[0] or expected[1]):
            stats["skipped"].append(uid)       # keys unavailable: never republish a PDF blindly
            stats["reasons"][uid] = "data keys unavailable from the database"
            continue
        found = deps["read_keys"](uid, otp)
        if found is None:
            stats["skipped"].append(uid)       # PDF missing / not opened by this OTP: reconcile re-issues it
            stats["reasons"][uid] = "PDF missing or not opened by its OTP"
            continue
        if pdf_is_current(model, expected, found):
            stats["current"].append(uid)
            continue
        try:
            ok = deps["republish"](uid, otp, model, row.get("plan_valid_until"))
        except Exception:
            ok = False
        (stats["refreshed"] if ok else stats["failed"]).append(uid)
    return stats
