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
import unittest
from unittest.mock import patch, MagicMock, Mock, call
from datetime import datetime, time, timedelta
import pytz
import threading
import time as time_module
import sys
import os
import pytest
from types import ModuleType

from pkscreener.classes.MenuOptions import menus, level0MenuDict

# The real telegram / PKDevTools packages are used (no sys.modules replacement, which leaks into every other test).


class TestPKScreenerBot(unittest.TestCase):
    """Tests for PKScreener bot functionality."""
    
    def test_level0ButtonsHaveAllSupportedParentButtons(self):
        m0 = menus()
        l0_menus = m0.renderForMenu(selectedMenu=None,asList=True,skip=[x for x in level0MenuDict.keys() if x not in ["X","B","P"]])
        l0_buttons = [x.menuKey for x in l0_menus]
        self.assertTrue(x in l0_buttons for x in ["X","B","P"])
        self.assertTrue(x not in l0_buttons for x in [x for x in level0MenuDict.keys() if x not in ["X","B","P"]])


class TestScheduledWorkflowTrigger(unittest.TestCase):
    """Test cases for scheduled_workflow_trigger function"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.ist_tz = pytz.timezone('Asia/Kolkata')
        self.trigger_patcher = None
        self.mock_trigger = None
        
    def tearDown(self):
        """Clean up after tests"""
        if self.trigger_patcher:
            self.trigger_patcher.stop()
    
    
    @patch('pkscreener.pkscreenerbot.trigger_prod_scans_workflow')
    @patch('pkscreener.pkscreenerbot.sleep')
    @patch('pkscreener.pkscreenerbot.datetime')
    def test_no_trigger_before_9_30(self, mock_datetime, mock_sleep, mock_trigger):
        """Test no trigger before 9:30 AM"""
        mock_now = Mock()
        mock_now.date.return_value = datetime(2026, 5, 6).date()
        mock_now.time.return_value = time(9, 15, 0)
        mock_now.hour = 9
        mock_now.minute = 15
        mock_datetime.now.return_value = mock_now
        
        mock_trigger.return_value = False
        
        stop_event = threading.Event()
        import pkscreener.pkscreenerbot as bot
        bot._trigger_stop_event = stop_event
        
        # Run for a short time
        def run_and_stop():
            # Mock sleep to return quickly
            def quick_sleep(*args, **kwargs):
                stop_event.set()
            mock_sleep.side_effect = quick_sleep
            bot.scheduled_workflow_trigger()
        
        trigger_thread = threading.Thread(target=run_and_stop, daemon=True)
        trigger_thread.start()
        trigger_thread.join(timeout=2)
        
        mock_trigger.assert_not_called()
    
    
    


class TestHelperFunctions(unittest.TestCase):
    """Test helper functions in pkscreenerbot"""
    
    def setUp(self):
        """Set up test fixtures"""
        self.mock_user = Mock()
        self.mock_user.id = 12345
        self.mock_user.first_name = "Test"
        self.mock_user.last_name = "User"
        self.mock_user.username = "testuser"
    
    @patch('pkscreener.pkscreenerbot.DBManager')
    def test_register_user_new_user(self, mock_db_manager):
        """Test registering a new user"""
        import pkscreener.pkscreenerbot as bot
        
        mock_db = Mock()
        mock_db.getOTP.return_value = (123456, 1, None, Mock())
        mock_db_manager.return_value = mock_db
        
        # Clear cache
        bot.PKLocalCache().registeredIDs = []
        
        otp, subs, validity, alert = bot.registerUser(self.mock_user)
        
        self.assertEqual(otp, 123456)
        self.assertIn(self.mock_user.id, bot.PKLocalCache().registeredIDs)
    

    
    @patch('pkscreener.pkscreenerbot.DBManager')
    @patch('pkscreener.pkscreenerbot.PKEnvironment')
    def test_register_user_menu_click_skips_emergency_otp(self, mock_env, mock_db_manager):
        """Plain registration (menu clicks) must not generate/commit an emergency OTP."""
        import pkscreener.pkscreenerbot as bot
        mock_env.return_value.SUBSCRIPTION_ENABLED = "0"
        mock_db_manager.return_value.getOTP.return_value = (0, 0, None, None)
        bot.PKLocalCache().registeredIDs = []
        with patch('PKDevTools.classes.DBManager.LocalOTPCache') as mock_cache:
            gen = mock_cache.return_value.generate_emergency_otp_with_pdf
            gen.return_value = (0, None)
            bot.registerUser(self.mock_user)
            gen.assert_not_called()
            bot.registerUser(self.mock_user, forceFetch=True)
            gen.assert_called_once()

    def test_sanitise_texts(self):
        """Test text sanitization for Telegram message length limit"""
        import pkscreener.pkscreenerbot as bot
        
        # Short text - should remain unchanged
        short_text = "Short message"
        self.assertEqual(bot.sanitiseTexts(short_text), short_text)
        
        # Long text - truncated below Telegram's 4096 limit (headroom for the version header
        # editMessageText prepends)
        long_text = "A" * 5000
        self.assertEqual(len(bot.sanitiseTexts(long_text)), 4000)

        # HTML is never cut mid-tag and never left with an unclosed tag
        html_text = "<b>" + "line <i>x</i>\n" * 2000 + "</b>"
        out = bot.sanitiseTexts(html_text)
        self.assertLess(len(out), 4096)
        self.assertEqual(out.count("<b>"), out.count("</b>"))
        self.assertEqual(out.count("<i>"), out.count("</i>"))
    
    @patch('pkscreener.pkscreenerbot.PKDateUtilities')
    def test_is_in_market_hours_trading_time(self, mock_date_utils):
        """Test market hours detection during trading hours"""
        import pkscreener.pkscreenerbot as bot
        
        # Test during trading hours (10:30 AM)
        mock_date_utils.currentDateTime.side_effect = [
            datetime(2026, 5, 6, 10, 30, 0),  # current time
            datetime(2026, 5, 6, 9, 15, 0),   # market start
            datetime(2026, 5, 6, 15, 30, 0),  # market close
        ]

        bot.MarketHours.openHour = 9
        bot.MarketHours.openMinute = 15
        bot.MarketHours.closeHour = 15
        bot.MarketHours.closeMinute = 30

        # This should be True during trading hours on a day NSE trades
        with patch.object(bot, "isNseTradingDay", return_value=True):
            result = bot.isInMarketHours()
        self.assertTrue(result)

    @patch('pkscreener.pkscreenerbot.PKDateUtilities')
    def test_is_in_market_hours_holiday(self, mock_date_utils):
        """Test market hours detection on holiday"""
        import pkscreener.pkscreenerbot as bot

        mock_date_utils.currentDateTime.side_effect = [
            datetime(2026, 5, 6, 10, 30, 0),  # current time
            datetime(2026, 5, 6, 9, 15, 0),   # market start
            datetime(2026, 5, 6, 15, 30, 0),  # market close
        ]
        with patch.object(bot, "isNseTradingDay", return_value=False):
            result = bot.isInMarketHours()
        self.assertFalse(result)
    
    @patch('pkscreener.pkscreenerbot.run_workflow')
    def test_trigger_prod_scans_workflow_success(self, mock_run_workflow):
        """Test successful workflow trigger"""
        import pkscreener.pkscreenerbot as bot
        
        mock_response = Mock()
        mock_response.status_code = 204
        mock_run_workflow.return_value = mock_response
        
        # Mock environment
        with patch.dict(os.environ, {'GITHUB_TOKEN': 'test_token'}):
            result = bot.trigger_prod_scans_workflow()
            self.assertTrue(result)
    
    


class TestBotMenuOptions(unittest.TestCase):
    """Tests to ensure all bot menu options are available."""
    
    def test_all_scanner_menu_options_available(self):
        """Test that key scanner menu options are available."""
        from pkscreener.classes.MenuOptions import menus
        
        m0 = menus()
        
        # These are the main scanner options that should be available
        expected_options = ['X', 'P']
        
        all_menus = m0.renderForMenu(selectedMenu=None, asList=True, skip=[])
        menu_keys = [menu.menuKey for menu in all_menus]
        
        for option in expected_options:
            self.assertIn(option, menu_keys, f"Menu option {option} should be available")
    
    def test_level0_menu_has_scanner_option(self):
        """Test that level 0 menu has X (Scanner) option."""
        from pkscreener.classes.MenuOptions import menus, level0MenuDict
        
        # X should be in level0MenuDict
        self.assertIn('X', level0MenuDict)
    
    def test_level0_menu_has_piped_scanner_option(self):
        """Test that level 0 menu has P (Piped Scanner) option."""
        from pkscreener.classes.MenuOptions import menus, level0MenuDict
        
        # P should be in level0MenuDict
        self.assertIn('P', level0MenuDict)
    
    def test_menu_render_returns_list(self):
        """Test that menu rendering returns a list."""
        from pkscreener.classes.MenuOptions import menus
        
        m0 = menus()
        
        # Render with asList=True should return a list
        result = m0.renderForMenu(selectedMenu=None, asList=True, skip=[])
        
        self.assertIsInstance(result, list)
        self.assertTrue(len(result) > 0)


class TestBotWorkflowIntegration(unittest.TestCase):
    """Tests to ensure bot workflow triggering works with scalable architecture."""
    
    def test_run_workflow_imports(self):
        """Test that run_workflow can be imported without errors."""
        from pkscreener.classes.WorkflowManager import run_workflow
        self.assertIsNotNone(run_workflow)
    
    def test_screener_fetcher_post_url_available(self):
        """Test that screenerStockDataFetcher.postURL is available for workflow triggers."""
        from pkscreener.classes.Fetcher import screenerStockDataFetcher
        
        fetcher = screenerStockDataFetcher()
        self.assertTrue(hasattr(fetcher, 'postURL'))
        self.assertTrue(callable(fetcher.postURL))
    
    def test_fetcher_has_scalable_data_sources(self):
        """Test that Fetcher has scalable data source attributes."""
        from pkscreener.classes.Fetcher import screenerStockDataFetcher
        
        fetcher = screenerStockDataFetcher()
        
        # Should have high-performance provider attribute
        self.assertTrue(hasattr(fetcher, '_hp_provider'))
        
        # Should have scalable fetcher attribute
        self.assertTrue(hasattr(fetcher, '_scalable_fetcher'))
    
    def test_fetcher_health_check_method_exists(self):
        """Test that Fetcher has healthCheck method for monitoring."""
        from pkscreener.classes.Fetcher import screenerStockDataFetcher
        
        fetcher = screenerStockDataFetcher()
        
        self.assertTrue(hasattr(fetcher, 'healthCheck'))
        self.assertTrue(callable(fetcher.healthCheck))
        
        # Should return a dict with expected keys
        health = fetcher.healthCheck()
        self.assertIsInstance(health, dict)
        self.assertIn('overall_status', health)
    
    def test_fetcher_data_source_stats_method_exists(self):
        """Test that Fetcher has getDataSourceStats method."""
        from pkscreener.classes.Fetcher import screenerStockDataFetcher
        
        fetcher = screenerStockDataFetcher()
        
        self.assertTrue(hasattr(fetcher, 'getDataSourceStats'))
        self.assertTrue(callable(fetcher.getDataSourceStats))
        
        stats = fetcher.getDataSourceStats()
        self.assertIsInstance(stats, dict)
    


class TestTimeZoneHandling(unittest.TestCase):
    """Test timezone handling in scheduled_workflow_trigger"""
    
    def test_timezone_aware_comparison(self):
        """Test that timezone-aware datetime works correctly"""
        ist_tz = pytz.timezone('Asia/Kolkata')
        utc_tz = pytz.timezone('UTC')
        
        # 9:33 AM IST
        ist_time = ist_tz.localize(datetime(2026, 5, 6, 9, 33, 0))
        utc_time = ist_time.astimezone(utc_tz)
        
        # UTC should be 4:03 AM (IST is UTC+5:30)
        self.assertEqual(utc_time.hour, 4)
        self.assertEqual(utc_time.minute, 3)
        
        # When comparing, use naive time for hour/minute extraction
        naive_time = ist_time.replace(tzinfo=None)
        self.assertEqual(naive_time.hour, 9)
        self.assertEqual(naive_time.minute, 33)
    
    def test_boundary_time_calculation(self):
        """Test boundary time calculations"""
        ist_tz = pytz.timezone('Asia/Kolkata')
        
        # Test various times
        test_times = [
            (9, 29, False, "Should not trigger"),
            (9, 30, False, "Should not trigger"),
            (9, 31, False, "Should not trigger"),
            (9, 32, False, "Should not trigger"),
            (9, 33, True, "Should trigger"),
            (9, 34, False, "Should not trigger"),
        ]
        
        for hour, minute, should_trigger, _ in test_times:
            dt = ist_tz.localize(datetime(2026, 5, 6, hour, minute, 0))
            is_trigger_time = (dt.hour == 9 and dt.minute == 33)
            self.assertEqual(is_trigger_time, should_trigger)


class TestBotDataIntegration(unittest.TestCase):
    """Tests to ensure bot can access data through the scalable architecture."""
    
    def test_fetcher_fetch_stock_data_available(self):
        """Test that fetchStockData method is available."""
        from pkscreener.classes.Fetcher import screenerStockDataFetcher
        
        fetcher = screenerStockDataFetcher()
        
        self.assertTrue(hasattr(fetcher, 'fetchStockData'))
        self.assertTrue(callable(fetcher.fetchStockData))
    
    def test_fetcher_is_data_fresh_available(self):
        """Test that isDataFresh method is available for freshness checks."""
        from pkscreener.classes.Fetcher import screenerStockDataFetcher
        
        fetcher = screenerStockDataFetcher()
        
        self.assertTrue(hasattr(fetcher, 'isDataFresh'))
        self.assertTrue(callable(fetcher.isDataFresh))
        
        # Should return boolean
        result = fetcher.isDataFresh(max_age_seconds=900)
        self.assertIsInstance(result, bool)
    
    def test_fetcher_get_latest_price_available(self):
        """Test that getLatestPrice method is available."""
        from pkscreener.classes.Fetcher import screenerStockDataFetcher
        
        fetcher = screenerStockDataFetcher()
        
        self.assertTrue(hasattr(fetcher, 'getLatestPrice'))
        self.assertTrue(callable(fetcher.getLatestPrice))
    
    def test_fetcher_get_realtime_ohlcv_available(self):
        """Test that getRealtimeOHLCV method is available."""
        from pkscreener.classes.Fetcher import screenerStockDataFetcher
        
        fetcher = screenerStockDataFetcher()
        
        self.assertTrue(hasattr(fetcher, 'getRealtimeOHLCV'))
        self.assertTrue(callable(fetcher.getRealtimeOHLCV))


    


    


class TestStartStopWorkflow(unittest.TestCase):
    """Test start and stop workflow functions"""
    
    @patch('pkscreener.pkscreenerbot.threading.Thread')
    def test_start_scheduled_workflow(self, mock_thread):
        """Test starting the scheduled workflow thread"""
        import pkscreener.pkscreenerbot as bot
        
        mock_thread_instance = Mock()
        mock_thread.return_value = mock_thread_instance
        
        bot.start_scheduled_workflow()
        
        # Other background threads (notifications, analytics) may also start while this test runs, so
        # check the call for the scheduled trigger itself instead of counting every Thread created.
        trigger_calls = [c for c in mock_thread.call_args_list
                         if c.kwargs.get("target") is bot.scheduled_workflow_trigger]
        self.assertEqual(len(trigger_calls), 1)
        mock_thread_instance.start.assert_called()
    


# def run_all_tests():
#     """Run all tests with detailed output"""
#     # Set up test loader
#     loader = unittest.TestLoader()
    
#     # Create test suites
#     suite = unittest.TestSuite()
#     suite.addTests(loader.loadTestsFromTestCase(TestPKScreenerBot))
#     suite.addTests(loader.loadTestsFromTestCase(TestScheduledWorkflowTrigger))
#     suite.addTests(loader.loadTestsFromTestCase(TestHelperFunctions))
#     suite.addTests(loader.loadTestsFromTestCase(TestBotMenuOptions))
#     suite.addTests(loader.loadTestsFromTestCase(TestBotWorkflowIntegration))
#     suite.addTests(loader.loadTestsFromTestCase(TestTimeZoneHandling))
#     suite.addTests(loader.loadTestsFromTestCase(TestBotDataIntegration))
#     suite.addTests(loader.loadTestsFromTestCase(TestEdgeCases))
#     suite.addTests(loader.loadTestsFromTestCase(TestIntegrationScenarios))
#     suite.addTests(loader.loadTestsFromTestCase(TestStartStopWorkflow))
    
#     # Run tests
#     runner = unittest.TextTestRunner(verbosity=2)
#     result = runner.run(suite)
    
#     # Print summary
#     print("\n" + "="*60)
#     print("TEST SUMMARY")
#     print("="*60)
#     print(f"Tests Run: {result.testsRun}")
#     print(f"Failures: {len(result.failures)}")
#     print(f"Errors: {len(result.errors)}")
#     print(f"Skipped: {len(result.skipped)}")
    
#     if result.failures:
#         print("\nFAILURES:")
#         for failure in result.failures:
#             print(f"  - {failure[0]}")
    
#     if result.errors:
#         print("\nERRORS:")
#         for error in result.errors:
#             print(f"  - {error[0]}")
    
#     return result.wasSuccessful()


# if __name__ == '__main__':
#     success = run_all_tests()
#     sys.exit(0 if success else 1)

class TestProdScansTriggerTimeConfig(unittest.TestCase):
    """Prod scans trigger time is configurable via ConfigManager (no network)."""

    def test_parse_trigger_time(self):
        from pkscreener.classes.ConfigManager import tools
        self.assertEqual(tools.parseTriggerTime("9:05"), "09:05")
        self.assertEqual(tools.parseTriggerTime("25:00"), "09:27")
        self.assertEqual(tools.parseTriggerTime("abc"), "09:27")
        self.assertEqual(tools.parseTriggerTime(None), "09:27")

    def test_triggers_use_configured_time(self):
        import pkscreener.pkscreenerbot as bot
        with patch.object(bot.configManager, "getConfig"), \
             patch.object(bot.configManager, "prodScansTriggerTime", "10:15"):
            triggers = bot.get_workflow_triggers()
        self.assertEqual(triggers[0][:2], (10, 15))
        self.assertEqual(triggers[0][3], "w7-workflow-prod-scans-trigger.yml")


class TestSpawnLoggedProcess(unittest.TestCase):
    """Child monitors must not write to the bot's console."""

    def test_output_goes_to_log_file_not_console(self):
        import tempfile
        import pkscreener.pkscreenerbot as bot
        with tempfile.TemporaryDirectory() as tmp, \
             patch("PKDevTools.classes.Archiver.get_user_data_dir", return_value=tmp):
            proc = bot._spawnLoggedProcess(
                [sys.executable, "-c", "import sys; print('out'); print('err', file=sys.stderr)"],
                "child.log")
            proc.wait(timeout=20)
            with open(os.path.join(tmp, "child.log")) as f:
                content = f.read()
        self.assertIn("out", content)
        self.assertIn("err", content)


