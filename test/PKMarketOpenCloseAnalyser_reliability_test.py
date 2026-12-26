"""Regression tests for the C:12: morning-vs-close analysis."""
import os
import pickle
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from pkscreener.classes.PKMarketOpenCloseAnalyser import PKMarketOpenCloseAnalyser as A

TZ = "Asia/Kolkata"


def _split(rows):
    """rows: list of (timestamp, o, h, l, c, v)"""
    return {
        "index": [pd.Timestamp(r[0]).tz_localize(TZ) if pd.Timestamp(r[0]).tzinfo is None else pd.Timestamp(r[0]) for r in rows],
        "columns": ["open", "high", "low", "close", "volume"],
        "data": [list(r[1:]) for r in rows],
    }


def _scenario(symbols=("AAA",), extra_intraday=None):
    daily, intraday = {}, {}
    for symbol in symbols:
        daily[symbol] = _split([
            ("2026-12-22", 10, 11, 9, 10, 100),
            ("2026-12-23", 10, 20, 10, 15, 1000),
        ])
        minutes = pd.date_range("2026-12-23 09:15", "2026-12-23 15:29", freq="1min", tz=TZ)
        rows = []
        for i, ts in enumerate(minutes):
            price = 10 + (5 if ts.hour >= 12 else 0) + (10 if ts.strftime("%H:%M") == "09:29" else 0)
            rows.append((ts, price, price, price, price, 10))
        intraday[symbol] = _split(rows)
    return daily, intraday


class TestDailyCacheProtection(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "stock_data_23122026.pkl")
        with open(self.path, "wb") as f:
            pickle.dump({"REAL": [1, 2, 3]}, f)
        p1 = patch("pkscreener.classes.PKMarketOpenCloseAnalyser.Archiver.get_user_data_dir",
                   return_value=self.tmp.name)
        p2 = patch("pkscreener.classes.PKMarketOpenCloseAnalyser.AssetsManager.PKAssetsManager.afterMarketStockDataExists",
                   return_value=(True, "stock_data_23122026.pkl"))
        p1.start(); p2.start()
        self.addCleanup(p1.stop); self.addCleanup(p2.stop)

    def _fake_save(self, data, *args, **kwargs):
        with open(self.path, "wb") as f:
            pickle.dump(data, f)

    def test_simulation_is_undone_even_when_analysis_fails(self):
        with patch("pkscreener.classes.PKMarketOpenCloseAnalyser.AssetsManager.PKAssetsManager.saveStockData",
                   side_effect=self._fake_save):
            A._persistSimulatedDailyCache({"SIMULATED": 1})
            self.assertEqual(pickle.load(open(self.path, "rb")), {"SIMULATED": 1})
            with patch.object(A, "diffMorningCandleDataWithLatestDailyCandleData", side_effect=ValueError("boom")):
                with self.assertRaises(ValueError):
                    A.runOpenCloseAnalysis({}, {}, pd.DataFrame(), pd.DataFrame())
        self.assertEqual(pickle.load(open(self.path, "rb")), {"REAL": [1, 2, 3]})
        self.assertFalse(os.path.exists(self.path + A._BASELINE_SUFFIX))

    def test_second_persist_keeps_first_real_baseline(self):
        with patch("pkscreener.classes.PKMarketOpenCloseAnalyser.AssetsManager.PKAssetsManager.saveStockData",
                   side_effect=self._fake_save):
            A._persistSimulatedDailyCache({"SIM1": 1})
            A._persistSimulatedDailyCache({"SIM2": 1})
        self.assertTrue(A.restoreRealDailyCache())
        self.assertEqual(pickle.load(open(self.path, "rb")), {"REAL": [1, 2, 3]})
        self.assertFalse(A.restoreRealDailyCache())  # idempotent: nothing pending

    def test_stale_simulation_from_crashed_run_is_repaired_on_next_start(self):
        with patch("pkscreener.classes.PKMarketOpenCloseAnalyser.AssetsManager.PKAssetsManager.saveStockData",
                   side_effect=self._fake_save):
            A._persistSimulatedDailyCache({"SIMULATED": 1})  # run "crashes" here
        self.assertTrue(A.restoreRealDailyCache())  # what ensureDailyStockDataExists does first
        self.assertEqual(pickle.load(open(self.path, "rb")), {"REAL": [1, 2, 3]})


class TestDiffOutcome(unittest.TestCase):
    def _run(self, symbols, scan_order=None, alert_minutes=15):
        daily, intraday = _scenario(symbols)
        old = (A.allIntradayCandles, A.configManager.morninganalysiscandlenumber)
        self.addCleanup(lambda: (setattr(A, "allIntradayCandles", old[0]),
                                 setattr(A.configManager, "morninganalysiscandlenumber", old[1])))
        A.configManager.morninganalysiscandlenumber = alert_minutes
        morning = A.getIntradayCandleFromMorning(stockDictInt=intraday)
        updated = A.combineDailyStockDataWithMorningSimulation(daily, morning)
        order = scan_order or list(symbols)
        save = pd.DataFrame({"Stock": order, "LTP": [1.0] * len(order)})
        return A.diffMorningCandleDataWithLatestDailyCandleData(
            save.copy(), save.copy(), updated, daily, runOptionName="x", filteredListOfStocks=list(symbols))

    def test_no_helper_column_leaks_and_screen_matches_save_order(self):
        symbols = ["AAA", "ZZZ", "BBB"]  # sorted universe differs from scan order
        save, screen = self._run(symbols, scan_order=["ZZZ", "AAA", "BBB"])
        for frame in (save, screen):
            self.assertNotIn("_AnalysisSymbol", frame.columns)
        self.assertEqual(list(save.index), ["ZZZ", "AAA", "BBB", "BASKET"])
        self.assertEqual(list(screen["Stock"].iloc[:3]), ["ZZZ", "AAA", "BBB"])

    def test_similar_symbols_are_not_mixed_up(self):
        save, screen = self._run(["BAJAJ", "BAJAJFINSV"], scan_order=["BAJAJFINSV", "BAJAJ"])
        self.assertEqual(list(screen["Stock"].iloc[:2]), ["BAJAJFINSV", "BAJAJ"])
        self.assertEqual(len(screen), 3)  # two stocks + BASKET, no cross-matches

    def test_day_high_ignores_the_alert_candle_itself(self):
        # The 09:29 candle (spike to 20) is inside the morning window, so it cannot be a
        # post-alert high. The afternoon trades at 15, which is the real best outcome.
        save, _ = self._run(["AAA"])
        row = save.loc["AAA"]
        self.assertEqual(row["DayHigh"], 15)
        self.assertEqual(row["LTP@Alert"], 20)
        self.assertGreater(pd.Timestamp(f"2026-12-23 {row['DayHighTime']}"), pd.Timestamp("2026-12-23 09:29"))

    def test_alert_window_over_45_minutes_does_not_crash(self):
        save, _ = self._run(["AAA"], alert_minutes=50)
        self.assertIn("BASKET", save.index)


if __name__ == "__main__":
    unittest.main()
