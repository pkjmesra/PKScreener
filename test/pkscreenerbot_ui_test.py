"""Handler-level tests that every converted bot response is sent as valid Telegram HTML.

All Telegram objects, analytics, channel sharing and keyboards are mocked; no network.
"""
import unittest
from html.parser import HTMLParser
from unittest.mock import MagicMock, patch

import pkscreener.pkscreenerbot as bot

ALLOWED = {"b", "i", "u", "code", "pre", "a", "blockquote"}


class _Checker(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.bad = [], []

    def handle_starttag(self, tag, attrs):
        if tag not in ALLOWED:
            self.bad.append(tag)
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            self.bad.append(tag)


def assert_valid_html(testcase, text):
    c = _Checker()
    c.feed(text)
    testcase.assertEqual((c.bad, c.stack), ([], []), text)


def make_update(text="/cmd", username="someone", first_name="Pra<v>een"):
    user = MagicMock()
    user.id = 111
    user.first_name = first_name
    user.username = username
    update = MagicMock()
    update.callback_query = None
    update.message.from_user = user
    update.message.text = text
    update.effective_user = user
    update.effective_message = update.message
    return update


class TestConvertedBotResponses(unittest.TestCase):
    def setUp(self):
        for name, value in (
            ("default_markup", MagicMock(return_value="markup")),
            ("shareUpdateWithChannel", MagicMock()),
            ("sendAnalytics", MagicMock()),
            ("registerUser", MagicMock()),
            ("_shouldAvoidResponse", MagicMock(return_value=False)),
        ):
            p = patch.object(bot, name, value)
            p.start()
            self.addCleanup(p.stop)

    def _sent(self, update):
        args, kwargs = update.message.reply_text.call_args
        text = args[0] if args else kwargs["text"]
        self.assertEqual(kwargs.get("parse_mode"), "HTML")
        assert_valid_html(self, text)
        return text

    def test_request_submitted_is_a_card_with_escaped_scan_and_sponsor_link(self):
        update = make_update()
        bot.sendRequestSubmitted("X_12_<1>", update, MagicMock())
        text = self._sent(update)
        self.assertIn("Request received", text)
        self.assertIn("X_12_&lt;1&gt;", text)
        self.assertIn("sponsor", text)

    def test_help_command_lists_commands_in_a_card(self):
        update = make_update(username="someone")
        with patch.object(bot, "bot_available", True):
            bot.help_command(update, MagicMock())
        text = self._sent(update)
        self.assertIn("PKScreener help", text)
        self.assertIn("/otp", text)
        self.assertIn("▸ /Y — ", text)

    def test_check_without_utr_shows_usage_card(self):
        update = make_update(text="/check")
        with patch.object(bot, "bot_available", True):
            bot.matchUTR(update, MagicMock())
        text = self._sent(update)
        self.assertIn("Confirm your payment", text)
        self.assertIn("screenshot", text)
        self.assertNotIn("/check", text)
        self.assertNotIn("ItsOnlyPK", text)
        self.assertTrue(bot.PaymentProof.isAwaiting(111))
        bot.PaymentProof.clearAwaiting(111)

    def test_check_with_unknown_utr_shows_not_found_card(self):
        update = make_update(text="/check 123456789012")
        with patch.object(bot, "bot_available", True), patch.object(bot.PKGmailReader, "matchUTR", return_value=None):
            bot.matchUTR(update, MagicMock())
        self.assertIn("No payment found yet", self._sent(update))

    def test_check_with_matched_utr_records_a_claim_and_never_credits_in_the_bot(self):
        update = make_update(text="/check 123456789012")
        with patch.object(bot, "bot_available", True), \
             patch.object(bot.PKGmailReader, "matchUTR", return_value={"amountPaid": "100", "note": "<b>x"}), \
             patch.object(bot.PaymentProof, "recordClaim", return_value=(bot.PaymentProof.NEW, None)) as claim, \
             patch.object(bot, "DBManager", MagicMock()), \
             patch.object(bot, "updateSubscription") as credit:
            bot.matchUTR(update, MagicMock())
        text = self._sent(update)
        self.assertIn("Payment received", text)
        self.assertEqual(claim.call_args.args[1:4], ("123456789012", 111, 100))
        credit.assert_not_called()  # the writer credits; the bot only records the claim

    def test_utr_already_used_by_another_account_is_reported_not_credited(self):
        update = make_update(text="/check 123456789012")
        with patch.object(bot, "bot_available", True), \
             patch.object(bot.PKGmailReader, "matchUTR", return_value={"amountPaid": "100"}), \
             patch.object(bot.PaymentProof, "recordClaim", return_value=(bot.PaymentProof.TAKEN, 5)), \
             patch.object(bot, "DBManager", MagicMock()), \
             patch.object(bot, "_alertPaymentReuse") as alert, \
             patch.object(bot, "updateSubscription") as credit:
            bot.matchUTR(update, MagicMock())
        self.assertIn("Payment already used", self._sent(update))
        alert.assert_called_once_with(111, 5, "123456789012")
        credit.assert_not_called()

    def test_manual_trigger_denied_for_non_owner_is_a_status_line(self):
        update = make_update(username="intruder")
        bot.manual_trigger(update, MagicMock())
        text = self._sent(update)
        self.assertTrue(text.startswith("❌"))

    def test_stop_trigger_denied_for_non_owner(self):
        update = make_update(username="intruder")
        bot.stop_trigger(update, MagicMock())
        self.assertTrue(self._sent(update).startswith("❌"))

    def test_update_subscription_failure_text_has_no_none_prefix(self):
        env = MagicMock()
        env.return_value.allSecrets = {"PKG": "token"}
        with patch.object(bot, "PKEnvironment", env), \
             patch.object(bot, "run_workflow", side_effect=RuntimeError("x")):
            result = bot.updateSubscription(1, 10)
        self.assertTrue(result.startswith("Uh oh!"))
        resp = MagicMock(status_code=500)
        with patch.object(bot, "PKEnvironment", env), patch.object(bot, "run_workflow", return_value=resp):
            self.assertTrue(bot.updateSubscription(1, 10).startswith("Uh oh!"))


class TestStartEndAndOtpResponses(unittest.TestCase):
    def setUp(self):
        for name, value in (
            ("default_markup", MagicMock(return_value="markup")),
            ("shareUpdateWithChannel", MagicMock()),
            ("sendAnalytics", MagicMock()),
            ("registerUser", MagicMock()),
            ("Channel_Id", None),
        ):
            p = patch.object(bot, name, value)
            p.start()
            self.addCleanup(p.stop)
        env = MagicMock()
        env.return_value.SUBSCRIPTION_ENABLED = "1"
        p = patch.object(bot, "PKEnvironment", env)
        p.start()
        self.addCleanup(p.stop)

    def _text(self, update):
        args, kwargs = update.message.reply_text.call_args
        self.assertEqual(kwargs.get("parse_mode"), "HTML")
        text = args[0] if args else kwargs["text"]
        assert_valid_html(self, text)
        return text

    def test_start_sends_welcome_card_with_escaped_name_links_and_commands(self):
        update = make_update(text="/start")
        with patch.object(bot, "bot_available", True):
            result = bot.start(update, MagicMock())
        self.assertEqual(result, bot.START_ROUTES)
        text = self._text(update)
        self.assertIn("Welcome <b>Pra&lt;v&gt;een</b>", text)
        self.assertIn("/otp", text)
        self.assertIn("/pay", text)
        self.assertNotIn("UPI_UTR", text)
        self.assertIn("Disclaimer", text)
        self.assertNotIn("Pra<v>een", text)

    def test_start_when_bot_unavailable_shows_unavailable_card(self):
        update = make_update(text="/start")
        with patch.object(bot, "bot_available", False), patch.object(bot, "isUserSubscribed", return_value=True):
            bot.start(update, MagicMock())
        self.assertIn("unavailable", self._text(update).lower())

    def test_end_edits_message_with_goodbye_card(self):
        update = MagicMock()
        query = update.callback_query
        edited = {}
        with patch.object(bot, "editMessageText", side_effect=lambda **kw: edited.update(kw)):
            result = bot.end(update, MagicMock())
        self.assertEqual(result, bot.ConversationHandler.END)
        self.assertIn("See you next time!", edited["editedText"])
        assert_valid_html(self, edited["editedText"])

    def test_edit_message_text_prefixes_compact_valid_header(self):
        query = MagicMock()
        bot.editMessageText(query, "<b>card</b>", "markup")
        text = query.edit_message_text.call_args.kwargs["text"]
        self.assertTrue(text.startswith("<b>📈 PKScreener v"))
        assert_valid_html(self, text)

    def test_otp_card_is_sent_for_the_otp_command(self):
        update = make_update(text="/otp")
        with patch.object(bot, "bot_available", True), \
             patch.object(bot, "alertSubscriptionsAvailable", return_value=False), \
             patch.object(bot, "DBManager", MagicMock()), \
             patch.object(bot, "registerUser", return_value=(987654, 0, "", None)):
            bot.viewSubscriptionOptions(update, MagicMock(), sendOTP=True)
        text = self._text(update)
        self.assertIn("Your PKScreener login", text)
        self.assertIn("<code>987654</code>", text)
        self.assertIn("<code>111</code>", text)

    def test_otp_failure_card(self):
        update = make_update(text="/otp")
        with patch.object(bot, "bot_available", True), \
             patch.object(bot, "alertSubscriptionsAvailable", return_value=False), \
             patch.object(bot, "DBManager", MagicMock()), \
             patch.object(bot, "registerUser", return_value=(0, 0, "", None)):
            bot.viewSubscriptionOptions(update, MagicMock(), sendOTP=True)
        self.assertIn("Could not generate your OTP", self._text(update))

    def test_premium_blocked_scan_for_unsubscribed_user(self):
        update = make_update(text="/B_1")
        with patch.object(bot, "DBManager", MagicMock()), \
             patch.object(bot.Entitlements, "canRequestScan", return_value=(False, "NEED_SUBSCRIPTION")), \
             patch.object(bot, "sendSubscriptionOption", MagicMock()):
            ok = bot.launchScreener("B:12:1", update.message.from_user, MagicMock(), "B_12_1", update)
        self.assertFalse(ok)
        text = self._text(update)
        self.assertIn("Premium backtest", text)
        self.assertIn("/OTP", text)

    def test_single_scan_plan_blocked_for_other_scan_with_reason(self):
        update = make_update(text="/X")
        with patch.object(bot, "DBManager", MagicMock()), \
             patch.object(bot.Entitlements, "canRequestScan", return_value=(False, "OTHER_SCAN_ONLY")), \
             patch.object(bot, "sendSubscriptionOption", MagicMock()):
            ok = bot.launchScreener("X:12:9:2.5", update.message.from_user, MagicMock(), "X_12_9_2.5", update)
        self.assertFalse(ok)
        self.assertIn("only the single scan", self._text(update))

    def test_entitled_scan_is_launched(self):
        update = make_update(text="/X")
        with patch.object(bot, "DBManager", MagicMock()), \
             patch.object(bot.Entitlements, "canRequestScan", return_value=(True, "ALLOWED")), \
             patch.object(bot, "run_workflow", MagicMock()) as run:
            ok = bot.launchScreener("X:12:9:2.5", update.message.from_user, MagicMock(), "X_12_9_2.5", update)
        self.assertTrue(ok)
        run.assert_called_once()

    def test_refresh_console_access_dispatches_update_in_background(self):
        with patch.object(bot, "updateSubscription", MagicMock()) as upd, \
             patch("threading.Thread") as thread:
            bot.refreshConsoleAccess(42)
        thread.assert_called_once()
        self.assertEqual(thread.call_args.kwargs["args"], (42, 0, "update"))
        thread.return_value.start.assert_called_once()
        upd.assert_not_called()  # only handed to the thread, never run inline


if __name__ == "__main__":
    unittest.main()
