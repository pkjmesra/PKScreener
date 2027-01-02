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

"""
# pylint: disable=unused-argument, wrong-import-position
# This program is dedicated to the public domain under the CC0 license.

"""
Simple inline keyboard bot with multiple CallbackQueryHandlers.

This Bot uses the Application class to handle the bot.
First, a few callback functions are defined as callback query handler. Then, those functions are
passed to the Application and registered at their respective places.
Then, the bot is started and runs until we press Ctrl-C on the command line.
Usage:
Example of a bot that uses inline keyboard that has multiple CallbackQueryHandlers arranged in a
ConversationHandler.
Send /start to initiate the conversation.
Press Ctrl-C on the command line to stop the bot.
"""
# pylint: disable=unused-argument, wrong-import-position
# This program is dedicated to the public domain under the CC0 license.

import os
import html
import json
import logging
import re
import sys
import tempfile
import threading
import traceback
from datetime import datetime, time as dt_time
from time import sleep, time
import threading
import pytz
import telegram
import requests

# =============================================================================
# MOCK PKG_RESOURCES FOR APSCHEDULER COMPATIBILITY
# =============================================================================
"""
This mock is required because PyInstaller builds sometimes miss pkg_resources,
which apscheduler needs for entry point discovery. This mock provides all
necessary functions and classes that apscheduler imports from pkg_resources.
"""
import sys
from types import ModuleType

try:
    import pkg_resources
    # If it exists, we're good
    pass
except ImportError:
    # Create a comprehensive mock pkg_resources module
    mock_pkg_resources = ModuleType('pkg_resources')
    
    class DistributionNotFound(Exception):
        """Mock DistributionNotFound exception."""
        pass
    
    class Distribution:
        """Mock Distribution class."""
        version = "0.0.0"
        project_name = "mock"
        location = "/mock/location"
        key = "mock"
        
        def __init__(self, *args, **kwargs):
            pass
        
        def get_entry_map(self, *args, **kwargs):
            return {}
        
        def get_entry_info(self, *args, **kwargs):
            return None
    
    class EntryPoint:
        """Mock EntryPoint class."""
        def __init__(self, name, module_name, attrs=(), extras=(), dist=None):
            self.name = name
            self.module_name = module_name
            self.attrs = attrs
            self.extras = extras
            self.dist = dist
            self.key = name
            
        def load(self):
            """Mock load method."""
            return None
        
        def resolve(self):
            """Mock resolve method."""
            return None
        
        def require(self):
            """Mock require method."""
            pass
    
    def get_distribution(*args, **kwargs):
        """Mock get_distribution function."""
        return Distribution()
    
    def require(*args, **kwargs):
        """Mock require function."""
        return [Distribution()]
    
    def iter_entry_points(group, name=None):
        """Mock iter_entry_points function - what apscheduler needs."""
        return []
    
    def entry_points():
        """Mock entry_points function."""
        return {}
    
    def get_entry_info(dist, group, name):
        """Mock get_entry_info function."""
        return None
    
    def get_entry_map(dist, group=None):
        """Mock get_entry_map function."""
        return {}
    
    def resource_filename(package_or_requirement, resource_name):
        """Mock resource_filename function."""
        return "/mock/filename"
    
    def resource_string(package_or_requirement, resource_name):
        """Mock resource_string function."""
        return b""
    
    def resource_stream(package_or_requirement, resource_name):
        """Mock resource_stream function."""
        import io
        return io.BytesIO()
    
    def resource_exists(package_or_requirement, resource_name):
        """Mock resource_exists function."""
        return True
    
    def resource_isdir(package_or_requirement, resource_name):
        """Mock resource_isdir function."""
        return False
    
    def resource_listdir(package_or_requirement, resource_name):
        """Mock resource_listdir function."""
        return []
    
    def cleanup_resources(*args, **kwargs):
        """Mock cleanup_resources function."""
        pass
    
    def get_provider(package_or_requirement):
        """Mock get_provider function."""
        return None
    
    def working_set():
        """Mock working_set function."""
        return []
    
    def find_distributions(*args, **kwargs):
        """Mock find_distributions function."""
        return []
    
    def get_platform():
        """Mock get_platform function."""
        return sys.platform
    
    def load_entry_point(dist, group, name):
        """Mock load_entry_point function."""
        return None
    
    def get_build_platform():
        """Mock get_build_platform function."""
        return sys.platform
    
    def declare_namespace(name):
        """Mock declare_namespace function."""
        pass
    
    def fixup_namespace_packages(path):
        """Mock fixup_namespace_packages function."""
        pass
    
    # Add all the functions to the mock module
    mock_pkg_resources.DistributionNotFound = DistributionNotFound
    mock_pkg_resources.Distribution = Distribution
    mock_pkg_resources.EntryPoint = EntryPoint
    mock_pkg_resources.get_distribution = get_distribution
    mock_pkg_resources.require = require
    mock_pkg_resources.iter_entry_points = iter_entry_points
    mock_pkg_resources.entry_points = entry_points
    mock_pkg_resources.get_entry_info = get_entry_info
    mock_pkg_resources.get_entry_map = get_entry_map
    mock_pkg_resources.resource_filename = resource_filename
    mock_pkg_resources.resource_string = resource_string
    mock_pkg_resources.resource_stream = resource_stream
    mock_pkg_resources.resource_exists = resource_exists
    mock_pkg_resources.resource_isdir = resource_isdir
    mock_pkg_resources.resource_listdir = resource_listdir
    mock_pkg_resources.cleanup_resources = cleanup_resources
    mock_pkg_resources.get_provider = get_provider
    mock_pkg_resources.working_set = working_set
    mock_pkg_resources.find_distributions = find_distributions
    mock_pkg_resources.get_platform = get_platform
    mock_pkg_resources.load_entry_point = load_entry_point
    mock_pkg_resources.get_build_platform = get_build_platform
    mock_pkg_resources.declare_namespace = declare_namespace
    mock_pkg_resources.fixup_namespace_packages = fixup_namespace_packages
    mock_pkg_resources.__version__ = "0.0.0-mock"
    
    # Insert the mock into sys.modules
    sys.modules['pkg_resources'] = mock_pkg_resources
    
    # Also mock pkg_resources.py2_warn if needed
    mock_py2_warn = ModuleType('pkg_resources.py2_warn')
    sys.modules['pkg_resources.py2_warn'] = mock_py2_warn
    
    import warnings
    warnings.warn("pkg_resources not found, using comprehensive mock for apscheduler compatibility")

# =============================================================================
# END OF MOCK
# =============================================================================

try:
    import thread
except ImportError:
    import _thread as thread
from telegram import __version__ as TG_VER
from typing import List, Tuple, Optional
_trigger_thread: Optional[threading.Thread] = None
_trigger_stop_event: Optional[threading.Event] = None

# from telegram.constants import ParseMode

start_time = datetime.now()
MINUTES_2_IN_SECONDS = 120
OWNER_USER = "Itsonlypk"
PROGRESS_RESPONSE_TIMEOUT = 1

def applyDatabaseProvider():
    """
    Pick the database for users/subscriptions from the ``dbProvider`` ini setting
    ("turso", "sqlite", or "auto" = Turso with guarded failover to the encrypted SQLite
    backup). An already-set PK_DB_PROVIDER environment variable wins.
    Must run before the first DBManager() is created.
    """
    try:
        configManager.getConfig(ConfigManager.parser)
        os.environ.setdefault("PK_DB_PROVIDER", str(configManager.dbProvider))
    except Exception as e:  # pragma: no cover
        logger.error(e)
    return os.environ.get("PK_DB_PROVIDER", "turso")


def alertSubscriptionsAvailable(user):
    """Alert subscriptions are offered only if enabled and (in test mode) the user is OWNER_USER."""
    return AlertSubs.subscriptionsAvailableTo(user, OWNER_USER)
APOLOGY_TEXT = "Apologies! The @nse_pkscreener_bot is NOT available for the time being! We are working with our host GitHub and other data source providers to sort out pending invoices and restore the services soon! Thanks for your patience and support! 🙏"

from pkscreener.classes import VERSION
from PKDevTools.classes.Environment import PKEnvironment
from PKDevTools.classes.PKDateUtilities import PKDateUtilities
from PKDevTools.classes.ColorText import colorText
from PKDevTools.classes.MarketHours import MarketHours
from PKDevTools.classes.UserSubscriptions import PKUserSusbscriptions, PKSubscriptionModel
from PKDevTools.classes.GmailReader import PKGmailReader
from pkscreener.classes.MenuOptions import MenuRenderStyle, menu, menus,MAX_MENU_OPTION
from pkscreener.classes.WorkflowManager import run_workflow
import pkscreener.classes.AlertSubscriptions as AlertSubs
import pkscreener.classes.ScanEntitlements as Entitlements
from pkscreener.classes import FreeScanOfTheDay
from pkscreener.classes import TelegramUI
from pkscreener.classes import AdminPanel
from pkscreener.classes.AlertLog import AlertLog
import pkscreener.classes.ConfigManager as ConfigManager
from pkscreener.classes.bot import PaymentProof
from pkscreener.classes.PKAnalytics import PKAnalyticsService, AnalyticsCategory, AnalyticsAction, AnalyticsLabel
from PKDevTools.classes.FunctionTimeouts import ping
from PKDevTools.classes.log import default_logger
try:
    from PKDevTools.classes.DBManager import DBManager
    from PKDevTools.classes.UserSubscriptions import PKUserSusbscriptions
except: # pragma: no cover
    pass

# Global variables
monitor_proc = None
configManager = ConfigManager.tools()
bot_available=True

# try:
#     from telegram import __version_info__
# except ImportError:
#     __version_info__ = (0, 0, 0, 0, 0)  # type: ignore[assignment]

# if __version_info__ < (20, 0, 0, "alpha", 1):
#     raise RuntimeError(
#         f"This example is not compatible with your current PTB version {TG_VER}. To view the "
#         f"{TG_VER} version of this example, "
#         f"visit https://docs.python-telegram-bot.org/en/v{TG_VER}/examples.html"
#     )
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Updater,
    Defaults,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    Filters,
    CallbackContext
)
from PKDevTools.classes.Singleton import SingletonType, SingletonMixin
from PKDevTools.classes.Utils import random_user_agent

class PKLocalCache(SingletonMixin, metaclass=SingletonType):
    def __init__(self):
        super(PKLocalCache, self).__init__()
        self.registeredIDs = []

logger = default_logger()

# # State definitions for top level conversation
# SELECTING_ACTION, ADDING_MEMBER, ADDING_SELF, DESCRIBING_SELF = map(chr, range(4))
# # State definitions for second level conversation
# SELECTING_LEVEL, SELECTING_GENDER = map(chr, range(4, 6))
# # State definitions for descriptions conversation
# SELECTING_FEATURE, TYPING = map(chr, range(6, 8))
# # Meta states
# STOPPING, SHOWING = map(chr, range(8, 10))
# # Shortcut for ConversationHandler.END
# END = ConversationHandler.END
# Stages
START_ROUTES, END_ROUTES = map(chr, range(2)) #range(2)
# Callback data
ONE, TWO, THREE, FOUR = range(4)

m0 = menus()
m1 = menus()
m2 = menus()
m3 = menus()
m4 = menus()
int_timer = None
_updater = None
QR_CODE_PAYMENT_LINK = "upi://pay?pa=PKSCREENER@APL&pn=PKSCREENER&tn=undefined&am=undefined"

# Menu configuration constants
TOP_LEVEL_SCANNER_MENUS = ["X", "B","DV", "P"]
# Main-screen buttons: the scanners plus the Intraday Monitor ("MI_<index>")
TOP_LEVEL_BUTTON_MENUS = TOP_LEVEL_SCANNER_MENUS + ["MI"]
TOP_LEVEL_SCANNER_SKIP_MENUS = ["M", "MI", "S", "F", "G", "C", "T", "D", "I", "E", "U", "L", "Z", "P"]
TOP_LEVEL_MARKUP_SKIP_MENUS = TOP_LEVEL_SCANNER_SKIP_MENUS[:len(TOP_LEVEL_SCANNER_SKIP_MENUS)-1]
TOP_LEVEL_MARKUP_SKIP_MENUS.extend(["X","P","B"])
INDEX_SKIP_MENUS_1_To_4 = ["W","E","M","Z","0","5","6","7","8","9","10","11","12","13","14","S","15"]
INDEX_SKIP_MENUS_5_TO_9 = ["W","E","M","Z","N","0","1","2","3","4","10","11","12","13","14","S","15"]
INDEX_SKIP_MENUS_10_TO_15 = ["W","E","M","Z","N","0","1","2","3","4","5","6","7","8","9","S"]
SCANNER_SKIP_MENUS_1_TO_6 = ["0","7","8","9","10","11","12","13","14","15","16","17","18","19","20","21","22","23","24","25","26","27","28","29","30","31","32","33","34","35","36","37","38","39","40","41","42","43","44","45","46","47","48","49","51","M","Z",str(MAX_MENU_OPTION)]
SCANNER_SKIP_MENUS_7_TO_12 = ["0","1","2","3","4","5","6","13","14","15","16","17","18","19","20","21","22","23","24","25","26","27","28","29","30","31","32","33","34","35","36","37","38","39","40","41","42","43","44","45","46","47","48","49","51","M","Z",str(MAX_MENU_OPTION)]
SCANNER_SKIP_MENUS_13_TO_18 = ["0","1","2","3","4","5","6","7","8","9","10","11","12","19","20","21","22","23","24","25","26","27","28","29","30","31","32","33","34","35","36","37","38","39","40","41","42","43","44","45","46","47","48","49","51","M","Z",str(MAX_MENU_OPTION)]
SCANNER_SKIP_MENUS_19_TO_25 = ["0","1","2","3","4","5","6","7","8","9","10","11","12","13","14","15","16","17","18","26","27","28","29","30","31","32","33","34","35","36","37","38","39","40","41","42","43","44","45","46","47","48","49","51","M","Z",str(MAX_MENU_OPTION)]
SCANNER_SKIP_MENUS_26_TO_31 = ["0","1","2","3","4","5","6","7","8","9","10","11","12","13","14","15","16","17","18","19","20","21","22","23","24","25","32","33","34","35","36","37","38","39","40","41","42","43","44","45","46","47","48","49","51","M","Z",str(MAX_MENU_OPTION)]
SCANNER_SKIP_MENUS_32_TO_37 = ["0","1","2","3","4","5","6","7","8","9","10","11","12","13","14","15","16","17","18","19","20","21","22","23","24","25","26","27","28","29","30","31","38","39","40","41","42","43","44","45","46","47","48","49","51","M","Z",str(MAX_MENU_OPTION)]
SCANNER_SKIP_MENUS_38_TO_43 = ["0","1","2","3","4","5","6","7","8","9","10","11","12","13","14","15","16","17","18","19","20","21","22","23","24","25","26","27","28","29","30","31","32","33","34","35","36","37","44","45","46","47","48","49","51","M","Z",str(MAX_MENU_OPTION)]
SCANNER_SKIP_MENUS_44_TO_47 = ["0","1","2","3","4","5","6","7","8","9","10","11","12","13","14","15","16","17","18","19","20","21","22","23","24","25","26","27","28","29","30","31","32","33","34","35","36","37","38","39","40","41","42","43","M","Z",str(MAX_MENU_OPTION)]
SCANNER_MENUS_WITH_NO_SUBMENUS = ["1","2","3","10","11","12","13","14","15","16","17","18","19","20","21","23","24","25","26","27","28","29","30","31","32","33","34","35","36","37","38","39","40","41","42","43","44","45","46","47","48","49"]
SCANNER_MENUS_WITH_SUBMENU_SUPPORT = ["6", "7", "21","22","30","32","33","40","51"]
SCANNER_SUBMENUS_CHILDLEVEL_SUPPORT = {"6":[ "7","10"], "7":[ "3","6","7","9"],}
INDEX_COMMANDS_SKIP_MENUS_SCANNER = ["W", "E", "M", "Z", "S"]
INDEX_COMMANDS_SKIP_MENUS_BACKTEST = ["W", "E", "M", "Z", "S", "N", "0", "15"]
PIPED_SCAN_SKIP_COMMAND_MENUS =["2", "3", "M", "0", "4"]
PIPED_SCAN_SKIP_INDEX_MENUS =["W","N","E","S","0","Z","M","15"]
UNSUPPORTED_COMMAND_MENUS =["22","M","Z","0",str(MAX_MENU_OPTION)]
SUPPORTED_COMMAND_MENUS = ["1","2","3","4","5","6","7","8","9","10","11","12","13","14","15","16","17","18","19","20","21","22","23","24","25","26","27","28","29","30","31","32","33","34","35","36","37","38","39","40","41","42","43","44","45","46","47","51"]

# Conversation states
START_ROUTES, END_ROUTES = map(chr, range(2))

# Menu instances
m0 = menus()
m1 = menus()
m2 = menus()
m3 = menus()
m4 = menus()

# User state storage
user_states = {}

# Channel and group IDs
chat_idADMIN = 123456789
Channel_Id = 12345678
GROUP_CHAT_ID = 1001907892864

# Thread control variables for workflow trigger
_trigger_thread: Optional[threading.Thread] = None
_trigger_stop_event: Optional[threading.Event] = None


class PKLocalCache(SingletonMixin, metaclass=SingletonType):
    """
    Singleton class for managing local cache of registered user IDs.
    
    This class maintains a thread-safe cache of user IDs that have been
    registered with the system to avoid redundant database lookups.
    """
    
    def __init__(self):
        """Initialize the cache with an empty list of registered IDs."""
        super(PKLocalCache, self).__init__()
        self.registeredIDs = []


# Enable logging
class _SkipHandledPKLogs(logging.Filter):
    """The "pkscreener" logger has its own handlers; skip its records on the root handler
    so that bot messages are not printed twice."""
    def filter(self, record):
        return not (record.name.startswith("pkscreener") and logging.getLogger("pkscreener").handlers)


logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
for _rootHandler in logging.getLogger().handlers:
    _rootHandler.addFilter(_SkipHandledPKLogs())
# set higher logging level for httpx to avoid all GET and POST requests being logged
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


def registerUser(user, forceFetch=False, query=None):
    """
    Register a user in the system and retrieve their OTP and subscription information.
    
    Args:
        user: Telegram user object containing user.id, username, first_name, last_name
        forceFetch (bool): If True, forces fetching from database even if already cached
        
    Returns:
        tuple: (otpValue, subsModel, subsValidity, alertUser) containing:
            - otpValue: One-time password for user authentication
            - subsModel: User's subscription model
            - subsValidity: Subscription expiration date
            - alertUser: User's alert subscription information
    """
    otpValue, subsModel, subsValidity, alertUser = 0, 0, None, None
    try:
        otpInterval = int(configManager.otpInterval)
    except (TypeError, ValueError):
        otpInterval = 120
        logger.warning("Invalid OTP interval; using the 120-second default.")
    if otpInterval <= 0:
        otpInterval = 120
        logger.warning("Non-positive OTP interval; using the 120-second default.")

    if user is not None and (user.id not in PKLocalCache().registeredIDs or forceFetch):
        dbManager = DBManager()
        # Never store the literal "None" for a missing username / last name.
        username, fullName = AlertSubs.telegramProfile(user)
        otpValue, subsModel, subsValidity, alertUser = dbManager.getOTP(
            user.id, username, fullName,
            validityIntervalInSeconds=otpInterval
        )
        if AlertSubs.isSubscriptionEnabled():
            # getOTP only writes username/name when it first creates the row.
            AlertSubs.syncUserProfile(dbManager, user)
        if query is not None:
            try:
                query.answer(text="Working. Please wait...", show_alert=False)
            except:
                pass
        if str(otpValue).strip() != '0' and user.id not in PKLocalCache().registeredIDs:
            PKLocalCache().registeredIDs.append(user.id)
    is_subscription_enabled = bool(int(PKEnvironment().SUBSCRIPTION_ENABLED))
    # Generating an emergency OTP builds a PDF and commits it to GitHub (several
    # network calls, with sleeps/retries). Only do that when the user explicitly
    # asked for an OTP (forceFetch=True). Doing it on every menu click blocked the
    # bot and also rotated the user's token each time.
    # The console app validates the OTP by opening <userid>.pdf from the SubData branch.
    # With subscriptions on, the sub-data workflow only builds that PDF for users with a paid
    # subscription model, so everyone else (free / alert-balance-only users) still needs the
    # PDF-password path, exactly as when subscriptions are off.
    if forceFetch and user is not None:
        otpValue = _issueOtpForUser(user, otpValue, subsModel, subsValidity, otpInterval,
                                    is_subscription_enabled, query)
    return otpValue, subsModel, subsValidity, alertUser

def _issueOtpForUser(user, dbOtp, subsModel, subsValidity, otpInterval, subscriptionsEnabled, query=None):
    """Return the OTP to hand out for an explicit /otp request, or 0 if none that works exists.

    The OTP is the password of <userid>.pdf on the SubData branch, so one is only handed out once
    that PDF exists. Which OTP, and for how long it stays valid, is decided from
    results/Data/otp_metadata.json (see OTPIssuer/OTPMetadata): paid users keep one OTP for their
    plan's window, free users (or users without a record) get one that lasts an hour, and while the
    database is unreachable the record stays the source of truth and its window is extended.
    """
    from PKDevTools.classes.DBManager import LocalOTPCache
    from pkscreener.classes import OTPIssuer
    from pkscreener.classes import OTPMetadata as meta

    def issueFreeOtp():
        pdfOtp, _ = LocalOTPCache().generate_emergency_otp_with_pdf(
            userid=user.id, username=user.username, validityIntervalInSeconds=otpInterval)
        return pdfOtp

    if not subscriptionsEnabled:
        otpValue, action = issueFreeOtp(), "free"
    else:
        secrets = PKEnvironment().allSecrets
        token = secrets.get("CI_PAT") or secrets.get("GITHUB_TOKEN") or secrets.get("PKG")
        if not token:
            logger.warning("No GitHub token: cannot publish OTP metadata; using the emergency OTP path.")
            otpValue, action = issueFreeOtp(), "free"
        else:
            try:
                dbAvailable = len(DBManager().getUserByID(int(user.id))) > 0
            except Exception:
                dbAvailable = False
            cached = LocalOTPCache().get_cached_user(user.id) or {}
            def claimFor(userid, model, validity):
                try:
                    dbManager = DBManager()
                except Exception:
                    dbManager = None
                return OTPIssuer.plan_claim_for(userid, model, validity, dbManager)
            deps = OTPIssuer.default_deps(token, issueFreeOtp, claim_for=claimFor)
            otpValue, action = OTPIssuer.resolve_otp(
                user.id, subsModel, subsValidity, dbOtp, dbAvailable, deps, cached_otp=cached.get("lastotp"))
            logger.info(f"OTP for user {user.id}: {action} (db available: {dbAvailable})")
    # Let's try and download the PDF ourselves for upto 30 seconds
    if action in ("free", "issued") and query is not None:
        trial_attempt, max_trial = 0, 3
        while trial_attempt <= max_trial and bool(otpValue) and str(otpValue).strip() not in ("", "0"):
            try:
                query.answer(text="Still working. Please wait...", show_alert=False)
            except Exception:
                pass
            resp = tryFetchFromServer(cache_file=f"{user.id}.pdf", directory="results/Data", hideOutput=False, branchName="SubData")
            if resp is None or resp.status_code != 200:
                trial_attempt = trial_attempt + 1
                sleep(10)
            else:
                break
    return otpValue


def tryFetchFromServer(cache_file,repoOwner="pkjmesra",repoName="PKScreener",directory="results/Data",hideOutput=False,branchName="refs/heads/actions-data-download"):
    resp = None
    try:
        cache_buster = f"?t={int(time())}"
        cache_url = f"https://raw.githubusercontent.com/{repoOwner}/{repoName}/{branchName}/{directory}/{cache_file}{cache_buster}"
        headers = {
                    'authority': 'raw.githubusercontent.com',
                    'accept': '*/*',
                    'accept-language': 'en-US,en;q=0.9',
                    'dnt': '1',
                    'sec-ch-ua-mobile': '?0',
                    # 'sec-ch-ua-platform': '"macOS"',
                    'sec-fetch-dest': 'empty',
                    'sec-fetch-mode': 'cors',
                    'sec-fetch-site': 'cross-site',                  
                    'origin': 'https://github.com',
                    'referer': f'https://github.com/{repoOwner}/{repoName}/blob/{branchName}/{directory}/{cache_file}',
                    'user-agent': f'{random_user_agent()}' 
                    #'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36
            }
        default_logger().debug(f"Fetching cache file: {cache_file}")
        # Use direct requests without cache for no_cache=True
        headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        headers['Pragma']= 'no-cache'
        resp = requests.get(cache_url, headers=headers, timeout=30)
        default_logger().debug(f"Fetching cache file: {cache_file} with no_cache=True, status code: {resp.status_code}")
    except Exception as e:
        pass
    return resp
    
        
def loadRegisteredUsers():
    """Load all registered user IDs from the database into the local cache."""
    dbManager = DBManager()
    users = dbManager.getUsers(fieldName="userid")
    userIDs = [user.userid for user in users]
    PKLocalCache().registeredIDs.extend(userIDs)


# NSE calendar (holidays and special weekend sessions), the same file PKBrokers' kite gate reads.
NSE_CALENDAR_URL = "https://raw.githubusercontent.com/pkjmesra/PKScreener/main/.github/dependencies/nse-holidays.json"
_NSE_CALENDAR_TTL_SECONDS = 3600  # a successful download is reused for an hour
_NSE_CALENDAR_RETRY_SECONDS = 300  # after a failed download, wait five minutes before trying again
_nseCalendarCache = {"data": None, "fetchedAt": 0.0, "failedAt": None}


def _nseCalendar():
    """nse-holidays.json as a dict, or None when it cannot be read. Cached, so callers may ask often."""
    now = time()
    cache = _nseCalendarCache
    if cache["data"] is not None and now - cache["fetchedAt"] < _NSE_CALENDAR_TTL_SECONDS:
        return cache["data"]
    if cache["failedAt"] is not None and now - cache["failedAt"] < _NSE_CALENDAR_RETRY_SECONDS:
        return None
    try:
        response = requests.get(NSE_CALENDAR_URL, timeout=10)
        response.raise_for_status()
        data = response.json()
    except Exception as e:
        logger.debug(f"NSE calendar unavailable: {e}")
        cache["failedAt"] = now
        return None
    cache.update(data=data, fetchedAt=now, failedAt=None)
    return data


def _nseCalendarEntry(day):
    """Entry for ``day`` in nse-holidays.json: ``{}`` if not listed, ``None`` if the calendar is unreadable.
    Every ``CM*`` list is searched (``CM`` and year lists such as ``CM2026``)."""
    calendar = _nseCalendar()
    if calendar is None:
        return None
    key = day.strftime("%d-%b-%Y")  # e.g. 26-Jan-2027
    for listName, entries in calendar.items():
        if not str(listName).startswith("CM") or not isinstance(entries, list):
            continue
        for entry in entries:
            if isinstance(entry, dict) and entry.get("tradingDate") == key:
                return entry
    return {}


def isNseTradingDay(now=None):
    """Whether the NSE cash market trades on the IST date of ``now`` (defaults to the current time).

    A weekday trades unless nse-holidays.json lists it as a holiday. A weekend day trades only when the
    calendar lists it with a morning or evening session (NSE opens on a few weekends a year). If the calendar
    cannot be read, weekdays trade and weekends do not.
    """
    if now is None:
        now = PKDateUtilities.currentDateTime()
    isWeekend = now.weekday() >= 5  # Saturday=5, Sunday=6
    entry = _nseCalendarEntry(now.date())
    if entry is None:
        return not isWeekend
    if entry:  # listed: a holiday, unless it carries a special session
        return bool(entry.get("morning_session") or entry.get("evening_session"))
    return not isWeekend


def isInMarketHours():
    """
    Check if current time falls within NSE market trading hours.

    Returns:
        bool: True if current time is between market open and close hours
              on a day NSE trades (see isNseTradingDay), False otherwise
    """
    now = PKDateUtilities.currentDateTime()
    marketStartTime = PKDateUtilities.currentDateTime(simulate=True, hour=MarketHours().openHour, minute=MarketHours().openMinute)
    marketCloseTime = PKDateUtilities.currentDateTime(simulate=True, hour=MarketHours().closeHour, minute=MarketHours().closeMinute)
    # We are in between market open and close hours; the calendar is read only inside that window
    return now >= marketStartTime and now <= marketCloseTime and isNseTradingDay(now)


def initializeIntradayTimer():
    """
    Initialize and start the intraday monitor timer based on market hours.
    
    Sets up a timer to launch the intraday monitor at market open time.
    If already within market hours, launches immediately.
    Only runs if subscription system is enabled.
    """
    is_subscription_enabled = bool(int(PKEnvironment().SUBSCRIPTION_ENABLED))
    if not is_subscription_enabled:
        return
    try:
        now = PKDateUtilities.currentDateTime()
        if isNseTradingDay(now):
            marketStartTime = PKDateUtilities.currentDateTime(simulate=True, hour=MarketHours().openHour, minute=MarketHours().openMinute-1)
            marketCloseTime = PKDateUtilities.currentDateTime(simulate=True, hour=MarketHours().closeHour, minute=MarketHours().closeMinute)
            marketOpenAnHourandHalfPrior = PKDateUtilities.currentDateTime(simulate=True, hour=MarketHours().openHour-2, minute=MarketHours().openMinute+30)
            if now < marketStartTime and now >= marketOpenAnHourandHalfPrior: # Telegram bot might keep running beyond an hour. So let's start watching around 7:45AM
                difference = (marketStartTime - now).total_seconds() + 1
                global int_timer
                int_timer = threading.Timer(difference, launchIntradayMonitor, args=[])
                int_timer.start()
            elif now >= marketStartTime and now <= marketCloseTime:
                launchIntradayMonitor()
    except Exception as e: # pragma: no cover
        logger.error(e)
        launchIntradayMonitor()
        pass


def sanitiseTexts(text):
    """
    Sanitize and truncate text to meet Telegram's message length limit.
    
    Args:
        text (str): Input text to be sanitized
        
    Returns:
        str: Text truncated to maximum allowed length (4096 characters)
    """
    # Leave room for the version header editMessageText prepends, and never cut a tag in
    # half or leave one open (Telegram rejects the whole message if the HTML is invalid).
    MAX_MSG_LENGTH = 4000
    if len(text) > MAX_MSG_LENGTH:
        return TelegramUI.safe_truncate_html(text, MAX_MSG_LENGTH)
    return text


def updateSubscription(userid, subvalue, subtype="add"):
    """
    Update user subscription information via GitHub workflow.
    
    Args:
        userid (int): User ID to update
        subvalue (float): Subscription value or balance amount
        subtype (str): Type of update - "add" or "remove"
        
    Returns:
        str: Error message if update fails, None if successful
    """
    workflow_name = "w18-workflow-sub-data.yml"
    branch = "main"
    updatedResults = None
    try:
        workflow_postData = (
            '{"ref":"'
            + branch
            + '","inputs":{"userid":"'
            + f"{userid}"
            + '","subtype":"'
            + f"{subtype}"
            + '","subvalue":"'
            + f"{subvalue}"
            + '"}}'
        )
        secrets = PKEnvironment().allSecrets
        ghp_token = secrets.get("CI_PAT") or secrets.get("PKG") or secrets.get("GITHUB_TOKEN")
        if not ghp_token:
            return "Uh oh! GitHub token (CI_PAT/PKG/GITHUB_TOKEN) is missing; could not trigger sub-data workflow."
        resp = run_workflow(workflowType="O", repo="PKScreener", owner="pkjmesra", branch=branch, ghp_token=ghp_token, workflow_name=workflow_name, workflow_postData=workflow_postData)
        if resp is None or resp.status_code != 204:
            updatedResults = "Uh oh! We ran into a problem enabling your subscription. Please reach out to @ItsOnlyPK to resolve."
    except Exception as e:
        logger.error(e)
        updatedResults = "Uh oh! We ran into a problem enabling your subscription. Please reach out to @ItsOnlyPK to resolve."
        pass
    return updatedResults


def refreshConsoleAccess(userid):
    """
    A paid alert plan also unlocks the console app: ask the Sub Data workflow to rebuild the user's
    OTP PDF (PKDevTools grants the model from the alert tables). It runs hourly anyway; this makes it
    immediate. Fire-and-forget in a thread so the Telegram reply is never delayed or failed by it.
    """
    import threading
    threading.Thread(target=updateSubscription, args=(userid, 0, "update"), daemon=True).start()


def _checkUtr(user, utr):
    """
    Match one UTR against the payment emails and record this user's claim on it.

    The bot never credits here: the writer job credits each UTR exactly once (PKBrokers payment_ledger), and
    reports every reuse. Shared by /check, a typed UTR and a payment screenshot, so all three behave the same.
    Returns (card_html, matched).
    """
    sendAnalytics(f"check_{utr}", user.id)
    matchedTran = PKGmailReader.matchUTR(utr=utr)
    if matchedTran is None:
        return TelegramUI.utr_not_found_card(), False
    try:
        amount = int(float(matchedTran.get("amountPaid")))
        if amount <= 0:
            raise ValueError(f"amount {amount} is not creditable")
    except Exception as e:
        logger.error(e)
        return TelegramUI.status_card("error", "We could not read the amount", "Please reach out to @ItsOnlyPK with this UTR."), True
    try:
        conn = DBManager().connection()
        outcome, firstUserId = PaymentProof.recordClaim(conn, utr, user.id, amount, datetime.now(pytz.utc).isoformat())
    except Exception as e:
        logger.error(e)
        outcome, firstUserId = PaymentProof.UNAVAILABLE, None
    if outcome == PaymentProof.NEW:
        return TelegramUI.payment_received_card(), True
    if outcome == PaymentProof.DUPLICATE:
        return TelegramUI.payment_already_credited_card(), True
    if outcome == PaymentProof.TAKEN:
        _alertPaymentReuse(user.id, firstUserId, utr)
        return TelegramUI.payment_reused_card(), True
    return TelegramUI.payment_setup_card(), False


def _alertPaymentReuse(userId, firstUserId, utr):
    """Tell the owner, and the account that first used this payment, that a reuse was blocked. Never raises."""
    try:
        from PKDevTools.classes import Telegram as PKTelegram
        ownerId = PKEnvironment().chat_idADMIN
        PKTelegram.send_message(
            f"🚨 Payment reuse blocked. UTR {utr}: claimed by {userId}, already used by {firstUserId}.", userID=ownerId)
        if firstUserId is not None:
            PKTelegram.send_message(
                f"⚠️ Someone tried to use your payment (UTR ending {str(utr)[-4:]}) on another account. "
                "It was blocked; your credit is not affected.", userID=firstUserId)
    except Exception as e:
        logger.error(f"Could not send the payment reuse alert: {e}")


def _checkCandidates(user, candidates):
    """Check the UTR candidates in order; stop at the first match. Returns (card_html, matched)."""
    firstCard = None
    for utr in candidates:
        card, matched = _checkUtr(user, utr)
        if matched:
            return card, True
        if firstCard is None:
            firstCard = card
    return firstCard, False


def matchUTR(update: Update, context: CallbackContext) -> str:
    """
    Handle /check: with a UTR, match it and enable the subscription; without one, ask for the
    payment screenshot or UTR (the same prompt the Pay button gives).

    Args:
        update: Telegram update object
        context: Callback context

    Returns:
        str: START_ROUTES conversation state
    """
    global bot_available
    updateCarrier = None
    if update is None:
        return
    else:
        if update.callback_query is not None:
            updateCarrier = update.callback_query
        if update.message is not None:
            updateCarrier = update.message
            updateCarrier.reply_chat_action(telegram.ChatAction.TYPING)
        if updateCarrier is None:
            return
    # Get user that sent /start and log his name
    user = updateCarrier.from_user
    sendAnalytics("check",user.id)
    logger.info("User %s started the conversation.", user.first_name)
    if not bot_available:
        # Sometimes, either the payment does not go through or 
        # it takes time to process the last month's payment if
        # done in the past 24 hours while the last date was today.
        # If that happens, we won't be able to run bots or scanners
        # without incurring heavy charges. Let's run in the 
        # unavailable mode instead until this gets fixed.
        updatedResults = TelegramUI.bot_unavailable_card(APOLOGY_TEXT)
    
    if bot_available:
        msg = update.effective_message
        try:
            m = re.match(r"\s*/([0-9a-zA-Z-]+)\s*(.*)", msg.text)
            cmd = m.group(1).lower()
            args = [arg for arg in re.split(r"\s+", m.group(2)) if len(arg)]
        except:
            pass
            return start(update,context)
        if len(args) > 0: # UTR typed after /check
            updatedResults, matched = _checkCandidates(user, args[:1])
            if matched:
                PaymentProof.clearAwaiting(user.id)
        else:
            PaymentProof.markAwaiting(user.id)
            updatedResults = TelegramUI.utr_usage_card()
    update.message.reply_text(sanitiseTexts(updatedResults), reply_markup=default_markup(user=user), parse_mode="HTML")
    shareUpdateWithChannel(update=update, context=context, optionChoices=f"/otp\n{updatedResults}")
    return START_ROUTES


def _paymentKeyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ I've paid", callback_data="PAYDONE")],
        [InlineKeyboardButton("🏠 Menu", callback_data="start")],
    ])


def showPayment(update: Update, context: CallbackContext) -> str:
    """
    /pay or the Pay button: the permanent PKScreener@APL UPI QR code with one button to confirm the payment.
    """
    if update is None:
        return START_ROUTES
    if update.callback_query is not None:
        try:
            update.callback_query.answer(timeout=PROGRESS_RESPONSE_TIMEOUT)
        except Exception as e:
            logger.error(f"Error answering callback query: {e}")
    user = update.effective_user
    chatId = update.effective_chat.id
    sendAnalytics("pay", user.id)
    if not alertSubscriptionsAvailable(user) or not bool(int(PKEnvironment().SUBSCRIPTION_ENABLED)):
        context.bot.send_message(chat_id=chatId, text=TelegramUI.status_line("info", "Subscriptions are not open yet."))
        return START_ROUTES
    if not bot_available:
        context.bot.send_message(chat_id=chatId, text=sanitiseTexts(TelegramUI.bot_unavailable_card(APOLOGY_TEXT)), parse_mode="HTML")
        return START_ROUTES
    caption = sanitiseTexts(TelegramUI.payment_card())
    try:
        with PaymentProof.qr_image() as qr:   # the committed PNG, else the same code rendered from the embedded matrix
            context.bot.send_photo(chat_id=chatId, photo=qr, caption=caption, parse_mode="HTML",
                                   reply_markup=_paymentKeyboard())
    except Exception as e:  # neither the file nor Pillow is available: still give the UPI id
        logger.error(e)
        context.bot.send_message(chat_id=chatId, text=caption, parse_mode="HTML", reply_markup=_paymentKeyboard())
    return START_ROUTES


def payDone(update: Update, context: CallbackContext) -> str:
    """'I've paid': ask for the screenshot or the UTR; the next photo or number from this user is checked."""
    query = update.callback_query
    try:
        query.answer(timeout=PROGRESS_RESPONSE_TIMEOUT)
    except Exception as e:
        logger.error(f"Error answering callback query: {e}")
    PaymentProof.markAwaiting(query.from_user.id)
    context.bot.send_message(chat_id=query.message.chat_id, text=sanitiseTexts(TelegramUI.payment_proof_card()),
                             parse_mode="HTML", reply_markup=InlineKeyboardMarkup(
                                 [[InlineKeyboardButton("🏠 Menu", callback_data="start")]]))
    return START_ROUTES


