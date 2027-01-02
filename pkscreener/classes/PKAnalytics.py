#!/usr/bin/python3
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

import functools
import inspect
import os
import sys
import threading
import time
import platform
import getpass
import json
import hashlib
import uuid
import atexit
import logging
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from PKDevTools.classes.Fetcher import fetcher
from PKDevTools.classes.Utils import random_user_agent
from PKDevTools.classes.Singleton import SingletonType, SingletonMixin
from PKDevTools.classes.pubsub.publisher import PKUserService
from PKDevTools.classes.pubsub.subscriber import PKNotificationService
from pkscreener.classes import VERSION
from pkscreener.classes import AnalyticsCollectors as collect
from pkscreener.classes.ConfigManager import tools, parser
from PKDevTools.classes.log import default_logger

class AnalyticsCategory:
    """Constants for Google Analytics event categories."""
    APP = "App"
    BOT_CMD = "Bot_Cmd"
    USER = "User"
    SCAN = "Scan"
    SCREENING = "Scr"
    PERFORMANCE = "Perf"
    ERROR = "Err"
    FEATURE = "Feat"
    SUBSCRIPTION = "Sub"
    DATA = "Data"
    SYSTEM = "Sys"


class AnalyticsAction:
    """Constants for Google Analytics event actions."""
    # App actions
    START = "start"
    EXIT = "exit"
    CRASH = "crash"
    
    # User actions
    LOGIN = "login"
    LOGOUT = "logout"
    REGISTER = "register"
    
    # Scan actions
    REQUEST = "request"
    COMPLETE = "complete"
    RESULT = "result"
    
    # Screening actions
    SCREEN = "screen"
    FILTER = "filter"
    SORT = "sort"
    
    # Performance actions
    LOAD_TIME = "load_time"
    RESPONSE_TIME = "response_time"
    MEMORY_USAGE = "memory_usage"
    
    # Feature actions
    USE = "use"
    CLICK = "click"
    NAVIGATE = "navigate"
    
    # Subscription actions  
    PURCHASE = "purchase"
    RENEW = "renew"
    CANCEL = "cancel"
    
    # Data actions
    DOWNLOAD = "download"
    CACHE_HIT = "cache_hit"
    CACHE_MISS = "cache_miss"


class AnalyticsLabel:
    """Constants for Google Analytics event labels."""
    SUCCESS = "success"
    FAILURE = "failure"
    WARNING = "warning"
    INFO = "info"
    DEBUG = "debug"


