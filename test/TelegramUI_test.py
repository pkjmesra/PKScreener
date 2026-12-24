"""Unit tests for pkscreener.classes.TelegramUI (Telegram HTML bot responses). Pure functions."""
import unittest
from html.parser import HTMLParser

from pkscreener.classes import TelegramUI as ui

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
            self.bad.append(f"unbalanced </{tag}>")


def valid(html_text):
    c = _Checker()
    c.feed(html_text)
    return c.bad == [] and c.stack == []


CMDS = [(f"/X_{i}", f"Scanners > Option <{i}> & more") for i in range(300)]


class TestBuilders(unittest.TestCase):
    def test_every_card_is_valid_telegram_html(self):
        cards = [
            ui.welcome_card("Pra<v>een & co", CMDS[:5], "0.46", True),
            ui.welcome_card("A", CMDS[:5], "0.46", False, piped_only=True),
            ui.help_card(CMDS[:5]),
            ui.help_card(CMDS[:5], subscription_enabled=False),
            ui.otp_card(123, 456789, "\n<b>Plan</b>: x\n"),
            ui.otp_card(123, 456789),
            ui.otp_unavailable_card(123),
            ui.request_submitted_card("X_12_1 <b>", "https://s?a=1&b=2"),
            ui.not_implemented_card("/zzz <x>"),
            ui.error_card(),
            ui.goodbye_card("https://x"),
            ui.premium_required_card(True),
            ui.premium_required_card(False),
            ui.premium_blocked_card("B_1", is_backtest=True),
            ui.utr_found_card({"amountPaid": "100", "utr": "<1>"}),
            ui.utr_not_found_card(),
            ui.utr_usage_card(),
            ui.no_results_card("X > 12 > <1>"),
            ui.bot_unavailable_card("Sorry"),
            ui.backtest_links_card("B_1", [("Insights", "https://a?x=1&y=2")]),
            ui.subscribe_prompt_card("X_12_1"),
            ui.menu_text_card("\n/X_0 STOCK <b> for y\nClick /start if you want to restart the session."),
            ui.status_card("success", "Done", "ok & <fine>"),
        ]
        for card in cards:
            self.assertTrue(valid(card), card)

    def test_dynamic_values_are_escaped(self):
        text = ui.welcome_card("<script>alert(1)</script>", [], "1", False)
        self.assertNotIn("<script>", text)
        self.assertIn("&lt;script&gt;", text)
        self.assertIn("&lt;b&gt;", ui.not_implemented_card("<b>"))

    def test_commands_stay_plain_text_so_they_remain_tappable(self):
        text = ui.welcome_card("A", [("/X_1", "Nifty 50")], "1", False)
        self.assertIn("▸ /X_1 — Nifty 50", text)
        self.assertNotIn("<b>/X_1", text)
        self.assertNotIn("<code>/X_1", text)

    def test_otp_values_are_tap_to_copy(self):
        text = ui.otp_card(42, 123456, "")
        self.assertIn("<code>42</code>", text)
        self.assertIn("<code>123456</code>", text)

    def test_long_command_lists_are_trimmed_within_limit_and_stay_valid(self):
        for card in (ui.welcome_card("A", CMDS, "1", True), ui.help_card(CMDS), ui.command_menu_card("Menu", CMDS)):
            self.assertLessEqual(len(card), ui.MAX_HTML_LENGTH)
            self.assertTrue(valid(card))
            self.assertIn("more. Send /help", card)

    def test_short_lists_are_not_trimmed(self):
        self.assertNotIn("more. Send /help", ui.welcome_card("A", CMDS[:5], "1", True))

    def test_status_kinds_use_matching_icons(self):
        self.assertTrue(ui.status_line("success", "ok").startswith("✅"))
        self.assertTrue(ui.status_line("error", "x").startswith("❌"))
        self.assertTrue(ui.status_line("stop", "x").startswith("🛑"))
        self.assertIn("&lt;x&gt;", ui.status_line("info", "<x>"))

    def test_menu_text_card_drops_legacy_restart_line_and_keeps_commands(self):
        text = ui.menu_text_card("/X_1 for Nifty 50\nType /X_0 SBIN\nClick /start if you want to restart the session.")
        self.assertIn("▸ /X_1 for Nifty 50", text)
        self.assertIn("💡 Type /X_0 SBIN", text)
        self.assertEqual(text.count("restart the session"), 1)  # only the card footer

    def test_premium_required_card_depends_on_subscription_mode(self):
        self.assertIn("/OTP", ui.premium_required_card(True))
        self.assertNotIn("/OTP", ui.premium_required_card(False))