def paymentPhotoHandler(update: Update, context: CallbackContext) -> str:
    """A photo: when the user is awaiting payment proof, read the UTR from it and check it."""
    if _shouldAvoidResponse(update):
        return
    message = update.effective_message
    user = message.from_user
    if user is None:
        return
    if not PaymentProof.isAwaiting(user.id):
        message.reply_text(TelegramUI.status_line("info", "Tap 💳 Pay first, then send your payment screenshot."))
        return START_ROUTES
    if not bot_available:
        message.reply_text(sanitiseTexts(TelegramUI.bot_unavailable_card(APOLOGY_TEXT)), parse_mode="HTML")
        return START_ROUTES
    tmp = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
    tmp.close()
    try:
        message.photo[-1].get_file().download(custom_path=tmp.name)
        text = PaymentProof.ocr_text(tmp.name)
    except Exception as e:
        logger.error(e)
        text = None
    finally:
        PaymentProof.removeFile(tmp.name)  # the screenshot shows personal details: never keep it
    if text is None:
        message.reply_text(TelegramUI.status_line(
            "info", "I can't read screenshots on this server right now. Please type the 12-digit UTR instead."))
        return START_ROUTES
    candidates = PaymentProof.utr_candidates(text)[:PaymentProof.MAX_CANDIDATES]
    if not candidates:
        message.reply_text(TelegramUI.status_line(
            "info", "I couldn't find a 12-digit UTR in that screenshot. Please type it instead."))
        return START_ROUTES
    card, matched = _checkCandidates(user, candidates)
    if matched:
        PaymentProof.clearAwaiting(user.id)
    message.reply_text(sanitiseTexts(card), reply_markup=default_markup(user=user), parse_mode="HTML")
    return START_ROUTES


def editMessageText(query, editedText, reply_markup):
    """
    Edit an existing message with new text and markup.
    
    Args:
        query: Telegram callback query object
        editedText (str): New text content for the message
        reply_markup: Inline keyboard markup for the edited message
    """
    # .replace(microsecond=0).isoformat()
    editedText = f"<b>📈 PKScreener v{VERSION}</b> <i>· {PKDateUtilities.currentDateTime()}</i>\n{editedText}" # .strftime('%d %b %Y, %H:%M')
    if query is not None and hasattr(query, "edit_message_text"):
        query.edit_message_text(text=editedText, reply_markup=reply_markup, parse_mode="HTML")


def otp(update: Update, context: CallbackContext) -> str:
    """
    Handle /otp command to generate and display user OTP.
    
    Args:
        update: Telegram update object
        context: Callback context
        
    Returns:
        str: START_ROUTES conversation state
    """
    updateCarrier = None
    if update is None:
        return
    else:
        if update.callback_query is not None:
            updateCarrier = update.callback_query
        if update.message is not None:
            updateCarrier = update.message
            updateCarrier.reply_chat_action(telegram.ChatAction.TYPING)
        if updateCarrier is None:
            return
    # Get user that sent /start and log his name
    user = updateCarrier.from_user
    sendAnalytics("OTP", user.id)
    if update.message is not None:
        update.message.reply_chat_action(telegram.ChatAction.TYPING)
    viewSubscriptionOptions(update, context, sendOTP=True)
    return START_ROUTES


def start(update: Update, context: CallbackContext, updatedResults=None, monitorIndex=0, chosenBotMenuOption="") -> str:
    """
    Handle /start command - initialize bot session and display main menu.
    
    Args:
        update: Telegram update object
        context: Callback context
        updatedResults (str, optional): Results to display instead of default menu
        monitorIndex (int): Index for intraday monitor display
        chosenBotMenuOption (str): Additional menu option text
        
    Returns:
        str: START_ROUTES conversation state
    """
    global bot_available
    updateCarrier = None
    if update is None:
        return
    else:
        if update.callback_query is not None:
            updateCarrier = update.callback_query
        if update.message is not None:
            updateCarrier = update.message
            updateCarrier.reply_chat_action(telegram.ChatAction.TYPING)
        if updateCarrier is None:
            return
    # Get user that sent /start and log his name
    user = updateCarrier.from_user
    logger.info("User %s started the conversation.", user.first_name)
    try:
        preSelection = (str(updateCarrier.data).upper())
        sendAnalytics(preSelection,user.id)
    except:
        pass
    if not bot_available:
        # Sometimes, either the payment does not go through or 
        # it takes time to process the last month's payment if
        # done in the past 24 hours while the last date was today.
        # If that happens, we won't be able to run bots or scanners
        # without incurring heavy charges. Let's run in the 
        # unavailable mode instead until this gets fixed.
        updatedResults = TelegramUI.bot_unavailable_card(APOLOGY_TEXT)
    # Build InlineKeyboard where each button has a displayed text
    # and a string as callback_data
    # The keyboard is a list of button rows, where each row is in turn
    # a list (hence `[[...]]`).
    if bot_available:
        reply_markup = default_markup(user=user, monitorIndex=monitorIndex)
        cmds = m0.renderForMenu(
            selectedMenu=None,
            skip=TOP_LEVEL_SCANNER_SKIP_MENUS[:len(TOP_LEVEL_SCANNER_SKIP_MENUS)-1],
            asList=True,
            renderStyle=MenuRenderStyle.STANDALONE,
        )
    else:
        reply_markup = None

    is_subscription_enabled = bool(int(PKEnvironment().SUBSCRIPTION_ENABLED))
    if updatedResults is None:
        menuCommands = [
            (cmd.commandTextKey(), cmd.commandTextLabel())
            for cmd in cmds
            if cmd.menuKey not in TOP_LEVEL_MARKUP_SKIP_MENUS
        ]
        isPipedMenu = False
        try:
            isPipedMenu = bool(updateCarrier is not None and hasattr(updateCarrier, "data") and updateCarrier.data is not None and updateCarrier.data == "CP")
        except Exception as e: # pragma: no cover
            logger.error(e)
        menuText = TelegramUI.welcome_card(
            user.first_name, menuCommands, version=VERSION,
            subscription_enabled=is_subscription_enabled, piped_only=isPipedMenu,
            free_scan_html=freeScanNotice(not isUserSubscribed(user)),
        )
    else:
        if not isUserSubscribed(user):
            updatedResults = TelegramUI.premium_required_card(is_subscription_enabled)
        chosenBotMenuOption = f"{chosenBotMenuOption}\nInt. Monitor. MonitorIndex:{monitorIndex}\n{updatedResults}"
        menuText = updatedResults
    # Send message with text and appended InlineKeyboard
    if update.callback_query is not None:
        sendUpdatedMenu(
            menuText=menuText, update=update, context=context, reply_markup=reply_markup, replaceWhiteSpaces=(updatedResults is None)
        )
    elif update.message is not None:
        update.message.reply_text(
            sanitiseTexts(menuText),
            reply_markup=reply_markup,
            parse_mode="HTML"
        )
    if Channel_Id is not None and len(str(Channel_Id)) > 0:
        context.bot.send_message(
            chat_id=int(f"-{Channel_Id}"),
            text=f"Name: {user.first_name}, Username:@{user.username} with ID: {str(user.id)} started using the bot!\n{chosenBotMenuOption}",
            parse_mode="HTML",
        )
    registerUser(user)
    # Tell ConversationHandler that we're in state `FIRST` now
    return START_ROUTES


def removeMonitorFile():
    """
    Remove intraday monitor output files from the filesystem.
    
    Cleans up all monitor output files based on configured dashboard dimensions.
    """
    from PKDevTools.classes import Archiver
    configManager.getConfig(ConfigManager.parser)
    filePath = os.path.join(Archiver.get_user_data_dir(), "monitor_outputs")
    index = 0
    while index < configManager.maxDashboardWidgetsPerRow * configManager.maxNumResultRowsInMonitor:
        try:
            os.remove(f"{filePath}_{index}.txt")
        except FileNotFoundError:
            pass  # nothing to clean up, e.g. on the first launch of the day
        except Exception as e: # pragma: no cover
            logger.error(e)
        index += 1


def _spawnLoggedProcess(args, logFileName):
    """
    Start a child process whose stdout/stderr go to ``logFileName`` in the user data dir,
    so that its logs and progress bars never mix with the bot's console output.
    """
    from subprocess import Popen, DEVNULL
    from PKDevTools.classes import Archiver
    logFile = open(os.path.join(Archiver.get_user_data_dir(), logFileName), "ab")
    try:
        return Popen(args, stdin=DEVNULL, stdout=logFile, stderr=logFile,
                     start_new_session=(os.name != "nt"))
    finally:
        logFile.close()  # the child keeps its own copy of the descriptor


def launchIntradayMonitor():
    """
    Launch the intraday monitor process to track stock movements.
    
    Returns:
        tuple: (result_outputs, filePath) containing status message and output file path
    """
    from PKDevTools.classes import Archiver
    global int_timer
    if int_timer is not None:
        int_timer.cancel()
    is_subscription_enabled = bool(int(PKEnvironment().SUBSCRIPTION_ENABLED))
    if not is_subscription_enabled:
        return None, None
    # Scans users subscribed to (kept in the remote DB, so this also covers a bot restart)
    # are watched from market open, independent of the dashboard monitor below.
    launchSubscriptionMonitor()
    filePath = os.path.join(Archiver.get_user_data_dir(), "monitor_outputs")
    result_outputs = ""
    if (PKDateUtilities.isTradingTime() and isNseTradingDay()) or ("PKDevTools_Default_Log_Level" in os.environ.keys() or sys.argv[0].endswith(".py")):
        result_outputs = "Starting up the monitor for this hour. Please try again after 30-40 seconds."
    else:
        result_outputs = f"{PKDateUtilities.currentDateTime()}\nIntraday Monitor is available only during the NSE trading hours! Please try during the next trading session."
        try:
            removeMonitorFile()
        except Exception as e: # pragma: no cover
            logger.error(e)
            pass
        return result_outputs, filePath

    appLogsEnabled = ("PKDevTools_Default_Log_Level" in os.environ.keys() or sys.argv[0].endswith(".py"))
    # User wants an Int. Monitor
    from PKDevTools.classes.System import PKSystem
    _, _, _, _, sysArch = PKSystem.get_platform()
    launcher = f"/home/runner/work/PKScreener/PKScreener/pkscreenercli_{sysArch}.bin" if "MONITORING_BOT_RUNNER" in os.environ.keys() else "pkscreener"
    launcher = f"python3.12 {launcher}" if launcher.endswith(".py") else launcher
    
    try:
        from subprocess import Popen
        global monitor_proc
        if monitor_proc is None or monitor_proc.poll() is not None: # Process finished from an earlier launch
            # Let's remove the old file(s) so that the new app can begin to run
            # If we don't remove, it might just exit assuming that there's another instance
            # already running.
            removeMonitorFile()
            appArgs = [f"{launcher}", "-a", "Y", "-m", "X", "--telegram",]
            if appLogsEnabled:
                appArgs.append("-l")
            else:
                appArgs.append("-p")
            monitor_proc = _spawnLoggedProcess(appArgs, "intraday_monitor.log")
            logger.info(f"{launcher} -a Y -m 'X' -p --telegram launched")
        else:
            result_outputs = "Intraday Monitor is already running/launching, but the results are being prepared. Try again in the next few seconds."
            logger.info(f"{launcher} -a Y -m 'X' -p --telegram already running")
    except Exception as e: # pragma: no cover
        result_outputs = "Hmm...It looks like you caught us taking a break! Try again later :-)"
        logger.info(f"{launcher} -a Y -m 'X' -p --telegram could not be launched")
        logger.error(e)
        pass
    return result_outputs, filePath


