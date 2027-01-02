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
import argparse
import os
import datetime
import requests
import sys
import pytz
from time import sleep

from PKDevTools.classes.Committer import Committer
from PKDevTools.classes.UserSubscriptions import PKUserSusbscriptions,PKSubscriptionModel
from PKDevTools.classes.DBManager import DBManager
from PKDevTools.classes import Archiver
from PKDevTools.classes.PKDateUtilities import PKDateUtilities
from PKNSETools.PKNSEStockDataFetcher import nseStockDataFetcher

import importlib.util


def _loadOTPMetadata():
    """Load pkscreener/classes/OTPMetadata.py straight from its path (stdlib only, no package install)."""
    root = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    path = os.path.join(root, "pkscreener", "classes", "OTPMetadata.py")
    spec = importlib.util.spec_from_file_location("OTPMetadata", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.__file__ = path
    return module


otpMeta = _loadOTPMetadata()


def _loadOTPKeyRefresh():
    """Load pkscreener/classes/OTPKeyRefresh.py from its path; None when this checkout does not have it yet."""
    try:
        root = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
        path = os.path.join(root, "pkscreener", "classes", "OTPKeyRefresh.py")
        if not os.path.exists(path):
            return None
        spec = importlib.util.spec_from_file_location("OTPKeyRefresh", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception as e:
        print(f"OTPKeyRefresh unavailable ({e}); OTP PDFs will not be refreshed for new data keys in this run")
        return None


otpKeyRefresh = _loadOTPKeyRefresh()

MORNING_ALERT_HOUR = 9
MORNING_ALERT_MINUTE = 13

argParser = argparse.ArgumentParser()
required = False

argParser.add_argument(
    "--branchname",
    help="branch name for check-in, check-out",
    required=required,
)
argParser.add_argument(
    "--resetscanners",
    action="store_true",
    help="Triggers daily scanner jobs reset",
    required=required,
)
argParser.add_argument(
    "--updatesubscriptions",
    action="store_true",
    help="Triggers subscription update",
    required=required,
)
argParser.add_argument(
    "--addsubscription",
    action="store_true",
    help="Triggers subscription update for a user",
    required=required,
)
argParser.add_argument(
    "--removesubscription",
    action="store_true",
    help="Triggers subscription update for a user",
    required=required,
)
argParser.add_argument(
    "--subscriptionvalue",
    help="Subscription value for the user",
    required=required,
)
argParser.add_argument(
    "--triggeralertscanners",
    action="store_true",
    help="Triggers alert scanner jobs for all users",
    required=required,
)
argParser.add_argument(
    "--userid",
    help="Telegram userID for a user",
    required=required,
)
argParser.add_argument(
    "--refreshkeys",
    action="store_true",
    help="Republish (same OTP) every still-valid OTP PDF that lacks today's data keys / key ring",
    required=required,
)
argsv = argParser.parse_known_args()
args = argsv[0]

def aset_output(name, value):
    if "GITHUB_OUTPUT" in os.environ.keys():
        with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
            print(f"{name}={value}", file=fh)
try:
    if __name__ == '__main__':
        nse = nseStockDataFetcher()
        marketStatusFromNSE = ""
        willTradeOnDate = False
        wasTradedToday = False
        today = PKDateUtilities.currentDateTime().strftime("%Y-%m-%d")
        marketStatus, _ ,tradeDate = nse.capitalMarketStatus()
        try:
            from PKDevTools.classes.NSEMarketStatus import NSEMarketStatus
            import multiprocessing
            NSEMarketStatus(multiprocessing.Manager().dict(),None).startMarketMonitor()
            sleep(10)
            marketStatusFromNSE = NSEMarketStatus({},None).status
            willTradeOnDate = PKDateUtilities.willNextTradeOnDate()
            wasTradedToday = PKDateUtilities.wasTradedOn()
        except Exception as e: # pragma: no cover
            print(e)
            pass
        aset_output("MARKET_STATUS", marketStatus)
        aset_output("MARKET_TRADED_TODAY", "1" if (today in [tradeDate] or willTradeOnDate or wasTradedToday) else "0")
except:
    marketStatus ,tradeDate = None,None
    pass

def shouldRunWorkflow():
    return (marketStatus == "Open" or marketStatusFromNSE == "Open") or (today in [tradeDate] or willTradeOnDate or wasTradedToday) or (not PKDateUtilities.isTodayHoliday()[0] and PKDateUtilities.isTradingWeekday()) or args.force

if __name__ == '__main__':
    def scanOutputDirectory(backtest=False):
        dirName = 'actions-data-scan' if not backtest else "Backtest-Reports"
        outputFolder = os.path.join(os.getcwd(),dirName)
        if not os.path.isdir(outputFolder):
            print("This must be run with actions-data-download or gh-pages branch checked-out")
            print("Creating actions-data-scan directory now...")
            os.makedirs(os.path.dirname(os.path.join(os.getcwd(),f"{dirName}{os.sep}")), exist_ok=True)
        return outputFolder

    def getFormattedChoices(options):
        selectedChoice = options.split(":")
        choices = ""
        for choice in selectedChoice:
            if len(choice) > 0 and choice != 'D':
                if len(choices) > 0:
                    choices = f"{choices}_"
                choices = f"{choices}{choice}"
        if choices.endswith("_"):
            choices = choices[:-1]
        return choices

    def scanChoices(options, backtest=False):
        choices = getFormattedChoices(options).replace("B:30","X").replace("B_30","X").replace("B","X").replace("G","X")
        return choices if not backtest else choices.replace("X","B")

    def tryCommitOutcomes(options,pathSpec=None,delete=False):
        choices = scanChoices(options)
        if delete:
            choices =f"Cleanup-{choices}"
        if pathSpec is None:
            scanResultFilesPath = f"{os.path.join(scanOutputDirectory(),choices)}_*.txt"
        else:
            scanResultFilesPath = pathSpec
            if delete:
                scanResultFilesPath = f"-A '{scanResultFilesPath}'"

        if args.branchname is not None:
            Committer.commitTempOutcomes(addPath=scanResultFilesPath,commitMessage=f"[Temp-Commit-{choices}]",branchName=args.branchname, showStatus=True)

    def run_workflow(workflow_name, postdata, option=""):
        owner = os.popen('git ls-remote --get-url origin | cut -d/ -f4').read().replace("\n","")
        repo = os.popen('git ls-remote --get-url origin | cut -d/ -f5').read().replace(".git","").replace("\n","")
        ghp_token = ""
        # from PKDevTools.classes.Environment import PKEnvironment
        # _, _, _, ghp_token = PKEnvironment().secrets
        
        if "GITHUB_TOKEN" in os.environ.keys():
            ghp_token = os.environ["GITHUB_TOKEN"]
        url = f"https://api.github.com/repos/{owner}/{repo}/actions/workflows/{workflow_name}/dispatches"

        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {ghp_token}",
            "Content-Type": "application/json",
        }
        resp = requests.post(url, data=postdata, headers=headers, timeout=4)
        if resp.status_code == 204:
            print(f"{datetime.datetime.now(pytz.timezone('Asia/Kolkata'))}: Workflow {option} {workflow_name} Triggered!")
        else:
            print(f"{datetime.datetime.now(pytz.timezone('Asia/Kolkata'))}: [{resp.status_code}] Something went wrong while triggering {workflow_name}")
        return resp
    
    def triggerRemoteScanAlertWorkflow(scanOptions, branch):
        cmd_options = scanOptions.replace("_",":")
        if 'ALERT_TRIGGER' in os.environ.keys() and os.environ["ALERT_TRIGGER"] == 'Y':
            alertTrigger = 'Y'
        else:
            alertTrigger = 'N'
        if args.userid is None or len(str(args.userid)) == 0:
            args.userid = ""
        postdata = (
                    '{"ref":"'
                    + branch
                    + '","inputs":{"user":"'
                    + f"{args.userid}"
                    + '","params":"'
                    + f'{cmd_options}'
                    + f'","ref":"{branch}","alertTrigger":"'
                    + f"{alertTrigger}"
                    + '"}}'
                )
        resp = run_workflow("w8-workflow-alert-scan_generic.yml", postdata,cmd_options)
        return resp

    def triggerOneOnOneAlertScanWorkflowActions():
        branch = "main"

        # If the job got triggered before, let's wait until alert time (3 min for job setup, so effectively it will be 9:40am)
        while (PKDateUtilities.currentDateTime() < PKDateUtilities.currentDateTime(simulate=True,hour=MORNING_ALERT_HOUR,minute=MORNING_ALERT_MINUTE)):
            sleep(60) # Wait for alert time

        if "ALERT_TRIGGER" not in os.environ.keys():
            try:
                os.remove(os.path.join(os.getcwd(),".env.dev"))
            except:
                pass
            try:
                os.remove(os.path.join(os.getcwd(),f"pkscreener{os.sep}.env.dev"))
            except:
                pass
        dbManager = DBManager()
        scannerJobs = dbManager.scannerJobsWithActiveUsers()
        timestamp = int(PKDateUtilities.currentDateTimestamp())
        for scannerJob in scannerJobs:
            print(f"Launching {scannerJob.scannerId}")
            options = f'--triggertimestamp {timestamp} --systemlaunched -a Y -m {scannerJob.scannerId.replace("_",":")}'
            resp = triggerRemoteScanAlertWorkflow(options, branch)
            if resp.status_code == 204:
                sleep(5)
            else:
                break
        print(f"All scanner jobs launched!")

    def resetUserScannnerAlertJobs():
        if (marketStatus == "Closed" or marketStatusFromNSE == "Closed") and (today in [tradeDate]):
            dbManager = DBManager()
            dbManager.resetScannerJobs()

    def metadataPath():
        return os.path.join(Archiver.get_user_data_dir(), otpMeta.METADATA_FILE)

    def pdfOpensWith(userid, otp):
        """True if <userid>.pdf already exists and its password is this OTP (never deletes anything)."""
        try:
            import pikepdf
            from PKDevTools.classes.Pikey import PKPikey
            path = PKPikey.savedFilePath(str(userid))
            if not os.path.exists(path):
                return False
            with pikepdf.Pdf.open(path, password=str(otp)):
                return True
        except BaseException:
            return False

    def pdfHasClaim(userid, otp):
        """True if <userid>.pdf (opened with this OTP) carries a signed plan claim."""
        try:
            from PKDevTools.classes.Pikey import PKPikey
            return bool(PKPikey.readClaim(str(userid), str(otp)))
        except BaseException:
            return False

    def pdfHasCurrentDataKeys(userid, otp, expectedBase, expectedPaid, expectedRing=None):
        """True if <userid>.pdf already carries the current daily data keys (and the whole key ring)."""
        if not expectedBase and not expectedPaid:
            return True
        try:
            from PKDevTools.classes.Pikey import PKPikey
            base_k, paid_k = PKPikey.readDataKeys(str(userid), str(otp))
            if expectedRing and dict(PKPikey.readPaidKeyring(str(userid), str(otp)) or {}) != dict(expectedRing):
                return False
            return base_k == expectedBase and paid_k == expectedPaid
        except BaseException:
            return False

    def dbUsersOrNone(dbManager):
        """The users, or None when the database cannot be read (an empty answer is treated as down)."""
        try:
            users = dbManager.getUsers()
        except BaseException as e:
            print(f"Could not read users: {e}")
            return None
        return users if users else None

    def userRow(user):
        validity = str(user.otpvaliduntil or "").strip()
        return {"userid": str(user.userid), "model": str(user.subscriptionmodel or "0"),
                "plan_valid_until": validity if len(validity) > 1 else ""}

    def commitOTPFiles(options, delete):
        """Commit the PDFs and the metadata; git merges concurrent metadata changes with the merge driver."""
        otpMeta.ensure_git_merge_driver(os.getcwd(), otpMeta.__file__)
        tryCommitOutcomes(options=options, pathSpec=f"{os.path.join(Archiver.get_user_data_dir(),'*.pdf')}", delete=delete)
        tryCommitOutcomes(options=f"{options}-metadata", pathSpec=metadataPath(), delete=False)

    def triggerSubscriptionsUpdate():
        """Keep every user's OTP/PDF for as long as otp_metadata.json says it is valid.

        Only users whose record is missing/lapsed (or whose plan changed) get a new OTP and PDF.
        Paid users whose plan has ended are expired; with the database down no PDF is touched and
        the records are extended by the window of their plan instead.
        """
        now = otpMeta.now_utc()
        doc = otpMeta.load(metadataPath())
        dbManager = DBManager()
        # Renew due auto-renewing plans and charge credits days BEFORE checking expirations. This job runs
        # every hour of every day, so it is also the backup for a bot that is down at the open. It is safe
        # because DBManager never charges on a weekend or NSE holiday (nse-holidays.json) and charges each
        # day exactly once. The bot still tells the user when it is the one that renews.
        try:
            if hasattr(dbManager, "restoreStandingSubscriptions"):
                outcome = dbManager.restoreStandingSubscriptions(charge=True)
                if outcome.get("failed"):
                    print(f"Could not renew yet (will retry on the next run): {outcome['failed']}")
        except Exception as renew_err:
            print(f"Auto-renewal check skipped: {renew_err}")
        users = dbUsersOrNone(dbManager)
        dailyKeys = dbManager.getDataKeys() if users is not None else None
        rows = [userRow(u) for u in users] if users else []
        needClaim = otpMeta.claims_enforced()
        doc, actions = otpMeta.reconcile(rows, doc, db_up=users is not None, now=now, need_claim=needClaim)
        if users is None:
            print("Database unavailable: treating otp_metadata.json as the source of truth and extending OTP windows.")
        byId = {str(u.userid): u for u in (users or [])}
        for uid, action, model, planEnd in actions:
            user = byId.get(uid)
            if action == otpMeta.EXPIRE:
                from PKDevTools.classes.Pikey import PKPikey
                PKPikey.removeSavedFile(uid)
                if user is not None and otpMeta.is_paid_model(model):
                    # the plan is over: let PKDevTools downgrade the user in the database as well
                    PKUserSusbscriptions.updateUserSubscription(user, dbManager)
                print(f"OTP expired for user {uid}; PDF removed")
            elif action == otpMeta.ISSUE and user is not None:
                if not planEnd:
                    planEnd = otpMeta.default_plan_end(model, now)
                    user.otpvaliduntil = planEnd
                claim = PKUserSusbscriptions.claimFor(user, dbManager)
                if needClaim and not claim:
                    print(f"No signed plan claim for user {uid} (is PK_PLAN_SIGNING_KEY set?); "
                          "leaving the PDF as it is and retrying on the next run")
                    continue
                expectedBase = (dailyKeys or {}).get("baseKey")
                expectedPaid = (dailyKeys or {}).get("paidKey") if otpMeta.is_paid_model(model) else None
                expectedRing = keyringFor(dbManager, model)
                if (pdfOpensWith(uid, user.lastotp)
                        and (not needClaim or pdfHasClaim(uid, user.lastotp))
                        and pdfHasCurrentDataKeys(uid, user.lastotp, expectedBase, expectedPaid, expectedRing)):
                    print(f"Adopted the existing OTP/PDF of user {uid}")     # no rotation needed
                elif pdfOpensWith(uid, user.lastotp):
                    # Rebuild with the SAME OTP to attach/refresh claim and daily data keys
                    if not PKPikey_create(uid, user.lastotp, claim, expectedBase, expectedPaid, expectedRing, model=model):
                        print(f"Could not republish the PDF of user {uid}; will retry on the next run")
                        continue
                    print(f"Republished the PDF of user {uid} with updated claim/data keys (same OTP)")
                else:
                    created, otp = dbManager.refreshOTPForUser(user)
                    if not created or not PKPikey_create(uid, otp, claim, expectedBase, expectedPaid, expectedRing, model=model):
                        print(f"Could not issue OTP for user {uid}; will retry on the next run")
                        continue
                doc = otpMeta.upsert(doc, uid, otpMeta.make_entry(model, planEnd, now, claim=bool(claim)))
                print(f"OTP valid until {doc['users'][uid]['otp_valid_until']} for user {uid}")
        if users is not None:
            # Users that were KEPT (valid OTP, same plan) are not in `actions`, so a new day key would
            # never reach them until their OTP window ends. Refresh their PDFs here (same OTP).
            refreshKeyringPDFs(dbManager, doc, users, now)
        otpMeta.save(doc, metadataPath())
        commitOTPFiles("UpdateSubscriptions", delete=True)

    def PKPikey_create(uid, otp, claim=None, baseDataKey=None, paidDataKey=None, paidKeyring=None, *, model):
        """Create a plan PDF, but only if it carries what its plan needs and reads back correctly.

        Paid PDFs need the paid key and the 90-day ring; free PDFs are unchanged. Returns True only
        when the PDF was written and verified, so the caller commits nothing otherwise."""
        from PKDevTools.classes.Pikey import PKPikey
        if otpKeyRefresh is None:
            if otpMeta.is_paid_model(model):
                print(f"Not publishing the PDF of user {uid}: key-check module unavailable. Retrying on the next run.")
                return False
        else:
            problem = otpKeyRefresh.paid_keys_problem(model, baseDataKey, paidDataKey, paidKeyring)
            if problem:
                print(f"Not publishing the PDF of user {uid}: {problem}. Retrying on the next run.")
                return False
        kwargs = {}
        if claim:
            kwargs["claim"] = claim
        if baseDataKey:
            kwargs["baseDataKey"] = baseDataKey
        if paidDataKey:
            kwargs["paidDataKey"] = paidDataKey
        if paidKeyring and paidDataKey:
            # A rebuilt PDF must keep the 90-day key ring, or historical intraday analysis stops working.
            kwargs["paidKeyring"] = paidKeyring
        try:
            created = PKPikey.createFile(str(uid), str(otp), "PKScreener", **kwargs)
        except TypeError:       # older PKDevTools without key-ring support
            kwargs.pop("paidKeyring", None)
            created = PKPikey.createFile(str(uid), str(otp), "PKScreener", **kwargs)
        if not created or otpKeyRefresh is None:
            return bool(created)
        # Read back with the OTP: a PDF that does not carry what was written is removed, never committed.
        found_base, found_paid = PKPikey.readDataKeys(str(uid), str(otp))
        found_ring = (PKPikey.readPaidKeyring(str(uid), str(otp)) if hasattr(PKPikey, "readPaidKeyring") else {}) or {}
        reason = otpKeyRefresh.verify_created(model, (baseDataKey, paidDataKey, paidKeyring), (found_base, found_paid, found_ring))
        if reason:
            PKPikey.removeSavedFile(str(uid))
            print(f"Not publishing the PDF of user {uid}: {reason}. Retrying on the next run.")
            return False
        return True

    def keyringFor(dbManager, model):
        """{keyDate: paidKey} for the last 90 days; paid plans only (free plans never get paid keys)."""
        try:
            return (dbManager.getRecentPaidKeys() or {}) if otpMeta.is_paid_model(model) else {}
        except BaseException as e:
            print(f"Could not read the paid key ring: {e}")
            return {}

    def refreshKeyringPDFs(dbManager, doc, users, now):
        """Give every still-valid OTP PDF today's data keys + the 90-day ring, keeping its OTP.

        Runs on every Sub Data update and on its own (``--refreshkeys``) the moment a new day key is
        created, so users of the console app can open the newest data straight away.  Returns the
        list of refreshed user ids."""
        if otpKeyRefresh is None or not users:
            return []
        from PKDevTools.classes.Pikey import PKPikey
        latest = dbManager.getDataKeys() or {}
        byId = {str(u.userid): u for u in users}
        needClaim = otpMeta.claims_enforced()

        def expected_keys(model):
            paid = otpMeta.is_paid_model(model)
            return latest.get("baseKey"), (latest.get("paidKey") if paid else None), keyringFor(dbManager, model)

        def read_keys(uid, otp):
            if not pdfOpensWith(uid, otp):
                return None
            base_k, paid_k = PKPikey.readDataKeys(str(uid), str(otp))
            ring = {}
            if hasattr(PKPikey, "readPaidKeyring"):
                ring = PKPikey.readPaidKeyring(str(uid), str(otp)) or {}
            return base_k, paid_k, ring

        def republish(uid, otp, model, planEnd):
            user = byId.get(str(uid))
            claim = PKUserSusbscriptions.claimFor(user, dbManager) if user is not None else None
            if needClaim and not claim:
                print(f"No signed plan claim for user {uid}; not refreshing its PDF")
                return False
            base_k, paid_k, ring = expected_keys(model)
            return PKPikey_create(uid, otp, claim, base_k, paid_k, ring, model=model)

        rows = [dict(userRow(u), otp=getattr(u, "lastotp", None)) for u in users]
        stats = otpKeyRefresh.refresh_stale_pdfs(
            doc, rows, now, {"expected_keys": expected_keys, "read_keys": read_keys, "republish": republish})
        print(f"Data-key refresh: refreshed={len(stats['refreshed'])} current={len(stats['current'])} "
              f"skipped={len(stats['skipped'])} failed={len(stats['failed'])}")
        for uid in stats["refreshed"]:
            print(f"Republished the PDF of user {uid} with the new data keys (same OTP)")
        for uid in stats["failed"]:
            print(f"Could not refresh the PDF of user {uid}; will retry on the next run")
        for uid in stats["skipped"]:
            print(f"Skipped the PDF of user {uid}: {stats.get('reasons', {}).get(uid, 'unknown reason')}")
        return stats["refreshed"]

    def triggerRefreshKeys():
        """Only refresh the data keys inside valid OTP PDFs (fast path, dispatched when a day key changes)."""
        now = otpMeta.now_utc()
        doc = otpMeta.load(metadataPath())
        dbManager = DBManager()
        users = dbUsersOrNone(dbManager)
        if users is None:
            print("Database unavailable: cannot read the data keys or OTPs; nothing refreshed")
            return
        if refreshKeyringPDFs(dbManager, doc, users, now):
            commitOTPFiles("RefreshKeys", delete=False)

    def recordUserInMetadata(userid, remove=False):
        """Reflect an explicit add/remove of a subscription in otp_metadata.json."""
        now = otpMeta.now_utc()
        doc = otpMeta.load(metadataPath())
        entry = otpMeta.get_entry(doc, userid)
        if remove:
            if entry is not None:
                doc = otpMeta.upsert(doc, userid, otpMeta.expire_entry(entry, now))
        else:
            users = DBManager().getUserByID(userID=int(userid))
            if users:
                row = userRow(users[0])
                doc = otpMeta.upsert(doc, userid, otpMeta.make_entry(row["model"], row["plan_valid_until"], now))   # claim unknown here: the hourly run republishes if needed
        otpMeta.save(doc, metadataPath())

    def triggerAddSubscription():
        sub_val = int(float(args.subscriptionvalue))
        PKUserSusbscriptions.updateSubscription(
            userID=args.userid,
            subscription=PKUserSusbscriptions.subscriptionModelFromValue(sub_val),
            subValue=sub_val,
        )
        # Immediately rebuild the user's PDF with signed PlanClaim + today's Base & Paid DEKs
        # so local console upgrades take effect without waiting for the hourly workflow.
        dbManager = DBManager()
        users = dbManager.getUserByID(userID=int(args.userid))
        dailyKeys = dbManager.getDataKeys() or {}
        if users:
            user = users[0]
            claim = PKUserSusbscriptions.claimFor(user, dbManager)
            if user.lastotp:
                PKPikey_create(
                    str(user.userid),
                    user.lastotp,
                    claim=claim,
                    baseDataKey=dailyKeys.get("baseKey"),
                    paidDataKey=dailyKeys.get("paidKey"),
                    paidKeyring=keyringFor(dbManager, userRow(user)["model"]),
                    model=userRow(user)["model"],
                )
            now = otpMeta.now_utc()
            doc = otpMeta.load(metadataPath())
            row = userRow(user)
            doc = otpMeta.upsert(
                doc,
                str(user.userid),
                otpMeta.make_entry(row["model"], row["plan_valid_until"], now, claim=bool(claim)),
            )
            otpMeta.save(doc, metadataPath())
        else:
            recordUserInMetadata(args.userid)
        commitOTPFiles(f"AddSubscriptionFor-{args.userid}", delete=False)
        print("Added Sub Data")

    def triggerRemoveSubscription():
        print("Removing Sub data now")
        PKUserSusbscriptions.updateSubscription(userID=args.userid,subscription=PKSubscriptionModel.No_Subscription)
        recordUserInMetadata(args.userid, remove=True)
        commitOTPFiles(f"RemoveSubscriptionFor-{args.userid}", delete=True)
        print("Removed Sub Data")

    if args.refreshkeys:
        triggerRefreshKeys()
    if args.updatesubscriptions:
        triggerSubscriptionsUpdate()
    if args.addsubscription:
        triggerAddSubscription()
    if args.removesubscription:
        triggerRemoveSubscription()
    if args.resetscanners:
        resetUserScannnerAlertJobs()
    if args.triggeralertscanners:
        triggerOneOnOneAlertScanWorkflowActions()

    print(f"{datetime.datetime.now(pytz.timezone('Asia/Kolkata'))}: All done!")
    sys.exit(0)