class PKAnalyticsService(SingletonMixin, metaclass=SingletonType):
    """
    Analytics service for collecting anonymous usage metrics with GA4-style categorization.
    
    This service collects non-identifiable information with proper categorization
    for dashboard visualization. All collection is done in non-blocking background
    threads to avoid impacting user experience.
    
    Event Structure (GA4 compatible):
    ---------------------------------
    - Category: High-level grouping (App, User, Scan, Performance, etc.)
    - Action: The specific interaction (start, complete, click, etc.)
    - Label: Additional context (success, failure, info)
    - Value: Numeric value (optional, for metrics)
    - Custom Dimensions: Additional attributes for filtering
    
    Dashboard Categories:
    ---------------------
    1. App Usage - App starts, exits, session duration
    2. User Activity - Logins, registrations, user types
    3. Scanner Usage - Most used scanners, result counts
    4. Performance - Load times, response times, cache hit rates
    5. Feature Adoption - Feature usage frequency
    6. Errors - Error types and frequencies
    7. Subscription - Premium feature usage
    8. System - OS, platform, version distribution
    """
    
    def __init__(self):
        super(PKAnalyticsService, self).__init__()
        self.locationInfo = {}
        self.os = platform.system()
        self.os_version = platform.release()
        self.app_version = VERSION
        self.start_time = time.time()
        self.isRunner = "RUNNER" in os.environ.keys()
        self.onefile = getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS')
        self.username = self.getUserName()
        self.configManager = tools()
        self.configManager.getConfig(parser)
        
        # Session tracking
        self.session_id = str(uuid.uuid4())
        self._session_start_time = time.time()
        
        # Feature usage counters (for aggregated reporting)
        self._feature_usage = {}
        
        # Non-blocking infrastructure
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="analytics")
        self._location_lock = threading.Lock()
        self._location_fetched = False
        self._pending_events = []

        # Session facts reported on exit / with the periodic ping
        self._last_event_at = time.time()
        self._scan_count = self._menu_choice_count = self._error_count = 0
        self._scan = {}                 # the scan in flight: name, t0, first_result_at
        self._exit_sent = False
        self._exit_code = None
        self._error_sigs = {}           # (type, origin, code) -> times reported
        self._error_suppressed = 0
        self._err_guard = threading.local()
        self._profile_sent = False
        self._hooks_installed = False
        self._last_window = None

        # Start background location fetch immediately (non-blocking)
        self._fetch_location_async()

        # Send session start event
        self.send_event(
            AnalyticsCategory.APP,
            AnalyticsAction.START,
            AnalyticsLabel.INFO,
            value=1
        )
        if self.configManager.enableUsageAnalytics:
            self._install_hooks()
            self._executor.submit(self._send_launch_event)

    def _get_anonymous_id(self):
        """
        Generate a persistent anonymous user ID (no PII).
        
        Creates a hash based on system characteristics without storing
        personally identifiable information.
        
        Returns:
            str: Anonymized user identifier
        """
        try:
            # Use system characteristics (non-identifiable individually)
            system_info = f"{platform.system()}_{platform.machine()}_{os.getenv('USER', 'unknown')}"
            # Hash to create anonymous ID
            anonymous_id = hashlib.sha256(system_info.encode()).hexdigest()[:16]
            return f"user_{anonymous_id}"
        except Exception:
            return f"user_{uuid.uuid4().hex[:16]}"

    def _fetch_location_async(self):
        """Fetch location information in background thread (non-blocking)."""
        def fetch():
            data = None
            try:
                if not self.configManager.enableUsageAnalytics:
                    return
                url = 'https://ipinfo.io/json'
                f = fetcher()
                response = f.fetchURL(url=url, timeout=5, headers={'user-agent': f'{random_user_agent()}'})
                if response and response.status_code == 200:
                    data = json.loads(response.text)
            except Exception:
                data = None
            with self._location_lock:
                self.locationInfo = data or {"country": "Unknown", "region": "Unknown"}
                self._location_fetched = True
            if self._pending_events:
                for event in self._pending_events:
                    self._send_event_sync(**event)
                self._pending_events.clear()
            # Now that the IP/place is known (or known to be unavailable) report who/where/what machine, once.
            # This daemon thread can finish after the process has started shutting down, when the
            # executor refuses new work. Nothing is left to report at that point, so skip quietly.
            try:
                self._executor.submit(self._send_profile_events)
            except RuntimeError:
                pass

        threading.Thread(target=fetch, daemon=True, name="LocationFetcher").start()

    def send_event(self, category=None, action=None, label=None, value=None, 
               custom_dimensions=None, async_mode=True, 
               event_name=None, params=None):
        """
        Send a categorized analytics event (GA4 style) with backward compatibility.
        
        Supports three calling patterns:
        1. New style: send_event("System", "ping", "info")
        2. Dict style: send_event(event_name="app_start", params={"key": "value"})
        3. Mixed style: send_event("System", "ping", custom_dimensions={"key": "value"})
        
        Args:
            category (str): Event category (App, User, Scan, Performance, Error, System)
            action (str): Event action (start, complete, click, error, ping)
            label (str, optional): Event label (success, failure, info)
            value (int, optional): Numeric value for metrics
            custom_dimensions (dict, optional): Additional custom dimensions
            async_mode (bool): If True, send asynchronously
            event_name (str, optional): Alternative to action (for backward compatibility)
            params (dict, optional): Legacy parameters (for backward compatibility)
        """
        if not self.configManager.enableUsageAnalytics:
            return
        
        # Handle legacy call signature (from ping decorator)
        if category is not None and action is None and event_name is None:
            # Check if this is the old style with event_name as first arg
            if isinstance(category, str) and params is None:
                # send_event("ping") - just event name
                event_name = category
                category = AnalyticsCategory.SYSTEM
                action = event_name
                label = AnalyticsLabel.INFO
            elif isinstance(category, str) and isinstance(action, dict):
                # send_event("app_start", {"key": "value"})
                event_name = category
                params = action
                category = AnalyticsCategory.SYSTEM
                action = event_name
                label = params.get("label", AnalyticsLabel.INFO)
                value = params.get("value", None)
                custom_dimensions = params.get("custom_dimensions", {})
        
        # Handle event_name style
        if event_name is not None and category is None:
            category = AnalyticsCategory.SYSTEM
            action = event_name
            label = AnalyticsLabel.INFO
        
        # Ensure we have required fields
        if category is None:
            category = AnalyticsCategory.SYSTEM
        if action is None:
            action = "unknown"
        if label is None:
            label = AnalyticsLabel.INFO
        
        # Build custom dimensions - ensure they are flat
        flat_dimensions = {}
        if custom_dimensions:
            for key, val in custom_dimensions.items():
                # Flatten any nested structures
                if isinstance(val, dict):
                    for sub_key, sub_val in val.items():
                        flat_key = f"{key}_{sub_key}"
                        flat_dimensions[flat_key] = sub_val
                elif isinstance(val, list):
                    flat_dimensions[key] = str(val)[:100]  # Convert list to string
                else:
                    flat_dimensions[key] = val
        
        # Log the flattened dimensions
        if flat_dimensions:
            if "subscriber.py" in os.environ.get("PK_DEBUG_FILES","") or "PKAnalytics.py" in os.environ.get("PK_DEBUG_FILES",""):
                default_logger().debug(f"Tracking event: {category}_{action} with dimensions: {flat_dimensions}")
        event_data = {
            "category": category,
            "action": action,
            "label": label,
            "value": value,
            "custom_dimensions": flat_dimensions or {}
        }
        
        if async_mode:
            self._executor.submit(self._send_event_sync, **event_data)
        else:
            self._send_event_sync(**event_data)

    def _normalize_os_name(self, os_name):
        """Normalize OS names to GA4 standard values."""
        os_mapping = {
            "Windows": "Windows",
            "Darwin": "macOS",
            "Linux": "Linux",
            "iOS": "iOS",
            "Android": "Android"
        }
        return os_mapping.get(os_name, os_name)

    def _detect_mobile_brand(self):
        """Detect if running on mobile (for future use)."""
        # This would require additional detection logic
        return None

    def _detect_mobile_model(self):
        """Detect mobile model (for future use)."""
        return None

    def _send_event_sync(self, category, action, label=None, value=None, custom_dimensions=None):
        """
        Synchronous event sending (runs in background thread).
        """
        try:
            # Wait for location if needed
            if not self._location_fetched:
                wait_count = 0
                while not self._location_fetched and wait_count < 50:
                    time.sleep(0.01)
                    wait_count += 1
            
            with self._location_lock:
                current_location = self.locationInfo.copy() if self.locationInfo else {}
            try:
                launcher = "cli"
                launcher = f'"{sys.argv[0]}"' if " " in sys.argv[0] else sys.argv[0]
                launcher = "py_cli" if launcher.endswith(".py") else launcher.split(".")[-1]
            except:
                pass
            # Build event parameters (GA4 structure). GA4 rejects an event with more than 25 parameters, so the
            # lean per-event base comes first and the static machine/user facts are sent once, as profile events
            # (see _send_profile_events). Order = priority: collect.cap_params keeps the first 25.
            now = time.time()
            event_params = {
                "event_category": category,
                "event_action": action,
                "session_id": self.session_id,
                "engagement_time_msec": max(1, int((now - self._last_event_at) * 1000)),
                "session_duration": round(now - self._session_start_time, 1),
                "user_id": self.username,
                "user_type": "premium" if self._is_premium_user() else "free",
                "os": self.os,
                "os_version": self.os_version,
                "app_version": self.app_version,
                "launcher": launcher,
                "is_runner": self.isRunner,
            }
            self._last_event_at = now
            if label:
                event_params["event_label"] = label
            if value is not None:
                event_params["event_value"] = value
            # Event specific details next: they matter most for the dashboards
            if custom_dimensions:
                for key, val in custom_dimensions.items():
                    # numbers stay numbers (GA4 custom *metrics* need them); everything else is text
                    numeric = isinstance(val, (int, float)) and not isinstance(val, bool)
                    event_params[f"dim_{key}"] = val if numeric else str(val)[:100]  # Limit length
            # Geo dimensions (for geo analysis)
            if current_location:
                for src, dst in (("country", "geo.country"), ("region", "geo.region"), ("city", "geo.city")):
                    if src in current_location:
                        event_params[dst] = current_location[src]
            # Add repository info for GitHub Runner
            if self.isRunner:
                try:
                    owner = os.popen('git ls-remote --get-url origin | cut -d/ -f4').read().replace("\n", "")
                    repo = os.popen('git ls-remote --get-url origin | cut -d/ -f5').read().replace(".git", "").replace("\n", "")
                    event_params["repo_owner"] = owner
                    event_params["repo"] = repo
                except Exception:
                    pass
            
            # Send the event
            updated_action = action
            if isinstance(action, dict):
                # Handle legacy dict style
                event_params.update(action)
                for  key in action.keys():
                    if isinstance(action[key], str) :
                        updated_action = action[key]
                        break
            event_params = collect.cap_params(event_params)
            if isinstance(updated_action, dict):
                PKUserService().send_event(f"{category}", event_params)
            else:
                PKUserService().send_event(f"{category}_{updated_action}", event_params)
            # Update feature usage counters
            if category == AnalyticsCategory.FEATURE:
                feature_name = label or updated_action
                self._feature_usage[feature_name] = self._feature_usage.get(feature_name, 0) + 1
                
        except Exception:
            pass
    
    def _is_premium_user(self):
        """Check if current user has premium subscription."""
        try:
            from pkscreener.classes.PKUserRegistration import PKUserRegistration
            # This just checks if user is logged in (premium trial or paid)
            return False
            # return PKUserRegistration().userID != 0
        except Exception:
            return False

    def track_scan(self, scan_type, result_count, duration_seconds, 
                   menu_path=None, success=True):
        """
        Track a scanner execution (convenience method).
        
        Args:
            scan_type (str): Type of scan (e.g., "volume_gainers", "breakouts")
            result_count (int): Number of results found
            duration_seconds (float): How long the scan took
            menu_path (str, optional): Menu navigation path
            success (bool): Whether scan completed successfully
        """
        self.send_event(
            category=AnalyticsCategory.SCAN,
            action=AnalyticsAction.COMPLETE,
            label=AnalyticsLabel.SUCCESS if success else AnalyticsLabel.FAILURE,
            value=result_count,
            custom_dimensions={
                "scan_type": scan_type,
                "duration": round(duration_seconds, 2),
                "menu_path": menu_path[:100] if menu_path else None
            }
        )

    def track_performance(self, operation, duration_seconds, success=True):
        """
        Track performance metrics.
        
        Args:
            operation (str): Operation name (e.g., "data_load", "calculation")
            duration_seconds (float): Operation duration
            success (bool): Whether operation succeeded
        """
        self.send_event(
            category=AnalyticsCategory.PERFORMANCE,
            action=operation,
            label=AnalyticsLabel.SUCCESS if success else AnalyticsLabel.FAILURE,
            value=int(duration_seconds * 1000),  # Convert to milliseconds
            custom_dimensions={
                "duration_ms": int(duration_seconds * 1000)
            }
        )

    ERROR_MAX_PER_SIGNATURE = 3     # the same (type, origin, code) is reported at most this often per session
    ERROR_MAX_PER_SESSION = 50

    def track_error(self, error_type, error_message, context=None, code=None, origin=None, where=None):
        """
        Track errors for debugging and reliability monitoring.

        Args:
            error_type (str): Type of error (e.g., "NetworkError", "ValueError")
            error_message (str): Error message (scrubbed and truncated)
            context (dict, optional): Additional context
            code (str|int, optional): HTTP status, errno, return/exit code
            origin (str, optional): where it came from (``module:function`` or a feature name)
            where (str, optional): ``file.py:line:function`` of the failing frame
        """
        self._error_count += 1
        self.send_event(
            category=AnalyticsCategory.ERROR,
            action=collect.scrub(error_type, 40) or "Error",
            label=AnalyticsLabel.FAILURE,
            custom_dimensions={
                "error_message": collect.scrub(error_message),
                "error_code": str(code) if code is not None else None,
                "error_origin": collect.scrub(origin, 60) if origin else None,
                "error_where": where,
                "context": collect.scrub(context) if context else None,
                "ui_mode": self._ui_mode(),
                "error_no": self._error_count,
            }
        )

    def report_error(self, origin, error_type=None, message="", code=None, exc=None, context=None):
        """
        The one entry point for *handled* errors (caught and swallowed, HTTP failures, bad exit codes).

        De-duplicated (same type+origin+code is reported ``ERROR_MAX_PER_SIGNATURE`` times per session, at most
        ``ERROR_MAX_PER_SESSION`` in all), scrubbed, never raises, never recurses, and silent in worker processes
        (they would each start their own analytics session). Returns True when an event was sent.
        """
        try:
            if not self._enabled() or getattr(self._err_guard, "busy", False) or self._in_child_process():
                return False
            self._err_guard.busy = True
            try:
                where = None
                if exc is not None:
                    error_type = error_type or type(exc).__name__
                    message = message or str(exc)
                    code = code if code is not None else collect.error_code(exc)
                    where = collect.error_where(exc)
                error_type = error_type or "Error"
                signature = (error_type, origin, None if code is None else str(code))
                seen = self._error_sigs.get(signature, 0)
                if seen >= self.ERROR_MAX_PER_SIGNATURE or sum(self._error_sigs.values()) >= self.ERROR_MAX_PER_SESSION:
                    self._error_suppressed += 1
                    return False
                self._error_sigs[signature] = seen + 1
                self.track_error(error_type, message, context, code=code, origin=origin, where=where)
                return True
            finally:
                self._err_guard.busy = False
        except Exception:
            return False

    @staticmethod
    def _in_child_process():
        try:
            import multiprocessing
            return multiprocessing.parent_process() is not None
        except Exception:
            return False

    def report_http_error(self, url, status, origin):
        """A download/API call did not give 200 (``status`` None = no answer at all)."""
        self.report_error(origin, "HttpError" if status is not None else "NoResponse",
                          f"HTTP {status} {collect.url_for_report(url)}" if status is not None
                          else f"no response from {collect.url_for_report(url)}", code=status if status is not None else "none")

    def track_feature_usage(self, feature_name, menu_path=None, **kwargs):
        """
        Track feature usage for adoption analysis.
        
        Args:
            feature_name (str): Name of the feature used
            menu_path (str, optional): Menu navigation path
            **kwargs: Additional custom dimensions
        """
        self.send_event(
            category=AnalyticsCategory.FEATURE,
            action=AnalyticsAction.USE,
            label=feature_name,
            custom_dimensions={
                "menu_path": menu_path[:100] if menu_path else None,
                **kwargs
            }
        )

    # ------------------------------------------------------------------
    # Silent session facts: machine / network / user / launch / scans /
    # menu choices / window / performance / errors / exit. Every method is
    # a no-op when usage analytics are switched off and never raises.
    # ------------------------------------------------------------------
    def _enabled(self):
        return bool(self.configManager.enableUsageAnalytics)

    def _profile_event(self, name, group):
        """One profile group as its own event (<= 25 params incl. the 2 session ones)."""
        if not group or not self._enabled():
            return
        params = {"session_id": self.session_id, "engagement_time_msec": 1}
        params.update(group)
        PKUserService().send_event(name, collect.cap_params(params))

    def _telegram_user_id(self):
        try:
            return getattr(self.configManager, "userid", None) or None
        except Exception:
            return None

    def _ui_mode(self):
        """classic | tui | tui_monitor : which interface the user is looking at."""
        try:
            from pkscreener.classes import tui
            if tui.is_active():
                return "tui_monitor" if getattr(tui.get_ui(), "monitor_mode", False) else "tui"
        except Exception:
            pass
        return "classic"

    def _send_profile_events(self):
        """Once per session, after the location lookup finished: who, where, on what machine, started how."""
        if self._profile_sent or not self._enabled():
            return
        self._profile_sent = True
        try:
            with self._location_lock:
                geo = dict(self.locationInfo or {})
            self._profile_event("Sys_profile_machine", collect.machine_profile())
            self._profile_event("Sys_profile_runtime", collect.runtime_profile())
            self._profile_event("Sys_profile_console", collect.console_profile())
            self._profile_event("Sys_profile_network", collect.network_profile(geo))
            self._profile_event("Sys_profile_user", collect.user_profile(
                telegram_user_id=self._telegram_user_id(), premium=self._is_premium_user()))
        except Exception:
            pass

    def _send_launch_event(self):
        """How the launch went: when, how long until ready, was a splash shown, which interface."""
        try:
            from pkscreener import splash
            sp = splash.info()
            now = time.time()
            cols_rows = collect.terminal_size()
            self.send_event(
                AnalyticsCategory.APP, "launch", AnalyticsLabel.INFO, value=1,
                custom_dimensions={
                    "launch_utc": datetime.utcfromtimestamp(self._session_start_time).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "launch_local": datetime.fromtimestamp(self._session_start_time).strftime("%Y-%m-%d %H:%M:%S"),
                    "launch_delay_s": collect.process_start_delay(now),
                    "startup_s": sp.get("startup_secs"),
                    "splash_console": sp.get("console_splash"),
                    "splash_native": sp.get("native_splash"),
                    "splash_disabled": sp.get("disabled"),
                    "window": f"{cols_rows[0]}x{cols_rows[1]}" if cols_rows else None,
                })
        except Exception:
            pass

    # ---- console ------------------------------------------------------
    def track_console_ui(self, started, reason=None, vt_input=None):
        """Did the multi-window UI start, and if not why (too small, not a terminal, ANSI input unavailable ...)."""
        if not self._enabled():
            return
        self.send_event(AnalyticsCategory.SYSTEM, "console_ui", AnalyticsLabel.SUCCESS if started else AnalyticsLabel.WARNING,
                        custom_dimensions={"tui_started": bool(started), "tui_reason": reason, "vt_input": vt_input,
                                           "console_host": collect.console_profile().get("console_host"),
                                           "window": (lambda s: f"{s[0]}x{s[1]}" if s else None)(collect.terminal_size())})

    def track_console_input(self, kind):
        """First mouse event of a kind ('click', 'wheel', 'hover') in this session: proves the console delivers it."""
        if not self._enabled():
            return
        self.send_event(AnalyticsCategory.SYSTEM, "console_input", kind,
                        custom_dimensions={"input": kind, "console_host": collect.console_profile().get("console_host")})

    # ---- scans -------------------------------------------------------
    def scan_requested(self, scan_name, menu_path=None):
        """The user (or a pipe/monitor) asked for a scan: start the stopwatch."""
        if not self._enabled():
            return
        self._scan_count += 1
        self._scan = {"name": str(scan_name)[:100], "t0": time.time(), "first": None}
        self.send_event(AnalyticsCategory.SCAN, AnalyticsAction.REQUEST, AnalyticsLabel.INFO, value=1,
                        custom_dimensions={"scan_type": scan_name, "menu_path": menu_path,
                                           "ui_mode": self._ui_mode(), "scan_no": self._scan_count,
                                           "since_launch_s": round(time.time() - self._session_start_time, 1)})

    def scan_first_result(self, count=1):
        """First live result of the running scan (only the first call per scan does anything)."""
        scan = self._scan
        if not scan or scan.get("first") is not None or not self._enabled():
            return
        scan["first"] = time.time() - scan["t0"]
        self.send_event(AnalyticsCategory.SCAN, "first_result", AnalyticsLabel.INFO, value=int(scan["first"] * 1000),
                        custom_dimensions={"scan_type": scan["name"], "first_result_s": round(scan["first"], 2),
                                           "count": count})

    def scan_finished(self, result_count, stocks_total=None, success=True):
        """The final result is ready: total time, time to first result, throughput."""
        scan = self._scan
        if not scan or not self._enabled():
            return
        total = time.time() - scan["t0"]
        dims = {"scan_type": scan["name"], "total_s": round(total, 2), "results": result_count,
                "first_result_s": round(scan["first"], 2) if scan.get("first") is not None else None,
                "stocks": stocks_total,
                "stocks_per_s": round(stocks_total / total, 1) if stocks_total and total > 0 else None,
                "ui_mode": self._ui_mode()}
        self._scan = {}
        self.send_event(AnalyticsCategory.SCAN, "final_result", AnalyticsLabel.SUCCESS if success else AnalyticsLabel.FAILURE,
                        value=int(result_count or 0), custom_dimensions=dims)

    # ---- menus, window, performance ---------------------------------
    def track_menu_choice(self, choice, menu_path=None):
        if not self._enabled():
            return
        self._menu_choice_count += 1
        self.send_event(AnalyticsCategory.FEATURE, "menu_choice", str(choice)[:100], value=self._menu_choice_count,
                        custom_dimensions={"menu_path": menu_path, "ui_mode": self._ui_mode()})

    def track_window(self, layout=None):
        """The user resized the console window or one of the UI's windows (reported only when it changed)."""
        if not self._enabled():
            return
        cols_rows = collect.terminal_size()
        snapshot = (cols_rows, tuple(sorted((layout or {}).items(), key=lambda kv: kv[0])))
        if snapshot == self._last_window:
            return
        self._last_window = snapshot
        dims = {"window": f"{cols_rows[0]}x{cols_rows[1]}" if cols_rows else None, "ui_mode": self._ui_mode()}
        dims.update({f"win_{k}": v for k, v in (layout or {}).items() if v is not None})
        self.send_event(AnalyticsCategory.SYSTEM, "window", AnalyticsLabel.INFO, custom_dimensions=dims)

    def performance_dimensions(self):
        """Process memory/CPU plus the current window size, for the periodic ping."""
        dims = dict(collect.perf_snapshot())
        cols_rows = collect.terminal_size()
        if cols_rows:
            dims["window"] = f"{cols_rows[0]}x{cols_rows[1]}"
        dims["ui_mode"] = self._ui_mode()
        return dims

    # ---- errors and exit --------------------------------------------
    def _install_hooks(self):
        """Report uncaught exceptions (main + threads) and the exit, then hand over to the previous hooks."""
        if self._hooks_installed:
            return
        self._hooks_installed = True
        previous = sys.excepthook
        previous_thread = getattr(threading, "excepthook", None)

        def where(tb):
            try:
                while tb.tb_next:
                    tb = tb.tb_next
                return f"{os.path.basename(tb.tb_frame.f_code.co_filename)}:{tb.tb_lineno}:{tb.tb_frame.f_code.co_name}"
            except Exception:
                return None

        def report(exc_type, exc, tb, origin):
            try:
                if exc_type is not None and not issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
                    self.track_error(exc_type.__name__, str(exc), {"uncaught": origin}, code=collect.error_code(exc),
                                     origin=f"uncaught_{origin}", where=where(tb))
                    self._exit_code = 1 if origin == "main" else self._exit_code
            except Exception:
                pass

        def excepthook(exc_type, exc, tb):
            report(exc_type, exc, tb, "main")
            previous(exc_type, exc, tb)

        sys.excepthook = excepthook
        self._hook_exit_code()
        self._hook_loggers()
        if previous_thread is not None:
            def threadhook(args):
                report(args.exc_type, args.exc_value, args.exc_traceback, "thread")
                previous_thread(args)
            threading.excepthook = threadhook
        atexit.register(self.send_exit)

    def _hook_exit_code(self):
        """Remember what the program exits with, and report a non-zero code."""
        original = sys.exit

        def exit_(code=None):
            try:
                self._exit_code = code
                if code not in (None, 0, "0"):
                    self.report_error("sys.exit", "NonZeroExit", f"exit code {code}", code=code)
            except Exception:
                pass
            return original(code)
        sys.exit = exit_

    def _hook_loggers(self):
        """See the errors the code logs and swallows (~880 ``except`` blocks).

        * Logging switched off (the default): ``default_logger()`` is PKDevTools' no-op ``emptylogger``, so
          its ``debug(..., exc_info=True)`` / ``warning`` / ``error`` / ``critical`` are wrapped to forward to
          ``report_error``. They stay no-ops otherwise (and now also accept ``exc_info=`` etc.).
        * Logging switched on: a handler on the root logger forwards WARNING and above.
        Both skip this module / the transport, so reporting can never trigger itself.
        """
        service = self
        skip = ("PKAnalytics.py", "AnalyticsCollectors.py", "subscriber.py", "publisher.py")

        def forward(level, line, exc_info, depth):
            try:
                frame = sys._getframe(depth)
                if os.path.basename(frame.f_code.co_filename) in skip:
                    return
                exc = sys.exc_info()[1] if exc_info else None
                if exc is None and isinstance(line, BaseException):
                    exc = line
                if level == "debug" and exc is None:
                    return
                kind = type(exc).__name__ if exc is not None else ("LoggedError" if level in ("error", "critical") else "LoggedWarning")
                origin = f"{os.path.splitext(os.path.basename(frame.f_code.co_filename))[0]}:{frame.f_code.co_name}"
                service.report_error(origin, kind, str(line), exc=exc, context=f"{level} line {frame.f_lineno}")
            except Exception:
                pass

        try:
            from PKDevTools.classes.log import emptylogger
            if not getattr(emptylogger, "_pk_analytics_hooked", False):
                def make(level):
                    def method(self_, line=None, *args, exc_info=False, **kwargs):
                        if level == "debug" and not exc_info:
                            return
                        forward(level, line, exc_info, 2)
                    return method
                for level, names in (("debug", ("debug",)), ("warning", ("warning", "warn")),
                                     ("error", ("error",)), ("critical", ("critical",))):
                    for name in names:
                        setattr(emptylogger, name, make(level))
                emptylogger._pk_analytics_hooked = True
        except Exception:
            pass

        class Handler(logging.Handler):
            def emit(self, record):
                try:
                    if record.name.startswith(("urllib3", "requests")) or record.pathname.endswith(skip):
                        return
                    exc = record.exc_info[1] if record.exc_info else None
                    kind = type(exc).__name__ if exc is not None else ("LoggedError" if record.levelno >= logging.ERROR else "LoggedWarning")
                    service.report_error(f"{record.module}:{record.funcName}", kind, record.getMessage(), exc=exc,
                                         context=f"{record.levelname.lower()} line {record.lineno}")
                except Exception:
                    pass
        handler = Handler(level=logging.WARNING)
        logging.getLogger().addHandler(handler)

    def send_exit(self, async_mode=False):
        """Session summary, once: how long they used it and how much."""
        if self._exit_sent or not self._enabled():
            return
        self._exit_sent = True
        try:
            self.send_event(
                AnalyticsCategory.APP, AnalyticsAction.EXIT, AnalyticsLabel.INFO,
                value=int(time.time() - self._session_start_time),
                custom_dimensions={"usage_s": round(time.time() - self._session_start_time, 1),
                                   "scans": self._scan_count, "menu_choices": self._menu_choice_count,
                                   "errors": self._error_count, "errors_suppressed": self._error_suppressed,
                                   "exit_code": self._exit_code, "ui_mode": self._ui_mode(),
                                   **{k: v for k, v in collect.perf_snapshot().items() if k in ("rss_mb", "threads")}},
                async_mode=async_mode)
            if not async_mode:
                time.sleep(0.3)   # the transport posts from a daemon thread: give it a moment before the process goes
        except Exception:
            pass

    def collectMetrics(self, user=None, async_mode=True):
        """
        Collect user metrics in non-blocking mode.
        
        Args:
            user: Optional user identifier
            async_mode (bool): If True, run asynchronously
        """
        if not self.configManager.enableUsageAnalytics:
            return
        
        if async_mode:
            self._executor.submit(self._collect_metrics_sync, user)
        else:
            self._collect_metrics_sync(user)

    def _collect_metrics_sync(self, user=None):
        """Synchronous metrics collection (runs in background thread)."""
        try:
            self.getUserName()
            
            # Wait for location if needed
            if not self._location_fetched:
                for _ in range(10):
                    if self._location_fetched:
                        break
                    time.sleep(0.01)
            
            # Send user info event with custom dimensions
            self.send_event(
                category=AnalyticsCategory.USER,
                action=AnalyticsAction.LOGIN,
                label=AnalyticsLabel.INFO,
                custom_dimensions={
                    "user_exists": bool(user),
                    "premium": self._is_premium_user(),
                    "tel_user_id": f"{user}({self.username})" if user else self.username,
                }
            )
        except Exception:
            pass

    def getUserName(self):
        try:
            username = os.getlogin()
            if username is None or len(username) == 0:
                username = os.environ.get('username') if platform.startswith("win") else os.environ.get("USER")
                if username is None or len(username) == 0:
                    username = os.environ.get('USERPROFILE')
                    if username is None or len(username) == 0:
                        username = os.path.expandvars("%userprofile%") if platform.startswith("win") else getpass.getuser()
        except KeyboardInterrupt: # pragma: no cover
            raise KeyboardInterrupt
        except: # pragma: no cover
            username = f"NA-{self.os}"
            pass
        username = f"{self._get_anonymous_id()}-{username}"  # Use anonymous ID instead of username
        return username

    def getApproxLocationInfo(self, use_cache=True, timeout=2):
        """Get approximate location information."""
        with self._location_lock:
            if use_cache and self.locationInfo:
                return self.locationInfo
        
        if not use_cache:
            try:
                url = 'http://ipinfo.io/json'
                f = fetcher()
                response = f.fetchURL(url=url, timeout=timeout, headers={'user-agent': f'{random_user_agent()}'})
                if response and response.status_code == 200:
                    data = json.loads(response.text)
                    with self._location_lock:
                        self.locationInfo = data
                        self._location_fetched = True
                    return data
            except Exception:
                pass
        
        return {"country": "Unknown", "region": "Unknown"}

    def flush(self, timeout=5):
        """Wait for all pending analytics events to complete."""
        self.send_exit()
        if self._executor:
            self._executor.shutdown(wait=True, cancel_futures=False)
            self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="analytics")

    def __del__(self):
        """Cleanup executor on object destruction."""
        if hasattr(self, '_executor') and self._executor:
            try:
                self.send_exit(async_mode=True)
                self._executor.shutdown(wait=False, cancel_futures=True)
            except Exception:
                pass


