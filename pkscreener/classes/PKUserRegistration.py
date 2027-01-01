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
import sys
import os
from time import monotonic, sleep
from enum import Enum

from PKDevTools.classes.Singleton import SingletonType, SingletonMixin
from pkscreener.classes.ConfigManager import tools, parser
from PKDevTools.classes.OutputControls import OutputControls
from PKDevTools.classes.ColorText import colorText
from PKDevTools.classes.Pikey import PKPikey
from PKDevTools.classes import Archiver
from PKDevTools.classes.log import default_logger
from pkscreener.classes import Utility, ConsoleUtility
from pkscreener.classes.MenuOptions import menus
from PKDevTools.classes.Environment import PKEnvironment
from pkscreener.classes.PKAnalytics import PKAnalyticsService, track_all

class ValidationResult(Enum):
    Success = 0
    BadUserID = 1
    BadOTP = 2
    Trial = 3
    UserDoesNotExist = 4
    PlanInvalid = 5  # signed plan claim missing/forged/expired/for another user

class PKUserRegistration(SingletonMixin, metaclass=SingletonType):
    def __init__(self):
        super(PKUserRegistration, self).__init__()
        self._userID = 0
        self._otp = 0
        self.trialMode = False
        self.plan = None  # verified plan claim of the logged-in user: {"m": 600, "v": "2027-01-01", ...}
        self._baseDataKey = None  # in-memory only; never persisted to disk
        self._paidDataKey = None  # in-memory only; active paid plans only
        self._paidKeyring = {}  # in-memory only; {"YYYY-MM-DD": paidKey} for recent days (paid plans)

    SESSION_RECHECK_SECONDS = 120          # Re-verify every 15 minutes
    SESSION_OFFLINE_GRACE_SECONDS = 3600   # Fail closed to Free plan after 1 hour offline

    @classmethod
    def isTrialMode(cls) -> bool:
        return cls().trialMode or not cls.hasPaidPlan()

    @classmethod
    def getDataKeys(cls):
        """Return in-memory (baseDataKey, paidDataKey) read from the user's OTP"""
        cls.revalidateSessionIfStale()
        reg = cls()
        return reg._baseDataKey, (reg._paidDataKey if cls.hasPaidPlan() and not reg.trialMode else None)

    @classmethod
    def getPaidKeyForDate(cls, ymd):
        """Paid data key for trading day ``ymd`` ("YYYY-MM-DD") from the plan PDF keyring, or None."""
        reg = cls()
        if not cls.hasPaidPlan() or reg.trialMode:
            return None
        return (getattr(reg, "_paidKeyring", None) or {}).get(str(ymd))

    @classmethod
    def populateSavedUserCreds(self):
        configManager = tools()
        configManager.getConfig(parser)
        PKUserRegistration().userID = configManager.userID
        PKUserRegistration().otp = configManager.otp

    @classmethod
    def clearSession(cls):
        """Clear in-process session state so a mid-day plan upgrade re-downloads and unlocks the new plan data."""
        reg = cls()
        reg.trialMode = False
        reg.plan = None
        reg._baseDataKey = None
        reg._paidDataKey = None
        reg._paidKeyring = {}
        cls._session = {"userID": None, "until": None, "checked_at": 0.0, "last_ok_at": 0.0, "etag": None}

    @classmethod
    def downgradeToFreePlan(cls, reason: str = "Subscription inactive or revoked"):
        """Immediately enforce Free / Limited Mode in the active console session."""
        reg = cls()
        was_paid = (not reg.trialMode) and cls.hasPaidPlan()
        reg.trialMode = True
        reg.plan = {"m": 0}
        reg._paidDataKey = None
        reg._paidKeyring = {}
        cls._session["checked_at"] = monotonic()
        cls._session["etag"] = None
        try:
            from pkscreener.classes.AssetsManager import PKAssetsManager
            PKAssetsManager._encrypted_data_cache.clear()
        except Exception:
            pass
        default_logger().warning(
            f"Enforcing Free plan for user {reg.userID}: {reason}"
        )
        if was_paid:
            OutputControls().printOutput(
                f"\n{colorText.FAIL}[+] Your premium subscription is no longer active ({reason}).{colorText.END}\n"
                f"{colorText.WARN}[+] Switching this session to Free / Limited Mode immediately.{colorText.END}\n"
            )

    @classmethod
    def resetSavedUserCreds(self):
        configManager = tools()
        configManager.getConfig(parser)
        PKUserRegistration().userID = ""
        PKUserRegistration().otp = ""
        PKUserRegistration()._baseDataKey = None
        PKUserRegistration()._paidDataKey = None
        configManager.otp = ""
        configManager.userID = ""
        configManager.setConfig(parser,default=True,showFileCreatedText=False)

    @classmethod
    def savedUserCreds(self):
        configManager = tools()
        configManager.getConfig(parser)
        configManager.userID = str(PKUserRegistration().userID)
        configManager.otp = str(PKUserRegistration().otp)
        configManager.setConfig(parser,default=True,showFileCreatedText=False)

    @property
    def userID(self):
        return self._userID

    @userID.setter
    def userID(self, newuserID):
        self._userID = newuserID

    @property
    def otp(self):
        return self._otp
    
    @otp.setter
    def otp(self, newotp):
        self._otp = newotp

    @classmethod
    def validateToken(self, retrialCount=0):
        # In the multi-window UI the "Logging in and validating..." progress belongs to the
        # Banner & Progress window and the controls read "Pause login"/"Stop login".
        from pkscreener.classes import tui
        with tui.progress("login"):
            return PKUserRegistration._validateToken(retrialCount=retrialCount)

    @classmethod
    def _validateToken(self, retrialCount=0):
        try:
            if PKUserRegistration.isTrustedRunner() or PKUserRegistration.sessionValidated():
                return True, ValidationResult.Success
            # Clear any cached responses for this user. Best effort only: a locked/unwritable cache
            # database (common for one-file Windows binaries) must not abort the login.
            try:
                import requests_cache
                requests_cache.clear()
                from PKDevTools.classes.Fetcher import session
                session.cache.clear()
            except Exception as e:
                default_logger().warning(f"Could not clear request cache before login: {e}")
            PKPikey.removeSavedFile(f"{PKUserRegistration().userID}")
            max_retries = 5
            resp = None
            for retry in range(max_retries):
                try:
                    resp = Utility.tools.tryFetchFromServer(cache_file=f"{PKUserRegistration().userID}.pdf",directory="results/Data",hideOutput=False, branchName="refs/heads/SubData", no_cache=True)
                except Exception as e:
                    # e.g. SSL/proxy/connection errors: retry instead of reporting a wrong "Invalid OTP"
                    default_logger().warning(f"Login Plan data download attempt {retry + 1}/{max_retries} failed: {e}")
                    resp = None
                if resp is not None and resp.status_code == 200:
                    # success
                    break
                if retry < max_retries - 1:
                    sleep(2 * (retry + 1))   # exponential backoff
            else:
                # all retries failed
                if resp is None:
                    # No response at all: this is a network problem, not a bad OTP or bad user.
                    PKAnalyticsService().track_error(error_type="validateTokenError", error_message=f"No response while downloading plan data for user {PKUserRegistration().userID}", context="PKUserRegistration.validateToken:ValidationResult.BadUserID")
                    if retrialCount <= 3:
                        sleep(2)
                        return PKUserRegistration.validateToken(retrialCount=retrialCount+1)
                    return False, ValidationResult.BadUserID
                if resp.status_code != 200:
                    PKAnalyticsService().track_error(error_type="validateTokenError", error_message=f"Invalid Response for user {PKUserRegistration().userID}, status: {resp.status_code}", context="PKUserRegistration.validateToken:ValidationResult.BadUserID")
                    if resp.status_code == 404:
                        PKUserRegistration.resetSavedUserCreds()
                        return False, ValidationResult.UserDoesNotExist
                    if retrialCount <= 3:
                        sleep(2)
                        return PKUserRegistration.validateToken(retrialCount=retrialCount+1)
                    PKUserRegistration.resetSavedUserCreds()
                    return False, ValidationResult.BadUserID
            with open(os.path.join(Archiver.get_user_data_dir(),f"{PKUserRegistration().userID}.pdf"),"wb",) as f:
                f.write(resp.content)
            if not PKPikey.openFile(f"{PKUserRegistration().userID}.pdf",PKUserRegistration().otp):
                PKAnalyticsService().track_error(error_type="validateTokenError", error_message=f"Invalid OTP for user {PKUserRegistration().userID}", context=f"PKUserRegistration.validateToken:ValidationResult.BadOTP:{PKUserRegistration().userID}")
                return False, ValidationResult.BadOTP

            PKUserRegistration().plan = None
            claimStatus = PKUserRegistration.verifyPlanClaim()
            if claimStatus is not None:
                default_logger().warning(
                    f"Plan claim validation failed for user {PKUserRegistration().userID}: {claimStatus}"
                )
                PKAnalyticsService().track_error(error_type="validateTokenError", error_message=f"Plan claim {claimStatus} for user {PKUserRegistration().userID}", context="PKUserRegistration.validateToken:ValidationResult.PlanInvalid")
                PKPikey.removeSavedFile(f"{PKUserRegistration().userID}")
                return False, ValidationResult.PlanInvalid
            try:
                if hasattr(PKPikey, "readDataKeys"):
                    base_k, paid_k = PKPikey.readDataKeys(f"{PKUserRegistration().userID}", str(PKUserRegistration().otp))
                    PKUserRegistration()._baseDataKey = base_k
                    PKUserRegistration()._paidDataKey = paid_k if PKUserRegistration.hasPaidPlan() else None
                if hasattr(PKPikey, "readPaidKeyring"):
                    PKUserRegistration()._paidKeyring = (
                        PKPikey.readPaidKeyring(f"{PKUserRegistration().userID}", str(PKUserRegistration().otp))
                        if PKUserRegistration.hasPaidPlan() else {})
            except Exception as key_err:
                default_logger().debug(f"Could not read data keys from plan data: {key_err}")
                PKUserRegistration()._baseDataKey = None
                PKUserRegistration()._paidDataKey = None
            PKUserRegistration.savedUserCreds()
            PKUserRegistration.rememberSession(etag=resp.headers.get("ETag") if resp is not None else None)
            return True, ValidationResult.Success
        except Exception as e: # pragma: no cover
            if PKUserRegistration.isTrustedRunner():
                return True, ValidationResult.Success
            default_logger().warning(f"Login validation failed: {type(e).__name__}: {e}", exc_info=True)
            PKAnalyticsService().track_error(error_type="validateTokenError", error_message=str(e), context=f"PKUserRegistration.validateToken:ValidationResult.BadOTP:{PKUserRegistration().userID}")
            if retrialCount < 2:
                sleep(2)
                return PKUserRegistration.validateToken(retrialCount=retrialCount+1)
            PKUserRegistration.resetSavedUserCreds()
            return False, ValidationResult.BadOTP

    _session = {"userID": None, "until": None, "checked_at": 0.0, "last_ok_at": 0.0, "etag": None}  # in-process only

    @classmethod
    def isTrustedRunner(self):
        """
        CI/bot runs (``RUNNER`` set) skip login: the bot already decided what the user may run. Once
        plan claims are enforced (a public key is configured) a bare ``RUNNER=1`` on a user's laptop is
        no longer enough: it must also look like GitHub Actions (``GITHUB_ACTIONS=true``). Environment
        variables can still be spoofed on an open-source client; this only removes the one-liner.
        """
        if "RUNNER" not in os.environ.keys():
            return False
        try:
            from PKDevTools.classes import PlanClaim
            enforced = bool(PlanClaim.publicKey())
        except ImportError:  # pragma: no cover
            enforced = False
        return (not enforced) or str(os.environ.get("GITHUB_ACTIONS", "")).strip().lower() == "true"

    @classmethod
    def rememberSession(self, etag=None):
        """Remember in this process that the current userID passed validation (until the claim's expiry)."""
        plan = PKUserRegistration().plan
        now = monotonic()
        self._session = {
            "userID": str(PKUserRegistration().userID),
            "until": (plan or {}).get("v"),
            "checked_at": now,
            "last_ok_at": now,
            "etag": etag,
        }

    @classmethod
    def sessionValidated(self):
        """True if this process already validated the current userID and the claim has not expired."""
        if self._session.get("userID") is None or self._session["userID"] != str(PKUserRegistration().userID):
            return False
        until = self._session.get("until")
        if until:
            from PKDevTools.classes.PKDateUtilities import PKDateUtilities
            return str(until) >= PKDateUtilities.YmdStringFromDate()
        return True

    @classmethod
    def revalidateSessionIfStale(cls, force: bool = False) -> bool:
        """Periodically re-check the user's plan data to enforce mid-session revocations.

        Returns True if the session remains a valid paid session, False if downgraded / not paid.
        """
        if cls.isTrustedRunner() or not cls.sessionValidated():
            return cls.isTrustedRunner()
        reg = cls()
        if reg.trialMode or not cls.hasPaidPlan():
            return False

        now = monotonic()
        checked_at = float(cls._session.get("checked_at") or 0.0)
        if not force and checked_at > 0 and (now - checked_at) < cls.SESSION_RECHECK_SECONDS:
            return True

        user_id = str(reg.userID).strip()
        if not user_id or user_id == "0":
            cls.downgradeToFreePlan("Missing user ID")
            return False

        url = (
            "https://raw.githubusercontent.com/pkjmesra/PKScreener/"
            f"refs/heads/SubData/results/Data/{user_id}.pdf"
        )
        headers = {"Cache-Control": "no-cache", "Pragma": "no-cache"}
        if cls._session.get("etag"):
            headers["If-None-Match"] = cls._session["etag"]

        try:
            import requests
            resp = requests.get(url, headers=headers, timeout=5)
        except Exception as exc:
            default_logger().debug(f"Periodic session recheck network error for {user_id}: {exc}")
            cls._session["checked_at"] = now
            last_ok = float(cls._session.get("last_ok_at") or 0.0)
            if last_ok > 0 and (now - last_ok) >= cls.SESSION_OFFLINE_GRACE_SECONDS:
                cls.downgradeToFreePlan("Unable to verify subscription status online")
                return False
            return True

        if resp.status_code == 304:
            cls._session["checked_at"] = now
            cls._session["last_ok_at"] = now
            return True

        if resp.status_code == 404:
            PKPikey.removeSavedFile(user_id)
            cls.downgradeToFreePlan("Subscription data removed")
            return False

        if resp.status_code == 200 and resp.content:
            pdf_path = os.path.join(Archiver.get_user_data_dir(), f"{user_id}.pdf")
            with open(pdf_path, "wb") as f:
                f.write(resp.content)
            if not PKPikey.openFile(f"{user_id}.pdf", reg.otp):
                PKPikey.removeSavedFile(user_id)
                cls.downgradeToFreePlan("OTP no longer valid")
                return False
            reg.plan = None
            claim_status = cls.verifyPlanClaim()
            if claim_status is not None or not cls.hasPaidPlan():
                cls.downgradeToFreePlan(f"Plan downgraded or invalid ({claim_status or 'free'})")
                return False
            try:
                if hasattr(PKPikey, "readDataKeys"):
                    base_k, paid_k = PKPikey.readDataKeys(user_id, str(reg.otp))
                    reg._baseDataKey = base_k
                    reg._paidDataKey = paid_k
                if hasattr(PKPikey, "readPaidKeyring"):
                    reg._paidKeyring = PKPikey.readPaidKeyring(user_id, str(reg.otp))
            except Exception:
                pass
            cls.rememberSession(etag=resp.headers.get("ETag"))
            return True

        # Transient 5xx / rate limit: keep within grace window
        cls._session["checked_at"] = now
        last_ok = float(cls._session.get("last_ok_at") or 0.0)
        if last_ok > 0 and (now - last_ok) >= cls.SESSION_OFFLINE_GRACE_SECONDS:
            cls.downgradeToFreePlan(f"Verification failed (HTTP {resp.status_code})")
            return False
        return True

    @classmethod
    def hasPaidPlan(self):
        """
        Logged in is not the same as paid. With claims enforced, premium needs a verified claim of
        a paid plan (value > 0): a free user's claim (0) only proves who they are. Without claim
        enforcement (no public key / older PKDevTools) a validated login keeps meaning premium.
        """
        if self.isTrustedRunner():
            return True
        plan = PKUserRegistration().plan
        if plan is None:
            try:
                from PKDevTools.classes import PlanClaim
                if PlanClaim.publicKey():
                    return False
            except ImportError:
                pass
            return True
        return int(plan.get("m", 0) or 0) > 0

    @classmethod
    def verifyPlanClaim(self):
        """
        Check the signed plan claim inside the (already opened) user plan data. Returns None when the
        claim is fine, or when this install does not enforce claims (no public key configured, or an
        older PKDevTools without PlanClaim: legacy "a plan data that opens is enough"); otherwise the
        failure name (MISSING, BAD_SIGNATURE, WRONG_USER, EXPIRED). The plan is kept in ``plan``.
        """
        try:
            from PKDevTools.classes import PlanClaim
        except ImportError:  # pragma: no cover
            return None
        if not PlanClaim.publicKey():
            return None
        user = PKUserRegistration()
        token = PKPikey.readClaim(f"{user.userID}", str(user.otp)) if hasattr(PKPikey, "readClaim") else None
        status, claim = PlanClaim.verify(token, user.userID)
        if status == PlanClaim.OK:
            user.plan = claim
            return None
        return status

    @classmethod
    @track_all("PKUserRegistration_login")
    def login(self, trialCount=0):
        try:
            configManager = tools()
            configManager.getConfig(parser)
            PKAnalyticsService().collectMetrics(user=configManager.userID if configManager.userID is not None and len(configManager.userID) > 0 else None, async_mode=True)
            if PKUserRegistration.isTrustedRunner():
                return ValidationResult.Success
        except Exception as e: # pragma: no cover
            PKAnalyticsService().track_error(error_type="UserLoginError", error_message=str(e), context="PKUserRegistration.login:ValidationResult.BadUserID")
            return ValidationResult.BadUserID
        ConsoleUtility.PKConsoleTools.clearScreen(userArgs=None, clearAlways=True, forceTop=True)
        if configManager.userID is not None and len(configManager.userID) > 0:
            PKUserRegistration.populateSavedUserCreds()
            if PKUserRegistration.validateToken()[0]:
                if PKUserRegistration.sessionValidated():
                    return ValidationResult.Trial if PKUserRegistration().trialMode else ValidationResult.Success
            else:
                PKUserRegistration.resetSavedUserCreds()
        if trialCount >= 1:
            return PKUserRegistration.presentTrialOptions()

        is_subscription_enabled = bool(int(PKEnvironment().SUBSCRIPTION_ENABLED))
        premiumHelpText = f"\n[+] {colorText.FAIL}PKScreener does offer certain premium/paid features!{colorText.END}" if is_subscription_enabled else ""
        OutputControls().printOutput(f"[+] {colorText.GREEN}PKScreener will always remain free and open source!{colorText.END}{premiumHelpText}\n[+] {colorText.GREEN}Please use {colorText.END}{colorText.WARN}@nse_pkscreener_bot{colorText.END}{colorText.GREEN} in telegram app on \n    your mobile phone to request your {colorText.END}{colorText.WARN}userID{colorText.END}{colorText.GREEN} and {colorText.END}{colorText.WARN}OTP{colorText.END}{colorText.GREEN} to login:\n{colorText.END}")
        username = None
        if configManager.userID is not None and len(configManager.userID) >= 1:
            username = OutputControls().takeUserInput(f"[+] Your UserID from telegram: (Default: {colorText.GREEN}{configManager.userID}{colorText.END}): ",enableUserInput=True) or configManager.userID
        else:
            username = OutputControls().takeUserInput(f"[+] {colorText.GREEN}Your UserID from telegram: {colorText.END}",enableUserInput=True)
        if username is None or not username or len(username.strip()) <= 0:
            OutputControls().printOutput(f"{colorText.WARN}[+] We urge you to register on telegram (/OTP on @nse_pkscreener_bot) and then login to use PKScreener!{colorText.END}\n")
            OutputControls().printOutput(f"{colorText.FAIL}[+] Invalid userID!{colorText.END}\n{colorText.WARN}[+] Maybe try entering the {colorText.END}{colorText.GREEN}UserID{colorText.END}{colorText.WARN} instead of username?{colorText.END}\n[+] {colorText.WARN}If you have purchased a subscription and are still not able to login, please reach out to {colorText.END}{colorText.GREEN}@ItsOnlyPK{colorText.END} {colorText.WARN}on Telegram!{colorText.END}\n[+] {colorText.FAIL}Please try again or press Ctrl+C to exit!{colorText.END}")
            return PKUserRegistration.presentTrialOptions()
        otp = OutputControls().takeUserInput(f"[+] {colorText.WARN}OTP received on telegram from {colorText.END}{colorText.GREEN}@nse_pkscreener_bot (Use command /otp to get OTP): {colorText.END}",enableUserInput=True) or configManager.otp
        otp = str(otp).strip() if otp is not None and otp is not False else otp
        username = username.strip() if isinstance(username, str) else username
        try:
            from PKDevTools.classes.PKDataCrypto import PKDataCrypto
            invalidOTP = not PKDataCrypto.isValidOTPFormat(otp)
        except KeyboardInterrupt: # pragma: no cover
            raise KeyboardInterrupt
        except Exception as e: # pragma: no cover
            default_logger().debug(e, exc_info=True)
            invalidOTP = not (otp and len(str(otp).strip()) >= 6)
        if otp is None or len(str(otp)) <= 0:
            OutputControls().printOutput(f"{colorText.WARN}[+] We urge you to register on telegram (/OTP on @nse_pkscreener_bot) and then login to use PKScreener!{colorText.END}\n")
            OutputControls().printOutput(f"{colorText.FAIL}[+] Invalid userID/OTP!{colorText.END}\n{colorText.WARN}[+] Maybe try entering the {colorText.END}{colorText.GREEN}UserID{colorText.END}{colorText.WARN} instead of username?{colorText.END}\n[+] {colorText.WARN}If you have purchased a subscription and are still not able to login, please reach out to {colorText.END}{colorText.GREEN}@ItsOnlyPK{colorText.END} {colorText.WARN}on Telegram!{colorText.END}\n[+] {colorText.FAIL}Please try again or press Ctrl+C to exit!{colorText.END}")
            return PKUserRegistration.presentTrialOptions()
    
        if invalidOTP:
            OutputControls().printOutput(f"{colorText.WARN}[+] Please enter a valid OTP!{colorText.END}\n[+] {colorText.FAIL}Please try again or press Ctrl+C to exit!{colorText.END}")
            sleep(3)
            return PKUserRegistration.login()
        try:
            userUsedUserID = False
            try:
                usernameInt = int(username)
                userUsedUserID = True
            except: # pragma: no cover
                userUsedUserID = False
                pass
            if userUsedUserID:
                from pkscreener.classes import tui
                with tui.progress("login"):
                    OutputControls().printOutput(f"{colorText.GREEN}[+] Please wait!{colorText.END}\n[+] {colorText.WARN}Validating the OTP. You can press Ctrl+C to exit!{colorText.END}")
                PKUserRegistration().userID = usernameInt
                PKUserRegistration().otp = otp
                PKUserRegistration.savedUserCreds()
                if trialCount == 1:
                    # For some reason, at times, the first validation attempt 
                    # after entering correct credentials fails due to some 
                    # caching issue. So we can add a retry with some 
                    # delay before it is marked as failed.
                    sleep(10)
                validationResult,validationReason = PKUserRegistration.validateToken()
                if not validationResult and validationReason == ValidationResult.UserDoesNotExist:
                    OutputControls().printOutput(f"{colorText.FAIL}[+] Server busy!{colorText.END}\n{colorText.WARN}[+] Maybe try entering the {colorText.END}{colorText.GREEN}UserID{colorText.END} and {colorText.GREEN}OTP{colorText.END} after a few seconds!\n[+] {colorText.WARN}If you have purchased a subscription and are still not able to login, please reach out to {colorText.END}{colorText.GREEN}@ItsOnlyPK{colorText.END} {colorText.WARN}on Telegram!{colorText.END}\n[+] {colorText.FAIL}Please try again or press Ctrl+C to exit!{colorText.END}")
                    sleep(5)
                    return PKUserRegistration.login(trialCount=trialCount+1)
                if not validationResult and validationReason == ValidationResult.BadUserID:
                    PKUserRegistration.resetSavedUserCreds()
                    OutputControls().printOutput(f"{colorText.FAIL}[+] Invalid userID!{colorText.END}\n{colorText.WARN}[+] Maybe try entering the {colorText.END}{colorText.GREEN}UserID{colorText.END}{colorText.WARN} instead of username?{colorText.END}\n[+] {colorText.WARN}If you have purchased a subscription and are still not able to login, please reach out to {colorText.END}{colorText.GREEN}@ItsOnlyPK{colorText.END} {colorText.WARN}on Telegram!{colorText.END}\n[+] {colorText.FAIL}Please try again or press Ctrl+C to exit!{colorText.END}")
                    return PKUserRegistration.presentTrialOptions()
                if not validationResult and validationReason == ValidationResult.BadOTP:
                    PKUserRegistration.resetSavedUserCreds()
                    OutputControls().printOutput(f"{colorText.FAIL}[+] Invalid OTP!{colorText.END}\n[+] {colorText.GREEN}If you have purchased a subscription and are still not able to login, please reach out to @ItsOnlyPK on Telegram!{colorText.END}\n[+] {colorText.FAIL}Please try again or press Ctrl+C to exit!{colorText.END}")
                    sleep(5)
                    return PKUserRegistration.login(trialCount=trialCount+1)
                if not validationResult and validationReason == ValidationResult.PlanInvalid:
                    PKUserRegistration.resetSavedUserCreds()
                    OutputControls().printOutput(f"{colorText.FAIL}[+] Your login has expired or has invalid plan signature.{colorText.END}\n[+] {colorText.WARN}Please run {colorText.GREEN}/OTP{colorText.WARN} again on @nse_pkscreener_bot (or contact @ItsOnlyPK if it persists).{colorText.END}")
                    sleep(5)
                    return PKUserRegistration.login(trialCount=trialCount+1)
                if validationResult and validationReason == ValidationResult.Success:
                    # Remember the userID for future login
                    configManager.userID = str(PKUserRegistration().userID)
                    configManager.otp = str(PKUserRegistration().otp)
                    configManager.setConfig(parser,default=True,showFileCreatedText=False)
                    ConsoleUtility.PKConsoleTools.clearScreen(userArgs=None, clearAlways=True, forceTop=True)
                    if PKUserRegistration.sessionValidated():
                        return ValidationResult.Trial if PKUserRegistration().trialMode else ValidationResult.Success
                    else:
                        return PKUserRegistration.login(trialCount=0)
        except KeyboardInterrupt: # pragma: no cover
            raise KeyboardInterrupt
        except Exception as e: # pragma: n`o cover
            default_logger().debug(e, exc_info=True)
            pass
        PKUserRegistration.resetSavedUserCreds()
        OutputControls().printOutput(f"{colorText.WARN}[+] Invalid userID or OTP!{colorText.END}\n{colorText.GREEN}[+] May be try entering the {'UserID instead of username?' if userUsedUserID else 'Username instead of userID?'} {colorText.END}\n[+] {colorText.FAIL}Please try again or press Ctrl+C to exit!{colorText.END}")
        sleep(3)
        return PKUserRegistration.login(trialCount=trialCount+1)

    @classmethod
    def presentTrialOptions(cls):
        m = menus()
        multilineOutputEnabled = OutputControls().enableMultipleLineOutput
        OutputControls().enableMultipleLineOutput = True
        m.renderUserType()
        userTypeOption = OutputControls().takeUserInput(
            colorText.FAIL + "  [+] Select option: ", enableUserInput=True, defaultInput="1"
        )
        OutputControls().enableMultipleLineOutput = multilineOutputEnabled
        is_subscription_enabled = bool(int(PKEnvironment().SUBSCRIPTION_ENABLED))
        if str(userTypeOption).upper() in ["1"]:
            # When SUBSCRIPTION_ENABLED is unset/0, option "1" is "Enjoy the Premium trial in Limited Mode!"
            PKUserRegistration().trialMode = not is_subscription_enabled
            PKUserRegistration.resetSavedUserCreds()
            return PKUserRegistration.login(trialCount=0)
        elif str(userTypeOption).upper() in ["2"]:
            PKUserRegistration().trialMode = True
            PKUserRegistration.resetSavedUserCreds()
            return PKUserRegistration.login(trialCount=0)
        sys.exit(0)
    