def XDevModeHandler(update: Update, context: CallbackContext) -> str:
    """
    Handle developer mode operations (DV menu).
    
    Provides developer options like enabling/disabling logging and restarting the bot.
    
    Args:
        update: Telegram update object
        context: Callback context
        
    Returns:
        str: START_ROUTES conversation state
    """
    updateCarrier = None
    if update is None:
        return
    else:
        if update.callback_query is not None:
            updateCarrier = update.callback_query
        if update.message is not None:
            updateCarrier = update.message
            updateCarrier.reply_chat_action(telegram.ChatAction.TYPING)
        if updateCarrier is None:
            return
    # Get user that sent /start and log his name
    user = updateCarrier.from_user
    query = update.callback_query
    if query is not None:
        try:
            query.answer(text="Processing your request...", show_alert=False, timeout=PROGRESS_RESPONSE_TIMEOUT)
        except Exception as e:
            logger.error(f"Error answering callback query: {e}")
    data = str(query.data).upper().replace("CX", "X").replace("CB", "B").replace("CG", "G").replace("CMI", "MI").replace("CDV","DV")
    sendAnalytics(str(query.data).upper(), user.id)
    if data[0:2] not in TOP_LEVEL_SCANNER_MENUS:
        return start(update, context)
    if data.startswith("DV"):
        # Dev Mode
        devModeIndex = int(data.split("_")[1])
        if devModeIndex == 0: # Enable/Disable intraday monitor along with logging
            if "PKDevTools_Default_Log_Level" in os.environ.keys():
                del os.environ['PKDevTools_Default_Log_Level']
                configManager.maxNumResultRowsInMonitor = 2
                configManager.logsEnabled = False
            else:
                # Switch config file
                configManager.maxNumResultRowsInMonitor = 3
                configManager.logsEnabled = True
                os.environ["PKDevTools_Default_Log_Level"] = str(logging.INFO)
            configManager.setConfig(ConfigManager.parser, default=True, showFileCreatedText=False)
            chosenBotMenuOption = configManager.showConfigFile(defaultAnswer='Y')
            if monitor_proc is not None:
                try:
                    monitor_proc.kill()
                except Exception as e: # pragma: no cover
                    logger.error(e)
                    pass
            
            launchIntradayMonitor()
            start(update, context, chosenBotMenuOption=chosenBotMenuOption)
        elif devModeIndex == 1: # Restart the bot service
            resp = run_workflow(None, None, None, workflowType="R")
            start(update, context, chosenBotMenuOption=f"{resp.status_code}: {resp.text}")
    return START_ROUTES


def PScanners(update: Update, context: CallbackContext) -> str:
    """
    Handle piped scanner menu navigation.
    
    Args:
        update: Telegram update object
        context: Callback context
        
    Returns:
        str: START_ROUTES conversation state
    """
    updateCarrier = None
    if update is None:
        return
    else:
        if update.callback_query is not None:
            updateCarrier = update.callback_query
        if update.message is not None:
            updateCarrier = update.message
        if updateCarrier is None:
            return
    # Get user that sent /start and log his name
    user = updateCarrier.from_user
    query = update.callback_query
    if query is None:
        start(update, context)
        return START_ROUTES
    if query is not None:
        try:
            query.answer(text="Processing your request...", show_alert=False, timeout=PROGRESS_RESPONSE_TIMEOUT)
        except Exception as e:
            logger.error(f"Error answering callback query: {e}")
    data = str(query.data).upper().replace("C", "")
    sendAnalytics(str(query.data).upper(),user.id)
    if data[0:2] not in TOP_LEVEL_SCANNER_MENUS:
        # Someone is trying to send commands we do not support
        return start(update, context)
    global bot_available
    if not bot_available:
        # Bot is running but is running in unavailable mode.
        # Sometimes, either the payment does not go through or 
        # it takes time to process the last month's payment if
        # done in the past 24 hours while the last date was today.
        # If that happens, we won't be able to run bots or scanners
        # without incurring heavy charges. Let's run in the 
        # unavailable mode instead until this gets fixed.
        start(update, context)
        return START_ROUTES
    
    ########################### Scanners ##############################
    midSkip = "13" if data == "P" else "N"
    skipMenus = [midSkip]
    skipMenus.extend(PIPED_SCAN_SKIP_COMMAND_MENUS)
    # Create the menu text labels
    menuText = (
        m1.renderForMenu(
            m0.find(data),
            skip=skipMenus,
            renderStyle=MenuRenderStyle.STANDALONE,
        )
        .replace("     ", "")
        .replace("    ", "")
        .replace("  ", "")
        .replace("\t", "")
        .replace(colorText.FAIL, "").replace(colorText.END, "").replace(colorText.WHITE, "")
    )
    menuText = f"{menuText}\n\nH > Home"
    # menuText = f"{menuText}\n\nP2 > More Options"

    # Create the menu buttons
    mns = m1.renderForMenu(
        m0.find(data),
        skip=skipMenus,
        asList=True,
    )
    mns.append(menu().create("H", "Home", 2))
    # mns.append(menu().create("P2", "Next", 2))
    inlineMenus = []
    for mnu in mns:
        inlineMenus.append(
            InlineKeyboardButton(
                mnu.menuKey, callback_data=str(f"{query.data}_{mnu.menuKey}")
            )
        )
    keyboard = [inlineMenus]
    reply_markup = InlineKeyboardMarkup(keyboard)
    menuText = f"{menuText}\nClick /start if you want to restart the session."
    editMessageText(query=query, editedText=menuText, reply_markup=reply_markup)
    registerUser(user)
    return START_ROUTES


def addNewButtonsToReplyMarkup(reply_markup, buttonKeyTextDict={}):
    """
    Add new buttons to an existing inline keyboard markup.
    
    Args:
        reply_markup: Existing InlineKeyboardMarkup object
        buttonKeyTextDict (dict): Dictionary mapping callback_data to button text
        
    Returns:
        InlineKeyboardMarkup: Updated keyboard markup with new buttons added
    """
    # Get the existing inline keyboard
    keyboard = reply_markup.inline_keyboard if reply_markup else []
    inlineMenus = []  # Temporary list to hold a row of buttons
    for key, value in buttonKeyTextDict.items():
        inlineMenus.append(InlineKeyboardButton(f"{value}", callback_data=f"{key}"))
        # Add row of 2 buttons when full
        if len(inlineMenus) == 2:
            keyboard.append(inlineMenus)
            inlineMenus = []  # Reset row
    # Append any remaining buttons (if not forming a full row)
    if inlineMenus:
        keyboard.append(inlineMenus)
    return InlineKeyboardMarkup(keyboard)


def stopAutoRenew(update: Update, context: CallbackContext):
    """Turn auto-renew off for a package; it then simply runs to the end of its validity."""
    query = update.callback_query
    if query is None:
        return START_ROUTES
    user = query.from_user
    try:
        query.answer(text="Processing your request...", show_alert=False, timeout=PROGRESS_RESPONSE_TIMEOUT)
    except Exception as e:
        logger.error(f"Error answering callback query: {e}")
    if not alertSubscriptionsAvailable(user):
        start(update, context)
        return START_ROUTES
    scanId = str(query.data).upper().replace(AlertSubs.STOP_AUTO_RENEW_PREFIX, "", 1)
    done = bool(DBManager().setAutoRenew(user.id, scanId, False)) if hasattr(DBManager, "setAutoRenew") else False
    menuText = (f"Auto-renew is now off for <b>{'all scans' if scanId == AlertSubs.ALL_SCANS_ID else scanId}</b>. "
                "Your alerts continue until the end of the current validity and nothing more will be charged."
                if done else "We could not change auto-renew for that plan. Please try again later.")
    editMessageText(query=query, editedText=sanitiseTexts(f"{menuText}\nClick /start if you want to restart the session."),
                    reply_markup=default_markup(user=user))
    return START_ROUTES


def cancelAlertSubscription(update: Update, context: CallbackContext):
    """
    Cancel a user's alert subscription for a specific scanner.
    
    Args:
        update: Telegram update object
        context: Callback context
        
    Returns:
        str: START_ROUTES conversation state
    """
    global bot_available
    updatedResults = ""
    updateCarrier = None
    if update is None:
        return
    else:
        if update.callback_query is not None:
            updateCarrier = update.callback_query
        if update.message is not None:
            updateCarrier = update.message
        if updateCarrier is None:
            return
    # Get user that sent /start and log his name
    user = updateCarrier.from_user
    query = update.callback_query if update.callback_query is not None else None
    if query is not None:
        preSelection = (str(query.data).upper())
        sendAnalytics(preSelection,user.id)
        try:
            query.answer(text="Processing your request...", show_alert=False, timeout=PROGRESS_RESPONSE_TIMEOUT)
        except Exception as e:
            logger.error(f"Error answering callback query: {e}")
    scanId = str(updateCarrier.data).upper().replace("CAN_", "")
    logger.info("User %s started the conversation.", user.first_name)
    if not alertSubscriptionsAvailable(user):
        start(update, context)  # test mode: alert subscriptions are for the owner only
        return START_ROUTES
    if not bot_available:
        # Sometimes, either the payment does not go through or 
        # it takes time to process the last month's payment if
        # done in the past 24 hours while the last date was today.
        # If that happens, we won't be able to run bots or scanners
        # without incurring heavy charges. Let's run in the 
        # unavailable mode instead until this gets fixed.
        updatedResults = APOLOGY_TEXT
    reply_markup = default_markup(user=user)
    try:
        dbManager = DBManager()
        outcome = AlertSubs.cancelSubscription(dbManager, user.id, scanId)
        result = outcome["removed"]
        if result:
            updatedResults = f"<b>{scanId}</b> has been successfully removed from your alert subscription(s). If you re-subscribe, the associated charges will be deducted from your alerts remaining balance. For any feedback, please reach out to @ItsOnlyPK. You can use the <b>Subscriptions</b> button below to check/view your existing subscriptions. We thank you for your support and trust! Keep exploring!"
            if outcome["text"]:
                updatedResults = f"{updatedResults}\n\n{outcome['text']}"
        else:
            updatedResults = f"We encountered some <b>error</b> while trying to remove <b>{scanId}</b> from your alert subscription(s). Please try again or reach out to @ItsOnlyPK with feedback. If you re-subscribe, the associated charges will be deducted from your alerts remaining balance. You can use the <b>Subscriptions</b> button below to check/view your existing subscriptions. We thank you for your support and trust! Keep exploring!"
        if hasattr(updateCarrier, "reply_text"):
            updateCarrier.reply_text(text=sanitiseTexts(updatedResults), reply_markup=reply_markup, parse_mode="HTML")
        elif hasattr(updateCarrier, "edit_message_text"):
            editMessageText(query=updateCarrier, editedText=sanitiseTexts(updatedResults), reply_markup=reply_markup)
        shareUpdateWithChannel(update=update, context=context, optionChoices=f"/CAN_{scanId}_{user.id}\n{updatedResults}")
    except Exception as e: # pragma: no cover
        logger.error(e)
        pass
    return START_ROUTES


def viewSubscriptionOptions(update: Update, context: CallbackContext, sendOTP=False):
    """
    Display user's subscription information and available subscription options.
    
    Args:
        update: Telegram update object
        context: Callback context
        sendOTP (bool): If True, includes OTP in the response
        
    Returns:
        str: START_ROUTES conversation state
    """
    global bot_available
    updateCarrier = None
    updatedResults = ""
    if update is None:
        return
    else:
        if update.callback_query is not None:
            updateCarrier = update.callback_query
        if update.message is not None:
            updateCarrier = update.message
        if updateCarrier is None:
            return
    query = update.callback_query if update.callback_query is not None else None
    # Get user that sent /start and log his name
    user = updateCarrier.from_user
    if query is not None:
        preSelection = (str(query.data).upper())
        sendAnalytics(preSelection,user.id)
        try:
            query.answer(text="Processing your request...", show_alert=False, timeout=PROGRESS_RESPONSE_TIMEOUT)
        except Exception as e:
            logger.error(f"Error answering callback query: {e}")
    logger.info("User %s started the conversation.", user.first_name)
    if not bot_available:
        # Sometimes, either the payment does not go through or 
        # it takes time to process the last month's payment if
        # done in the past 24 hours while the last date was today.
        # If that happens, we won't be able to run bots or scanners
        # without incurring heavy charges. Let's run in the 
        # unavailable mode instead until this gets fixed.
        updatedResults = TelegramUI.bot_unavailable_card(APOLOGY_TEXT)
    
    reply_markup = default_markup(user=user)
    # Initialize variables to avoid UnboundLocalError
    scannerJobsSubscribed = ""
    alertUser = None
    subscriptionModelName = PKSubscriptionModel.No_Subscription.name
    subscriptionModelNames = ""
    is_subscription_enabled = bool(int(PKEnvironment().SUBSCRIPTION_ENABLED))
    if not sendOTP and not alertSubscriptionsAvailable(user):
        start(update, context)  # test mode: the Subscriptions view is for the owner only
        return START_ROUTES
    if bot_available:
        try:
            otpValue = 0
            subsModel = 0
            subsValidity = None
            alertUser = None
            dbManager = DBManager()
            otpValue, subsModel, subsValidity, alertUser = registerUser(user, forceFetch=True, query=query)
            if is_subscription_enabled:
                if alertUser is not None and len(alertUser.scannerJobs) > 0:
                    scannerJobsSubscribed = ", ".join(j for j in alertUser.scannerJobs if j)
                    if len(scannerJobsSubscribed) > 0:
                        scannerJobsSubscribed = f"Subscribed to [{scannerJobsSubscribed}]"
                if alertSubscriptionsAvailable(user) and hasattr(dbManager, "standingSubscriptions"):
                    plans = dbManager.standingSubscriptions(user.id)
                    if plans:
                        scannerJobsSubscribed = f"{scannerJobsSubscribed}\nYour Alert Subscriptions:\n" + "\n".join(AlertSubs.describePlan(p) for p in plans) + "\n"
            else:
                scannerJobsSubscribed = "Alert subscription is currently unavailable. Please check back later."
        except Exception as e: # pragma: no cover
            logger.error(e)
            pass
        userText = f"<b>UserID</b> : <code>{user.id}</code>"
        try:
            if is_subscription_enabled:
                # Test mode: the package/plan details are sent to OWNER_USER only.
                if alertSubscriptionsAvailable(user):
                    subscriptionModelNames = "\n<pre>Following basic and premium subscription models are available. Premium subscription allows for unlimited premium scans:\n"
                    for name, value in PKUserSusbscriptions().subscriptionKeyValuePairs.items():
                        if name == PKSubscriptionModel.No_Subscription.name:
                            subscriptionModelNames = f"{subscriptionModelNames}\n₹ {str(value).ljust(6)}: {name} (Only Basic Scans are free)\n"
                        else:
                            subscriptionModelNames = f"{subscriptionModelNames}\n₹ {str(value).ljust(6)}: {name}"
                    subscriptionModelNames = f"{subscriptionModelNames}{AlertSubs.autoRenewText()}"
                    subscriptionModelNames = f"{subscriptionModelNames}</pre>\n💳 Tap <b>/pay</b> to scan the UPI QR code and subscribe, or <a href='https://github.com/sponsors/pkjmesra?frequency=recurring&sponsor=pkjmesra&cache={int(time() / 86400)}'><b>sponsor</b></a>"

                subscriptionModelName = PKUserSusbscriptions().subscriptionValueKeyPairs[subsModel]
                if subscriptionModelName != PKSubscriptionModel.No_Subscription.name:
                    subscriptionModelName = f"{subscriptionModelName} (Expires on: {subsValidity})"
            else:
                subscriptionModelName = PKSubscriptionModel.No_Subscription.name
                subscriptionModelNames = ""
        except Exception as e:
            logger.error(e)
            subscriptionModelName = PKSubscriptionModel.No_Subscription.name
            pass
        # Test mode: the plan, expiry, alerts balance and plan list are shown to OWNER_USER only.
        planDetails = AlertSubs.otpPlanDetails(
            user, OWNER_USER, subscriptionModelName, alertUser.balance if alertUser is not None else 0,
            scannerJobsSubscribed, subscriptionModelNames)
        onFreePlan = (str(subscriptionModelName).startswith(PKSubscriptionModel.No_Subscription.name)
                      and not (alertUser is not None and len(alertUser.scannerJobs) > 0))
        freeScans = freeScanNotice(onFreePlan)
        if sendOTP:
            if not otpValue or str(otpValue).strip() in ("", "0"):
                updatedResults = TelegramUI.otp_unavailable_card(user.id)
            else:
                updatedResults = TelegramUI.otp_card(user.id, otpValue, planDetails, free_scan_html=freeScans)
        else:
            infoLines = [planDetails.strip("\n")] if planDetails and planDetails.strip() else []
            if freeScans:
                infoLines += ([""] if infoLines else []) + [freeScans]
            updatedResults = TelegramUI.card("Your subscription", icon="💳", lines=infoLines) if infoLines else TelegramUI.status_card("info", "Your subscription", "No plan details to show right now.")
        
        #Add new buttons with alert subscription options to cancel
        if alertSubscriptionsAvailable(user) and alertUser is not None:
            stoppable = list(alertUser.scannerJobs)
            if hasattr(dbManager, "standingSubscriptions"):
                stoppable += [p["scannerId"] for p in dbManager.standingSubscriptions(user.id)]
            buttonDict = {}
            for scannerJob in dict.fromkeys(stoppable):
                if len(scannerJob) > 0:
                    buttonDict[f"CAN_{scannerJob}"] = f"Stop {scannerJob} 🔔"
            if hasattr(dbManager, "standingSubscriptions"):
                for p in dbManager.standingSubscriptions(user.id):
                    if p.get("autoRenew") and p.get("plan") != AlertSubs.CREDITS:
                        buttonDict[f"{AlertSubs.STOP_AUTO_RENEW_PREFIX}{p['scannerId']}"] = f"Stop auto-renew {AlertSubs.describePlan(p).split(' - ')[0]}"
            if buttonDict:
                reply_markup = addNewButtonsToReplyMarkup(reply_markup, buttonDict)

    if hasattr(updateCarrier, "reply_text"):
        updateCarrier.reply_text(text=sanitiseTexts(updatedResults), reply_markup=reply_markup, parse_mode="HTML")
    elif hasattr(updateCarrier, "edit_message_text"):
        editMessageText(query=updateCarrier, editedText=sanitiseTexts(updatedResults), reply_markup=reply_markup)
    shareUpdateWithChannel(update=update, context=context, optionChoices=f"/otp\n{updatedResults}")
    return START_ROUTES


def subscribeToScannerAlerts(update: Update, context: CallbackContext) -> str:
    """
    Subscribe a user to automated scanner alerts for a specific scanner.
    
    Checks user's balance and subscription status before processing subscription.
    
    Args:
        update: Telegram update object
        context: Callback context
        
    Returns:
        str: START_ROUTES conversation state
    """
    updateCarrier = None
    if update is None:
        return
    else:
        if update.callback_query is not None:
            updateCarrier = update.callback_query
        if update.message is not None:
            updateCarrier = update.message
        if updateCarrier is None:
            return
    # Get user that sent /start and log his name
    user = updateCarrier.from_user
    query = update.callback_query
    if query is None:
        start(update, context)
        return START_ROUTES
    if query is not None:
        try:
            query.answer(text="Processing your request...", show_alert=False, timeout=PROGRESS_RESPONSE_TIMEOUT)
        except Exception as e:
            logger.error(f"Error answering callback query: {e}")
    choice = AlertSubs.parseRenewChoiceRequest(query.data)
    if choice is not None:
        # An All_Scans package was tapped: ask once whether it should renew itself
        editMessageText(query=query, editedText=AlertSubs.renewChoiceText(*choice),
                        reply_markup={"inline_keyboard": AlertSubs.renewChoiceButtons(*choice)})
        return START_ROUTES
    parsed = AlertSubs.parseSubscribeRequest(query.data)
    if parsed is None:
        start(update, context)
        return START_ROUTES
    plan, scanId, autoRenew = parsed
    sendAnalytics(str(query.data).upper(),user.id)
    global bot_available
    if not bot_available:
        # Bot is running but is running in unavailable mode.
        # Sometimes, either the payment does not go through or 
        # it takes time to process the last month's payment if
        # done in the past 24 hours while the last date was today.
        # If that happens, we won't be able to run bots or scanners
        # without incurring heavy charges. Let's run in the 
        # unavailable mode instead until this gets fixed.
        start(update, context)
        return START_ROUTES
    menuText = ""
    if not alertSubscriptionsAvailable(user):
        menuText = "Alert subscription is currently unavailable. Please check back later."
        editMessageText(query=query, editedText=sanitiseTexts(menuText), reply_markup=default_markup(user=user))
        return START_ROUTES

    scanId = AlertSubs.canonicalScanId(scanId)
    requiredBalance = AlertSubs.priceForScan(scanId, plan)
    allScans = AlertSubs.isAllScansPlan(plan)
    what = AlertSubs.PACKAGE_NAMES[plan] if allScans else scanId
    if not allScans and AlertSubs.monitorOptionForScanId(scanId) is None:
        menuText = f"<b>{scanId}</b> cannot be subscribed to for automated alerts."
        editMessageText(query=query, editedText=sanitiseTexts(menuText), reply_markup=default_markup(user=user))
        return START_ROUTES
    # upi://pay?pa=PKScreener@APL&pn=PKScreener&cu=INR
    payWall = "💳 Tap <b>/pay</b> to scan the UPI QR code, then confirm with your screenshot or UTR."
    dbManager = DBManager()
    # A single-scan plan holds exactly one scan; extra scans need an All_Scans package.
    subscribeAllowed, denialReason = Entitlements.canSubscribeToScan(dbManager, user.id, scanId, plan)
    if not subscribeAllowed:
        menuText = f"{Entitlements.denialText(denialReason, scanId)}\nClick /start if you want to restart the session."
        editMessageText(query=query, editedText=sanitiseTexts(menuText), reply_markup=default_markup(user=user))
        return START_ROUTES
    # Charge and register atomically: never subscribes without enough balance.
    status, balance = AlertSubs.subscribeUser(
        dbManager, user.id, scanId, requiredBalance, plan=plan,
        chargedFor=AlertSubs.firstChargeDay() if plan == AlertSubs.CREDITS else None,
        autoRenew=autoRenew)
    if status == AlertSubs.SUBSCRIBED:
        validity = {
            AlertSubs.DAILY: "It is valid only for today during Market Hours and resets right after that. <b>You will need to re-subscribe if you need it on the next market open day</b>.",
            AlertSubs.ALL_1D: "You will receive every alert raised today during Market Hours. It ends right after the close.",
            AlertSubs.ALL_1W: "You will receive every alert on each market day for the next 7 days (including today). Unused days are not refunded.",
            AlertSubs.ALL_1M: "You will receive every alert on each market day for the next 30 days (including today). Unused days are not refunded.",
            AlertSubs.ALL_6M: "You will receive every alert on each market day for the next 182 days (including today). Unused days are not refunded.",
            AlertSubs.ALL_1Y: "You will receive every alert on each market day for the next 365 days (including today). Unused days are not refunded.",
            AlertSubs.CREDITS: f"It renews automatically: ₹ {requiredBalance} is taken from your alerts balance on each market day, for as long as the balance lasts. You will be told when it stops. Stop it any time from the Subscriptions button.",
        }[plan]
        menuText = f"You have been added to receive the alerts for <b>{what}</b> ({AlertSubs.PLAN_LABELS[plan]}). ₹ {requiredBalance} was deducted; your balance is now <b>₹ {balance}</b>. {validity} Thank you for trusting PKScreener!"
        if autoRenew and plan != AlertSubs.CREDITS:
            menuText = f"{menuText}\n<b>Auto-renew is on</b>: when this validity ends, ₹ {requiredBalance} will be deducted from your alerts balance at the next market open and the package continues. If your balance is short it stops and you will be told. You can turn it off from the Subscriptions button."
        markNotifiedIfMarketOpen(user.id)
        ensureSubscriptionMonitor(scanId, user)
        refreshConsoleAccess(user.id)
    elif status == AlertSubs.ALREADY_SUBSCRIBED:
        menuText = f"You are already subscribed to <b>{what}</b> (or a package that covers it) ! Alerts will be delivered as and when they are raised during market hours on a market-open day. <b>You need to subscribe every morning for any specific alert.</b>"
        ensureSubscriptionMonitor(scanId, user)
    elif status == AlertSubs.INSUFFICIENT_BALANCE:
        menuText = f"You need at least <b>₹ {requiredBalance}</b> to subscribe to <b>{what} alerts ({AlertSubs.PLAN_LABELS[plan]})</b> ! Your current balance <b>₹ {balance}</b> is <b>insufficient</b>. {payWall}"
    else:
        menuText = "We couldn't update your subscription, and you have not been charged. Please try again in a little while or reach out to @ItsOnlyPK."

    menuText = f"{menuText}\nClick /start if you want to restart the session."
    editMessageText(query=query, editedText=sanitiseTexts(menuText), reply_markup=default_markup(user=user))
    return START_ROUTES