class TestRemoveMonitorFile(unittest.TestCase):
    def test_missing_files_are_not_logged_as_errors(self):
        import tempfile
        import pkscreener.pkscreenerbot as bot
        with tempfile.TemporaryDirectory() as tmp, \
             patch("PKDevTools.classes.Archiver.get_user_data_dir", return_value=tmp), \
             patch.object(bot.configManager, "getConfig"), \
             patch.object(bot.logger, "error") as err:
            bot.removeMonitorFile()
        err.assert_not_called()

    def test_existing_file_is_removed(self):
        import tempfile
        import pkscreener.pkscreenerbot as bot
        with tempfile.TemporaryDirectory() as tmp, \
             patch("PKDevTools.classes.Archiver.get_user_data_dir", return_value=tmp), \
             patch.object(bot.configManager, "getConfig"):
            f = os.path.join(tmp, "monitor_outputs_0.txt")
            open(f, "w").close()
            bot.removeMonitorFile()
            self.assertFalse(os.path.exists(f))


class TestIntradayMonitorButton(unittest.TestCase):
    def _can_use(self, username, trading=True, subscribed=True, available=True):
        import pkscreener.pkscreenerbot as bot
        user = MagicMock()
        user.username = username
        user.id = 42
        with patch.object(bot, "alertSubscriptionsAvailable", return_value=available), \
             patch.object(bot, "DBManager", MagicMock()), \
             patch.object(bot.PKDateUtilities, "isTradingTime", return_value=trading), \
             patch.object(bot, "isNseTradingDay", return_value=True), \
             patch.object(bot.AlertSubs, "hasActiveSubscription", return_value=subscribed):
            return bot.canUseIntradayMonitor(user)

    def test_owner_always(self):
        import pkscreener.pkscreenerbot as bot
        self.assertTrue(self._can_use(bot.OWNER_USER, trading=False, subscribed=False))

    def test_subscriber_during_market_hours(self):
        self.assertTrue(self._can_use("someone"))

    def test_subscriber_outside_market_hours_is_denied(self):
        self.assertFalse(self._can_use("someone", trading=False))

    def test_user_without_valid_subscription_is_denied(self):
        self.assertFalse(self._can_use("someone", subscribed=False))

    def test_subscriptions_unavailable_is_denied(self):
        self.assertFalse(self._can_use("someone", available=False))

    def test_button_shown_to_owner_only_when_allowed(self):
        import pkscreener.pkscreenerbot as bot
        user = MagicMock()
        user.username = "someone"
        for allowed in (True, False):
            with patch.object(bot, "canUseIntradayMonitor", return_value=allowed), \
                 patch.object(bot, "alertSubscriptionsAvailable", return_value=False):
                markup = bot.default_markup(user=user)
            keys = [b.callback_data for row in markup.inline_keyboard for b in row]
            self.assertEqual("CMI_0" in keys, allowed)