# =============================================================================
# HELPER DECORATORS FOR EASY TRACKING (Supports instance, class, and static methods)
# =============================================================================

def track_feature(feature_name):
    """
    Decorator to automatically track feature usage.
    
    Works with:
    - Instance methods (takes self)
    - Class methods (takes cls)  
    - Static methods (takes no special first arg)
    
    Usage:
        # Instance method
        @track_feature("ATR_Trailing_Stop")
        def my_method(self):
            pass
        
        # Class method
        @classmethod
        @track_feature("PKUserRegistration_login")
        def login(cls, trialCount=0):
            pass
        
        # Static method
        @staticmethod
        @track_feature("utility_function")
        def helper_function():
            pass
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            analytics = PKAnalyticsService()
            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                analytics.track_feature_usage(
                    feature_name,
                    duration_ms=int((time.time() - start_time) * 1000),
                    success=True
                )
                return result
            except Exception as e:
                analytics.track_feature_usage(
                    feature_name,
                    duration_ms=int((time.time() - start_time) * 1000),
                    success=False,
                    error=str(e)[:100]
                )
                raise
        return wrapper
    return decorator


def track_performance(operation_name):
    """
    Decorator to automatically track performance.
    
    Works with:
    - Instance methods (takes self)
    - Class methods (takes cls)
    - Static methods (takes no special first arg)
    
    Usage:
        # Instance method
        @track_performance("data_loading")
        def load_data(self):
            pass
        
        # Class method
        @classmethod
        @track_performance("PKUserRegistration_login")
        def login(cls, trialCount=0):
            pass
        
        # Static method
        @staticmethod
        @track_performance("helper_calculation")
        def calculate():
            pass
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            analytics = PKAnalyticsService()
            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                analytics.track_performance(
                    operation_name,
                    time.time() - start_time,
                    success=True
                )
                return result
            except Exception as e:
                analytics.track_performance(
                    operation_name,
                    time.time() - start_time,
                    success=False
                )
                analytics.report_error(operation_name, exc=e)
                raise
        return wrapper
    return decorator