subscription_monitor_proc = None
subscription_monitor_options = None


def subscriptionMonitorArgs(options):
    """CLI arguments of the headless monitor that raises alerts for the subscribed scans."""
    appLogsEnabled = ("PKDevTools_Default_Log_Level" in os.environ.keys() or sys.argv[0].endswith(".py"))
    from PKDevTools.classes.System import PKSystem
    _, _, _, _, sysArch = PKSystem.get_platform()
    launcher = f"/home/runner/work/PKScreener/PKScreener/pkscreenercli_{sysArch}.bin" if "MONITORING_BOT_RUNNER" in os.environ.keys() else "pkscreener"
    launcher = f"python3.12 {launcher}" if launcher.endswith(".py") else launcher
    # No --telegram: that mode shares monitor_outputs_*.txt with the dashboard monitor and a
    # second instance would exit. Alerts go to the subscribers straight from the monitor.
    return launcher.split(" ") + ["-a", "Y", "-m", "~".join(options), "-l" if appLogsEnabled else "-p"]


standing_plans_activated_on = None
standing_plans_failed_attempts = 0
# The watchdog calls this every minute. A renewal that hit a transient DB error is retried on the next
# tick; after this many failed rounds (about half an hour) the day is closed so the DB is not hammered.
STANDING_PLANS_MAX_RETRIES = 30


def activateStandingPlansOncePerDay(dbManager):
    """
    First thing on a market day: bring back the weekly / monthly / credits subscriptions the
    daily reset kept, charge each credits subscription its day, renew the auto-renew plans, and tell
    users whose plan ended, renewed or lapsed. Safe to call repeatedly (and after a bot restart):
    once a day has been handled it does nothing; a day with an unfinished renewal is retried.
    """
    global standing_plans_activated_on, standing_plans_failed_attempts
    today = PKDateUtilities.currentDateTime().strftime("%Y-%m-%d")
    if standing_plans_activated_on == today:
        return
    try:
        outcome = dbManager.restoreStandingSubscriptions(charge=True)
    except Exception as e:  # pragma: no cover
        logger.error(f"activateStandingPlansOncePerDay failed (will retry): {e}")
        return
    failed = outcome.get("failed") or []
    if failed:
        standing_plans_failed_attempts += 1
        logger.warning(f"{len(failed)} standing plan(s) could not be renewed yet "
                       f"(attempt {standing_plans_failed_attempts}/{STANDING_PLANS_MAX_RETRIES}): {failed}")
        if standing_plans_failed_attempts >= STANDING_PLANS_MAX_RETRIES:
            standing_plans_activated_on = today   # give up for today
            standing_plans_failed_attempts = 0
    else:
        standing_plans_activated_on = today
        standing_plans_failed_attempts = 0
    from PKDevTools.classes.Telegram import send_message
    for userId, text in AlertSubs.endOfSubscriptionNotices(outcome):
        try:
            send_message(message=text, userID=int(userId), parse_type="HTML")
        except Exception as e: # pragma: no cover
            logger.error(e)
    for userId, _, _ in outcome.get("renewed", []):
        refreshConsoleAccess(userId)


def ownerSetPlan(update: Update, context: CallbackContext):
    """Owner-only: /setplan <PLAN|DAILY|PIPED|RESET> [PRICE] [DAYS]"""
    user = update.effective_user
    if not user or str(user.username or "").lower() != OWNER_USER.lower():
        return
    parts = (update.message.text or "").split()[1:]
    db = DBManager()
    if not parts:
        update.message.reply_text("Usage: /setplan <DAILY|PIPED|ALL_1D|ALL_1W|ALL_1M|ALL_6M|ALL_1Y|RESET> [price] [days]")
        return
    plan = parts[0].upper()
    if plan == "RESET":
        db.resetPlanConfig(parts[1].upper() if len(parts) > 1 else None)
        AlertSubs.getDynamicPlanConfig(force_refresh=True)
        update.message.reply_text("✅ Plan config reset to defaults.")
        return
    price = float(parts[1]) if len(parts) > 1 else None
    days = int(parts[2]) if len(parts) > 2 else None
    ok = db.setPlanConfig(plan, price=price, validityDays=days)
    AlertSubs.getDynamicPlanConfig(force_refresh=True)
    update.message.reply_text(f"{'✅ Updated' if ok else '❌ Failed'} {plan}: price={price}, days={days}")


def ownerExtendPlan(update: Update, context: CallbackContext):
    """Owner-only: /extendplan <ALL_1W|ALL_1M|...|USERID> <EXTRA_DAYS>"""
    user = update.effective_user
    if not user or str(user.username or "").lower() != OWNER_USER.lower():
        return
    parts = (update.message.text or "").split()[1:]
    if len(parts) < 2 or not parts[1].lstrip("-").isdigit():
        update.message.reply_text("Usage: /extendplan <PLAN_NAME|USERID> <EXTRA_DAYS>")
        return
    target, extra_days = parts[0].upper(), int(parts[1])
    db = DBManager()
    affected = (db.extendStandingPlan(extraDays=extra_days, userID=int(target))
                if target.isdigit() else db.extendStandingPlan(extraDays=extra_days, plan=target))
    for uid in affected:
        refreshConsoleAccess(uid)
    update.message.reply_text(f"✅ Extended {target} by {extra_days} day(s) for {len(affected)} user(s).")


def ownerGiveawayPlan(update: Update, context: CallbackContext):
    """Owner-only: /giveaway <USERID> <ALL_1D|ALL_1W|ALL_1M|ALL_6M|ALL_1Y> [DAYS]"""
    user = update.effective_user
    if not user or str(user.username or "").lower() != OWNER_USER.lower():
        return
    parts = (update.message.text or "").split()[1:]
    if len(parts) < 2 or not parts[0].isdigit():
        update.message.reply_text("Usage: /giveaway <USERID> <ALL_1D|ALL_1W|ALL_1M|ALL_6M|ALL_1Y> [DAYS]")
        return
    uid, plan = int(parts[0]), parts[1].upper()
    days = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else None
    ok, valid_until = DBManager().grantComplimentaryPlan(uid, plan, validityDays=days)
    if ok:
        refreshConsoleAccess(uid)
        update.message.reply_text(f"🎁 Granted {plan} to {uid} until {valid_until} (₹ 0). Wait for 15 minutes to take effect.")
    else:
        update.message.reply_text(f"❌ Could not grant {plan} to {uid}.")

def _grantUserAlertScans(uid: int, raw_scans_text: str, owner_user, bot=None) -> str:
    """Subscribe ``uid`` to one or more comma/space-separated scan IDs at ₹ 0 for market-hours alerts."""
    tokens = [t.strip() for t in re.split(r"[\s,]", str(raw_scans_text or "")) if t.strip()]
    scan_ids = list(dict.fromkeys(AlertSubs.canonicalScanId(t) for t in tokens if AlertSubs.canonicalScanId(t)))
    if not scan_ids:
        return TelegramUI.status_card("error", "No scan IDs provided", "Provide one or more scan IDs (e.g. X_12_9_2.5, P_1_1_12).")

    dbMgr = DBManager()
    added, already, invalid, failed = [], [], [], []
    for sid in scan_ids:
        if AlertSubs.monitorOptionForScanId(sid) is None:
            invalid.append(sid)
            continue
        status, _ = AlertSubs.subscribeUser(dbMgr, uid, sid, price=0, plan=AlertSubs.DAILY)
        if status == AlertSubs.SUBSCRIBED:
            added.append(sid)
        elif status == AlertSubs.ALREADY_SUBSCRIBED:
            already.append(sid)
        else:
            failed.append(sid)

    active = added + already
    if active:
        markNotifiedIfMarketOpen(uid)
        ensureSubscriptionMonitor(active[0], owner_user)
        refreshConsoleAccess(uid)
    if added and bot is not None:
        try:
            user_card = TelegramUI.card(
                "Scan alerts enabled", icon="🔔",
                lines=["You have been subscribed to receive live market-hours alerts (NSE, IST) for:"]
                      + [f"▸ <b>{TelegramUI.esc(s)}</b>" for s in added],
                footer="⏰ New matching stocks will be sent here as they appear during market hours.",
            )
            bot.send_message(chat_id=uid, text=user_card, parse_mode="HTML")
        except Exception as e:
            logger.debug(f"Could not notify user {uid} of added alert scans: {e}")

    lines = [TelegramUI.kv("🆔", "UserID", uid, code=True)]
    if added:
        lines.append(TelegramUI.kv("✅", "Subscribed", ", ".join(added), code=True))
    if already:
        lines.append(TelegramUI.kv("ℹ️", "Already active", ", ".join(already), code=True))
    if invalid:
        lines.append(TelegramUI.kv("⚠️", "Invalid scan IDs", ", ".join(invalid), code=True))
    if failed:
        lines.append(TelegramUI.kv("❌", "Failed", ", ".join(failed), code=True))
    icon = "✅" if (added or already) and not (invalid or failed) else ("⚠️" if (added or already) else "❌")
    return TelegramUI.card("Alert scans updated", icon=icon, lines=lines)


def ownerAddAlertScans(update: Update, context: CallbackContext):
    """Owner-only: /addalerts <USERID> <SCAN_ID1>[,SCAN_ID2 ...]"""
    user = update.effective_user
    if not user or str(user.username or "").lower() != OWNER_USER.lower():
        return
    parts = (update.message.text or "").split(None, 2)
    if len(parts) < 3 or not parts[1].strip().isdigit():
        update.message.reply_text("Usage: /addalerts <USERID> <SCAN_ID1>[,SCAN_ID2 ...]\nExample: /addalerts 12345678 X_12_9_2.5, P_1_1_12")
        return
    card_html = _grantUserAlertScans(int(parts[1].strip()), parts[2], user, bot=context.bot)
    update.message.reply_text(card_html, parse_mode="HTML")


refunds_settled_on = None
settle_timer = None


def settleRefundsAndNotify():
    """
    After the close: reverse the one-day charges of users who were sent no alert all day, and tell each
    of them why, their current balance and what they remain subscribed to. Once a day; each charge can
    only ever be reversed once, so a user who already cancelled (and was refunded) is not refunded again.
    """
    global refunds_settled_on
    today = PKDateUtilities.currentDateTime().strftime("%Y-%m-%d")
    if refunds_settled_on == today or not AlertSubs.isSubscriptionEnabled():
        return []
    refunds_settled_on = today
    notices = []
    rearm = threading.Timer(20 * 3600, scheduleEndOfDaySettlement)  # the bot may keep running for days
    rearm.daemon = True
    rearm.start()
    try:
        notices = AlertSubs.settleDayRefunds(DBManager())
        from PKDevTools.classes.Telegram import send_message
        for userId, text in notices:
            try:
                send_message(message=text, userID=int(userId), parse_type="HTML")
            except Exception as e: # pragma: no cover
                logger.error(e)
    except Exception as e: # pragma: no cover
        logger.error(e)
    return notices


def scheduleEndOfDaySettlement():
    """Run settleRefundsAndNotify a couple of minutes after today's close (or now, if the bot started after it)."""
    global settle_timer
    try:
        if not AlertSubs.isSubscriptionEnabled():
            return
        if not isNseTradingDay():  # nothing to settle today; look again later (the bot may run for days)
            settle_timer = threading.Timer(6 * 3600, scheduleEndOfDaySettlement)
            settle_timer.daemon = True
            settle_timer.start()
            return
        from datetime import timedelta
        now = PKDateUtilities.currentDateTime()
        close = PKDateUtilities.currentDateTime(simulate=True, hour=MarketHours().closeHour, minute=MarketHours().closeMinute) + timedelta(minutes=2)
        if now >= close:
            threading.Thread(target=settleRefundsAndNotify, daemon=True).start()
        else:
            settle_timer = threading.Timer((close - now).total_seconds(), settleRefundsAndNotify)
            settle_timer.daemon = True
            settle_timer.start()
    except Exception as e: # pragma: no cover
        logger.error(e)


def inSubscriptionWindow():
    """Market-open day, from a few minutes before the open (the timer fires at ~9:14) to the close."""
    from datetime import timedelta
    now = PKDateUtilities.currentDateTime()
    opens = PKDateUtilities.currentDateTime(simulate=True, hour=MarketHours().openHour, minute=MarketHours().openMinute) - timedelta(minutes=5)
    closes = PKDateUtilities.currentDateTime(simulate=True, hour=MarketHours().closeHour, minute=MarketHours().closeMinute)
    return opens <= now <= closes and isNseTradingDay(now)


def _spawnSubscriptionMonitor(options):
    """
    Start the alert monitor as its own process, in its own session, with its output going to a
    log file (``subscription_monitor.log`` in the user data dir) instead of the bot's console.
    """
    from subprocess import Popen, DEVNULL
    from PKDevTools.classes import Archiver
    logFile = open(os.path.join(Archiver.get_user_data_dir(), "subscription_monitor.log"), "ab")
    try:
        return Popen(subscriptionMonitorArgs(options), stdin=DEVNULL, stdout=logFile, stderr=logFile,
                     start_new_session=(os.name != "nt"))
    finally:
        logFile.close()  # the child keeps its own copy of the descriptor


def _openNoticeLedger(dbManager=None):
    from PKDevTools.classes import Archiver
    return AlertSubs.OpenNoticeLedger(dbManager or DBManager(), PKDateUtilities.currentDateTime().strftime("%Y-%m-%d"),
                                      localDir=Archiver.get_user_data_dir())


def markNotifiedIfMarketOpen(userId):
    """Someone who subscribes while the market is open was just told what they get: no open-of-day notice."""
    try:
        if isInMarketHours():
            _openNoticeLedger().mark(userId)
    except Exception as e: # pragma: no cover
        logger.error(e)


def sendMarketOpenNoticesOncePerDay(dbManager):
    """At the open, tell each subscribed user which alerts they have today. Once per user per day, restart-safe."""
    try:
        if isInMarketHours():
            AlertSubs.sendMarketOpenNotices(dbManager, _openNoticeLedger(dbManager))
    except Exception as e: # pragma: no cover
        logger.error(e)


watchdog_started = False
WATCHDOG_INTERVAL_SECONDS = 60


def subscriptionMonitorWatchdog(stop_event=None, interval=WATCHDOG_INTERVAL_SECONDS):
    """
    Keep the alert monitor alive for the whole bot life: every ``interval`` seconds start it if the
    market is open and it is not running (it also restarts one that crashed), and stop it after the
    close. The one-shot timer this replaces never armed if the bot was started before ~7:45 IST.
    """
    stop_event = stop_event or threading.Event()
    while not stop_event.is_set():
        try:
            launchSubscriptionMonitor()
        except Exception as e: # pragma: no cover
            logger.error(e)
        stop_event.wait(interval)


def startSubscriptionWatchdog():
    """Start the watchdog thread once (daemon: it ends with the bot); the monitor is terminated at exit."""
    global watchdog_started
    if watchdog_started or not AlertSubs.isSubscriptionEnabled():
        return False
    watchdog_started = True
    import atexit
    atexit.register(lambda: subscription_monitor_proc is not None and subscription_monitor_proc.poll() is None
                    and subscription_monitor_proc.terminate())
    threading.Thread(target=subscriptionMonitorWatchdog, name="subscription-monitor-watchdog", daemon=True).start()
    return True


def launchSubscriptionMonitor(force=False):
    """
    (Re)start the monitor that watches every scan that has a subscriber, as read from the DB
    (so it is correct after a bot restart). One process serves all subscribed scans; it is
    restarted only when the set of subscribed scans changes. Returns True if one is running.
    """
    global subscription_monitor_proc, subscription_monitor_options
    if not AlertSubs.isSubscriptionEnabled():
        return False
    try:
        if not inSubscriptionWindow():
            if subscription_monitor_proc is not None and subscription_monitor_proc.poll() is None:
                subscription_monitor_proc.terminate()  # market closed: today's subscriptions are over
            return False
        dbManager = DBManager()
        activateStandingPlansOncePerDay(dbManager)
        sendMarketOpenNoticesOncePerDay(dbManager)
        options = sorted(set(AlertSubs.activeScanOptions(dbManager).values()))
        if len(options) == 0:
            return False
        running = subscription_monitor_proc is not None and subscription_monitor_proc.poll() is None
        if running and options == subscription_monitor_options and not force:
            return True
        if running:
            subscription_monitor_proc.terminate()
        subscription_monitor_proc = _spawnSubscriptionMonitor(options)
        subscription_monitor_options = options
        logger.info(f"Subscription monitor launched for {len(options)} scan(s)")
        return True
    except Exception as e: # pragma: no cover
        logger.error(e)
        return False


def ensureSubscriptionMonitor(scanId, user):
    """After a subscription: make sure a monitor is watching this scan today."""
    if launchSubscriptionMonitor():
        return
    if not inSubscriptionWindow():
        # Subscribed before the open: the monitor is started at market open from the DB.
        return
    if AlertSubs.monitorOptionForScanId(scanId) is None:
        return  # an All_Scans package has no single scan to fall back to
    # Could not start it here: fall back to a dedicated alerts job for this scan.
    run_workflow(f"{scanId}_{user.id}", str(user.id), f'--systemlaunched -a y -m {AlertSubs.monitorOptionForScanId(scanId)}', workflowType="S")


def trigger_prod_scans_workflow(repo="PKScreener", owner="pkjmesra",workflow_name="w7-workflow-prod-scans-trigger.yml", github_token=None):
    """
    Trigger the production scans workflow via GitHub Actions.
    
    Returns:
        bool: True if workflow was triggered successfully, False otherwise
    """
    try:
        result = None
        logger.info("Attempting to trigger production scans workflow...")
        
        if not github_token:
            # Get GitHub token from environment
            github_tokens = [PKEnvironment().allSecrets.get('CI_PAT'), PKEnvironment().allSecrets.get('GITHUB_TOKEN'), PKEnvironment().allSecrets.get("PKG")]
            github_token = github_tokens[0]
        
        if not github_token:
            logger.error("No GitHub token found, cannot trigger workflow")
            return False, result
        
        # Use run_workflow with correct parameters
        result = run_workflow(
            repo=repo, 
            owner=owner,
            workflow_name=workflow_name,
            ghp_token=github_token,
            workflowType=""
        )
        
        if result and result.status_code == 204:
            logger.info(f"✅ Successfully triggered {workflow_name} workflow in {repo} repository at {PKDateUtilities.currentDateTime()}")
            return True, result
        else:
            index = github_tokens.index(github_token)
            logger.error(f"Failed to trigger workflow {workflow_name} in {repo} repository at {PKDateUtilities.currentDateTime()}: {str(result.status_code)+ ':'+ str(result.content) if result is not None else 'No response'}")
            if len(github_tokens) > 0 and github_token == github_tokens[len(github_tokens) - 1]:
                logger.error("All GitHub tokens have been tried and failed.")
                return False, result
            elif len(github_tokens) > index + 1:
                logger.info("Trying next GitHub token...")
                return trigger_prod_scans_workflow(repo, owner, workflow_name, github_tokens[index + 1])
            else:
                return False, result
            
    except Exception as e:
        logger.error(f"Error triggering production scans workflow: {e}")
        return False, result