# ---- market-open renewal is retried until it has really finished -------------------------------
class TestStandingPlansRetry(unittest.TestCase):
    """activateStandingPlansOncePerDay used to mark the day done after ANY call that did not raise,
    so a renewal that hit a transient DB error was never retried and the user just lost the plan."""

    def setUp(self):
        import pkscreener.pkscreenerbot as bot
        self.bot = bot
        bot.standing_plans_activated_on = None
        bot.standing_plans_failed_attempts = 0

    def _db(self, *outcomes):
        db = MagicMock()
        db.restoreStandingSubscriptions.side_effect = list(outcomes)
        return db

    def _ok(self, **extra):
        out = {"restored": [], "expired": [], "lapsed": [], "renewed": [], "failed": []}
        out.update(extra)
        return out

    def test_a_failed_renewal_is_retried_on_the_next_tick_until_it_clears(self):
        db = self._db(self._ok(failed=[(1, "ALL")]), self._ok(renewed=[(1, "ALL", 100.0)]))
        with patch.object(self.bot, "refreshConsoleAccess") as refresh, \
                patch("PKDevTools.classes.Telegram.send_message") as send:
            self.bot.activateStandingPlansOncePerDay(db)     # tick 1: transient error
            self.bot.activateStandingPlansOncePerDay(db)     # tick 2: works
            self.bot.activateStandingPlansOncePerDay(db)     # tick 3: the day is done, nothing happens
        self.assertEqual(db.restoreStandingSubscriptions.call_count, 2)
        self.assertEqual(send.call_count, 1)                 # told once, about the renewal
        refresh.assert_called_once_with(1)

    def test_a_clean_run_is_not_repeated(self):
        db = self._db(self._ok(restored=[(1, "X_1")]))
        with patch("PKDevTools.classes.Telegram.send_message"):
            self.bot.activateStandingPlansOncePerDay(db)
            self.bot.activateStandingPlansOncePerDay(db)
        self.assertEqual(db.restoreStandingSubscriptions.call_count, 1)

    def test_retrying_stops_after_the_limit(self):
        failing = self._ok(failed=[(1, "ALL")])
        db = self._db(*[failing] * (self.bot.STANDING_PLANS_MAX_RETRIES + 5))
        with patch("PKDevTools.classes.Telegram.send_message"):
            for _ in range(self.bot.STANDING_PLANS_MAX_RETRIES + 5):
                self.bot.activateStandingPlansOncePerDay(db)
        self.assertEqual(db.restoreStandingSubscriptions.call_count, self.bot.STANDING_PLANS_MAX_RETRIES)


class TestYesSubscribeAsksOnceOrRenew(unittest.TestCase):
    """Tapping 'Yes! Subscribe' under an alert (SUBQ_<scan>) must ask once-or-renew, not charge."""

    def _tap(self, data):
        import pkscreener.pkscreenerbot as bot
        query = MagicMock()
        query.data = data
        query.from_user.id = 77
        update = MagicMock()
        update.callback_query = query
        update.message = None
        with patch.object(bot, "editMessageText") as edit, \
                patch.object(bot, "sendAnalytics"), \
                patch.object(bot.AlertSubs, "subscribeUser") as subscribe, \
                patch.object(bot, "DBManager") as db:
            bot.subscribeToScannerAlerts(update, MagicMock())
        return edit, subscribe, db

    def test_the_tap_shows_the_choice_and_charges_nothing(self):
        edit, subscribe, db = self._tap("SUBQ_P_1_1_12")
        subscribe.assert_not_called()
        db.assert_not_called()
        markup = edit.call_args.kwargs["reply_markup"]["inline_keyboard"]
        self.assertEqual([r[0]["callback_data"] for r in markup], ["SUB_P_1_1_12", "SUBC_P_1_1_12"])
        self.assertIn("Renew automatically?", edit.call_args.kwargs["editedText"])