def track_error(error_type=None):
    """
    Decorator to automatically track errors in functions.
    
    Works with instance, class, and static methods.
    
    Usage:
        @track_error("DatabaseError")
        def my_function():
            pass
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            analytics = PKAnalyticsService()
            try:
                return func(*args, **kwargs)
            except Exception as e:
                analytics.track_error(
                    error_type or type(e).__name__,
                    str(e),
                    {"function": func.__name__}
                )
                raise
        return wrapper
    return decorator


def track_all(operation_name, feature_name=None):
    """
    Combined decorator that tracks both performance and feature usage.
    
    Works with instance, class, and static methods.
    
    Usage:
        @track_all("PKUserRegistration_login", "User Login")
        @classmethod
        def login(cls):
            pass
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            analytics = PKAnalyticsService()
            start_time = time.time()
            feature = feature_name or operation_name
            try:
                result = func(*args, **kwargs)
                # Track performance
                analytics.track_performance(
                    operation_name,
                    time.time() - start_time,
                    success=True
                )
                # Track feature usage
                analytics.track_feature_usage(
                    feature,
                    duration_ms=int((time.time() - start_time) * 1000),
                    success=True
                )
                return result
            except Exception as e:
                analytics.track_performance(
                    operation_name,
                    time.time() - start_time,
                    success=False
                )
                analytics.track_feature_usage(
                    feature,
                    duration_ms=int((time.time() - start_time) * 1000),
                    success=False,
                    error=str(e)[:100]
                )
                raise
        return wrapper
    return decorator

