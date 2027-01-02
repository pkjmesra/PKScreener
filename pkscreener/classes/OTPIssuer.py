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

Decides which OTP the bot hands out when a user asks for one, and keeps the SubData branch
(``<userid>.pdf`` + ``otp_metadata.json``) in step with that decision.

All side effects (reading/committing the metadata, publishing the PDF, issuing a free OTP) are
passed in as callables, so the decision logic runs without a network or database.
"""
from pkscreener.classes import OTPMetadata as meta
from pkscreener.classes import OTPKeyRefresh

REUSED, ISSUED, FREE_ISSUED, EXTENDED, FAILED = "reused", "issued", "free", "extended", "failed"


def resolve_otp(userid, model, plan_valid_until, db_otp, db_available, deps, cached_otp=None, now=None):
    """Return ``(otp, action)``; ``otp`` is 0 when no OTP that works could be produced.

    ``deps`` supplies:
      ``load_metadata()``              -> current metadata document (remote, else last known copy)
      ``save_metadata(userid, entry)`` -> True once the record is committed (merged with remote)
      ``publish_pdf(userid, otp, model, plan_valid_until)``
                                       -> True once ``<userid>.pdf`` (password = otp) is on SubData,
                                          carrying a signed plan claim where consoles require one
      ``claims_enforced()`` (optional) -> True when a PDF without a claim is rejected by consoles
      ``issue_free_otp()``             -> OTP (0 on failure) for a PDF built and published by the
                                          emergency path, used for free users
    """
    now = now or meta.now_utc()
    need_claim = bool(deps.get("claims_enforced", lambda: False)())
    doc = deps["load_metadata"]()
    entry = meta.get_entry(doc, userid)

    if not db_available:
        # The metadata is the source of truth until the database is back.
        if entry is not None and _ok(cached_otp):
            extended, changed = meta.extend_while_db_unavailable({"users": {str(userid): entry}}, now)
            new_entry = extended["users"][str(userid)]
            if meta.otp_valid(new_entry, now):
                if changed:
                    # the PDF itself is untouched, so the user can log in even if this save fails
                    deps["save_metadata"](userid, new_entry)
                return str(cached_otp), EXTENDED
        # nothing usable on record: issue a fresh OTP, with the window of the plan on record
        otp = deps["issue_free_otp"]()
        if not _ok(otp):
            return 0, FAILED
        plan_model = (entry or {}).get("model", "0") if meta.plan_active(entry, now) else "0"
        plan_end = (entry or {}).get("plan_valid_until") if plan_model != "0" else ""
        deps["save_metadata"](userid, meta.make_entry(plan_model, plan_end, now, source="metadata"))
        return otp, FREE_ISSUED if plan_model == "0" else ISSUED

    if meta.decide(None, model, plan_valid_until, now) == meta.ISSUE:     # an active paid plan
        if meta.decide(entry, model, plan_valid_until, now, need_claim=need_claim) == meta.KEEP and _ok(db_otp):
            return db_otp, REUSED          # same OTP, same PDF: nothing to publish
        if not _ok(db_otp) or not deps["publish_pdf"](userid, db_otp, model, plan_valid_until):
            return 0, FAILED
        # The PDF is only safe while its record exists: without one the workflow would rotate the OTP.
        if not deps["save_metadata"](userid, meta.make_entry(model, plan_valid_until, now, claim=need_claim)):
            return 0, FAILED
        return db_otp, ISSUED

    otp = deps["issue_free_otp"]()
    if not _ok(otp):
        return 0, FAILED
    # If this save fails the workflow still removes the PDF an hour after its commit.
    deps["save_metadata"](userid, meta.make_entry("0", "", now))
    return otp, FREE_ISSUED


def _ok(otp):
    try:
        from PKDevTools.classes.PKDataCrypto import PKDataCrypto
        return PKDataCrypto.isValidOTPFormat(otp)
    except Exception:
        pass
    try:
        return int(str(otp)) > 0
    except (TypeError, ValueError):
        return False

def data_keys_for_model(model, db_manager=None):
    """Return (baseKey, paidKey) for model; Free/Trial models get (baseKey, None)."""
    try:
        from PKDevTools.classes.DBManager import DBManager
        db = db_manager or DBManager()
        keys = db.getDataKeys()
        if not keys:
            return None, None
        base_key = keys.get("baseKey")
        paid_key = keys.get("paidKey") if meta.is_paid_model(model) else None
        return base_key, paid_key
    except Exception:
        return None, None



KEYRING_DAYS = 90  # calendar days of paid keys carried in the plan PDF = how far back historical analysis can go


def data_keyring_for_model(model, db_manager=None, days=KEYRING_DAYS):
    """``{keyDate: paidKey}`` for the last ``days`` days; only paid models get one (historical intraday)."""
    try:
        if not meta.is_paid_model(model):
            return {}
        from PKDevTools.classes.DBManager import DBManager
        db = db_manager or DBManager()
        return db.getRecentPaidKeys(days) or {}
    except Exception:
        return {}


# --------------------------------------------------------------------------- real dependencies
def default_deps(token, issue_free_otp, owner="pkjmesra", repo="PKScreener", branch="SubData",
                 claim_for=None, data_keys_for=None, keyring_for=None):
    """Wire ``resolve_otp`` to GitHub: metadata via the contents API, PDFs via the SafeGitHubCommitter.

    ``claim_for(userid, model, plan_valid_until)`` returns the signed plan claim to embed in the PDF
    (None without a signing key). While consoles enforce claims a PDF without one is never published:
    it would open with the OTP and still be refused at login."""
    last = {"doc": None}

    def load_metadata():
        try:
            doc, _ = meta.fetch_remote(token, owner, repo, branch)
            last["doc"] = doc
            return doc
        except Exception:
            return last["doc"] or meta.empty_document()

    def save_metadata(userid, entry):
        ok, merged = meta.commit_remote(lambda d: meta.upsert(d, userid, entry), token, owner, repo, branch,
                                        message=f"[OTP-Metadata-{userid}]")
        if ok:
            last["doc"] = merged
        return ok

    def publish_pdf(userid, otp, model="0", plan_valid_until=""):
        from PKDevTools.classes.Committer import SafeGitHubCommitter
        from PKDevTools.classes.Pikey import PKPikey
        claim = None
        try:
            claim = claim_for(userid, model, plan_valid_until) if claim_for else None
        except Exception:
            claim = None
        if claim is None and meta.claims_enforced():
            print(f"[OTP] No signed plan claim for user {userid} (is PK_PLAN_SIGNING_KEY set?): "
                  "not publishing a PDF that consoles would reject.")
            return False
        base_key, paid_key = (None, None)
        try:
            resolver = data_keys_for or data_keys_for_model
            base_key, paid_key = resolver(model)
        except Exception:
            base_key, paid_key = (None, None)
        kwargs = {}
        if claim:
            kwargs["claim"] = claim
        if base_key:
            kwargs["baseDataKey"] = base_key
        if paid_key:
            kwargs["paidDataKey"] = paid_key
        try:
            keyring = (keyring_for or data_keyring_for_model)(model) if paid_key else {}
        except Exception:
            keyring = {}
        # A paid PDF without its paid key or 90-day ring would open the account but not its history:
        # refuse it, keep the previous PDF, and let the next run try again.
        problem = OTPKeyRefresh.paid_keys_problem(model, base_key, paid_key, keyring)
        if problem:
            print(f"[OTP] Not publishing the PDF of user {userid}: {problem}. Retrying on the next run.")
            return False
        created = False
        if keyring:
            try:
                created = PKPikey.createFile(str(userid), str(otp), str(userid), paidKeyring=keyring, **kwargs)
            except TypeError:  # older PKDevTools without keyring support
                created = False
        if not created:
            created = PKPikey.createFile(str(userid), str(otp), str(userid), **kwargs)
        if not created:
            return False
        # Read the file back with its OTP before it is committed: only what was written may be published.
        found_base, found_paid = PKPikey.readDataKeys(str(userid), str(otp))
        found_ring = (PKPikey.readPaidKeyring(str(userid), str(otp)) if hasattr(PKPikey, "readPaidKeyring") else {}) or {}
        reason = OTPKeyRefresh.verify_created(model, (base_key, paid_key, keyring), (found_base, found_paid, found_ring))
        if reason:
            PKPikey.removeSavedFile(str(userid))
            print(f"[OTP] Not publishing the PDF of user {userid}: {reason}. Retrying on the next run.")
            return False
        path = PKPikey.savedFilePath(str(userid))
        res = SafeGitHubCommitter(token, owner).commit_large_binary_file(
            target_repo=repo, target_branch=branch, local_file_path=path,
            remote_file_path=f"{meta.METADATA_DIR}/{userid}.pdf", commit_message=f"[OTP-PDF-{userid}]")
        return bool(res.get("success"))

    return {"load_metadata": load_metadata, "save_metadata": save_metadata,
            "publish_pdf": publish_pdf, "issue_free_otp": issue_free_otp,
            "claims_enforced": meta.claims_enforced}


def plan_claim_for(userid, model, plan_valid_until, db_manager=None):
    """Signed PlanClaim token for a paid user (None when PKDevTools cannot sign: no key / older version)."""
    try:
        from types import SimpleNamespace
        from PKDevTools.classes import PlanClaim
        from PKDevTools.classes.UserSubscriptions import PKUserSusbscriptions
    except Exception:
        return None
    validity = str(plan_valid_until or "")[:10] or meta.default_plan_end(model)   # claims carry YYYY-MM-DD
    user = SimpleNamespace(userid=userid, subscriptionmodel=model, otpvaliduntil=validity)
    token = PKUserSusbscriptions.claimFor(user, db_manager)
    if token:
        return token
    try:   # e.g. the database is down so the user's alert jobs cannot be read: sign without them
        name = PKUserSusbscriptions().subscriptionValueKeyPairs.get(str(int(float(str(model)))), "")
        return PlanClaim.issue(userid, int(float(str(model))), validity, [], plan=name)
    except Exception:
        return None