class TestSafeTruncate(unittest.TestCase):
    def test_short_text_untouched(self):
        self.assertEqual(ui.safe_truncate_html("<b>a</b>", 100), "<b>a</b>")

    def test_cut_never_leaves_partial_or_unclosed_tags(self):
        text = "<b>" + "line <i>x</i>\n" * 2000 + "</b>"
        out = ui.safe_truncate_html(text, 4000)
        self.assertLess(len(out), 4096)
        self.assertTrue(valid(out))

    def test_tag_cut_in_the_middle_is_removed(self):
        out = ui.safe_truncate_html("abc <a href='http://x'>link</a>" + "z" * 50, 12)
        self.assertNotIn("<a href", out.replace("</a>", ""))
        self.assertTrue(valid(out))


if __name__ == "__main__":
    unittest.main()


# ---------------------------------------------------------------------------
# Phase 2: scan captions, dumps and alert-subscription notices
# ---------------------------------------------------------------------------
from html.parser import HTMLParser as _HP

TelegramUI = ui


class _TagCheck(_HP):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.ok = True

    def handle_starttag(self, tag, attrs):
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            self.ok = False


def _balanced(html_text):
    c = _TagCheck()
    c.feed(html_text)
    c.close()
    return c.ok and not c.stack


class TestScanCaption(unittest.TestCase):
    TABLE = "\n".join(["Stock   LTP   Vol", "-----   ---   ---"] + [f"STK{i:02d}  {100+i}  1.{i}x" for i in range(30)])

    def test_fits_limit_and_keeps_links(self):
        out = TelegramUI.scan_caption("Scanners > Nifty > Volume gainers", TelegramUI.scan_stats_line(6, 2, 14), self.TABLE)
        self.assertLessEqual(len(out), 1024)
        self.assertTrue(_balanced(out))
        for needle in ("t.me/nse_pkscreener_bot", "Disclaimer", "TOS"):
            self.assertIn(needle, out)
        self.assertEqual(out.count("Volume gainers"), 1)
        self.assertNotIn("Samples", out)

    def test_hint_dropped_first_when_tight(self):
        roomy = TelegramUI.scan_caption("T", "", "a\nb", limit=1024)
        self.assertIn("Open the attachments", roomy)
        tight = TelegramUI.scan_caption("T", "", "a\nb", limit=len(roomy) - 5)
        self.assertNotIn("Open the attachments", tight)
        self.assertIn("Disclaimer", tight)

    def test_ampersand_in_names_is_escaped_and_survives_legacy_amp(self):
        out = TelegramUI.scan_caption("T", "", "M&M  100\nAB  1")
        self.assertIn("M&amp;M", TelegramUI.legacy_amp(out))
        self.assertEqual(TelegramUI.legacy_amp("a & b"), "a n b")

    def test_stats_line(self):
        self.assertEqual(TelegramUI.scan_stats_line(1, 2.9, 0), "🔎 <b>1</b> stock · ⏱ 2s")
        self.assertIn("14s queue", TelegramUI.scan_stats_line(6, 2, 14))
        self.assertIn("top 50 shown", TelegramUI.scan_stats_line(50, 2, None, capped_at=50))

    def test_attachment_captions(self):
        self.assertIn("SELL", TelegramUI.kite_basket_caption("SELL"))
        self.assertTrue(_balanced(TelegramUI.backtest_caption("<b>X</b> & Y")))
        self.assertTrue(_balanced(TelegramUI.barometer_caption()))
        self.assertLessEqual(len(TelegramUI.corporate_actions_caption(self.TABLE)), 1024)


class TestPreDump(unittest.TestCase):
    def test_short_dump_is_single_card(self):
        cards = TelegramUI.pre_dump_cards("Your configuration", "⚙️", "a=1\nb=<2>")
        self.assertEqual(len(cards), 1)
        self.assertIn("&lt;2&gt;", cards[0])
        self.assertTrue(_balanced(cards[0]))

    def test_long_dump_is_split_within_encoded_limit(self):
        text = "\n".join(f"key{i} = " + "v" * 80 for i in range(200)) + "\n" + "x" * 2000
        cards = TelegramUI.pre_dump_cards("Help", "ℹ️", text)
        self.assertGreater(len(cards), 1)
        for c in cards:
            self.assertLessEqual(TelegramUI._encoded_len(c), TelegramUI.ENCODED_LIMIT)
            self.assertTrue(_balanced(c))
        self.assertIn("(1/", cards[0])


class TestAlertNotices(unittest.TestCase):
    def test_notices_are_valid_html_and_escape(self):
        cards = [
            TelegramUI.reversal_card("cancelled", "A<b>&B", 5, 10, "x"),
            TelegramUI.reversal_card("no_alert_day", "Scan", 5, 10, "x", day="2026-12-24"),
            TelegramUI.plan_lapsed_card("Scan"),
            TelegramUI.plan_renewed_card("Scan", 5),
            TelegramUI.plan_expired_card("Scan"),
            TelegramUI.already_subscribed_card("P_1_1"),
            TelegramUI.market_open_card(["A", "B&C"]),
            TelegramUI.renew_choice_card("Plan", 5),
        ]
        for c in cards:
            self.assertTrue(_balanced(c), c)
        self.assertNotIn("A<b>&B", cards[0])