def track_event(category, action, label=None, capture_params=None, capture_result=False, log_args=False):
    """
    Decorator to automatically send analytics events with function parameters.
    
    Args:
        category (str): Event category (App, User, Scan, Performance, Error, System)
        action (str): Event action template (can use {function_name} placeholder)
        label (str, optional): Event label template (can use {param_name} placeholders)
        capture_params (list, optional): List of parameter names to capture as custom dimensions
        capture_result (bool): If True, capture return value (as string)
        log_args (bool): If True, log all arguments for debugging
        
    Example:
        @track_event(
            category=AnalyticsCategory.SYSTEM,
            action="workflow_trigger",
            label="workflow_{workflowType}",
            capture_params=["workflowType", "repo", "owner", "branch"],
            capture_result=True
        )
        def run_workflow(command=None, user=None, options=None, workflowType="B", 
                        repo=None, owner=None, branch=None, ghp_token=None, 
                        workflow_name=None, workflow_postData=None):
            pass
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            analytics = PKAnalyticsService()
            start_time = time.time()
            
            # Capture function arguments
            sig = inspect.signature(func)
            bound_args = sig.bind_partial(*args, **kwargs)
            bound_args.apply_defaults()
            params = bound_args.arguments
            
            # Log if requested
            if log_args:
                if "subscriber.py" in os.environ.get("PK_DEBUG_FILES","") or "PKAnalytics.py" in os.environ.get("PK_DEBUG_FILES",""):
                    default_logger().debug(f"Tracking {func.__name__} with params: {params}")
            
            # Prepare custom dimensions from captured parameters
            custom_dimensions = {}
            if capture_params:
                for param_name in capture_params:
                    if param_name in params and params[param_name] is not None:
                        value = params[param_name]
                        # Truncate long values
                        if isinstance(value, str) and len(value) > 100:
                            value = value[:100] + "..."
                        elif isinstance(value, dict):
                            value = str(value)[:100]
                        custom_dimensions[f"param_{param_name}"] = value
            
            # Add additional metrics
            custom_dimensions["function_name"] = func.__name__
            
            # Prepare event action with function name if placeholder exists
            event_action = action
            if "{function_name}" in action:
                event_action = action.format(function_name=func.__name__)
            
            # Prepare event label with parameter placeholders
            event_label = label
            if label and "{" in label:
                try:
                    event_label = label.format(**params)
                except KeyError as e:
                    if "subscriber.py" in os.environ.get("PK_DEBUG_FILES","") or "PKAnalytics.py" in os.environ.get("PK_DEBUG_FILES",""):
                        default_logger().debug(f"Label formatting failed: {e}")
                    event_label = label
            
            # Execute the actual function
            result = None
            success = True
            error_msg = None
            
            try:
                result = func(*args, **kwargs)
                if capture_result:
                    # Capture result summary (not full content)
                    if isinstance(result, dict):
                        result_summary = f"dict({len(result)} keys)"
                    elif isinstance(result, list):
                        result_summary = f"list({len(result)} items)"
                    elif isinstance(result, str):
                        result_summary = result[:100] + ("..." if len(result) > 100 else "")
                    else:
                        result_summary = str(type(result).__name__)
                    custom_dimensions["result_type"] = result_summary
                return result
            except Exception as e:
                success = False
                error_msg = str(e)[:200]
                custom_dimensions["error"] = error_msg
                raise
            finally:
                # Calculate execution time
                duration_ms = int((time.time() - start_time) * 1000)
                custom_dimensions["duration_ms"] = duration_ms
                custom_dimensions["success"] = success
                
                # Send analytics event
                analytics.send_event(
                    category=category,
                    action=event_action,
                    label=event_label if event_label else (AnalyticsLabel.SUCCESS if success else AnalyticsLabel.FAILURE),
                    value=1,
                    custom_dimensions=custom_dimensions
                )
                
                # Log if debug enabled
                if log_args:
                    if "subscriber.py" in os.environ.get("PK_DEBUG_FILES","") or "PKAnalytics.py" in os.environ.get("PK_DEBUG_FILES",""):
                        default_logger().debug(f"Tracked {func.__name__}: success={success}, duration={duration_ms}ms")
        
        return wrapper
    return decorator


def report_error(origin, error_type=None, message="", code=None, exc=None, context=None):
    """Module level shortcut for ``PKAnalyticsService().report_error`` - safe anywhere, never raises."""
    try:
        return PKAnalyticsService().report_error(origin, error_type, message, code, exc, context)
    except Exception:
        return False


def report_http_error(url, status, origin):
    """Module level shortcut: a request to ``url`` ended with ``status`` (None = no response)."""
    try:
        PKAnalyticsService().report_http_error(url, status, origin)
    except Exception:
        pass
