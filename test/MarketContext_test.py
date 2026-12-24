"""Unit tests for pkscreener.classes.MarketContext. No network; all sources mocked."""
import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from pkscreener.classes import MarketContext as mc

NEG = {"sp500": -1.2, "nasdaq": -1.5, "brent": 3.0, "usdinr": 0.5, "us10y": 3.0, "indiavix": 8.0, "gold": 3.0}
POS = {"sp500": 1.0, "nasdaq": 1.2, "brent": -2.5, "usdinr": -0.4, "us10y": -2.5, "indiavix": -6.0, "gold": 0.1}


class TestRules(unittest.TestCase):
    def test_oil_up_is_headwind_and_us_up_is_tailwind(self):
        t = {x["key"]: x["tilt"] for x in mc.compute_tilts({"brent": 3.0, "sp500": 1.0})}
        self.assertLess(t["brent"], 0)
        self.assertGreater(t["sp500"], 0)

    def test_small_moves_are_neutral(self):
        for x in mc.compute_tilts({"brent": 0.5, "sp500": 0.1, "gold": 0.2}):
            self.assertEqual(x["tilt"], 0)

    def test_missing_factors_are_omitted(self):
        self.assertEqual([x["key"] for x in mc.compute_tilts({"gold": 5.0})], ["gold"])

    def test_news_tone(self):
        tilts = mc.compute_tilts({}, news_score=-0.4)
        self.assertEqual(tilts[0]["key"], "news")
        self.assertLess(tilts[0]["tilt"], 0)

    def test_gap_down_when_everything_negative(self):
        s = mc.summarize(mc.compute_tilts(NEG, -0.3))
        self.assertEqual((s["context"], s["gap"]), ("negative", "gap-down possible"))

    def test_gap_up_when_everything_positive(self):
        s = mc.summarize(mc.compute_tilts(POS, 0.3))
        self.assertEqual((s["context"], s["gap"]), ("positive", "gap-up possible"))

    def test_too_few_factors_gives_no_outlook(self):
        s = mc.summarize(mc.compute_tilts({"sp500": -3.0, "brent": 5.0}))
        self.assertEqual((s["context"], s["gap"]), ("unavailable", "insufficient data"))

    def test_compare_with_model(self):
        self.assertIn("agree", mc.compare_with_model("BULLISH", "positive"))
        self.assertIn("DISAGREE", mc.compare_with_model("BULLISH", "negative"))
        self.assertEqual(mc.compare_with_model("BULLISH", "mixed/neutral"), "")


class TestFormat(unittest.TestCase):
    def test_format_lists_factors_gap_and_disclaimer(self):
        data = {"tilts": mc.compute_tilts(NEG, -0.3), "headlines": ["Crude jumps", "Rupee slips"]}
        text = mc.format_context(data, "BULLISH")
        for expected in ("Gap outlook: gap-down possible", "Brent crude +3.00%", "Crude jumps", "DISAGREE", "not investment advice"):
            self.assertIn(expected, text)

    def test_format_unavailable(self):
        self.assertIn("unavailable", mc.format_context({"tilts": []}))


