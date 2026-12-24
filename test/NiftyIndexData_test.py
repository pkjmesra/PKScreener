"""Unit tests for the NIFTY 50 index data used by the Nifty AI prediction (X:N:).

All data sources are mocked; no network access is needed.
"""
import unittest
from unittest.mock import MagicMock, patch

import pandas as pd

from pkscreener.classes.AssetsManager import PKAssetsManager
from pkscreener.classes.Fetcher import screenerStockDataFetcher


def _ohlcv(rows=5, lower=False):
    idx = pd.date_range("2026-01-01", periods=rows, freq="D")
    cols = ["open", "high", "low", "close", "volume"] if lower else ["Open", "High", "Low", "Close", "Volume"]
    return pd.DataFrame({c: [float(i + 1) for i in range(rows)] for c in cols}, index=idx)


class TestNiftyIndexToStockDictEntry(unittest.TestCase):
    def test_converts_to_split_dict_with_capitalised_columns(self):
        entry = PKAssetsManager.niftyIndexToStockDictEntry(_ohlcv(lower=True))
        self.assertEqual(entry["columns"], ["Open", "High", "Low", "Close", "Volume"])
        self.assertEqual(len(entry["data"]), 5)
        self.assertEqual(len(entry["index"]), 5)

    def test_unusable_input_returns_none(self):
        self.assertIsNone(PKAssetsManager.niftyIndexToStockDictEntry(None))
        self.assertIsNone(PKAssetsManager.niftyIndexToStockDictEntry(pd.DataFrame()))
        self.assertIsNone(PKAssetsManager.niftyIndexToStockDictEntry(_ohlcv().drop(columns=["Close"])))


class TestEnsureNiftyIndexInStockDict(unittest.TestCase):
    def test_adds_missing_entry(self):
        fetcher = MagicMock()
        fetcher.fetchNiftyIndexData.return_value = _ohlcv()
        stock_dict = {"AARTIIND": {}}
        self.assertTrue(PKAssetsManager.ensureNiftyIndexInStockDict(stock_dict, fetcher))
        self.assertIn("NIFTY 50", stock_dict)
        self.assertEqual(len(stock_dict["NIFTY 50"]["data"]), 5)

    def test_keeps_existing_entry_without_fetching(self):
        fetcher = MagicMock()
        existing = {"columns": ["Close"], "data": [[1], [2]], "index": [1, 2]}
        stock_dict = {"NIFTY 50": existing}
        self.assertTrue(PKAssetsManager.ensureNiftyIndexInStockDict(stock_dict, fetcher))
        fetcher.fetchNiftyIndexData.assert_not_called()
        self.assertIs(stock_dict["NIFTY 50"], existing)

    def test_returns_false_when_no_source_has_data(self):
        fetcher = MagicMock()
        fetcher.fetchNiftyIndexData.return_value = None
        stock_dict = {}
        self.assertFalse(PKAssetsManager.ensureNiftyIndexInStockDict(stock_dict, fetcher))
        self.assertNotIn("NIFTY 50", stock_dict)

    def test_never_raises(self):
        fetcher = MagicMock()
        fetcher.fetchNiftyIndexData.side_effect = RuntimeError("boom")
        self.assertFalse(PKAssetsManager.ensureNiftyIndexInStockDict({}, fetcher))


class TestFetchNiftyIndexData(unittest.TestCase):
    def setUp(self):
        self.fetcher = screenerStockDataFetcher.__new__(screenerStockDataFetcher)

    def test_first_source_wins(self):
        with patch.object(self.fetcher, "fetchLatestNiftyDaily", return_value=_ohlcv()) as first, \
             patch.object(self.fetcher, "fetchStockData") as second, \
             patch.object(self.fetcher, "_fetchNiftyFromYFinance") as third:
            self.assertFalse(self.fetcher.fetchNiftyIndexData().empty)
            second.assert_not_called()
            third.assert_not_called()
            first.assert_called_once()

    def test_falls_back_to_nsei_then_yfinance(self):
        with patch.object(self.fetcher, "fetchLatestNiftyDaily", return_value=None), \
             patch.object(self.fetcher, "fetchStockData", side_effect=Exception("down")) as nsei, \
             patch.object(self.fetcher, "_fetchNiftyFromYFinance", return_value=_ohlcv()) as yf_src:
            self.assertEqual(len(self.fetcher.fetchNiftyIndexData()), 5)
            nsei.assert_called_once()
            yf_src.assert_called_once()

    def test_all_sources_fail_returns_none(self):
        with patch.object(self.fetcher, "fetchLatestNiftyDaily", return_value=None), \
             patch.object(self.fetcher, "fetchStockData", return_value=pd.DataFrame()), \
             patch.object(self.fetcher, "_fetchNiftyFromYFinance", return_value=None):
            self.assertIsNone(self.fetcher.fetchNiftyIndexData())


class TestSaveStockDataInjectsNifty(unittest.TestCase):
    def test_download_only_daily_save_adds_index(self):
        cfg = MagicMock()
        cfg.isIntradayConfig.return_value = False
        stock_dict = {}
        with patch.object(PKAssetsManager, "ensureNiftyIndexInStockDict") as ensure, \
             patch.object(PKAssetsManager, "afterMarketStockDataExists", return_value=(True, "stock_data_x.pkl")), \
             patch("os.makedirs"), patch("builtins.open", create=True), \
             patch("pickle.dump"), patch("sys.exit"):
            cfg.deleteFileWithPattern = MagicMock()
            PKAssetsManager.saveStockData(stock_dict, cfg, 0, False, True, forceSave=True)
        ensure.assert_called_once_with(stock_dict)


if __name__ == "__main__":
    unittest.main()