def scheduled_workflow_trigger(triggers: List[Tuple[int, int, str, str]]):
    """
    Background thread that triggers workflows at scheduled IST times.
    
    Args:
        triggers: List of (hour, minute, repo, workflow_name) tuples.
                  Example: [(9, 43, "PKScreener", "w7-workflow-prod-scans-trigger.yml"),
                            (15, 33, "PKBrokers", "w1-workflow-history-data-parent.yml")]
    """
    global _trigger_stop_event
    
    ist = pytz.timezone('Asia/Kolkata')
    last_date = None
    triggered_today = set()   # stores (hour, minute) that have been triggered (time-only key)
    
    logger.info(f"🕐 Scheduled workflow thread started. Triggers: {[(h,m) for h,m,_,_ in triggers]}")
    
    while not _trigger_stop_event.is_set():
        now = datetime.now(ist)
        current_date = now.date()
        current_hour = now.hour
        current_minute = now.minute
        
        # Reset at midnight
        if current_date != last_date:
            triggered_today.clear()
            last_date = current_date
            logger.debug(f"New day {current_date} – reset triggered set")
        github_token = None
        # Check each trigger
        for hour, minute, repo, wf_name in triggers:
            key = (hour, minute)
            if key not in triggered_today and current_hour == hour and current_minute == minute:
                logger.info(f"🕐 Trigger time {hour:02d}:{minute:02d} IST reached – firing workflow {wf_name}")
                success,response = trigger_prod_scans_workflow(repo=repo, workflow_name=wf_name, github_token=github_token)
                if success:
                    triggered_today.add(key)
                    logger.info(f"✅ Triggered {wf_name} successfully")
                else:
                    logger.warning(f"⚠️ Failed to trigger {repo}/{wf_name}, will retry next minute: {response.status_code}: {response.content}")
                    github_token = PKEnvironment().allSecrets.get('CI_PAT')
                    continue   # re-check after retry
        
        # Determine sleep interval based on next pending trigger (if any)
        if len(triggered_today) == len(triggers):
            # All done today
            sleep_interval = 3600
        else:
            now_minutes = current_hour * 60 + current_minute
            # Find smallest future minute among non-triggered times
            next_minutes = [h*60 + m for (h,m,_,_) in triggers if (h,m) not in triggered_today]
            if next_minutes:
                next_trigger = min(next_minutes)
                minutes_until = next_trigger - now_minutes
                if minutes_until <= 5:
                    sleep_interval = 30
                elif minutes_until <= 60:
                    sleep_interval = 60
                else:
                    sleep_interval = 600
            else:
                sleep_interval = 3600
        
        # Sleep in chunks to allow early stop
        chunk = min(10, sleep_interval)
        for _ in range(sleep_interval // chunk):
            if _trigger_stop_event.is_set():
                break
            sleep(chunk)
        if sleep_interval % chunk and not _trigger_stop_event.is_set():
            sleep(sleep_interval % chunk)
    
    logger.info("🛑 Scheduled workflow thread stopped")


def get_workflow_triggers():
    """Return default (hour, minute, repo, workflow) triggers; the prod scans time comes from the ini file."""
    try:
        configManager.getConfig(ConfigManager.parser)
    except Exception as e:  # pragma: no cover
        logger.warning(f"Could not load config, using default trigger time: {e}")
    hour, minute = configManager.prodScansTriggerHourMinute
    return [
        (hour, minute, "PKScreener", "w7-workflow-prod-scans-trigger.yml"),
        (15, 30, "PKBrokers", "w1-workflow-history-data-parent.yml")
    ]


def start_scheduled_workflow(triggers=None):
    """Start background thread for daily workflow triggers."""
    global _trigger_thread, _trigger_stop_event
    
    if triggers is None:
        triggers = get_workflow_triggers()
    
    stop_scheduled_workflow()   # ensure clean stop
    
    _trigger_stop_event = threading.Event()
    _trigger_thread = threading.Thread(
        target=scheduled_workflow_trigger,
        args=(triggers,),
        daemon=True
    )
    _trigger_thread.start()
    
    times_str = ", ".join([f"{h:02d}:{m:02d}" for h,m,_,_ in triggers])
    logger.info(f"✅ Started background thread for workflow triggers at {times_str} IST")


def stop_scheduled_workflow():
    """Stop the background thread."""
    global _trigger_thread, _trigger_stop_event
    if _trigger_stop_event:
        _trigger_stop_event.set()
    if _trigger_thread and _trigger_thread.is_alive():
        _trigger_thread.join(timeout=5)
    _trigger_thread = None
    _trigger_stop_event = None
    logger.info("🛑 Stopped scheduled workflow thread")


def manual_trigger(update: Update, context: CallbackContext) -> None:
    """
    Manual command to test the workflow trigger. Usage: /trigger_scans
    
    Args:
        update: Telegram update object
        context: Callback context
    """
    if _shouldAvoidResponse(update):
        return
    updateCarrier = None
    if update is None:
        return
    else:
        if update.callback_query is not None:
            updateCarrier = update.callback_query
        if update.message is not None:
            updateCarrier = update.message
            update.message.reply_chat_action(telegram.ChatAction.TYPING)
        if updateCarrier is None:
            return
    user = update.effective_user
    # Only allow owner or admins to manually trigger
    if user.username != OWNER_USER:
        update.message.reply_text(TelegramUI.status_line("error", "You don't have permission to manually trigger scans."), parse_mode="HTML")
        return
    
    update.message.reply_text(TelegramUI.status_line("working", "Manually triggering production scans workflow..."), parse_mode="HTML")
    triggers = get_workflow_triggers()
    for hour, minute, repo, wf_name in triggers:
        logger.info(f"🕐 Trigger time {hour:02d}:{minute:02d} IST. Manually triggering – firing workflow {repo}/{wf_name}")
        success, response = trigger_prod_scans_workflow(repo=repo, workflow_name=wf_name)
        if success:
            update.message.reply_text(TelegramUI.status_line("success", f"{repo}/{wf_name} workflow triggered successfully!"), parse_mode="HTML")
        else:
            update.message.reply_text(TelegramUI.status_line("error", f"Failed to trigger workflow - {repo}/{wf_name}. Check logs for details: {response}"), parse_mode="HTML")
            if response.status_code in [401,403]:
                github_token = PKEnvironment().allSecrets.get('CI_PAT')
                success, response = trigger_prod_scans_workflow(repo=repo, workflow_name=wf_name, github_token=github_token)
                if success:
                    update.message.reply_text(TelegramUI.status_line("success", f"{repo}/{wf_name} workflow triggered successfully in the 2nd attempt!"), parse_mode="HTML")


def stop_trigger(update: Update, context: CallbackContext) -> None:
    """
    Manual command to stop the scheduled workflow trigger. Usage: /stop_trigger
    
    Args:
        update: Telegram update object
        context: Callback context
    """
    if _shouldAvoidResponse(update):
        return
    updateCarrier = None
    if update is None:
        return
    else:
        if update.callback_query is not None:
            updateCarrier = update.callback_query
        if update.message is not None:
            updateCarrier = update.message
            update.message.reply_chat_action(telegram.ChatAction.TYPING)
        if updateCarrier is None:
            return
    user = update.effective_user
    # Only allow owner or admins
    if user.username != OWNER_USER:
        update.message.reply_text(TelegramUI.status_line("error", "You don't have permission to stop the trigger."), parse_mode="HTML")
        return
    
    stop_scheduled_workflow()
    update.message.reply_text(TelegramUI.status_line("stop", "Scheduled workflow trigger stopped."), parse_mode="HTML")

def sendAnalytics(data, userId=""):
    try:
        PKAnalyticsService().send_event(category=AnalyticsCategory.BOT_CMD,
                                        action=AnalyticsAction.REQUEST,
                                        label=AnalyticsLabel.INFO,
                                        custom_dimensions={"menu_path":f"/{data}", 
                                                           "user_id":userId})
    except:
        pass

def XScanners(update: Update, context: CallbackContext) -> str:
    """
    Handle scanner menu navigation for X (scanner) commands.
    
    Args:
        update: Telegram update object
        context: Callback context
        
    Returns:
        str: START_ROUTES conversation state
    """
    updateCarrier = None
    if update is None:
        return
    else:
        if update.callback_query is not None:
            updateCarrier = update.callback_query
        if update.message is not None:
            updateCarrier = update.message
        if updateCarrier is None:
            return
    # Get user that sent /start and log his name
    user = updateCarrier.from_user
    query = update.callback_query
    if query is None:
        start(update, context)
        return START_ROUTES
    # This must be done before any time-consuming operations
    if query is not None:
        try:
            query.answer(text="Processing your request...", show_alert=False, timeout=PROGRESS_RESPONSE_TIMEOUT)
        except Exception as e:
            logger.error(f"Error answering callback query: {e}")
    data = str(query.data).upper().replace("C", "")
    sendAnalytics(str(query.data).upper(),user.id)
    if data[0:2] not in TOP_LEVEL_BUTTON_MENUS:
        # Someone is trying to send commands we do not support
        return start(update, context)
    global bot_available
    if not bot_available:
        # Bot is running but is running in unavailable mode.
        # Sometimes, either the payment does not go through or 
        # it takes time to process the last month's payment if
        # done in the past 24 hours while the last date was today.
        # If that happens, we won't be able to run bots or scanners
        # without incurring heavy charges. Let's run in the 
        # unavailable mode instead until this gets fixed.
        start(update, context)
        return START_ROUTES
    ########################### Intraday Monitor ##############################
    if data.startswith("MI"): # Intraday monitor
        if not canUseIntradayMonitor(user):
            return start(update, context)
        monitorIndex = int(data.split("_")[1])
        result_outputs, filePath = launchIntradayMonitor()
        if filePath is not None:
            filePath = f"{filePath}_{monitorIndex}.txt"
        monitorIndex += 1
        if monitorIndex >= configManager.maxDashboardWidgetsPerRow * configManager.maxNumResultRowsInMonitor:
            monitorIndex = 0
        try:
            if filePath is not None and os.path.exists(filePath):
                f = open(filePath, "r")
                result_outputs = f.read()
                f.close()
            start(update, context, updatedResults=result_outputs, monitorIndex=monitorIndex)
            return START_ROUTES
        except Exception as e: # pragma: no cover
            result_outputs = "Hmm...It looks like you caught us taking a break! Try again later :-)\nCycleTime shows how much it's taking us to download latest data and then perform each cycle of analysis for all configured scanners. We may be downloading the latest data right now."
            logger.info(e)
            logger.info(f"Could not read {filePath}")
            start(update, context, updatedResults=result_outputs, monitorIndex=monitorIndex)
            return START_ROUTES

    ########################### Scanners ##############################
    midSkip = "13" if data == "X" else "N"
    skipMenus = [midSkip]
    skipMenus.extend(INDEX_SKIP_MENUS_1_To_4)
    # Create the menu text labels
    menuText = (
        m1.renderForMenu(
            m0.find(data),
            skip=skipMenus,
            renderStyle=MenuRenderStyle.STANDALONE,
        )
        .replace("     ", "")
        .replace("    ", "")
        .replace("  ", "")
        .replace("\t", "")
        .replace(colorText.FAIL, "").replace(colorText.END, "").replace(colorText.WHITE, "")
    )
    menuText = f"{menuText}\n\nH > Home"
    menuText = f"{menuText}\n\nP2 > More Options"

    # Create the menu buttons
    mns = m1.renderForMenu(
        m0.find(data),
        skip=skipMenus,
        asList=True,
    )
    mns.append(menu().create("H", "Home", 2))
    mns.append(menu().create("P2", "Next", 2))
    inlineMenus = []
    for mnu in mns:
        inlineMenus.append(
            InlineKeyboardButton(
                mnu.menuKey, callback_data=str(f"{query.data}_{mnu.menuKey}")
            )
        )
    keyboard = [inlineMenus]
    reply_markup = InlineKeyboardMarkup(keyboard)
    menuText = f"{menuText}\nClick /start if you want to restart the session."
    editMessageText(query=query, editedText=sanitiseTexts(menuText), reply_markup=reply_markup)
    registerUser(user)
    return START_ROUTES


def getinlineMenuListRow(keyboardRows=[]):
    """
    Get the first row from keyboard rows that has 7 or fewer buttons.
    
    Args:
        keyboardRows (list): List of keyboard row lists
        
    Returns:
        list: First row with 7 or fewer buttons, or None if no such row exists
    """
    for list in keyboardRows:
        if len(list) <= 7:
            return list


def Level2(update: Update, context: CallbackContext) -> str:
    """
    Handle second-level menu navigation for scanner options.
    
    Processes user selections at level 2 of the menu hierarchy and
    either displays more options or launches the selected scanner.
    
    Args:
        update: Telegram update object
        context: Callback context
        
    Returns:
        str: START_ROUTES conversation state
    """
    keyboardRows = []
    index = 0
    menuText = ""
    while index <= 10:
        keyboardRows.append([])
        index += 1

    menuText = "Hmm...It looks like you caught us taking a break! Try again later :-)"
    mns = []
    updateCarrier = None
    shouldSendUpdate = False
    if update is None:
        return
    else:
        if update.callback_query is not None:
            updateCarrier = update.callback_query
        if update.message is not None:
            updateCarrier = update.message
        if updateCarrier is None:
            return
    # Get user that sent /start and log his name
    user = updateCarrier.from_user

    query = update.callback_query
    if query is not None:
        try:
            query.answer(text="Processing your request...", show_alert=False, timeout=PROGRESS_RESPONSE_TIMEOUT)
        except Exception as e:
            logger.error(f"Error answering callback query: {e}")
    preSelection = (
        str(query.data).upper().replace("C", "")
    )
    sendAnalytics(str(query.data).upper(),user.id)
    selection = preSelection.split("_")
    preSelection = f"{selection[0]}_{selection[1]}"
    if (str(selection[0]).upper() not in TOP_LEVEL_SCANNER_MENUS):
        start(update, context)
        return START_ROUTES
    global bot_available
    if not bot_available:
        # Bot is running but is running in unavailable mode.
        # Sometimes, either the payment does not go through or 
        # it takes time to process the last month's payment if
        # done in the past 24 hours while the last date was today.
        # If that happens, we won't be able to run bots or scanners
        # without incurring heavy charges. Let's run in the 
        # unavailable mode instead until this gets fixed.
        start(update, context)
        return START_ROUTES
    if str(selection[len(selection)-1]).upper() == "H": # Home button
        start(update, context)
        return START_ROUTES
    
    reply_markup = None
    if (len(selection) == 2 and selection[0] in ["X","B"] and selection[1] in ["P1","P2","P3"]) or \
        (len(selection) == 4 and selection[0] in ["P"] and selection[3] in ["P1","P2","P3"]): # Piped scan index options
        nextOption = ""
        if selection[1] == "P2" or (selection[0] in ["P"] and selection[3] == "P2"):
            skipMenus = INDEX_SKIP_MENUS_5_TO_9
            nextOption = "P3"
        elif selection[1] == "P3" or (selection[0] in ["P"] and selection[3] == "P3"):
            skipMenus = INDEX_SKIP_MENUS_10_TO_15
            nextOption = "P1"
        elif selection[1] == "P1" or (selection[0] in ["P"] and selection[3] == "P1"):
            skipMenus = INDEX_SKIP_MENUS_1_To_4
            nextOption = "P2"
        # Create the menu text labels
        menuText = (
            m1.renderForMenu(
                m0.find(selection[0] if selection[0] not in ["P"] else "X"),
                skip=skipMenus,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            .replace("     ", "")
            .replace("    ", "")
            .replace("  ", "")
            .replace("\t", "")
            .replace(colorText.FAIL, "").replace(colorText.END, "").replace(colorText.WHITE, "")
        )
        menuText = f"{menuText}\n\nH > Home"
        menuText = f"{menuText}\n\n{nextOption} > More Options"

        # Create the menu buttons
        mns = m1.renderForMenu(
            m0.find(selection[0] if selection[0] not in ["P"] else "X"),
            skip=skipMenus,
            asList=True,
        )
        mns.append(menu().create("H", "Home", 2))
        mns.append(menu().create(f"{nextOption}", "More Options", 2))
        for mnu in mns:
            activeInlineRow = getinlineMenuListRow(keyboardRows)
            prefix = (selection[0]+'_'+selection[1]+'_'+selection[2]) if selection[0] == "P" else selection[0]
            activeInlineRow.append(
                InlineKeyboardButton(mnu.menuKey, callback_data=str(f"C{prefix}_{mnu.menuKey}")))

        keyboard = keyboardRows
        reply_markup = InlineKeyboardMarkup(keyboard)
        menuText = f"{menuText}\nClick /start if you want to restart the session."
        editMessageText(query=query, editedText=sanitiseTexts(menuText), reply_markup=reply_markup)
        return START_ROUTES
    if len(selection) == 2 or (len(selection) == 3 and selection[2] == "P"):
        if str(selection[1]).isnumeric():
            # It's only level 2
            menuText = m2.renderForMenu(
                m1.find(selection[1]),
                skip=SCANNER_SKIP_MENUS_1_TO_6,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            menuText = menuText if menuText is not None else ""
            menuText = menuText + "\n\nP1 > More options"
            menuText = menuText + "\nH > Home"
            mns = m2.renderForMenu(
                m1.find(selection[1]),
                skip=SCANNER_SKIP_MENUS_1_TO_6,
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            if mns is not None:
                mns.append(menu().create("P1", "More Options", 2))
                mns.append(menu().create("H", "Home", 2))
        elif selection[1] in ["P1", "N"]:
            selection.extend(["", ""])
    elif len(selection) == 3:
        if selection[2] == "P1":
            menuText = m2.renderForMenu(
                m1.find(selection[1]),
                skip=SCANNER_SKIP_MENUS_7_TO_12,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            menuText = menuText + "\n\nP2 > More Options"
            menuText = menuText + "\nH > Home"
            mns = m2.renderForMenu(
                m1.find(selection[1]),
                skip=SCANNER_SKIP_MENUS_7_TO_12,
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            mns.append(menu().create("P2", "More Options", 2))
            mns.append(menu().create("H", "Home", 2))
        elif selection[2] == "P2":
            menuText = m2.renderForMenu(
                m1.find(selection[1]),
                skip=SCANNER_SKIP_MENUS_13_TO_18,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            menuText = menuText + "\n\nP3 > More Options"
            menuText = menuText + "\nH > Home"
            mns = m2.renderForMenu(
                m1.find(selection[1]),
                skip=SCANNER_SKIP_MENUS_13_TO_18,
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            mns.append(menu().create("P3", "More Options", 2))
            mns.append(menu().create("H", "Home", 2))
        elif selection[2] == "P3":
            skipMenusP3 = ["22" if selection[0] in ["X","B"] else 'M'] # #22 not in X, but should be available in P
            skipMenusP3.extend(SCANNER_SKIP_MENUS_19_TO_25)
            menuText = m2.renderForMenu(
                m1.find(selection[1]),
                skip=skipMenusP3,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            menuText = menuText + "\n\nP4 > More Options"
            menuText = menuText + "\nH > Home"
            mns = m2.renderForMenu(
                m1.find(selection[1]),
                skip=skipMenusP3,
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            mns.append(menu().create("P4", "More Options", 2))
            mns.append(menu().create("H", "Home", 2))
        elif selection[2] == "P4":
            menuText = m2.renderForMenu(
                m1.find(selection[1]),
                skip=SCANNER_SKIP_MENUS_26_TO_31,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            menuText = menuText + "\n\nP5 > More Options"
            menuText = menuText + "\nH > Home"
            mns = m2.renderForMenu(
                m1.find(selection[1]),
                skip=SCANNER_SKIP_MENUS_26_TO_31,
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            mns.append(menu().create("P5", "More Options", 2))
            mns.append(menu().create("H", "Home", 2))
        elif selection[2] == "P5":
            menuText = m2.renderForMenu(
                m1.find(selection[1]),
                skip=SCANNER_SKIP_MENUS_32_TO_37,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            menuText = menuText + "\n\nP6 > More Options"
            menuText = menuText + "\nH > Home"
            mns = m2.renderForMenu(
                m1.find(selection[1]),
                skip=SCANNER_SKIP_MENUS_32_TO_37,
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            mns.append(menu().create("P6", "More Options", 2))
            mns.append(menu().create("H", "Home", 2))
        elif selection[2] == "P6":
            menuText = m2.renderForMenu(
                m1.find(selection[1]),
                skip=SCANNER_SKIP_MENUS_38_TO_43,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            menuText = menuText + "\n\nP7 > More Options"
            menuText = menuText + "\nH > Home"
            mns = m2.renderForMenu(
                m1.find(selection[1]),
                skip=SCANNER_SKIP_MENUS_38_TO_43,
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            mns.append(menu().create("P7", "More Options", 2))
            mns.append(menu().create("H", "Home", 2))
        elif selection[2] == "P7":
            menuText = m2.renderForMenu(
                m1.find(selection[1]),
                skip=SCANNER_SKIP_MENUS_44_TO_47,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            menuText = menuText + "\nH > Home"
            mns = m2.renderForMenu(
                m1.find(selection[1]),
                skip=SCANNER_SKIP_MENUS_44_TO_47,
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            mns.append(menu().create("H", "Home", 2))
        elif str(selection[2]).isnumeric() and selection[0].lower() not in ["p"]:
            preSelection = f"{selection[0]}_{selection[1]}_{selection[2]}"
            if selection[2] in SCANNER_MENUS_WITH_SUBMENU_SUPPORT:
                menuText = m3.renderForMenu(
                    m2.find(selection[2]),
                    renderStyle=MenuRenderStyle.STANDALONE,
                    skip=["0","M","Z"],
                )
                mns = m3.renderForMenu(
                    m2.find(selection[2]),
                    asList=True,
                    renderStyle=MenuRenderStyle.STANDALONE,
                    skip=["0","M","Z"],
                )
                menuText = f"{menuText}\n\nH > Home"
                menuText = f"{menuText}\nClick /start if you want to restart the session."
                mns.append(menu().create("H", "Home", 2))
            else:
                if selection[2] == "4":  # Last N days
                    selection.extend(["D", ""])
                elif selection[2] == "5":  # RSI range
                    selection.extend(["D", "D"])
                elif selection[2] == "8":  # CCI range
                    selection.extend(["D", "D"])
                elif selection[2] == "9":  # Vol gainer ratio
                    selection.extend(["D", ""])
                elif selection[2] in SCANNER_MENUS_WITH_NO_SUBMENUS:  # Vol gainer ratio
                    selection.extend(["", ""])
    elif len(selection) == 4:
        preSelection = (
            str(query.data).upper().replace("C", "")
        )
    optionChoices = ""
    if len(selection) <= 3 and mns is not None:
        for mnu in mns:
            activeInlineRow = getinlineMenuListRow(keyboardRows)
            activeInlineRow.append(
                InlineKeyboardButton(
                    mnu.menuKey,
                    callback_data="C" + str(f"{preSelection}_{mnu.menuKey}"),
                )
            )
        keyboard = keyboardRows
        reply_markup = InlineKeyboardMarkup(keyboard)
    if (len(selection) >= 4 and selection[0].lower() not in ["p"]) or (len(selection) >= 3 and selection[0].lower() in ["p"]):
        if len(selection) == 4:
            if selection[2] in SCANNER_SUBMENUS_CHILDLEVEL_SUPPORT.keys() and selection[3] in SCANNER_SUBMENUS_CHILDLEVEL_SUPPORT[selection[2]]:
                m0.renderForMenu(
                    selectedMenu=None,
                    skip=TOP_LEVEL_SCANNER_SKIP_MENUS,
                    asList=True,
                    renderStyle=MenuRenderStyle.STANDALONE,
                )
                selectedMenu = m0.find(str(selection[0]).upper())
                m1.renderForMenu(
                    selectedMenu=selectedMenu,
                    skip=(
                        INDEX_COMMANDS_SKIP_MENUS_SCANNER
                        if ("x_" in preSelection.lower() or "p_" in preSelection.lower())
                        else INDEX_COMMANDS_SKIP_MENUS_BACKTEST
                    ),
                    asList=True,
                    renderStyle=MenuRenderStyle.STANDALONE,
                )
                selectedMenu = m1.find(str(selection[1]).upper())
                m2.renderForMenu(
                    selectedMenu=selectedMenu,
                    skip=UNSUPPORTED_COMMAND_MENUS,
                    asList=True,
                    renderStyle=MenuRenderStyle.STANDALONE,
                )
                if selection[2] in SCANNER_MENUS_WITH_SUBMENU_SUPPORT:
                    selectedMenu = m2.find(str(selection[2]).upper())
                    m3.renderForMenu(
                        selectedMenu=selectedMenu,
                        skip=["0","M","Z"],
                        asList=True,
                        renderStyle=MenuRenderStyle.STANDALONE,
                    )
                    selectedMenu = m3.find(str(selection[3]).upper())
                    menuText = m4.renderForMenu(
                        selectedMenu=selectedMenu,
                        renderStyle=MenuRenderStyle.STANDALONE,
                        skip=["0","M","Z"],
                    )
                    mns = m4.renderForMenu(
                        selectedMenu=selectedMenu,
                        asList=True,
                        renderStyle=MenuRenderStyle.STANDALONE,
                        skip=["0","M","Z"],
                    )
                    menuText = f"{menuText}\n\nH > Home"
                    mns.append(menu().create("H", "Home", 3))
                    menuText = f"{menuText}\nClick /start if you want to restart the session."
            if mns is not None:
                for mnu in mns:
                    activeInlineRow = getinlineMenuListRow(keyboardRows)
                    activeInlineRow.append(InlineKeyboardButton(mnu.menuKey, callback_data="C" + str(f"{preSelection}_{mnu.menuKey}"),))
                keyboard = keyboardRows
                reply_markup = InlineKeyboardMarkup(keyboard)
            if len(mns) == 0:
                menuText = ''
        elif len(selection) > 4 or (len(selection) >= 3 and selection[0].lower() in ["p"]):
            if (selection[0] in 'P' and ((len(selection) >= 4 and len(selection[3]) == 0) or (len(selection) == 3 and str(selection[2]).isnumeric()))):
                preSelection = str(query.data).upper().replace("C", "")
                skipMenus = ["N"]
                skipMenus.extend(INDEX_SKIP_MENUS_1_To_4)
                # Create the menu text labels
                menuText = (
                    m1.renderForMenu(
                        m0.find("X"),
                        skip=skipMenus,
                        renderStyle=MenuRenderStyle.STANDALONE,
                    )
                    .replace("     ", "")
                    .replace("    ", "")
                    .replace("  ", "")
                    .replace("\t", "")
                    .replace(colorText.FAIL, "").replace(colorText.END, "").replace(colorText.WHITE, "")
                )
                menuText = f"{menuText}\n\nH > Home"
                menuText = f"{menuText}\n\nP2 > More Options"

                # Create the menu buttons
                mns = m1.renderForMenu(
                    m0.find("X"),
                    skip=skipMenus,
                    asList=True,
                )
                mns.append(menu().create("H", "Home", 2))
                mns.append(menu().create("P2", "Next", 2))
                inlineMenus = []
                for mnu in mns:
                    inlineMenus.append(
                        InlineKeyboardButton(
                            mnu.menuKey, callback_data=str(f"C{preSelection}_{mnu.menuKey}")
                        )
                    )
                keyboard = [inlineMenus]
                reply_markup = InlineKeyboardMarkup(keyboard)
            elif len(mns) == 0:
                menuText = ''
        
        if menuText is None or len(menuText) == 0:
            optionChoices = (
                f"{selection[0]} > {selection[1]} > {selection[2]} > {selection[3]}".replace(" > >", "").strip()
            )
            optionChoices = f"{optionChoices}{f' > {selection[4]}' if len(selection) > 4 else ''}".replace(" > >", "").strip()
            expectedTime = f"{'10 to 15' if '> 15' in optionChoices else '1 to 2'}"
            is_subscription_enabled = bool(int(PKEnvironment().SUBSCRIPTION_ENABLED))
            if is_subscription_enabled:
                menuText = f"Thank you for choosing {optionChoices.replace(' >  > ', '')}. You will receive the notification/results in about {expectedTime} minutes. It generally takes 1-2 minutes for NSE (2000+) stocks.\nPKScreener had been free for a long time, but owing to cost/budgeting issues, only a basic set of features will always remain free for everyone. Consider donating to help cover the basic server costs or subscribe to premium, if not subscribed yet:\nUPI (India): <a href='https://tinyurl.com/v7h3t233'>PKScreener@APL</a>\nor <a href='https://github.com/sponsors/pkjmesra?frequency=recurring&sponsor=pkjmesra&cache={int(time() / 86400)}'>sponsor</a>"
            else:
                menuText = f"Thank you for choosing {optionChoices.replace(' >  > ', '')}. You will receive the notification/results in about {expectedTime} minutes. It generally takes 1-2 minutes for NSE (2000+) stocks.\nPKScreener is being made available for free for a long time. We incur costs to maintain the service. Consider donating to help cover the basic server and maintenance costs:\nUPI (India): <a href='https://tinyurl.com/v7h3t233'>PKScreener@APL</a>\nor <a href='https://github.com/sponsors/pkjmesra?frequency=recurring&sponsor=pkjmesra&cache={int(time() / 86400)}'>sponsor</a>"

            reply_markup = default_markup(user=user)
            options = ":".join(selection)
            shouldSendUpdate = launchScreener(
                options=options,
                user=query.from_user,
                context=context,
                optionChoices=optionChoices,
                update=update,
            )
            if not shouldSendUpdate:
                registerUser(user)
                return START_ROUTES
        try:
            if optionChoices != "" and Channel_Id is not None and len(str(Channel_Id)) > 0:
                context.bot.send_message(
                    chat_id=int(f"-{Channel_Id}"),
                    text=f"Name: <b>{query.from_user.first_name}</b>, Username:@{query.from_user.username} with ID: <b>@{str(query.from_user.id)}</b> submitted scan request <b>{optionChoices}</b> to the bot!",
                    parse_mode="HTML",
                )
        except Exception as e: # pragma: no cover
            logger.error(e)
            start(update, context)
    menuText = menuText.replace("\n     ", "\n").replace("\n    ", "\n").replace(colorText.FAIL, "").replace(colorText.END, "").replace(colorText.WHITE, "")
    if not str(optionChoices.upper()).startswith("B"):
        if reply_markup is None:
            reply_markup = default_markup(user=user)
        sendUpdatedMenu(
            menuText=menuText, update=update, context=context, reply_markup=reply_markup
        )
        scanRequest = optionChoices.replace(" ", "").replace(">", "_").replace(":", "_").replace("_D", "").upper()
        sendSubscriptionOption(update, context, scanRequest)
    registerUser(user)
    return START_ROUTES


def planConfigMarkup():
    """Inline keyboard for the owner's plan-price screen: one button per plan + reset + back."""
    rows = []
    for index, (key, price, days, _) in enumerate(AlertSubs.planConfigTable()):
        rows.append([InlineKeyboardButton(f"✏️ {key}  ₹ {price:g} / {days}d", callback_data=f"CHSK_PE{index}")])
    rows.append([InlineKeyboardButton("♻️ Reset all to defaults", callback_data="CHSK_PRS")])
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data="start")])
    return InlineKeyboardMarkup(rows)


def applyOwnerPlanEdit(planKey, text):
    """Apply the owner's reply to a plan edit and return the HTML to show (live at once, no restart)."""
    try:
        price, days = AlertSubs.parsePlanEdit(text)
    except ValueError as e:
        return f"❌ {TelegramUI.esc(str(e))}"
    dbMgr = DBManager()
    if price == "RESET":
        ok = dbMgr.resetPlanConfig(planKey)
    else:
        ok = dbMgr.setPlanConfig(planKey, price=price, validityDays=days)
    AlertSubs.getDynamicPlanConfig(force_refresh=True)
    head = f"✅ {planKey} updated" if ok else f"❌ Could not update {planKey}"
    return f"{head}\n\n{AlertSubs.planConfigText()}"


def adminPanelMarkup():
    """Inline keyboard for the owner's Admin Panel (read-only views in phase 1)."""
    rows = [
        [InlineKeyboardButton("📊 Dashboard", callback_data="CHSK_DSH")],
        [InlineKeyboardButton("📈 Intraday scan report (30d)", callback_data="CHSK_IRP")],
        [InlineKeyboardButton("👤 User lookup", callback_data="CHSK_ADU")],
        [InlineKeyboardButton("🧾 Admin audit log", callback_data="CHSK_AUD")],
        [InlineKeyboardButton("⬅️ Back", callback_data="start")],
    ]
    return InlineKeyboardMarkup(rows)


def _userSnapshotMarkup(uid):
    rows = [
        [InlineKeyboardButton("🎁 Grant complimentary plan", callback_data=f"CHSK_ADG_{uid}")],
        [InlineKeyboardButton("🔕 Cancel a scan subscription", callback_data=f"CHSK_ADX_{uid}")],
        [InlineKeyboardButton("⬅️ Admin Panel", callback_data="CHSK_ADM")],
    ]
    return InlineKeyboardMarkup(rows)


def _userSnapshotCard(snap):
    standing = snap["standing"]
    items = [f"▸ {TelegramUI.esc(s['scannerId'])} · {TelegramUI.esc(s['plan'])} · until {TelegramUI.esc(s['validUntil'] or '-')}"
             for s in standing[:10]] or ["No standing subscriptions"]
    return TelegramUI.card("User", icon="👤", lines=[
        TelegramUI.kv("🆔", "UserID", snap["userid"], code=True),
        TelegramUI.kv("👤", "Username", snap["username"] or "-"),
        TelegramUI.kv("💎", "Plan model", snap["subscriptionmodel"]),
        TelegramUI.kv("📅", "OTP valid until", snap["otpvaliduntil"] or "-"),
        TelegramUI.kv("💰", "Alert balance", snap["alertBalance"]),
    ], items=items)


def _adminConfirmCard(title, lines, token):
    markup = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Confirm", callback_data=f"CHSK_ADY_{token}")],
        [InlineKeyboardButton("⬅️ Cancel", callback_data="CHSK_ADM")],
    ])
    return TelegramUI.card(title, icon="⚠️", lines=lines + ["Press Confirm within 10 minutes to apply this change."]), markup


def _adminTextStep(user, raw_text, state, dbMgr):
    """Handle the owner's typed reply to an Admin Panel prompt. Returns (html, markup)."""
    actor = user.username or user.id
    if state == "ADM_uid":
        user_states.pop(user.id, None)
        uid = AdminPanel.parseUserId(raw_text)
        if uid is None:
            return TelegramUI.status_card("error", "Invalid UserID", f"Expected a numeric Telegram UserID, got: {TelegramUI.esc(raw_text)}"), adminPanelMarkup()
        snap = AdminPanel.userSnapshot(dbMgr, uid)
        if snap is None:
            return TelegramUI.status_card("info", "User not found", f"No user with UserID {uid}."), adminPanelMarkup()
        return _userSnapshotCard(snap), _userSnapshotMarkup(uid)
    if state.startswith("ADM_grant:"):
        uid = int(state.split(":", 1)[1])
        user_states.pop(user.id, None)
        parts = raw_text.split()
        try:
            plan, days = AdminPanel.validatePlanRequest(parts[0] if parts else "", parts[1] if len(parts) > 1 else "")
        except ValueError as exc:
            return TelegramUI.status_card("error", "Invalid plan", TelegramUI.esc(str(exc))), adminPanelMarkup()
        token = AdminPanel.requestConfirm("GRANT_PLAN", uid, {"plan": plan, "days": days}, user.id)
        return _adminConfirmCard("Grant complimentary plan", [
            TelegramUI.kv("🆔", "UserID", uid, code=True),
            TelegramUI.kv("💎", "Plan", plan, code=True),
            TelegramUI.kv("📅", "Validity (days)", days, code=True),
            "₹ 0 charge. Existing subscription for this user is replaced.",
        ], token)
    if state.startswith("ADM_cancel:"):
        uid = int(state.split(":", 1)[1])
        user_states.pop(user.id, None)
        try:
            scanId = AdminPanel.validateScanId(raw_text)
        except ValueError as exc:
            return TelegramUI.status_card("error", "Invalid scan id", TelegramUI.esc(str(exc))), adminPanelMarkup()
        token = AdminPanel.requestConfirm("CANCEL_SCAN", uid, {"scanId": scanId}, user.id)
        return _adminConfirmCard("Cancel scan subscription", [
            TelegramUI.kv("🆔", "UserID", uid, code=True),
            TelegramUI.kv("📡", "Scan", scanId, code=True),
            "The charge is reversed only if this user received no alert since it was taken.",
        ], token)
    user_states.pop(user.id, None)
    return TelegramUI.status_card("error", "Unknown admin step", "Start again from the Admin Panel."), adminPanelMarkup()


def _adminExecuteConfirm(token, user, dbMgr):
    """Apply a confirmed write (token is single-use, expires, and only the requesting owner may confirm)."""
    entry = AdminPanel.takeConfirm(token, user.id)
    if entry is None:
        return TelegramUI.status_card("error", "Confirmation expired", "Nothing was changed. Start the action again."), adminPanelMarkup()
    actor = user.username or user.id
    if entry["action"] == "GRANT_PLAN":
        ok, validUntil = AdminPanel.executeGrantPlan(dbMgr, entry["uid"], entry["args"]["plan"], entry["args"]["days"], actor)
        if ok:
            refreshConsoleAccess(entry["uid"])
            return TelegramUI.card("Plan granted", icon="✅", lines=[
                TelegramUI.kv("🆔", "UserID", entry["uid"], code=True),
                TelegramUI.kv("💎", "Plan", entry["args"]["plan"], code=True),
                TelegramUI.kv("📅", "Valid until", validUntil or "-", code=True),
                "⏳ Wait for 15 minutes to take effect."]), adminPanelMarkup()
        return TelegramUI.status_card("error", "Grant failed", "The plan could not be granted. Check the logs."), adminPanelMarkup()
    if entry["action"] == "CANCEL_SCAN":
        result = AdminPanel.executeCancelScan(dbMgr, entry["uid"], entry["args"]["scanId"], actor)
        return TelegramUI.card("Scan subscription cancelled", icon="✅", lines=[
            TelegramUI.kv("🆔", "UserID", entry["uid"], code=True),
            TelegramUI.kv("📡", "Scan", entry["args"]["scanId"], code=True),
            TelegramUI.kv("↩️", "Refunded", result.get("refunded", 0), code=True),
            TelegramUI.kv("💳", "Balance now", result.get("balance", "-"), code=True)]), adminPanelMarkup()
    return TelegramUI.status_card("error", "Unknown action", "Nothing was changed."), adminPanelMarkup()


def _adminPanelView(selection, user, dbMgr):
    """(menuText, reply_markup) for an Admin Panel view. Owner-only; every view is audited."""
    AdminPanel.recordAudit(dbMgr, user.username or user.id, f"VIEW_{selection}")
    if selection == "ADM":
        text = TelegramUI.card("Admin Panel", icon="🛡️", lines=[
            "Owner-only tools. Choose a view below.",
            "Write actions (OTP rotation, data deletion, forced logouts) come in a later phase."])
        return text, adminPanelMarkup()
    if selection == "ADU":
        user_states[user.id] = "ADM_uid"
        return TelegramUI.card("User lookup", icon="👤", lines=["✍️ Please enter the UserID to look up:"]), adminPanelMarkup()
    if selection == "DSH":
        today = PKDateUtilities.currentDateTime().strftime("%Y-%m-%d")
        summary = AdminPanel.dashboard(
            dbMgr,
            users=dbMgr.getUsers(fieldName="userId"),
            payingUsers=dbMgr.getPayingUsers(),
            scannerJobs=dbMgr.scannerJobsWithActiveUsers(),
            alertsToday=AlertLog.alerts_for_day(today, db=dbMgr),
        )
        models = ", ".join(f"{TelegramUI.esc(k)}: {v}" for k, v in sorted(summary["paidByModel"].items())) or "none"
        text = TelegramUI.card("Dashboard", icon="📊", lines=[
            TelegramUI.kv("👥", "Registered users", summary["totalUsers"]),
            TelegramUI.kv("💎", "Paying users", summary["payingUsers"]),
            TelegramUI.kv("🧮", "Paid by model", models),
            TelegramUI.kv("💰", "Total alert balance", summary["totalAlertBalance"]),
            TelegramUI.kv("📡", "Scan jobs with users", summary["scanJobs"]),
            TelegramUI.kv("🔔", "Alert subscribers", summary["alertSubscribers"]),
            TelegramUI.kv("📨", "Alerts logged today", summary["alertsSentToday"]),
        ])
        return text, adminPanelMarkup()
    if selection == "IRP":
        rows = AdminPanel.intradayReport(dbMgr, days=AdminPanel.REPORT_DEFAULT_DAYS)
        if not rows:
            return TelegramUI.status_card("info", "No intraday runs recorded",
                                          "Run an intraday analysis first; its summary is stored for this report."), adminPanelMarkup()
        items = [
            f"▸ <b>{TelegramUI.esc(r['scanName'])}</b> — runs {r['runs']}, avg EoD "
            f"{'n/a' if r['avgEodPct'] is None else str(r['avgEodPct']) + '%'}, "
            f"WORKED {'n/a' if r['winRate'] is None else str(r['winRate']) + '%'}"
            for r in rows[:AdminPanel.REPORT_MAX_SCANS]
        ]
        text = TelegramUI.card("Intraday scan report (30 days)", icon="📈", items=items,
                               footer=AdminPanel.reportCaveat())
        return text, adminPanelMarkup()
    # AUD
    entries = AdminPanel.recentAudit(dbMgr, limit=15)
    items = [f"▸ {TelegramUI.esc(e['at'])} · {TelegramUI.esc(e['actor'])} · {TelegramUI.esc(e['action'])}"
             for e in entries] or ["No entries yet"]
    return TelegramUI.card("Admin audit log", icon="🧾", items=items), adminPanelMarkup()


def handleHousekeeping(update: Update, context: CallbackContext) -> str:
    """
    Handle housekeeping commands for admin users.
    
    Provides admin functions like viewing active users, paying users,
    and updating user balances/subscriptions.
    
    Args:
        update: Telegram update object
        context: Callback context
        
    Returns:
        str: START_ROUTES conversation state
    """
    updateCarrier = None
    menuText = TelegramUI.status_card("info", "Not available yet", "This housekeeping option is not implemented yet.")
    shouldSendUpdate = False
    if update is None:
        return
    else:
        if update.callback_query is not None:
            updateCarrier = update.callback_query
        if update.message is not None:
            updateCarrier = update.message
        if updateCarrier is None:
            return
    # Get user that sent /start and log his name
    user = updateCarrier.from_user
    query = update.callback_query
    if query is not None:
        preSelection = (str(query.data).upper())
        sendAnalytics(preSelection,user.id)
        try:
            query.answer(text="Processing your request...", show_alert=False, timeout=PROGRESS_RESPONSE_TIMEOUT)
        except Exception as e:
            logger.error(f"Error answering callback query: {e}")
    preSelection = (str(query.data).upper().replace("C", ""))
    selection = preSelection.split("_")[1]
    if query is None:
        start(update, context)
        return START_ROUTES
    if not AdminPanel.isOwner(user, OWNER_USER):
        return START_ROUTES  # every housekeeping option is owner-only (checked server-side)
    reply_markup = default_markup(user)
    dbMgr = DBManager()
    if selection in ("ADM", "ADU", "DSH", "IRP", "AUD"):
        menuText, reply_markup = _adminPanelView(selection, user, dbMgr)
    elif selection in ("ADG", "ADX"):
        uid = AdminPanel.parseUserId(preSelection.split("_")[2] if preSelection.count("_") >= 2 else "")
        if uid is None:
            menuText, reply_markup = TelegramUI.status_card("error", "Invalid UserID", "Open the user again from User lookup."), adminPanelMarkup()
        else:
            user_states[user.id] = f"ADM_{'grant' if selection == 'ADG' else 'cancel'}:{uid}"
            prompt = ("✍️ Enter the plan and validity, e.g. <code>ALL_1M 30</code> (plans: "
                      + ", ".join(AdminPanel.planNames()) + ")") if selection == "ADG" else \
                     "✍️ Enter the scan id to cancel, e.g. <code>X_12_9_2.5</code>:"
            menuText = TelegramUI.card("Admin action", icon="✍️", lines=[TelegramUI.kv("🆔", "UserID", uid, code=True), prompt])
            reply_markup = adminPanelMarkup()
    elif selection == "ADY":
        menuText, reply_markup = _adminExecuteConfirm(preSelection.split("_")[2] if preSelection.count("_") >= 2 else "", user, dbMgr)
    elif selection == "GAU":
        activeUsers = dbMgr.getUsers(fieldName="userId")
        if activeUsers is not None:
            menuText = TelegramUI.card("Registered users", icon="👥", lines=[TelegramUI.kv("🔢", "Total in the DB", len(activeUsers))])
    elif selection == "GAP":
        payingUsers = dbMgr.getPayingUsers()
        if payingUsers is not None and len(payingUsers) > 0:
            tableRows = ["UserID".ljust(10) + " : " + "UserName".ljust(10) + " : " + "Subs.".ljust(5) + " : " + "Bal.".ljust(5)]
            for payingUser in payingUsers:
                tableRows.append(f"{str(payingUser.userid).ljust(10)} : {str(payingUser.username).ljust(10)} : {str(payingUser.subscriptionmodel).ljust(5)} : {str(payingUser.balance).ljust(5)}")
            menuText = TelegramUI.card("Paying users", icon="💎", lines=[f"<pre>{TelegramUI.esc(chr(10).join(tableRows))}</pre>"])
    elif selection == "UUB":
        user_states[user.id] = f"{selection}_awaiting_input_1"  # Set user state
        menuText = TelegramUI.card("Update balance", icon="💰", lines=["✍️ Please enter the userID for whom to update the balance:"])
    elif selection in ["EUS", "DUS"]:
        user_states[user.id] = f"{selection}_awaiting_input_1"  # Set user state
        menuText = TelegramUI.card("Update subscription", icon="💎", lines=["✍️ Please enter the userID for whom to update the subscription:"])
    elif selection == "AAS":
        user_states[user.id] = f"{selection}_awaiting_input_1"  # Set user state
        menuText = TelegramUI.card("Add alert scans", icon="🔔", lines=["✍️ Please enter the userID to subscribe to scan alerts:"])
    elif selection in ("PLN", "PRS") or (selection.startswith("PE") and selection[2:].isdigit()):
        # Owner: view / edit the live plan prices. Everything users see is read from planconfig.
        if str(user.username or "").lower() != OWNER_USER.lower():
            return START_ROUTES
        if selection == "PRS":
            AdminPanel.auditAdminWrite(dbMgr, user.username or user.id, "PLAN_RESET_ALL")
            dbMgr.resetPlanConfig()
            AlertSubs.getDynamicPlanConfig(force_refresh=True)
        elif selection.startswith("PE"):
            index = int(selection[2:])
            if 0 <= index < len(AlertSubs.PLAN_KEYS):
                planKey = AlertSubs.PLAN_KEYS[index]
                user_states[user.id] = f"PLN_awaiting_plan_{planKey}"
                editMessageText(query=query, reply_markup=reply_markup, editedText=(
                    AlertSubs.planConfigText() + f"\n\n✍️ New price for <b>{planKey}</b>: send <code>price</code> or <code>price days</code> "
                    "(e.g. <code>600</code> or <code>600 7</code>), <code>- 10</code> for days only, or <code>RESET</code> for the default."))
                return START_ROUTES
        menuText = AlertSubs.planConfigText()
        reply_markup = planConfigMarkup()
    elif selection == "GAS":
        scanners = dbMgr.scannerJobsWithActiveUsers()
        if scanners is not None:
            if len(scanners) > 0:
                menuText = TelegramUI.card(
                    "Scans running today", icon="📡",
                    lines=[TelegramUI.kv("🔢", "Number of scans", len(scanners))],
                    items=[f"▸ <b>{TelegramUI.esc(scanner.scannerId)}</b> — users: {TelegramUI.esc(', '.join(scanner.userIds))}" for scanner in scanners],
                )
            else:
                menuText = TelegramUI.status_card("info", "No alert subscribers", "No users are subscribed for alerts today!")
    editMessageText(query=query, editedText=menuText, reply_markup=reply_markup)
    return START_ROUTES


def canUseIntradayMonitor(user):
    """
    The Intraday Monitor is for OWNER_USER at any time, and for a user holding an alert
    subscription valid today, during NSE trading hours.
    """
    if user is None:
        return False
    if getattr(user, "username", None) == OWNER_USER:
        return True
    try:
        if not (PKDateUtilities.isTradingTime() and isNseTradingDay()):
            return False
        return alertSubscriptionsAvailable(user) and AlertSubs.hasActiveSubscription(DBManager(), user.id)
    except Exception as e: # pragma: no cover
        logger.debug(e)
        return False


def default_markup(user=None, monitorIndex=0):
    """
    Generate the default inline keyboard markup for the bot.
    
    Args:
        user: Telegram user object (for admin-specific buttons)
        monitorIndex (int): Index for intraday monitor button
        
    Returns:
        InlineKeyboardMarkup: Keyboard markup with main menu buttons
    """
    mns = m0.renderForMenu(selectedMenu=None,
            skip=TOP_LEVEL_SCANNER_SKIP_MENUS[:len(TOP_LEVEL_SCANNER_SKIP_MENUS)-1],
            asList=True,
            renderStyle=MenuRenderStyle.STANDALONE,
        )
    if canUseIntradayMonitor(user):
        mns.append(menu().create(f"MI_{monitorIndex}", "👩‍💻 🚀 Intraday Monitor", 2))
    hskMenus = []
    if user is not None and user.username == OWNER_USER:
        hskMenus.append(menu().create(f"DV_0", ("✅ Enable Logging" if not configManager.logsEnabled else "🚫 Disable Logging"), 2))
        hskMenus.append(menu().create(f"DV_1", "🔄 Restart Bot", 2))
        hskMenus.append(menu().create(f"HSK_GAU", "👥 Active users", 2))
        hskMenus.append(menu().create(f"HSK_GAP", "💰 Paying users", 2))
        hskMenus.append(menu().create(f"HSK_GAS", "🔔 Alerting users", 2))
        hskMenus.append(menu().create(f"HSK_EUS", "✅ Enable user subs", 2))
        hskMenus.append(menu().create(f"HSK_DUS", "⛔ Disable user subs", 2))
        hskMenus.append(menu().create(f"HSK_UUB", "💳 Update balance", 2))
        hskMenus.append(menu().create(f"HSK_AAS", "➕ Add alert scans", 2))
        hskMenus.append(menu().create(f"HSK_PLN", "🏷️ Plan prices", 2))
        hskMenus.append(menu().create(f"HSK_ADM", "🛡️ Admin panel", 2))

    keyboard = []
    inlineMenus = []
    lastRowMenus = []
    rowIndex = 0
    # https://emojidb.org/otp-emojis
    iconDict = {"X": "🕵️‍♂️ 🔍 ", "B": "📈 🎯 ", "P": "🧨 💥 ", "MI": "", "DV": "", "VS": "🔔 📣 ", "start": "🟢 🏁 ", "HS": "", "otp": "🔐 "}
    for mnu in mns:
        if mnu.menuKey[0:2] in TOP_LEVEL_BUTTON_MENUS:
            rowIndex += 1
            inlineMenus.append(
                InlineKeyboardButton(
                    iconDict.get(str(mnu.menuKey[0:2])) + mnu.menuText.split("(")[0],
                    callback_data="C" + str(mnu.menuKey),
                )
            )
            if rowIndex % 2 == 0:
                keyboard.append(inlineMenus)
                inlineMenus = []

    is_subscription_enabled = bool(int(PKEnvironment().SUBSCRIPTION_ENABLED))
    subscriptionRow = []
    if is_subscription_enabled and alertSubscriptionsAvailable(user):
        subscriptionRow.append(
            InlineKeyboardButton(
                iconDict.get("VS") + "Subscriptions",
                callback_data="VS_",
            )
        )
    if is_subscription_enabled and alertSubscriptionsAvailable(user):  # test mode: owner only, like Subscriptions
        subscriptionRow.append(InlineKeyboardButton("💳 Pay via UPI", callback_data="PAY"))
    if len(inlineMenus) > 0:
        keyboard.append(inlineMenus)
    if subscriptionRow:
        keyboard.append(subscriptionRow)
    keyboard.append([
        InlineKeyboardButton(iconDict.get("start") + "Start", callback_data="start"),
        InlineKeyboardButton("🔐 Login OTP", callback_data="OTP"),
    ])
    rowIndex = 0
    inlineMenus = []
    for hskMenu in hskMenus:
        rowIndex += 1
        inlineMenus.append(
            InlineKeyboardButton(
                iconDict.get(str(hskMenu.menuKey[0:2])) + hskMenu.menuText.split("(")[0],
                callback_data="C" + str(hskMenu.menuKey),
            )
        )
        if rowIndex % 2 == 0:
            keyboard.append(inlineMenus)
            inlineMenus = []
    if len(inlineMenus) > 0:
        keyboard.append(inlineMenus)
    reply_markup = InlineKeyboardMarkup(keyboard)
    return reply_markup


def sendUpdatedMenu(menuText, update: Update, context, reply_markup, replaceWhiteSpaces=True):
    """
    Send or update a menu message with the provided text and markup.
    
    Args:
        menuText (str): Menu text to display
        update: Telegram update object
        context: Callback context
        reply_markup: Inline keyboard markup
        replaceWhiteSpaces (bool): Whether to clean up whitespace in the text
    """
    try:
        menuText.replace("     ", "").replace("    ", "").replace("\t", "").replace(colorText.FAIL, "").replace(colorText.END, "").replace(colorText.WHITE, "") if replaceWhiteSpaces else menuText
        menuText = f"{menuText}\nClick /start if you want to restart the session." if "/start" not in menuText else menuText
        editMessageText(query=update.callback_query, editedText=sanitiseTexts(menuText), reply_markup=reply_markup)
    except Exception as e: # pragma: no cover
        logger.log(e)
        start(update, context)


def freeScanNotice(isFreePlanUser):
    """Today's free scans as Telegram HTML for free-plan users while subscriptions are on, else ''."""
    try:
        if isFreePlanUser and bool(int(PKEnvironment().SUBSCRIPTION_ENABLED)):
            return FreeScanOfTheDay.message_html()
    except Exception as e:  # pragma: no cover
        logger.error(e)
    return ""


def isUserSubscribed(user):
    """
    Check if a user has an active subscription.
    
    Args:
        user: Telegram user object
        
    Returns:
        bool: True if user has active subscription, False otherwise
    """
    if user is not None:
        return PKUserSusbscriptions.userSubscribed(userID=str(user.id))
    return False


def launchScreener(options, user, context, optionChoices, update):
    """
    Launch a scanner workflow based on user's selected options.
    
    Args:
        options (str): Scanner options in colon-separated format
        user: Telegram user object
        context: Callback context
        optionChoices (str): Human-readable option choices
        update: Telegram update object
        
    Returns:
        bool: True if scan was launched successfully, False otherwise
    """
    try:
        scanRequest = optionChoices.replace(" ", "").replace(">", "_").replace(":", "_").replace("_D", "").upper()
        is_subscription_enabled = bool(int(PKEnvironment().SUBSCRIPTION_ENABLED))
        # Basic scans are free for all. Any other scan needs a plan that covers THAT scan:
        # All_Scans_*, or the one scan a single-scan plan was bought for (ScanEntitlements).
        scanAllowed, denialReason = True, Entitlements.ALLOWED
        if is_subscription_enabled:
            try:
                scanAllowed, denialReason = Entitlements.canRequestScan(DBManager(), user.id, scanRequest)
            except Exception as e: # pragma: no cover
                logger.error(e)
                scanAllowed, denialReason = Entitlements.isBasicScan(scanRequest), Entitlements.NEED_SUBSCRIPTION
        try:
            PKAnalyticsService().send_event("bot_scan", {"bot_userid": str(user.id), "bot_username": str(user.username), "scan_id": str(scanRequest), "user_subscribed": scanAllowed})
        except Exception as e:
            pass
        if is_subscription_enabled and not scanAllowed:
            responseText = TelegramUI.premium_blocked_card(scanRequest, is_backtest=str(scanRequest).startswith('B'))
            extra = Entitlements.denialText(denialReason, scanRequest)
            if extra:
                responseText = f"{responseText}\n{extra}"
            if update is not None and update.message is not None:
                update.message.reply_text(sanitiseTexts(responseText), reply_markup=default_markup(user=user), parse_mode="HTML")
            else:
                editMessageText(query=update.callback_query, editedText=sanitiseTexts(responseText), reply_markup=default_markup(user=user))
            shareUpdateWithChannel(update=update, context=context, optionChoices=responseText)
            sendSubscriptionOption(update, context, scanRequest)
            return False

        if str(optionChoices).upper().startswith("B"):
            optionChoices = optionChoices.replace(" ", "").replace(">", "_").replace(":", "_").replace("_D", "")
            while optionChoices.endswith("_"):
                optionChoices = optionChoices[:-1]
            if str(optionChoices).split("_")[2] == "6" and str(optionChoices).split("_")[3] == "7":
                optionChoices = f"{optionChoices}_3" # Lorenzian Any/All
            reportBase = "https://pkjmesra.github.io/PKScreener/Backtest-Reports"
            responseText = TelegramUI.backtest_links_card(optionChoices, [
                ("Insights", f"{reportBase}/PKScreener_{optionChoices}_Insights_DateSorted.html"),
                ("Summary", f"{reportBase}/PKScreener_{optionChoices}_Summary_StockSorted.html"),
                ("Stock-wise", f"{reportBase}/PKScreener_{optionChoices}_backtest_result_StockSorted.html"),
                ("Other reports", "https://pkjmesra.github.io/PKScreener/BacktestReports.html"),
            ])
            if update is not None and update.message is not None:
                update.message.reply_text(sanitiseTexts(responseText), reply_markup=default_markup(user=user), parse_mode="HTML")
            else:
                editMessageText(query=update.callback_query, editedText=sanitiseTexts(responseText), reply_markup=default_markup(user=user))
            shareUpdateWithChannel(
                update=update, context=context, optionChoices=optionChoices
            )
            return True
            # run_workflow(optionChoices, str(user.id), str(options.upper()))
        elif str(optionChoices).upper().startswith("G"):
            optionChoices = optionChoices.replace(" ", "").replace(">", "_")
            while optionChoices.endswith("_"):
                optionChoices = optionChoices[:-1]
            options = str(options).upper().replace("G", "G:3").replace("::", ":D:D:D")
            run_workflow(
                optionChoices, str(user.id), str(options), workflowType="G"
            )
            return True
        else: #str(optionChoices.upper()).startswith("X") or str(optionChoices.upper()).startswith("P"):
            optionChoices = optionChoices.replace(" ", "").replace(">", "_")
            while optionChoices.endswith("_"):
                optionChoices = optionChoices[:-1]
            run_workflow(
                optionChoices, str(user.id), str(str(options).upper().replace(":7:3:4", ":7:3:0.008:4")), workflowType="X"
            )
            return True
    except Exception as e: # pragma: no cover
        import traceback
        traceback.print_exc()
        print(e)
        start(update, context)


def BBacktests(update: Update, context: CallbackContext) -> str:
    """
    Handle backtesting menu option - currently not implemented in the bot.
    
    Args:
        update: Telegram update object
        context: Callback context
        
    Returns:
        str: START_ROUTES conversation state
    """
    updateCarrier = None
    if update is None:
        return
    else:
        if update.callback_query is not None:
            updateCarrier = update.callback_query
        if update.message is not None:
            updateCarrier = update.message
        if updateCarrier is None:
            return
    # Get user that sent /start and log his name
    user = updateCarrier.from_user
    query = update.callback_query
    if query is not None:
        try:
            query.answer(text="Processing your request...", show_alert=False, timeout=PROGRESS_RESPONSE_TIMEOUT)
        except Exception as e:
            logger.error(f"Error answering callback query: {e}")
    keyboard = [
        [
            InlineKeyboardButton("Try Scanners", callback_data=str("CX")),
            # InlineKeyboardButton("Growth of 10k", callback_data=str("CG")),
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    responseText = f"Backtesting NOT implemented yet in this Bot!\nYou can use backtesting by downloading the software from https://github.com/pkjmesra/PKScreener/?cache={int(time() / 86400)}"
    responseText = f"{responseText}\nClick /start if you want to restart the session."
    editMessageText(query=query, editedText=sanitiseTexts(responseText), reply_markup=default_markup(user=user))
    registerUser(user)
    return START_ROUTES


def sendSubscriptionOption(update: Update, context: CallbackContext, scanId):
    """
    Send a subscription prompt to the user for a specific scanner alert.
    
    Args:
        update: Telegram update object
        context: Callback context
        scanId (str): Scanner identifier to subscribe to
    """
    updateCarrier = None
    if update is None:
        return
    else:
        if update.callback_query is not None:
            updateCarrier = update.callback_query
        if update.message is not None:
            updateCarrier = update.message
        if updateCarrier is None:
            return
    # Get user that sent /start and log his name
    user = updateCarrier.from_user
    is_subscription_enabled = bool(int(PKEnvironment().SUBSCRIPTION_ENABLED))
    reply_markup = {"inline_keyboard": AlertSubs.planButtons(scanId)}
    if is_subscription_enabled and alertSubscriptionsAvailable(user):
        if len(str(scanId).strip()) > 0 and not str(scanId).startswith("B") \
                and AlertSubs.isUserSubscribedToScan(DBManager(), user.id, scanId):
            context.bot.send_message(chat_id=user.id, text=AlertSubs.alreadySubscribedText(scanId), parse_mode="HTML")
            return
        message = TelegramUI.subscribe_prompt_card(scanId)
        if len(str(scanId).strip()) > 0 and not str(scanId).startswith("B"):
            context.bot.send_message(
                chat_id=user.id, text=message, reply_markup=reply_markup, parse_mode="HTML"
            )


def end(update: Update, context: CallbackContext) -> str:
    """
    End the conversation and provide exit information.
    
    Args:
        update: Telegram update object
        context: Callback context
        
    Returns:
        str: ConversationHandler.END state
    """
    query = update.callback_query
    if query is not None:
        try:
            query.answer(text="Processing your request...", show_alert=False, timeout=PROGRESS_RESPONSE_TIMEOUT)
        except Exception as e:
            logger.error(f"Error answering callback query: {e}")
    responseText = TelegramUI.goodbye_card(f"https://github.com/pkjmesra/PKScreener/?cache={int(time() / 86400)}")
    editMessageText(query=query, editedText=sanitiseTexts(responseText), reply_markup=default_markup(query.from_user))
    return ConversationHandler.END


def error_handler(update: object, context: CallbackContext) -> None:
    """
    Handle errors that occur during bot operation.
    
    Logs the error, sends notification to the channel, and handles
    conflict errors by gracefully shutting down the bot.
    
    Args:
        update: Telegram update object that caused the error
        context: Callback context containing the error
    """
    # Log the error before we do anything else, so we can see it even if something breaks.
    logger.error("Exception while handling an update:", exc_info=context.error)

    # traceback.format_exception returns the usual python message about an exception, but as a
    # list of strings rather than a single string, so we have to join them together.
    tb_list = traceback.format_exception(
        None, context.error, context.error.__traceback__
    )
    tb_string = "".join(tb_list)
    global start_time
    timeSinceStarted = datetime.now() - start_time
    if (
        "telegram.error.Conflict" in tb_string
    ):  # A newer 2nd instance was registered. We should politely shutdown.
        if (
            timeSinceStarted.total_seconds() >= MINUTES_2_IN_SECONDS
        ):  # shutdown only if we have been running for over 2 minutes.
            # This also prevents this newer instance to get shutdown.
            # Instead the older instance will shutdown
            print(
                f"Stopping due to conflict after running for {timeSinceStarted.total_seconds()/60} minutes."
            )
            try:
                global int_timer, _updater
                if int_timer is not None:
                    int_timer.cancel()
                if _updater is not None:
                    _updater.stop() # This will unblock idle()
                if monitor_proc is not None:
                    monitor_proc.kill()
            except: # pragma: no cover
                pass
                #https://github.com/python-telegram-bot/python-telegram-bot/issues/209
                # if _updater is not None:
                #     _updater.stop() # Calling stop from within a handler will cause deadlock
            finally:
                # Force exit after stopping
                try:
                    # context.dispatcher.stop()
                    thread.interrupt_main() # causes ctrl + c
                    os._exit(0)  # Force exit immediately
                    # sys.exit(0)
                except RuntimeError:
                    pass
                except SystemExit:
                    thread.interrupt_main()
                finally:
                    sys.exit(0)
        else:
            print("Other instance running!")
            # context.application.run_polling(allowed_updates=Update.ALL_TYPES)
    # Build the message with some markup and additional information about what happened.
    # You might need to add some logic to deal with messages longer than the 4096 character limit.
    update_str = update.to_dict() if isinstance(update, Update) else str(update)
    message = (
        f"An exception was raised while handling an update\n"
        f"<pre>update = {html.escape(json.dumps(update_str, indent=2, ensure_ascii=False))}"
        "</pre>\n"
        f"<pre>context.chat_data = {html.escape(str(context.chat_data))}</pre>\n"
        f"<pre>context.user_data = {html.escape(str(context.user_data))}</pre>\n"
        f"<pre>{html.escape(tb_string)}</pre>"
    )

    try:
        # Finally, send the message
        if "telegram.error.Conflict" not in message and Channel_Id is not None and len(str(Channel_Id)) > 0:
            context.bot.send_message(
                chat_id=int(f"-{Channel_Id}"), text=message, parse_mode="HTML"
            )
    except Exception: # pragma: no cover
        try:
            if "telegram.error.Conflict" not in tb_string and Channel_Id is not None and len(str(Channel_Id)) > 0:
                context.bot.send_message(
                    chat_id=int(f"-{Channel_Id}"),
                    text=tb_string,
                    parse_mode="HTML",
                )
        except Exception: # pragma: no cover
            print(tb_string)
    finally:
        if "telegram.error.Conflict" not in message:
            sendUpdatedMenu(
                menuText=TelegramUI.error_card(), 
                update=update, context=context, 
                reply_markup=default_markup()
            )


def command_handler(update: Update, context: CallbackContext) -> None:
    """
    Handle text commands sent to the bot.
    
    Processes various command formats including scanner commands,
    piped commands, and special commands like /start, /help.
    
    Args:
        update: Telegram update object
        context: Callback context
        
    Returns:
        str: START_ROUTES conversation state (or None)
    """
    if _shouldAvoidResponse(update):
        return
    global bot_available
    if not bot_available:
        start(update, context)
        return START_ROUTES
    updateCarrier = None
    if update is None:
        return
    else:
        if hasattr(update, "callback_query") and update.callback_query is not None:
            updateCarrier = update.callback_query
        if hasattr(update, "message") and update.message is not None:
            updateCarrier = update.message
        if hasattr(update, "effective_message") and update.effective_message is not None:
            updateCarrier = update.effective_message
        if updateCarrier is None:
            return
    # Get user that sent /start and log his name
    user = updateCarrier.from_user

    msg = update.effective_message
    try:
        m = re.match(r"\s*/([0-9a-zA-Z_-]+)\s*(.*)", msg.text)
        cmd = m.group(1).lower()
        args = [arg for arg in re.split(r"\s+", m.group(2)) if len(arg)]
    except:
        pass
        return start(update, context)
    if cmd.startswith("cx_") or cmd.startswith("cb_") or cmd.startswith("cg_"):
        Level2(update=update, context=context)
        return START_ROUTES
    if cmd.startswith("cx") or cmd.startswith("cb") or cmd.startswith("cg"):
        XScanners(update=update, context=context)
        return START_ROUTES
    if cmd.startswith("cz"):
        end(update=update, context=context)
        return END_ROUTES

    if cmd == "start":
        start(update=update, context=context)
        return START_ROUTES
    if cmd == "help":
        help_command(update=update, context=context)
        return START_ROUTES
    cmdText = ""
    cmdText = f"{cmdText}\n/X_0 STOCK_CODE_HERE To get the stock analysis of an individual Stock"
    cmdText = f"{cmdText}\n/X_0 STOCK_CODE1,STOCK_CODE2 To get the stock analysis of multiple individual Stocks"
    cmdText = f"{cmdText}\n/F_0 STOCK_CODE1,STOCK_CODE2 To find which all scanners had these stock codes(Reverse look up)"

    if cmd.upper() in TOP_LEVEL_SCANNER_MENUS:
        shareUpdateWithChannel(update=update, context=context, optionChoices=msg)
        m0.renderForMenu(
            selectedMenu=None,
            skip=TOP_LEVEL_SCANNER_SKIP_MENUS[:len(TOP_LEVEL_SCANNER_SKIP_MENUS)-1],
            asList=True,
            renderStyle=MenuRenderStyle.STANDALONE,
        )
        selectedMenu = m0.find(cmd.upper())
        cmds = m1.renderForMenu(
            selectedMenu=selectedMenu,
            skip=(INDEX_COMMANDS_SKIP_MENUS_SCANNER if cmd in ["x"] else (INDEX_COMMANDS_SKIP_MENUS_BACKTEST if cmd in ["b"] else PIPED_SCAN_SKIP_COMMAND_MENUS)),
            asList=True,
            renderStyle=MenuRenderStyle.STANDALONE,
        )
        for cmd_item in cmds:
            if cmd_item in ["N", "0"]:
                continue
            cmdText = (
                f"{cmdText}\n\n{cmd_item.commandTextKey()} for {cmd_item.commandTextLabel()}"
            )
        if cmd in ["x"]:
            cmdText = f"{cmdText}\n\nFor option 0 [Screen stocks by the stock name], please type in the command in the following format\n/X_0 SBIN\n or \n/X_0_0 SBIN\nand hit send where SBIN is the NSE stock code.For multiple stocks, you can type in \n/X_0 SBIN,ICICIBANK,OtherStocks\nYou can put in any number of stocks separated by space or comma(,)."
        """Send a message when the command /help is issued."""
        cmdText = f"{cmdText}\nClick /start if you want to restart the session."
        update.message.reply_text(sanitiseTexts(TelegramUI.menu_text_card(cmdText)), reply_markup=default_markup(user=user), parse_mode="HTML")
        return START_ROUTES

    if update.message is None:
        help_command(update=update, context=context)
        return START_ROUTES

    if "x_0" in cmd or "x_0_0" in cmd or "b_0" in cmd or "g_0" in cmd or "f_0" in cmd:
        shareUpdateWithChannel(update=update, context=context, optionChoices=msg)
        shouldScan = False
        if len(args) > 0:
            shouldScan = True
            selection = [
                cmd.split("_")[0].upper(),
                "0",
                "0",
                f"{','.join(args)}".replace(" ", ""),
            ]
        if shouldScan:
            options = ":".join(selection)
            result = launchScreener(
                options=options,
                user=update.message.from_user,
                context=context,
                optionChoices=cmd.upper(),
                update=update,
            )
            if result:
                sendRequestSubmitted(cmd.upper(), update=update, context=context)
                scanRequest = cmd.upper().replace(" ", "").replace(">", "_").replace(":", "_").replace("_D", "").upper()
                sendSubscriptionOption(update, context, scanRequest)
            return START_ROUTES
        else:
            if cmd in ["x"]:
                cmdText = "For option 0 [Screen stocks by the stock name], please type in the command in the following format\n/X_0 SBIN or /X_0_0 SBIN and hit send where SBIN is the NSE stock code.For multiple stocks, you can type in /X_0 SBIN,ICICIBANK,OtherStocks . You can put in any number of stocks separated by space or comma(,)."
            """Send a message when the command /help is issued."""
            cmdText = f"{cmdText}\nClick /start if you want to restart the session."
            update.message.reply_text(sanitiseTexts(TelegramUI.menu_text_card(cmdText)), reply_markup=default_markup(user=user), parse_mode="HTML")
            return START_ROUTES

    if "p_" in cmd:
        shareUpdateWithChannel(update=update, context=context, optionChoices=msg)
        selection = cmd.split("_")
        if len(selection) == 2:
            m0.renderForMenu(
                selectedMenu=None,
                skip=TOP_LEVEL_SCANNER_SKIP_MENUS[:len(TOP_LEVEL_SCANNER_SKIP_MENUS)-1],
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            selectedMenu = m0.find(selection[0].upper())
            m1.renderForMenu(
                selectedMenu=selectedMenu,
                skip=PIPED_SCAN_SKIP_COMMAND_MENUS,
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            selectedMenu = m1.find(selection[1].upper())
            cmds = m2.renderForMenu(
                selectedMenu=selectedMenu,
                skip=UNSUPPORTED_COMMAND_MENUS,
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            for cmd_item in cmds:
                cmdText = (
                    f"{cmdText}\n\n{cmd_item.commandTextKey()} for {cmd_item.commandTextLabel()}"
                )
            cmdText = f"{cmdText}\nClick /start if you want to restart the session."
            update.message.reply_text(sanitiseTexts(TelegramUI.menu_text_card(cmdText)), reply_markup=default_markup(user=user), parse_mode="HTML")
            return START_ROUTES
        elif len(selection) == 3:
            m0.renderForMenu(
                selectedMenu=None,
                skip=TOP_LEVEL_SCANNER_SKIP_MENUS[:len(TOP_LEVEL_SCANNER_SKIP_MENUS)-1],
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            cmds = m1.renderForMenu(m0.find(key="X"), skip=PIPED_SCAN_SKIP_INDEX_MENUS, asList=True, renderStyle=MenuRenderStyle.STANDALONE)
            for indexCmd in cmds:
                cmdText = (
                    f"{cmdText}\n\n/{cmd.upper()}{indexCmd.commandTextKey().replace('/X', '')} for Piped scan of {indexCmd.commandTextLabel().replace('Scanners >', cmd.upper() + ' >')}"
                )
            cmdText = f"{cmdText}\nClick /start if you want to restart the session."
            update.message.reply_text(sanitiseTexts(TelegramUI.menu_text_card(cmdText)), reply_markup=default_markup(user=user), parse_mode="HTML")
            return START_ROUTES
        elif len(selection) == 4:
            options = ":".join(selection)
            result = launchScreener(
                options=options.upper(),
                user=update.message.from_user,
                context=context,
                optionChoices=cmd.upper(),
                update=update,
            )
            if result:
                sendRequestSubmitted(cmd.upper(), update=update, context=context)
                scanRequest = cmd.upper().replace(" ", "").replace(">", "_").replace(":", "_").replace("_D", "").upper()
                sendSubscriptionOption(update, context, scanRequest)
            return START_ROUTES
        
    if "x_" in cmd or "b_" in cmd or "g_" in cmd:
        shareUpdateWithChannel(update=update, context=context, optionChoices=msg)
        selection = cmd.split("_")
        if len(selection) == 2:
            m0.renderForMenu(
                selectedMenu=None,
                skip=TOP_LEVEL_SCANNER_SKIP_MENUS,
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            selectedMenu = m0.find(selection[0].upper())
            m1.renderForMenu(
                selectedMenu=selectedMenu,
                skip=(
                    INDEX_COMMANDS_SKIP_MENUS_SCANNER
                    if "x_" in cmd
                    else INDEX_COMMANDS_SKIP_MENUS_BACKTEST
                ),
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            selectedMenu = m1.find(selection[1].upper())
            if "x_" in cmd and selectedMenu.menuKey == "N":  # Nifty prediction
                options = ":".join(selection)
                result = launchScreener(
                    options=options,
                    user=update.message.from_user,
                    context=context,
                    optionChoices=cmd.upper(),
                    update=update,
                )
                if result:
                    sendRequestSubmitted(cmd.upper(), update=update, context=context)
                    scanRequest = cmd.upper().replace(" ", "").replace(">", "_").replace(":", "_").replace("_D", "").upper()
                    sendSubscriptionOption(update, context, scanRequest)
                return START_ROUTES
            elif (
                "x_" in cmd and selectedMenu.menuKey == "0"
            ):  # a specific stock by name
                cmdText = "For option 0 [Screen stocks by the stock name], please type in the command in the following format\n/X_0 SBIN or /X_0_0 SBIN and hit send where SBIN is the NSE stock code.For multiple stocks, you can type in /X_0 SBIN,ICICIBANK,OtherStocks. You can put in any number of stocks separated by space or comma(,)."
                """Send a message when the command /help is issued."""
                cmdText = f"{cmdText}\nClick /start if you want to restart the session."
                update.message.reply_text(sanitiseTexts(TelegramUI.menu_text_card(cmdText)), reply_markup=default_markup(user=user), parse_mode="HTML")
                return START_ROUTES
            cmds = m2.renderForMenu(
                selectedMenu=selectedMenu,
                skip=UNSUPPORTED_COMMAND_MENUS,
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            for cmd_item in cmds:
                cmdText = (
                    f"{cmdText}\n\n{cmd_item.commandTextKey()} for {cmd_item.commandTextLabel()}"
                )
            cmdText = f"{cmdText}\nClick /start if you want to restart the session."
            update.message.reply_text(sanitiseTexts(TelegramUI.menu_text_card(cmdText)), reply_markup=default_markup(user=user), parse_mode="HTML")
            return START_ROUTES
        elif len(selection) == 3:
            m0.renderForMenu(
                selectedMenu=None,
                skip=TOP_LEVEL_SCANNER_SKIP_MENUS,
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            selectedMenu = m0.find(selection[0].upper())
            m1.renderForMenu(
                selectedMenu=selectedMenu,
                skip=(
                    INDEX_COMMANDS_SKIP_MENUS_SCANNER
                    if "x_" in cmd
                    else INDEX_COMMANDS_SKIP_MENUS_BACKTEST
                ),
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            selectedMenu = m1.find(selection[1].upper())
            m2.renderForMenu(
                selectedMenu=selectedMenu,
                skip=UNSUPPORTED_COMMAND_MENUS,
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            if selection[2] in SCANNER_MENUS_WITH_SUBMENU_SUPPORT:
                selectedMenu = m2.find(selection[2].upper())
                cmds = m3.renderForMenu(
                    selectedMenu=selectedMenu,
                    asList=True,
                    renderStyle=MenuRenderStyle.STANDALONE,
                    skip=["0","M","Z"],
                )
                for cmd_item in cmds:
                    cmdText = f"{cmdText}\n\n{cmd_item.commandTextKey()} for {cmd_item.commandTextLabel()}"
                cmdText = f"{cmdText}\nClick /start if you want to restart the session."
                update.message.reply_text(sanitiseTexts(TelegramUI.menu_text_card(cmdText)), reply_markup=default_markup(user=user), parse_mode="HTML")
                return START_ROUTES
            else:
                if selection[2] == "4":  # Last N days
                    selection.extend(["D", ""])
                elif selection[2] == "5":  # RSI range
                    selection.extend(["D", "D"])
                elif selection[2] == "8":  # CCI range
                    selection.extend(["D", "D"])
                elif selection[2] == "9":  # Vol gainer ratio
                    selection.extend(["D", ""])
                elif selection[2] in SUPPORTED_COMMAND_MENUS:
                    selection.extend(["", ""])
        if len(selection) >= 4:
            if len(selection) == 4:
                if selection[2] in SCANNER_SUBMENUS_CHILDLEVEL_SUPPORT.keys() and selection[3] in SCANNER_SUBMENUS_CHILDLEVEL_SUPPORT[selection[2]]:
                    m0.renderForMenu(
                        selectedMenu=None,
                        skip=TOP_LEVEL_SCANNER_SKIP_MENUS,
                        asList=True,
                        renderStyle=MenuRenderStyle.STANDALONE,
                    )
                    selectedMenu = m0.find(selection[0].upper())
                    m1.renderForMenu(
                        selectedMenu=selectedMenu,
                        skip=(
                            INDEX_COMMANDS_SKIP_MENUS_SCANNER
                            if "x_" in cmd
                            else INDEX_COMMANDS_SKIP_MENUS_BACKTEST
                        ),
                        asList=True,
                        renderStyle=MenuRenderStyle.STANDALONE,
                    )
                    selectedMenu = m1.find(selection[1].upper())
                    m2.renderForMenu(
                        selectedMenu=selectedMenu,
                        skip=UNSUPPORTED_COMMAND_MENUS,
                        asList=True,
                        renderStyle=MenuRenderStyle.STANDALONE,
                    )
                    if selection[2] in SCANNER_MENUS_WITH_SUBMENU_SUPPORT:
                        selectedMenu = m2.find(selection[2].upper())
                        m3.renderForMenu(
                            selectedMenu=selectedMenu,
                            skip=["0","M","Z"],
                            asList=True,
                            renderStyle=MenuRenderStyle.STANDALONE,
                        )
                        selectedMenu = m3.find(selection[3].upper())
                        cmds = m4.renderForMenu(
                            selectedMenu=selectedMenu,
                            asList=True,
                            renderStyle=MenuRenderStyle.STANDALONE,
                            skip=["0","M","Z"],
                        )
                        for cmd_item in cmds:
                            cmdText = f"{cmdText}\n\n{cmd_item.commandTextKey()} for {cmd_item.commandTextLabel()}"
                        cmdText = f"{cmdText}\nClick /start if you want to restart the session."
                        update.message.reply_text(sanitiseTexts(TelegramUI.menu_text_card(cmdText)), reply_markup=default_markup(user=user), parse_mode="HTML")
                        return START_ROUTES

            options = ":".join(selection)
            result = launchScreener(
                options=options,
                user=update.message.from_user,
                context=context,
                optionChoices=cmd.upper(),
                update=update,
            )
            if result:
                sendRequestSubmitted(cmd.upper(), update=update, context=context)
                scanRequest = cmd.upper().replace(" ", "").replace(">", "_").replace(":", "_").replace("_D", "").upper()
                sendSubscriptionOption(update, context, scanRequest)
            return START_ROUTES
    if cmd == "y" or cmd == "h":
        shareUpdateWithChannel(update=update, context=context, optionChoices=msg)
        from pkscreener.globals import showSendConfigInfo, showSendHelpInfo
        if cmd == "y":
            showSendConfigInfo(defaultAnswer='Y', user=str(update.message.from_user.id))
        elif cmd == "h":
            showSendHelpInfo(defaultAnswer='Y', user=str(update.message.from_user.id))
        return START_ROUTES
    update.message.reply_text(sanitiseTexts(TelegramUI.not_implemented_card(cmd.upper())), reply_markup=default_markup(user=user), parse_mode="HTML")
    help_command(update=update, context=context)


def sendRequestSubmitted(optionChoices, update, context):
    """
    Send confirmation message that a scan request has been submitted.
    
    Args:
        optionChoices (str): Selected scanner options
        update: Telegram update object
        context: Callback context
    """
    updateCarrier = None
    if update is None:
        return
    else:
        if hasattr(update, "callback_query") and update.callback_query is not None:
            updateCarrier = update.callback_query
        if hasattr(update, "message") and update.message is not None:
            updateCarrier = update.message
        if hasattr(update, "effective_message") and update.effective_message is not None:
            updateCarrier = update.effective_message
        if updateCarrier is None:
            return
    # Get user that sent /start and log his name
    user = updateCarrier.from_user
    menuText = TelegramUI.request_submitted_card(optionChoices, f"https://github.com/sponsors/pkjmesra?frequency=recurring&sponsor=pkjmesra&cache={int(time() / 86400)}")
    update.message.reply_text(sanitiseTexts(menuText), reply_markup=default_markup(user=user), parse_mode="HTML")
    # help_command(update=update, context=context)
    shareUpdateWithChannel(
        update=update, context=context, optionChoices=optionChoices
    )


def shareUpdateWithChannel(update, context, optionChoices=""):
    """
    Share user activity updates with the configured channel.
    
    Args:
        update: Telegram update object
        context: Callback context
        optionChoices (str): Additional information about the user's action
    """
    query = update.message or update.callback_query
    message = f"Name: <b>{query.from_user.first_name}</b>, Username:@{query.from_user.username} with ID: <b>@{str(query.from_user.id)}</b> began using ({optionChoices}) the bot!"
    if Channel_Id is not None and len(str(Channel_Id)) > 0:
        context.bot.send_message(
            chat_id=int(f"-{Channel_Id}"), text=message, parse_mode="HTML"
        )


def help_command(update: Update, context: CallbackContext) -> None:
    """
    Handle /help command - display available commands and usage information.
    
    Args:
        update: Telegram update object
        context: Callback context
        
    Returns:
        str: START_ROUTES conversation state (or None)
    """
    if _shouldAvoidResponse(update):
        return
    global bot_available
    if not bot_available:
        start(update, context)
        return START_ROUTES
    updateCarrier = None
    if update is None:
        return
    else:
        if update.callback_query is not None:
            updateCarrier = update.callback_query
        if update.message is not None:
            updateCarrier = update.message
            update.message.reply_chat_action(telegram.ChatAction.TYPING)
        if updateCarrier is None:
            return
    # Get user that sent /start and log his name
    user = updateCarrier.from_user
    sendAnalytics("help",user.id)
    if user.id in user_states and str(user.username or "").lower() == OWNER_USER.lower():
        raw_text = str(getattr(updateCarrier, "text", "") or "").strip()
        if str(user_states[user.id]).startswith("PLN_awaiting_plan_"):
            planKey = str(user_states.pop(user.id)).replace("PLN_awaiting_plan_", "", 1)
            AdminPanel.auditAdminWrite(DBManager(), user.username or user.id, "PLAN_PRICE", target=planKey, detail=raw_text)
            update.message.reply_text(applyOwnerPlanEdit(planKey, raw_text), parse_mode="HTML", reply_markup=planConfigMarkup())
            return START_ROUTES
        if str(user_states[user.id]).startswith("ADM_"):
            html_text, markup = _adminTextStep(user, raw_text, str(user_states.pop(user.id)), DBManager())
            update.message.reply_text(html_text, parse_mode="HTML", reply_markup=markup)
            return START_ROUTES
        if "_awaiting_input_1" in user_states[user.id]:
            hskCmd = user_states[user.id].split("_")[0]
            if not raw_text.isdigit():
                user_states.pop(user.id, None)
                update.message.reply_text(TelegramUI.status_card("error", "Invalid UserID", f"Expected a numeric Telegram UserID, got: {TelegramUI.esc(raw_text)}"), parse_mode="HTML")
                return START_ROUTES
            if hskCmd == "DUS":
                uid = int(raw_text)
                user_states.pop(user.id, None)
                AdminPanel.auditAdminWrite(DBManager(), user.username or user.id, "HSK_DUS", target=uid)
                try:
                    from PKDevTools.classes.DBManager import PKUserModel
                    dbMgr = DBManager()
                    ok_model = dbMgr.updateUserModel(uid, PKUserModel.subscriptionmodel, "0")
                    dbMgr.updateUserModel(uid, PKUserModel.otpvaliduntil, "")
                    wf_err = updateSubscription(uid, 0, subtype="remove")
                    lines = [TelegramUI.kv("🆔", "UserID", uid, code=True), TelegramUI.kv("🗄️", "DB updated", "Yes" if ok_model else "User not found in DB")]
                    if wf_err:
                        lines.append(f"⚠️ PDF cleanup workflow warning: {TelegramUI.esc(wf_err)}")
                    else:
                        lines.append("⏳ OTP PDF cleanup triggered.")
                    update.message.reply_text(TelegramUI.card("Subscription disabled", icon="✅", lines=lines), parse_mode="HTML")
                except Exception as e:
                    logger.error(e)
                    update.message.reply_text(TelegramUI.status_card("error", "Disable failed", str(e)), parse_mode="HTML")
                return START_ROUTES
            user_states[user.id] = f"{hskCmd}_awaiting_input_2_{raw_text}"
            if hskCmd == "AAS":
                update.message.reply_text(TelegramUI.card("Add alert scans", icon="🔔", lines=[TelegramUI.kv("🆔", "UserID", raw_text, code=True), "✍️ Please enter one or more scan IDs (comma or space separated, e.g. <code>X_12_9_2.5, P_1_1_12</code>):"]), parse_mode="HTML")
            else:
                update.message.reply_text(TelegramUI.card(f"Update {'balance' if hskCmd == 'UUB' else 'subscription'}", icon="✅", lines=[TelegramUI.kv("🆔", "UserID", raw_text, code=True), f"✍️ Please enter the {'balance delta (e.g. 500 or -100)' if hskCmd == 'UUB' else 'subscription plan price (the current live price of a plan, e.g. see Plan Prices)'}:"]), parse_mode="HTML")
            return START_ROUTES
        elif "_awaiting_input_2_" in user_states[user.id]:
            hskCmd = user_states[user.id].split("_")[0]
            userID = user_states[user.id].split("_")[-1]
            user_states.pop(user.id, None)
            AdminPanel.auditAdminWrite(DBManager(), user.username or user.id, f"HSK_{hskCmd}", target=userID, detail=raw_text)
            if hskCmd == "AAS":
                card_html = _grantUserAlertScans(int(userID), raw_text, user, bot=context.bot)
                update.message.reply_text(card_html, parse_mode="HTML")
                return START_ROUTES
            try:
                uid = int(userID)
                val = float(raw_text)
            except ValueError:
                update.message.reply_text(TelegramUI.status_card("error", "Invalid value", f"Expected a numeric value, got: {TelegramUI.esc(raw_text)}"), parse_mode="HTML")
                return START_ROUTES
            try:
                dbMgr = DBManager()
                if hskCmd == "UUB":
                    ok = dbMgr.topUpAlertSubscriptionBalance(userID=uid, topup=val)
                    if ok:
                        alertUser = dbMgr.alertsForUser(uid)
                        new_bal = getattr(alertUser, "balance", "N/A") if alertUser else "N/A"
                        update.message.reply_text(TelegramUI.card("Balance updated", icon="✅", lines=[TelegramUI.kv("🆔", "UserID", uid, code=True), TelegramUI.kv("💰", "Delta", val, code=True), TelegramUI.kv("💳", "New balance", new_bal, code=True)]), parse_mode="HTML")
                    else:
                        update.message.reply_text(TelegramUI.status_card("error", "Balance update failed", f"Could not update balance for user {uid}."), parse_mode="HTML")
                else:
                    from PKDevTools.classes.DBManager import PKUserModel
                    model = PKUserSusbscriptions.subscriptionModelFromValue(val, dbManager=dbMgr)
                    if model == PKSubscriptionModel.No_Subscription:
                        update.message.reply_text(TelegramUI.status_card("error", "Invalid plan value", f"No paid subscription plan matches value {raw_text}."), parse_mode="HTML")
                        return START_ROUTES
                    # live validity (owner may have changed it); one-day plans keep their historical +1 day
                    live_days = PKUserSusbscriptions.liveValidityDays(model, dbMgr)
                    validity_days = live_days - 1 if live_days > 1 else 1
                    valid_until = PKDateUtilities.YmdStringFromDate(PKDateUtilities.currentDateTime(), n=validity_days)
                    ok_model = dbMgr.updateUserModel(uid, PKUserModel.subscriptionmodel, str(model.value))
                    dbMgr.updateUserModel(uid, PKUserModel.otpvaliduntil, valid_until)
                    refreshConsoleAccess(uid)
                    if ok_model:
                        update.message.reply_text(TelegramUI.card("Subscription enabled", icon="✅", lines=[TelegramUI.kv("🆔", "UserID", uid, code=True), TelegramUI.kv("💎", "Plan", f"{model.name} ({model.value})", code=True), TelegramUI.kv("📅", "Valid until", valid_until, code=True), "⏳ Wait for 15 minutes to take effect."]), parse_mode="HTML")
                    else:
                        update.message.reply_text(TelegramUI.status_card("error", "Subscription update failed", f"User {uid} was not found in the users table."), parse_mode="HTML")
            except Exception as e:
                logger.error(e)
                update.message.reply_text(TelegramUI.status_card("error", "Housekeeping update failed", str(e)), parse_mode="HTML")
            return START_ROUTES

    cmds = m0.renderForMenu(
        selectedMenu=None,
        skip=TOP_LEVEL_SCANNER_SKIP_MENUS[:len(TOP_LEVEL_SCANNER_SKIP_MENUS)-1],
        asList=True,
        renderStyle=MenuRenderStyle.STANDALONE,
    )
    helpCommands = [
        (cmd.commandTextKey(), cmd.commandTextLabel())
        for cmd in cmds
        if cmd.menuKey not in TOP_LEVEL_MARKUP_SKIP_MENUS
    ]
    
    """Send a message when the command /help is issued."""
    if update is not None and update.message is not None:
        update.message.reply_text(
            sanitiseTexts(TelegramUI.help_card(helpCommands, subscription_enabled=bool(int(PKEnvironment().SUBSCRIPTION_ENABLED)))),
            reply_markup=default_markup(user=user), parse_mode="HTML"
        )  #  \n\nThis bot restarts every hour starting at 5:30am IST until 10:30pm IST to keep it running on free servers. If it does not respond, please try again in a minutes to avoid the restart duration!
        query = update.message
        message = f"Name: <b>{query.from_user.first_name}</b>, Username:@{query.from_user.username} with ID: <b>@{str(query.from_user.id)}</b> began using the bot!"
        if Channel_Id is not None and len(str(Channel_Id)) > 0:
            context.bot.send_message(
                chat_id=int(f"-{Channel_Id}"), text=message, parse_mode="HTML"
            )
    registerUser(user)


def _shouldAvoidResponse(update):
    """
    Determine if the bot should avoid responding to a message.
    
    Prevents the bot from responding to its own messages or messages
    from channels/groups where it might cause loops.
    
    Args:
        update: Telegram update object
        
    Returns:
        bool: True if response should be avoided, False otherwise
    """
    sentFrom = []
    if update.callback_query is not None:
        sentFrom.append(abs(update.callback_query.from_user.id))
    if update.message is not None and update.message.from_user is not None:
        sentFrom.append(abs(update.message.from_user.id))
        if update.message.from_user.username is not None:
            sentFrom.append(update.message.from_user.username)
    if update.channel_post is not None:
        if update.channel_post.chat is not None:
            sentFrom.append(abs(update.channel_post.chat.id))
            if update.channel_post.chat.username is not None:
                sentFrom.append(update.channel_post.chat.username)
        if update.channel_post.sender_chat is not None:
            sentFrom.append(abs(update.channel_post.sender_chat.id))
            sentFrom.append(update.channel_post.sender_chat.username)
    if update.edited_channel_post is not None:
        sentFrom.append(abs(update.edited_channel_post.sender_chat.id))

    if (
        abs(int(Channel_Id)) in sentFrom
        or abs(int(GROUP_CHAT_ID)) in sentFrom
        or "GroupAnonymousBot" in sentFrom
        or "PKScreener" in sentFrom
        or "PKScreeners" in sentFrom
    ):
        # We want to avoid sending any help message back to channel
        # or group in response to our own messages
        return True
    return False


_command_application = None      # the dispatcher the menu commands were registered on (see isRegisteredCommand)
_registered_commands = None


def isRegisteredCommand(name):
    """Has the bot registered ``/name`` (lower case, no slash)? Used to suggest only commands that exist."""
    global _registered_commands
    if _registered_commands is None:
        names = set()
        try:
            for group in _command_application.handlers.values():
                for handler in group:
                    if isinstance(handler, CommandHandler):
                        names.update(str(c).lower() for c in handler.command)
        except Exception:
            return False
        _registered_commands = names
    return str(name).lower() in _registered_commands


def natural_language_handler(update: Update, context: CallbackContext) -> None:
    """
    Free text (not a /command): map it onto what PKScreener offers and answer with tappable commands.

    Nothing is run from here: the user taps the suggested command, which goes through ``command_handler`` like any typed
    command (entitlements and all). Text that cannot be mapped gets the normal help. A user in the middle of a multi-step
    admin entry keeps going to ``help_command``, which owns that flow.
    """
    if _shouldAvoidResponse(update):
        return
    try:
        message = update.effective_message
        user = message.from_user
        if user is not None and PaymentProof.isAwaiting(user.id):
            candidates = PaymentProof.utr_candidates(message.text)[:PaymentProof.MAX_CANDIDATES]
            if candidates:
                card, matched = _checkCandidates(user, candidates)
                if matched:
                    PaymentProof.clearAwaiting(user.id)
                message.reply_text(sanitiseTexts(card), reply_markup=default_markup(user=user), parse_mode="HTML")
                return START_ROUTES
        if user is None or user.id in user_states:
            return help_command(update, context)
        from pkscreener.classes import NaturalLanguageCommands as NL
        free = []
        try:
            from pkscreener.classes import FreeScanOfTheDay
            free = [(f"/{scan}", FreeScanOfTheDay.label(scan)) for scan in FreeScanOfTheDay.todays()]
        except Exception:
            pass
        result = NL.interpret(message.text, is_valid=isRegisteredCommand, free_scans=free)
        reply = NL.reply_html(result)
    except Exception as e:
        default_logger().debug(e, exc_info=True)
        return help_command(update, context)
    if not reply:
        sendAnalytics("nl_unmatched", user.id)
        message.reply_text("🤷 I couldn't match that to a scan. Here is what I can do - or tap a menu button:")
        return help_command(update, context)
    sendAnalytics(f"nl_{result.kind}", user.id)
    message.reply_text(sanitiseTexts(reply), parse_mode="HTML", disable_web_page_preview=True)
    return START_ROUTES


def addCommandsForMenuItems(application):
    """
    Register all menu command handlers with the application.
    
    Dynamically creates command handlers for all menu items at various levels.
    
    Args:
        application: Telegram application/dispatcher instance
    """
    global _command_application, _registered_commands
    _command_application, _registered_commands = application, None
    # Add commands for x_0, x_0_0 and f_0
    application.add_handler(CommandHandler("X_0", command_handler))
    application.add_handler(CommandHandler("X_0_0", command_handler))
    application.add_handler(CommandHandler("F_0", command_handler))
    cmds0 = m0.renderForMenu(
        selectedMenu=None,
        skip=TOP_LEVEL_SCANNER_SKIP_MENUS[:len(TOP_LEVEL_SCANNER_SKIP_MENUS)-1],
        asList=True,
        renderStyle=MenuRenderStyle.STANDALONE,
    )
    cmds3p = m4.renderForMenu(m0.find(key="X"), skip=PIPED_SCAN_SKIP_INDEX_MENUS, asList=True, renderStyle=MenuRenderStyle.STANDALONE)
    for mnu0 in cmds0:
        p0 = mnu0.menuKey.upper()
        application.add_handler(CommandHandler(p0, command_handler))
        selectedMenu = m0.find(p0)
        cmds1 = m1.renderForMenu(
            selectedMenu=selectedMenu,
            skip=(
                INDEX_COMMANDS_SKIP_MENUS_SCANNER if p0 == "X" else (INDEX_COMMANDS_SKIP_MENUS_BACKTEST if p0 == "B" else PIPED_SCAN_SKIP_COMMAND_MENUS)
            ),
            asList=True,
            renderStyle=MenuRenderStyle.STANDALONE,
        )
        for mnu1 in cmds1:
            p1 = mnu1.menuKey.upper()
            if p1 in ["N", "0"]:
                if p1 in ["N"]:
                    application.add_handler(
                        CommandHandler(f"{p0}_{p1}", command_handler)
                    )
                continue
            application.add_handler(CommandHandler(f"{p0}_{p1}", command_handler))
            selectedMenu = m1.find(p1)
            cmds2 = m2.renderForMenu(
                selectedMenu=selectedMenu,
                skip=UNSUPPORTED_COMMAND_MENUS,
                asList=True,
                renderStyle=MenuRenderStyle.STANDALONE,
            )
            for mnu2 in cmds2:
                p2 = mnu2.menuKey.upper()
                application.add_handler(
                    CommandHandler(f"{p0}_{p1}_{p2}", command_handler)
                )
                if p0 in ["P"]:
                    for indexCmd in cmds3p:
                        p3 = indexCmd.menuKey.upper()
                        application.add_handler(
                            CommandHandler(f"{p0}_{p1}_{p2}_{p3}", command_handler)
                        )
                if (p2 in SCANNER_MENUS_WITH_SUBMENU_SUPPORT and p0 in ["X", "B"]):
                    selectedMenu = m2.find(p2)
                    cmds3 = m3.renderForMenu(
                        selectedMenu=selectedMenu,
                        asList=True,
                        renderStyle=MenuRenderStyle.STANDALONE,
                        skip=["0","M","Z"],
                    )
                    for mnu3 in cmds3:
                        p3 = mnu3.menuKey.upper()
                        application.add_handler(
                            CommandHandler(f"{p0}_{p1}_{p2}_{p3}", command_handler)
                        )
                        if p2 in SCANNER_SUBMENUS_CHILDLEVEL_SUPPORT.keys() and p3 in SCANNER_SUBMENUS_CHILDLEVEL_SUPPORT[p2]:
                            selectedMenu = m3.find(p3)
                            cmds4 = m4.renderForMenu(
                                selectedMenu=selectedMenu,
                                asList=True,
                                renderStyle=MenuRenderStyle.STANDALONE,
                                skip=["0","M","Z"],
                            )
                            if cmds4 is not None and len(cmds4) > 0:
                                for mnu4 in cmds4:
                                    p4 = mnu4.menuKey.upper()
                                    application.add_handler(
                                        CommandHandler(f"{p0}_{p1}_{p2}_{p3}_{p4}", command_handler)
                                    )


@ping(interval=300, instance=PKAnalyticsService(), prefix="bot_")
def runpkscreenerbot(availability=True) -> None:
    """
    Main entry point to run the PKScreener Telegram bot.
    
    Initializes the bot, sets up command handlers, conversation handlers,
    and starts polling for updates.
    
    Args:
        availability (bool): Whether the bot should be marked as available
    """
    print(f"Database provider: {applyDatabaseProvider()}")
    print(f"Python-telegram-bot version: {TG_VER}")
    print(f"Python version: {sys.version}")
    print(f"Working directory: {os.getcwd()}")
    print(f"Environment variables: {[k for k in os.environ.keys() if 'TOKEN' in k or 'CHAT' in k]}")
    
    """Run the bot."""
    # Create the Application and pass it your bot's token.
    global chat_idADMIN, Channel_Id, bot_available, _updater
    bot_available = availability
    Channel_Id, TOKEN, chat_idADMIN, GITHUB_TOKEN = PKEnvironment().secrets
    # TOKEN = '1234567'
    # Channel_Id = 1001785195297
    # application = Application.builder().token(TOKEN).build()
    # run_async: without it python-telegram-bot v13 runs every handler serially on
    # one dispatcher thread, so one slow handler delays every user's next menu.
    application = Updater(TOKEN, defaults=Defaults(run_async=True))
    _updater = application
    # Get the dispatcher to register handlers
    dispatcher = application.dispatcher
    # Payment handlers go first: the catch-all "^" start route below would otherwise answer the Pay buttons.
    dispatcher.add_handler(CommandHandler("pay", showPayment))
    dispatcher.add_handler(CallbackQueryHandler(showPayment, pattern="^PAY$"))
    dispatcher.add_handler(CallbackQueryHandler(payDone, pattern="^PAYDONE$"))
    dispatcher.add_handler(MessageHandler(Filters.photo, paymentPhotoHandler))
    # Setup conversation handler with the states FIRST and SECOND
    # Use the pattern parameter to pass CallbackQueries with specific
    # data pattern to the corresponding handlers.
    # ^ means "start of line/string"
    # $ means "end of line/string"
    # So ^ABC$ will only allow 'ABC'
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start),
                      CommandHandler("otp", otp),
                      CommandHandler("check", matchUTR)],
        states={
            START_ROUTES: [
                CallbackQueryHandler(XScanners, pattern="^" + str("CX") + "$"),
                CallbackQueryHandler(otp, pattern="^" + str("OTP") + "$"),
                CallbackQueryHandler(XScanners, pattern="^" + str("CB") + "$"),
                CallbackQueryHandler(PScanners, pattern="^" + str("CP") + "$"),
                CallbackQueryHandler(XScanners, pattern="^" + str("CMI_")),
                CallbackQueryHandler(XDevModeHandler, pattern="^" + str("CDV_")),
                # CallbackQueryHandler(XScanners, pattern="^" + str("CG") + "$"),
                CallbackQueryHandler(Level2, pattern="^" + str("CX_")),
                CallbackQueryHandler(Level2, pattern="^" + str("CB_")),
                CallbackQueryHandler(Level2, pattern="^" + str("CP_")),
                CallbackQueryHandler(subscribeToScannerAlerts, pattern=AlertSubs.CALLBACK_PATTERN),
                CallbackQueryHandler(viewSubscriptionOptions, pattern="^" + str("VS_")),
                CallbackQueryHandler(cancelAlertSubscription, pattern="^" + str("CAN_")),
                CallbackQueryHandler(stopAutoRenew, pattern="^" + AlertSubs.STOP_AUTO_RENEW_PREFIX),
                CallbackQueryHandler(handleHousekeeping, pattern="^" + str("CHSK_")),
                # CallbackQueryHandler(Level2, pattern="^" + str("CG_")),
                CallbackQueryHandler(end, pattern="^" + str("CZ") + "$"),
                CallbackQueryHandler(start, pattern="^"),
            ],
            END_ROUTES: [],
        },
        fallbacks=[CommandHandler("start", start)],
    )
    for handler in conv_handler.entry_points:
        dispatcher.add_handler(handler)
    for handler in conv_handler.states[START_ROUTES]:
        dispatcher.add_handler(handler)
    # Register commands and ConversationHandler
    dispatcher.add_handler(CommandHandler("setplan", ownerSetPlan))
    dispatcher.add_handler(CommandHandler("extendplan", ownerExtendPlan))
    dispatcher.add_handler(CommandHandler("giveaway", ownerGiveawayPlan))
    dispatcher.add_handler(CommandHandler("addalerts", ownerAddAlertScans))
    dispatcher.add_handler(CommandHandler("trigger_scans", manual_trigger))
    dispatcher.add_handler(CommandHandler("stop_trigger_scans", stop_trigger))
    dispatcher.add_handler(CommandHandler("help", help_command))
    dispatcher.add_handler(
        MessageHandler(Filters.text & ~Filters.command, natural_language_handler)
    )
    # application.add_handler(MessageHandler(filters.TEXT & filters.COMMAND, command_handler))
    # application.add_handler(MessageHandler(filters.COMMAND, command_handler))
    # Add ConversationHandler to application that will be used for handling updates
    addCommandsForMenuItems(dispatcher)
    # dispatcher.add_handler(conv_handler)
    # ...and the error handler
    dispatcher.add_error_handler(error_handler)
    if bot_available:
        # Run the intraday monitor
        initializeIntradayTimer()
        startSubscriptionWatchdog()
        scheduleEndOfDaySettlement()
        loadRegisteredUsers()
        start_scheduled_workflow()
    # Run the bot until the user presses Ctrl-C
    # application.run_polling(allowed_updates=Update.ALL_TYPES)
    # Start the Bot
    application.start_polling()

    try:
        # Run the bot until you press Ctrl-C or the process receives SIGINT,
        # SIGTERM or SIGABRT. This should be used most of the time, since
        # start_polling() is non-blocking and will stop the bot gracefully.
        application.idle()
    except (KeyboardInterrupt, SystemExit):
        sys.exit(0)
    except Exception as e:
        print(f"Exception in runpkscreenerbot: {e}")
        sys.exit(1)


if __name__ == "__main__":
    runpkscreenerbot()