class TestGetMarketContextAndCache(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        p = patch.object(mc.Archiver, "get_user_data_dir", return_value=self.tmp.name)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_fetches_then_reuses_cache_for_the_day(self):
        calls = {"n": 0}

        def changes():
            calls["n"] += 1
            return NEG

        with patch.object(mc.PKDateUtilities, "isTradingTime", return_value=False):
            first = mc.get_market_context(changes, lambda: (-0.3, ["h"]))
            second = mc.get_market_context(changes, lambda: (-0.3, ["h"]))
        self.assertEqual(calls["n"], 1)
        self.assertEqual(first["tilts"], second["tilts"])
        self.assertTrue(os.path.exists(mc._cache_path()))

    def test_cache_expires_quickly_during_trading_hours(self):
        calls = {"n": 0}

        def changes():
            calls["n"] += 1
            return NEG

        with patch.object(mc.PKDateUtilities, "isTradingTime", return_value=True):
            mc.get_market_context(changes, lambda: (None, []))
            with patch.object(mc, "_now_ts", return_value=mc._now_ts() + mc.CACHE_TTL_TRADING_SECONDS + 1):
                mc.get_market_context(changes, lambda: (None, []))
        self.assertEqual(calls["n"], 2)

    def test_failures_are_swallowed_and_not_cached(self):
        def boom():
            raise RuntimeError("down")

        data = mc.get_market_context(boom, boom)
        self.assertEqual(data["tilts"], [])
        self.assertFalse(os.path.exists(mc._cache_path()))

    def test_old_day_files_are_pruned_and_corrupt_cache_ignored(self):
        old = os.path.join(self.tmp.name, f"{mc.CACHE_FILE_PREFIX}20200101.json")
        with open(old, "w") as f:
            json.dump({}, f)
        with open(mc._cache_path(), "w") as f:
            f.write("{not json")
        self.assertIsNone(mc.load_cached_context())
        with patch.object(mc.PKDateUtilities, "isTradingTime", return_value=False):
            mc.get_market_context(lambda: NEG, lambda: (None, []))
        self.assertFalse(os.path.exists(old))


class TestVixFromTicks(unittest.TestCase):
    def _tick(self, close=15.0, prev=14.0, age_days=0):
        from datetime import timedelta
        ts = (mc.PKDateUtilities.currentDateTime() - timedelta(days=age_days)).isoformat()
        return {"ohlcv": {"close": close, "timestamp": ts}, "prev_day_close": prev}

    def test_change_computed_from_close_and_prev_close(self):
        self.assertAlmostEqual(mc.vix_change_from_tick(self._tick(15.0, 14.0)), (15.0 / 14.0 - 1) * 100)

    def test_bad_or_stale_ticks_return_none(self):
        self.assertIsNone(mc.vix_change_from_tick(None))
        self.assertIsNone(mc.vix_change_from_tick(self._tick(prev=0)))
        self.assertIsNone(mc.vix_change_from_tick(self._tick(close=0)))
        self.assertIsNone(mc.vix_change_from_tick(self._tick(age_days=mc.MAX_TICK_AGE_DAYS + 2)))
        self.assertIsNone(mc.vix_change_from_tick({"ohlcv": {"close": 1, "timestamp": "garbage"}, "prev_day_close": 1}))

    def _response(self, payload, status=200):
        r = MagicMock()
        r.status_code = status
        r.json.return_value = payload
        return r

    def test_fetch_uses_first_source_that_has_vix(self):
        good = self._response({mc.INDIA_VIX_TOKEN: self._tick(15.0, 10.0)})
        with patch("requests.get", side_effect=[self._response({}, 404), good]) as get:
            self.assertAlmostEqual(mc.fetch_vix_change_from_ticks(), 50.0)
        self.assertEqual(get.call_count, 2)

    def test_fetch_returns_none_when_all_sources_fail(self):
        with patch("requests.get", side_effect=Exception("net down")):
            self.assertIsNone(mc.fetch_vix_change_from_ticks())


class TestFactorChangesVixSource(unittest.TestCase):
    def _yf_frame(self, keys):
        import pandas as pd
        cols = pd.MultiIndex.from_product([[f.ticker for f in mc.FACTORS if f.key in keys], ["Close"]])
        return pd.DataFrame([[100.0] * len(cols), [101.0] * len(cols)], columns=cols)

    def test_vix_from_ticks_is_not_requested_from_yfinance(self):
        other = [f.key for f in mc.FACTORS if f.key != "indiavix"]
        with patch.object(mc, "fetch_vix_change_from_ticks", return_value=7.5), \
             patch("yfinance.download", return_value=self._yf_frame(other)) as dl:
            changes = mc.fetch_factor_changes()
        self.assertEqual(changes["indiavix"], 7.5)
        self.assertNotIn("^INDIAVIX", dl.call_args[0][0])
        self.assertAlmostEqual(changes["sp500"], 1.0)

    def test_falls_back_to_yfinance_vix_when_ticks_unavailable(self):
        allkeys = [f.key for f in mc.FACTORS]
        with patch.object(mc, "fetch_vix_change_from_ticks", return_value=None), \
             patch("yfinance.download", return_value=self._yf_frame(allkeys)) as dl:
            changes = mc.fetch_factor_changes()
        self.assertIn("^INDIAVIX", dl.call_args[0][0])
        self.assertAlmostEqual(changes["indiavix"], 1.0)


if __name__ == "__main__":
    unittest.main()
