"""Unit tests for the Telegram HTML card of the Nifty AI prediction. Pure functions, no I/O."""
import re
import unittest
from html.parser import HTMLParser

from pkscreener.classes import MarketContext as mc
from pkscreener.classes import NiftyPredictionCard as card

NEG = {"sp500": -1.2, "nasdaq": -1.5, "brent": 3.0, "usdinr": 0.5, "us10y": 3.0, "indiavix": 8.0, "gold": 3.0}
POS = {"sp500": 1.0, "nasdaq": 1.2, "brent": -2.5, "usdinr": -0.4, "us10y": -2.5, "indiavix": -6.0, "gold": 0.1}
ALLOWED = {"b", "i", "code", "blockquote"}


class _TagChecker(HTMLParser):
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


def _ctx(changes, news=0.0, headlines=("Crude jumps",)):
    return {"tilts": mc.compute_tilts(changes, news), "headlines": list(headlines)}


def _build(direction_text="Market may Open BULLISH next day! Stay Bullish!", changes=NEG, **kw):
    return card.build_prediction_html(
        direction_text, "Model signal strength = 73% (not a probability)", _ctx(changes, **kw),
        market_status="NIFTY 50 | 23142.15 | -2.10%", warning_text="Market is closed today due to Christmas.",
    )


class TestCard(unittest.TestCase):
    def test_only_telegram_supported_tags_and_balanced(self):
        checker = _TagChecker()
        checker.feed(_build())
        self.assertEqual(checker.bad, [])
        self.assertEqual(checker.stack, [])

    def test_bearish_context_is_red_with_gap_down_and_disagreement_warning(self):
        text = _build()  # model BULLISH, context negative
        for expected in ("🔴", "Gap-down possible", "🛢️", "DISAGREE", "⚠️", "Negative"):
            self.assertIn(expected, text)

    def test_bullish_agreement_is_green_with_handshake(self):
        text = _build(changes=POS, news=0.3)
        for expected in ("🟢📈", "Gap-up possible", "🤝", "Positive"):
            self.assertIn(expected, text)

    def test_bearish_model_headline(self):
        self.assertIn("🔴📉", _build("Market may Open BEARISH next day! Hold your Short position!"))

    def test_confidence_bar_and_percent(self):
        text = _build()
        self.assertIn("73%", text)
        self.assertIn("███████░░░", text)
        self.assertIn("Model signal strength", text)
        self.assertIn("not a probability", text)
        self.assertNotIn("Probability/Strength", text)
        self.assertNotIn("Confidence", text)

    def test_untrusted_headlines_are_escaped(self):
        text = _build(headlines=("<script>alert(1)</script> & more",))
        self.assertNotIn("<script>", text)
        self.assertIn("&lt;script&gt;", text)
        checker = _TagChecker()
        checker.feed(text)
        self.assertEqual(checker.bad, [])

    def test_context_unavailable_still_sends_model_result(self):
        text = card.build_prediction_html("Market may Open BULLISH next day!", "x = 60%", {"tilts": []})
        self.assertIn("BULLISH", text)
        self.assertIn("Unavailable right now", text)
        self.assertNotIn("Gap outlook", text)

    def test_oversized_message_stays_within_encoded_budget_without_cutting_tags(self):
        from urllib.parse import quote
        big = card.build_prediction_html(
            "Market may Open BULLISH", "50%",
            {"tilts": _ctx(NEG)["tilts"], "headlines": ["z" * 900] * 3},
            warning_text="w" * 3000)
        self.assertLessEqual(len(quote(big)), card.TELEGRAM_MAX_LENGTH)
        self.assertNotIn("blockquote", big)
        checker = _TagChecker()
        checker.feed(big)
        self.assertEqual((checker.bad, checker.stack), ([], []))

    def test_typical_message_keeps_headlines(self):
        self.assertIn("<blockquote expandable>", _build())

    def test_gauge_marker_moves_with_score(self):
        self.assertTrue(card.gauge(-10).startswith("🔴 🔘"))
        self.assertTrue(card.gauge(10).endswith("🔘 🟢"))
        self.assertEqual(card.gauge(0).count("🔘"), 1)

    def test_confidence_bar_bounds(self):
        self.assertEqual(card.confidence_bar(None), "")
        self.assertEqual(card.confidence_bar(0), "░" * 10)
        self.assertEqual(card.confidence_bar(100), "█" * 10)


if __name__ == "__main__":
    unittest.main()
