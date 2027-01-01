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
import copy
import datetime
import shutil
import sys
import os
import pickle
import numpy as np
import pandas as pd
import pkscreener.classes.Utility as Utility
from pkscreener.classes.ConfigManager import parser, tools
from pkscreener.classes.ScreeningStatistics import ScreeningStatistics
from pkscreener.classes import AssetsManager

from PKDevTools.classes.ColorText import colorText
from PKDevTools.classes import Archiver
from PKDevTools.classes.Singleton import SingletonType, SingletonMixin
from PKDevTools.classes.PKPickler import PKPicklerDB
from PKDevTools.classes.PKDateUtilities import PKDateUtilities
from PKDevTools.classes.MarketHours import MarketHours
from PKDevTools.classes.log import default_logger
from PKDevTools.classes.OutputControls import OutputControls
from PKDevTools.classes.SuppressOutput import SuppressOutput
from PKDevTools.classes.MarketHours import MarketHours

from PKDevTools.classes.PKHalo import PKHalo

configManager = tools()

STD_ENCODING=sys.stdout.encoding if sys.stdout is not None else 'utf-8'

class PKDailyStockDataDB(SingletonMixin, metaclass=SingletonType):
    def __init__(self,fileName=None):
        super(PKDailyStockDataDB, self).__init__()
        self.pickler = PKPicklerDB(fileName=fileName)

    def searchCache(self, ticker:str=None, name:str=None):
        return self.pickler.searchCache(ticker=ticker, name=name)
    
    def saveCache(self, ticker:str=None, name:str=None, stockDict:dict=None):
        self.pickler.saveCache(ticker=ticker, name=name, stockDict=stockDict)

class PKIntradayStockDataDB(SingletonMixin, metaclass=SingletonType):
    def __init__(self,fileName=None):
        super(PKIntradayStockDataDB, self).__init__()
        self.pickler = PKPicklerDB(fileName=fileName)

    def searchCache(self, ticker:str=None, name:str=None):
        return self.pickler.searchCache(ticker=ticker, name=name)
    
    def saveCache(self, ticker:str=None, name:str=None, stockDict:dict=None):
        self.pickler.saveCache(ticker=ticker, name=name, stockDict=stockDict)


class PKMarketOpenCloseAnalyser:
    configManager = tools()
    configManager.getConfig(parser)
    updatedCandleData = None
    allDailyCandles = None
    allIntradayCandles = None
    simulationCacheKey = None

    @staticmethod
    def _analysisSessionDir():
        session_id = os.environ.get("PKSCREENER_ANALYSIS_SESSION_ID")
        if not session_id:
            return None
        session_dir = os.path.join(
            Archiver.get_user_data_dir(),
            ".pkscreener-analysis-sessions",
            str(session_id),
        )
        os.makedirs(session_dir, exist_ok=True)
        return session_dir

    @staticmethod
    def _loadSessionCache(cache_file):
        session_dir = PKMarketOpenCloseAnalyser._analysisSessionDir()
        if not session_dir:
            return False
        session_path = os.path.join(session_dir, cache_file)
        usable = (
            PKMarketOpenCloseAnalyser._intradayCacheIsUsable(session_path)
            if cache_file.startswith("intraday_stock_data_")
            else PKMarketOpenCloseAnalyser._cacheFileIsUsable(session_path)
        )
        if not usable:
            return False
        src_path = os.path.join(Archiver.get_user_data_dir(), cache_file)
        shutil.copyfile(session_path, src_path)
        return True

    @staticmethod
    def _saveSessionCache(cache_file):
        session_dir = PKMarketOpenCloseAnalyser._analysisSessionDir()
        src_path = os.path.join(Archiver.get_user_data_dir(), cache_file)
        usable = (
            PKMarketOpenCloseAnalyser._intradayCacheIsUsable(src_path)
            if cache_file.startswith("intraday_stock_data_")
            else PKMarketOpenCloseAnalyser._cacheFileIsUsable(src_path)
        )
        if not session_dir or not usable:
            return
        session_path = os.path.join(session_dir, cache_file)
        if not os.path.exists(session_path):
            temp_path = session_path + ".tmp"
            shutil.copyfile(src_path, temp_path)
            os.replace(temp_path, session_path)

    _BASELINE_SUFFIX = ".premorningsim"

    @staticmethod
    def _dailyCachePath():
        _, file_name = AssetsManager.PKAssetsManager.afterMarketStockDataExists(intraday=False)
        return os.path.join(Archiver.get_user_data_dir(), file_name)

    @staticmethod
    def restoreRealDailyCache():
        """Put the real end-of-day daily pkl back after a morning simulation.

        The morning simulation temporarily overwrites stock_data_<date>.pkl with
        candles truncated to the alert time. A byte-for-byte baseline is taken
        before that happens; its presence means "simulation active". Restoring is
        idempotent and is also used at start-up to repair a file left simulated by
        an interrupted or failed earlier run.

        Returns True if a baseline was found and restored.
        """
        try:
            path = PKMarketOpenCloseAnalyser._dailyCachePath()
            baseline = path + PKMarketOpenCloseAnalyser._BASELINE_SUFFIX
            if not os.path.isfile(baseline):
                return False
            temp_path = path + ".restoring"
            shutil.copyfile(baseline, temp_path)
            os.replace(temp_path, path)
            os.remove(baseline)
            default_logger().info(f"Restored real daily candle cache {path} after morning simulation")
            return True
        except Exception as exc: # pragma: no cover
            default_logger().error(f"Unable to restore real daily candle cache: {exc}")
            return False

    @staticmethod
    def _persistSimulatedDailyCache(updatedCandleData):
        """Write morning-simulated candles to the daily pkl, keeping a baseline of the real file."""
        path = PKMarketOpenCloseAnalyser._dailyCachePath()
        baseline = path + PKMarketOpenCloseAnalyser._BASELINE_SUFFIX
        if not os.path.isfile(path) and not os.path.isfile(baseline):
            # Encrypted in-memory mode: no plaintext daily pkl exists on disk; do not create one.
            return
        if os.path.isfile(path) and not os.path.isfile(baseline):
            temp_path = baseline + ".tmp"
            shutil.copyfile(path, temp_path)
            os.replace(temp_path, baseline)
        AssetsManager.PKAssetsManager.saveStockData(updatedCandleData,PKMarketOpenCloseAnalyser.configManager,1,False,False, True)

    @staticmethod
    def _cacheFileIsUsable(path):
        try:
            if not path or not os.path.isfile(path):
                return False
            if os.path.getsize(path) < 1024 * 1024:
                return False
            with open(path, "rb") as cache_file:
                data = pickle.load(cache_file)
            return isinstance(data, dict) and len(data) >= 100
        except Exception as exc:
            default_logger().debug(
                f"Unable to validate candle cache {path}: {exc}"
            )
            return False

    @staticmethod
    def _intradayCacheIsUsable(path):
        try:
            if not path or not os.path.isfile(path):
                return False
            with open(path, "rb") as cache_file:
                data = pickle.load(cache_file)
            if not isinstance(data, dict) or len(data) < 100:
                return False
            for candles in data.values():
                if isinstance(candles, pd.DataFrame):
                    indexes = candles.index
                elif isinstance(candles, dict):
                    indexes = candles.get("index", [])
                else:
                    continue
                parsed = pd.to_datetime(list(indexes), errors="coerce")
                parsed = parsed[pd.notna(parsed)]
                if len(parsed) < 100:
                    continue
                intraday_count = sum(
                    1 for timestamp in parsed
                    if getattr(timestamp, "hour", -1) >= 9
                    and getattr(timestamp, "hour", 25) < 16
                )
                if intraday_count >= 100:
                    return True
            return False
        except Exception as exc:
            default_logger().debug(
                f"Unable to validate intraday cache {path}: {exc}"
            )
            return False
    
    @staticmethod
    def normalizeAnalysisDate(text):
        """Validate a "YYYY-MM-DD" analysis day (weekday, not in the future). Returns it or raises ValueError."""
        parsed = datetime.datetime.strptime(str(text).strip()[:10], "%Y-%m-%d")
        if parsed.date() > PKDateUtilities.currentDateTime().date():
            raise ValueError(f"{text} is in the future")
        if parsed.weekday() >= 5:
            raise ValueError(f"{text} is a weekend: no trading session")
        return parsed.strftime("%Y-%m-%d")

    @staticmethod
    def setAnalysisDate(ymd=None):
        """Analyse trading day ``ymd`` ("YYYY-MM-DD"; None = latest session).

        Needs that day's encrypted ``intraday_stock_data_<DDMMYYYY>.pkl.enc`` on GitHub (and, for
        non-maintainers, a paid plan whose key ring contains that day's key). Clears the
        simulation caches so a previous day's candles can never leak into this analysis.
        """
        if ymd:
            ymd = PKMarketOpenCloseAnalyser.normalizeAnalysisDate(ymd)
        AssetsManager.PKAssetsManager.analysisDate = ymd or None
        PKMarketOpenCloseAnalyser.updatedCandleData = None
        PKMarketOpenCloseAnalyser.allDailyCandles = None
        PKMarketOpenCloseAnalyser.allIntradayCandles = None
        PKMarketOpenCloseAnalyser.simulationCacheKey = None
        return AssetsManager.PKAssetsManager.analysisDate

    @staticmethod
    def getAnalysisDate():
        return AssetsManager.PKAssetsManager.analysisDate

    @staticmethod
    def _truncateDailyToDate(allDailyCandles, ymd):
        """Keep only daily candles up to and including ``ymd`` so that day is the 'latest' candle."""
        if not ymd or not allDailyCandles:
            return allDailyCandles
        limit = pd.Timestamp(ymd).date()
        truncated = {}
        for symbol, candles in allDailyCandles.items():
            try:
                index = [PKMarketOpenCloseAnalyser._normalizeIstTimestamp(i).date() for i in candles["index"]]
                keep = [n for n, d in enumerate(index) if d <= limit]
                if not keep:
                    continue
                last = keep[-1] + 1
                entry = dict(candles)
                entry["data"] = candles["data"][:last]
                entry["index"] = candles["index"][:last]
                truncated[symbol] = entry
            except Exception:  # not a split dict / unparsable index: skip the symbol
                continue
        return truncated

    @staticmethod
    def alertTimeForScan(runOptionName):
        """Recorded IST time of this scan's alert on the analysed day, or None (use the ini time)."""
        try:
            from pkscreener.classes.AlertLog import AlertLog
            ymd = PKMarketOpenCloseAnalyser.getAnalysisDate()
            if not ymd:
                tradingDate = PKDateUtilities.tradingDate()
                ymd = (tradingDate.date() if hasattr(tradingDate, "date") else tradingDate).strftime("%Y-%m-%d")
            rows = PKMarketOpenCloseAnalyser._alertRowsCache.get(ymd)
            if rows is None:
                rows = AlertLog.alerts_for_day(ymd)
                PKMarketOpenCloseAnalyser._alertRowsCache[ymd] = rows
            return AlertLog.alert_time_for(runOptionName, ymd, rows=rows)
        except Exception as e:  # pragma: no cover - fall back to the configured time
            default_logger().debug(f"alertTimeForScan failed: {e}", exc_info=True)
            return None

    _alertRowsCache = {}

    @staticmethod
    def simulationForScan(runOptionName, listStockCodes, default):
        """(updatedCandleData, allDailyCandles, alertTimeUsed) for one scan.

        Uses the time the scan's alert was really generated (alert log) instead of the fixed
        ``morninganalysiscandlenumber`` (09:43); falls back to ``default`` when no record exists
        or the simulation for that time is unavailable.
        """
        alertTime = PKMarketOpenCloseAnalyser.alertTimeForScan(runOptionName)
        if alertTime is None:
            return default[0], default[1], None
        updated, daily = PKMarketOpenCloseAnalyser.getStockDataForSimulation(
            sliceWindowDatetime=alertTime, listStockCodes=listStockCodes)
        if updated and daily and len(updated) > 0 and len(daily) > 0:
            return updated, daily, alertTime
        return default[0], default[1], None

    @staticmethod
    def classifyOutcome(alertPrice, dayHigh, eodPrice):
        """(highWorked, eodWorked, outcome): worked = price later exceeded the alert-time price."""
        highWorked = bool(dayHigh is not None and dayHigh > alertPrice)
        eodWorked = bool(eodPrice is not None and eodPrice > alertPrice)
        if eodWorked:
            outcome = "WORKED"
        elif highWorked:
            outcome = "PARTIAL"  # it went up after the alert but closed at/below the alert price
        else:
            outcome = "NOT WORKED"
        return highWorked, eodWorked, outcome

    def getStockDataForSimulation(sliceWindowDatetime=None,listStockCodes=[]):
        cacheKey = str(sliceWindowDatetime or "")
        if (PKMarketOpenCloseAnalyser.simulationCacheKey is not None
                and PKMarketOpenCloseAnalyser.simulationCacheKey != cacheKey):
            # A different alert time is a different simulation: never reuse another scan's candles.
            PKMarketOpenCloseAnalyser.updatedCandleData = None
            PKMarketOpenCloseAnalyser.allDailyCandles = None
        if (
            PKMarketOpenCloseAnalyser.updatedCandleData
            and PKMarketOpenCloseAnalyser.allDailyCandles
            and PKMarketOpenCloseAnalyser.allIntradayCandles
            and PKMarketOpenCloseAnalyser.simulationCacheKey == cacheKey
        ):
            return (
                PKMarketOpenCloseAnalyser.updatedCandleData,
                PKMarketOpenCloseAnalyser.allDailyCandles,
            )
        int_exists, int_cache_file, stockDictInt = PKMarketOpenCloseAnalyser.ensureIntradayStockDataExists(listStockCodes=listStockCodes)
        daily_exists, daily_cache_file, stockDict = PKMarketOpenCloseAnalyser.ensureDailyStockDataExists(listStockCodes=listStockCodes)
        updatedCandleData = PKMarketOpenCloseAnalyser.updatedCandleData
        allDailyCandles = PKMarketOpenCloseAnalyser.allDailyCandles
        if updatedCandleData is not None and len(updatedCandleData) < 1:
            updatedCandleData = None
        if allDailyCandles is not None and len(allDailyCandles) < 1:
            allDailyCandles = None
        if  ((int_exists or (stockDictInt and len(stockDictInt) > 0)) and (daily_exists or (stockDict and len(stockDict) > 0))) and (updatedCandleData is None or allDailyCandles is None):
            allDailyCandles = PKMarketOpenCloseAnalyser.getLatestDailyCandleData(daily_cache_file,stockDict)
            morningIntradayCandle = PKMarketOpenCloseAnalyser.getIntradayCandleFromMorning(int_cache_file,sliceWindowDatetime=sliceWindowDatetime,stockDictInt=stockDictInt)
            updatedCandleData = PKMarketOpenCloseAnalyser.combineDailyStockDataWithMorningSimulation(allDailyCandles,morningIntradayCandle)
            PKMarketOpenCloseAnalyser.updatedCandleData = updatedCandleData
            PKMarketOpenCloseAnalyser.allDailyCandles = allDailyCandles
            PKMarketOpenCloseAnalyser.simulationCacheKey = cacheKey
            PKMarketOpenCloseAnalyser._persistSimulatedDailyCache(updatedCandleData)
        return updatedCandleData, allDailyCandles

    @PKHalo(text='  [+] Running final analysis...', spinner='dots')
    def runOpenCloseAnalysis(updatedCandleData,allDailyCandles,screen_df,save_df,runOptionName=None,filteredListOfStocks=[]):
        # stockListFromMorningTrade,morningIntraday_df = PKMarketOpenCloseAnalyser.simulateMorningTrade(updatedCandleData)
        # latest_daily_df = PKMarketOpenCloseAnalyser.runScanForStocksFromMorningTrade(stockListFromMorningTrade,allDailyCandles)
        restored = False
        try:
            shouldSuppress = not OutputControls().enableMultipleLineOutput
            with SuppressOutput(suppress_stderr=shouldSuppress, suppress_stdout=shouldSuppress):
                save_df, screen_df = PKMarketOpenCloseAnalyser.diffMorningCandleDataWithLatestDailyCandleData(screen_df,save_df, updatedCandleData, allDailyCandles,runOptionName=runOptionName,filteredListOfStocks=filteredListOfStocks)
        except Exception as exc:
            default_logger().error(
                "Morning vs close analysis failed; no partial/zeroed outcome "
                f"was reported: {exc}"
            )
            raise
        finally:
            # Always put the real daily candles back, even when the analysis fails.
            restored = PKMarketOpenCloseAnalyser.restoreRealDailyCache()
        if not restored and os.path.isfile(PKMarketOpenCloseAnalyser._dailyCachePath()):
            AssetsManager.PKAssetsManager.saveStockData(allDailyCandles,PKMarketOpenCloseAnalyser.configManager,1,False,False, True)
        return save_df, screen_df

    @PKHalo(text='  [+] Getting intraday data...', spinner='dots')
    def ensureIntradayStockDataExists(listStockCodes=[]):
        # Ensure that the intraday_stock_data_<date>.pkl file exists
        analysis_ymd = PKMarketOpenCloseAnalyser.getAnalysisDate()
        if analysis_ymd:
            # Historical day: straight from that day's encrypted file, in memory (nothing cached on disk
            # under a "latest session" name, so a past day can never be mistaken for today).
            cache_file = f"intraday_stock_data_{datetime.datetime.strptime(analysis_ymd, '%Y-%m-%d').strftime('%d%m%Y')}.pkl"
            stockDict = AssetsManager.PKAssetsManager.loadStockData(
                stockDict={}, configManager=PKMarketOpenCloseAnalyser.configManager, downloadOnly=False,
                defaultAnswer='Y', retrial=False, forceLoad=False, stockCodes=listStockCodes, isIntraday=True)
            return bool(stockDict), cache_file, stockDict
        exists, cache_file = AssetsManager.PKAssetsManager.afterMarketStockDataExists(intraday=True)
        copyFilePath = os.path.join(Archiver.get_user_data_dir(), f"copy_{cache_file}")
        srcFilePath = os.path.join(Archiver.get_user_data_dir(), cache_file)
        stockDict = None
        if (not PKMarketOpenCloseAnalyser._intradayCacheIsUsable(srcFilePath)
                and PKMarketOpenCloseAnalyser._loadSessionCache(cache_file)):
            exists = True
        if exists and not PKMarketOpenCloseAnalyser._intradayCacheIsUsable(srcFilePath):
            try:
                os.remove(srcFilePath)
                exists = False
            except: # pragma: no cover
                pass
        isTrading = PKDateUtilities.isTradingTime()
        if not exists or isTrading:
            savedPeriod = PKMarketOpenCloseAnalyser.configManager.period
            savedDuration = PKMarketOpenCloseAnalyser.configManager.duration
            PKMarketOpenCloseAnalyser.configManager.period = "1d"
            PKMarketOpenCloseAnalyser.configManager.duration = "1m"
            PKMarketOpenCloseAnalyser.configManager.setConfig(parser, default=True, showFileCreatedText=False)
            enc_path = os.path.join(Archiver.get_user_data_dir(), f"{cache_file}.enc")
            if os.path.exists(enc_path):
                OutputControls().printOutput(f"  [+] {colorText.GREEN}Loading encrypted intraday data ({cache_file}.enc){colorText.END}. Please wait ...")
            else:
                OutputControls().printOutput(f"  [+] {colorText.GREEN}Downloading intraday data ({cache_file}.enc / {cache_file}){colorText.END}. Please wait ...")
            stockDict = AssetsManager.PKAssetsManager.loadStockData(stockDict={},configManager=PKMarketOpenCloseAnalyser.configManager,downloadOnly=False,defaultAnswer='Y',retrial=False,forceLoad=False,stockCodes=listStockCodes,isIntraday=True)
            exists, cache_file = AssetsManager.PKAssetsManager.afterMarketStockDataExists(intraday=True)
            PKMarketOpenCloseAnalyser.configManager.period = savedPeriod
            PKMarketOpenCloseAnalyser.configManager.duration = savedDuration
            PKMarketOpenCloseAnalyser.configManager.setConfig(parser, default=True, showFileCreatedText=False)
            if not exists and (not stockDict or len(stockDict) <= 0):
                OutputControls().printOutput(f"  [+] {colorText.FAIL}{cache_file}{colorText.END} not found under {Archiver.get_user_data_dir()}/ !")
                OutputControls().printOutput(f"  [+] Please run {colorText.FAIL}pkscreener{colorText.END}{colorText.GREEN} -a Y -e -d -i 1m{colorText.END} and then run this menu option again.")
                if not os.environ.get("PKSCREENER_ANALYSIS_SESSION_ID"):
                    OutputControls().takeUserInput("Press any key to continue...")
        try:
            if (not PKMarketOpenCloseAnalyser._cacheFileIsUsable(copyFilePath)
                    and exists
                    and PKMarketOpenCloseAnalyser._intradayCacheIsUsable(srcFilePath)):
                shutil.copy(srcFilePath,copyFilePath)
            if exists:
                PKMarketOpenCloseAnalyser._saveSessionCache(cache_file)
        except: # pragma: no cover
            pass
        return exists, cache_file, stockDict

    @PKHalo(text='  [+] Getting daily data...', spinner='dots')
    def ensureDailyStockDataExists(listStockCodes=[]):
        # A previous interrupted/failed run may have left the morning-simulated
        # candles in the daily pkl; put the real data back before using it.
        PKMarketOpenCloseAnalyser.restoreRealDailyCache()
        # Ensure that the stock_data_<date>.pkl file exists
        exists, cache_file = AssetsManager.PKAssetsManager.afterMarketStockDataExists(intraday=False)
        copyFilePath = os.path.join(Archiver.get_user_data_dir(), f"copy_{cache_file}")
        srcFilePath = os.path.join(Archiver.get_user_data_dir(), cache_file)
        stockDict = None
        if (not PKMarketOpenCloseAnalyser._cacheFileIsUsable(srcFilePath)
                and PKMarketOpenCloseAnalyser._loadSessionCache(cache_file)):
            exists = True
        if exists and not PKMarketOpenCloseAnalyser._cacheFileIsUsable(srcFilePath):
            try:
                os.remove(srcFilePath)
                exists = False
            except: # pragma: no cover
                pass
        isTrading = PKDateUtilities.isTradingTime()
        if not exists or isTrading:
            savedPeriod = PKMarketOpenCloseAnalyser.configManager.period
            savedDuration = PKMarketOpenCloseAnalyser.configManager.duration
            PKMarketOpenCloseAnalyser.configManager.period = "1y"
            PKMarketOpenCloseAnalyser.configManager.duration = "1d"
            PKMarketOpenCloseAnalyser.configManager.setConfig(parser, default=True, showFileCreatedText=False)
        # We should download a fresh copy anyways because we may have altered the existing copy in
        # the previous run. -- !!!! Not required if we saved at the end of last operation !!!!
            if os.path.exists(os.path.join(Archiver.get_user_data_dir(), "daily_candles_base.pkl.enc")):
                OutputControls().printOutput(f"  [+] {colorText.GREEN}Loading encrypted daily data{colorText.END}. Please wait ...")
            else:
                OutputControls().printOutput(f"  [+] {colorText.GREEN}Downloading daily data ({cache_file}){colorText.END}. Please wait ...")
            stockDict = AssetsManager.PKAssetsManager.loadStockData(stockDict={},configManager=PKMarketOpenCloseAnalyser.configManager,downloadOnly=False,defaultAnswer='Y',retrial=False,forceLoad=False,stockCodes=listStockCodes,isIntraday=False,forceRedownload=False)
            exists, cache_file = AssetsManager.PKAssetsManager.afterMarketStockDataExists(intraday=False)
            PKMarketOpenCloseAnalyser.configManager.period = savedPeriod
            PKMarketOpenCloseAnalyser.configManager.duration = savedDuration
            PKMarketOpenCloseAnalyser.configManager.setConfig(parser, default=True, showFileCreatedText=False)
            if not exists and (not stockDict or len(stockDict) <= 0):
                OutputControls().printOutput(f"  [+] {colorText.FAIL}{cache_file}{colorText.END} not found under {Archiver.get_user_data_dir()}/ !")
                OutputControls().printOutput(f"  [+] Please run {colorText.FAIL}pkscreener{colorText.END}{colorText.GREEN} -a Y -e -d{colorText.END} and then run this menu option again.")
                if not os.environ.get("PKSCREENER_ANALYSIS_SESSION_ID"):
                    OutputControls().takeUserInput("Press any key to continue...")
        try:
            if (not PKMarketOpenCloseAnalyser._cacheFileIsUsable(copyFilePath)
                    and exists
                    and PKMarketOpenCloseAnalyser._cacheFileIsUsable(srcFilePath)):
                shutil.copy(srcFilePath,copyFilePath)
            if exists:
                PKMarketOpenCloseAnalyser._saveSessionCache(cache_file)
        except: # pragma: no cover
            pass
        return exists, cache_file, stockDict
    
    def simulateMorningTrade(updatedCandleData):
        # 1. For each stock, remove the latest daily data for today from stock_data_<date>.pkl
        # 2. For each stock, only take the configManager.morninganalysiscandlenumber data rows
        #    and combine them as one candle - open for the earliest candle and close for the last candle,
        #    low and high will be the lowest and highest for in-between candles. Volume should be combined
        #    for all.
        # 3. For each stock, replace the row from #1 above with the candle data from #2 above.
        # 4. Run scan and find stocks under each (selected) scan category as if the scan was
        #    running in the morning. 
        # 5. Compare the stock prices from #4 with the removed row from #1 and show the diff.
        stockListFromMorningTrade = []
        morningIntraday_df = None
        return stockListFromMorningTrade, morningIntraday_df
    
    def getLatestDailyCandleData(daily_cache_file,stockDict=None):
        allDailyCandles = stockDict
        if allDailyCandles is not None and len(allDailyCandles) > 0:
            normalized = {}
            for symbol, candles in allDailyCandles.items():
                if isinstance(candles, pd.DataFrame):
                    normalized[symbol] = PKMarketOpenCloseAnalyser._dataFrameToSplit(candles)
                else:
                    normalized[symbol] = candles
            return PKMarketOpenCloseAnalyser._truncateDailyToDate(normalized, PKMarketOpenCloseAnalyser.getAnalysisDate())
        dailyDB = PKDailyStockDataDB(fileName=daily_cache_file)
        allDailyCandles = dailyDB.pickler.pickler.unpickle(fileName=dailyDB.pickler.fileName)
        # latestDailyCandle = {}
        # stocks = list(allDailyCandles.keys())
        # for stock in stocks:
        #     try:
        #         df = pd.DataFrame(data=[allDailyCandles[stock]["data"][-1]],
        #                       columns=allDailyCandles[stock]["columns"],
        #                       index=[allDailyCandles[stock]["index"][-1]])
        #         latestDailyCandle[stock] = df.to_dict("split")
        #     except: # pragma: no cover
        #         continue
        normalized = {}
        for symbol, candles in (allDailyCandles or {}).items():
            if isinstance(candles, pd.DataFrame):
                normalized[symbol] = PKMarketOpenCloseAnalyser._dataFrameToSplit(candles)
            else:
                normalized[symbol] = candles
        return PKMarketOpenCloseAnalyser._truncateDailyToDate(normalized, PKMarketOpenCloseAnalyser.getAnalysisDate())

    @staticmethod
    def _dataFrameToSplit(candles):
        if candles is None or not isinstance(candles, pd.DataFrame):
            return candles
        frame = candles.copy()
        frame.columns = [str(column).strip().lower() for column in frame.columns]
        return {
            "index": frame.index.tolist(),
            "columns": frame.columns.tolist(),
            "data": frame.to_numpy().tolist(),
        }

    @staticmethod
    def _normalizeIstTimestamp(timestamp):
        value = pd.Timestamp(timestamp)
        if value.tzinfo is None:
            return value.tz_localize("Asia/Kolkata")
        return value.tz_convert("Asia/Kolkata")
    
    @PKHalo(text='  [+] Simulating morning alert...', spinner='dots')
    def getIntradayCandleFromMorning(int_cache_file=None,candle1MinuteNumberSinceMarketStarted=0,sliceWindowDatetime=None,stockDictInt=None):
        if candle1MinuteNumberSinceMarketStarted <= 0:
            candle1MinuteNumberSinceMarketStarted = PKMarketOpenCloseAnalyser.configManager.morninganalysiscandlenumber
        morningIntradayCandle = None
        if stockDictInt is not None and len(stockDictInt) > 0:
            allDailyIntradayCandles = stockDictInt
        else:
            intradayDB = PKIntradayStockDataDB(fileName=int_cache_file)
            allDailyIntradayCandles = intradayDB.pickler.pickler.unpickle(fileName=intradayDB.pickler.fileName)
        normalizedIntradayCandles = {}
        for symbol, candles in (allDailyIntradayCandles or {}).items():
            if isinstance(candles, pd.DataFrame):
                frame = candles.copy()
                frame.columns = [str(column).strip().lower() for column in frame.columns]
                normalizedIntradayCandles[symbol] = {
                    "data": frame.to_numpy().tolist(),
                    "columns": frame.columns.tolist(),
                    "index": frame.index.tolist(),
                }
            elif isinstance(candles, dict) and "columns" in candles:
                normalized_entry = dict(candles)
                normalized_entry["columns"] = [
                    str(column).strip().lower() for column in candles["columns"]
                ]
                normalizedIntradayCandles[symbol] = normalized_entry
            else:
                normalizedIntradayCandles[symbol] = candles
        allDailyIntradayCandles = normalizedIntradayCandles
        PKMarketOpenCloseAnalyser.allIntradayCandles = allDailyIntradayCandles
        morningIntradayCandle = {}
        stocks = list(allDailyIntradayCandles.keys())
        numOfCandles = PKMarketOpenCloseAnalyser.configManager.morninganalysiscandlenumber
        duration = str(PKMarketOpenCloseAnalyser.configManager.morninganalysiscandleduration)
        duration_minutes = int(duration.lower().replace("m", "") or "1")
        numOfCandles = numOfCandles * duration_minutes
        for stock in stocks:
            try:
                # Let's get the saved data from the DB. Then we need to only
                # get those candles which are earlier than 9:57AM which is
                # the time when the morning alerts collect data for generating alerts
                # We'd then combine the data from 9:15 to 9:57 as a single candle of 
                # OHLCV and replace the last daily candle with this one candle to
                # simulate the scan outcome from morning.
                stock_candles = allDailyIntradayCandles[stock]
                df = pd.DataFrame(
                    data=stock_candles["data"],
                    columns=stock_candles["columns"],
                    index=stock_candles["index"],
                )
                normalized_columns = []
                for column in df.columns:
                    name = str(column).strip().lower()
                    if name == "adj close":
                        name = "adj close"
                    normalized_columns.append(name)
                df.columns = normalized_columns
                df.index = pd.to_datetime(df.index)
                if df.index.tz is None:
                    df.index = df.index.tz_localize("Asia/Kolkata")
                else:
                    df.index = df.index.tz_convert("Asia/Kolkata")
                if PKMarketOpenCloseAnalyser.getAnalysisDate():
                    trading_date = pd.Timestamp(PKMarketOpenCloseAnalyser.getAnalysisDate()).date()
                else:
                    trading_date = PKDateUtilities.tradingDate()
                    trading_date = trading_date.date() if hasattr(trading_date, "date") else trading_date
                trading_rows = df[df.index.date == trading_date]
                if len(trading_rows) == 0:
                    trading_date = df.index.max().date()
                    trading_rows = df[df.index.date == trading_date]
                df = trading_rows
                market_open = pd.Timestamp(
                    f"{trading_date} {MarketHours().openHour:02}:{MarketHours().openMinute:02}",
                    tz="Asia/Kolkata",
                )
                if sliceWindowDatetime is not None:
                    alert_time = pd.Timestamp(sliceWindowDatetime)
                    if alert_time.tzinfo is None:
                        alert_time = alert_time.tz_localize("Asia/Kolkata")
                    else:
                        alert_time = alert_time.tz_convert("Asia/Kolkata")
                else:
                    alert_time = market_open + pd.Timedelta(
                        minutes=candle1MinuteNumberSinceMarketStarted
                    )
                df = df[(df.index >= market_open) & (df.index <= alert_time)]
                if sliceWindowDatetime is None:
                    df = df.head(numOfCandles)
                with pd.option_context('mode.chained_assignment', None):
                    df.dropna(axis=0, how="all", inplace=True)
                if df is not None and len(df) > 0:
                    close = PKMarketOpenCloseAnalyser.getMorningClose(df)
                    adjClose = df["adj close"].iloc[-1] if "adj close" in df.columns else close
                    combinedCandle = {"open":PKMarketOpenCloseAnalyser.getMorningOpen(df), "high":max(df["high"]), 
                                    "low":min(df["low"]),"close":close,
                                    "adj close":adjClose,"volume":sum(df["volume"])}
                    tradingDate = df.index[-1]
                    timestamp = tradingDate.to_pydatetime().replace(tzinfo=None)
                    df = pd.DataFrame([combinedCandle], columns=df.columns, index=[timestamp])
                    morningIntradayCandle[stock] = df.to_dict("split")
            except KeyboardInterrupt: # pragma: no cover
                raise KeyboardInterrupt
            except Exception as e: # pragma: no cover
                default_logger().debug(f"{stock}:{e}")
                continue
        return morningIntradayCandle

    def getMorningOpen(df):
        try:
            open = df["open"].iloc[0]
        except KeyError: # pragma: no cover
            open = df["open"][df.index.values[0]]
        index = 0
        while np.isnan(open) and index < len(df):
            try:
                open = df["open"][index + 1]
            except KeyError: # pragma: no cover
                open = df["open"][df.index.values[index + 1]]
            index += 1
        return open
    
    def getMorningClose(df):
        try:
            close = df["close"].iloc[-1]
        except KeyError: # pragma: no cover
            close = df["close"][df.index.values[-1]]
        index = len(df)
        while np.isnan(close) and index >= 0:
            try:
                close = df["close"][index - 1]
            except KeyError: # pragma: no cover
                close = df["close"][df.index.values[index - 1]]
            index -= 1
        return close
    
    @PKHalo(text='  [+] Updating candles...', spinner='dots')
    def combineDailyStockDataWithMorningSimulation(allDailyCandles,morningIntradayCandle):
        mutableAllDailyCandles = copy.deepcopy(allDailyCandles)
        stocks = list(mutableAllDailyCandles.keys())
        intradayStocks = list(morningIntradayCandle.keys())
        priceDict = {}
        listPriceDict = []
        for stock in stocks:
            try:
                priceDict = {}
                if stock in intradayStocks:
                    daily_candle = mutableAllDailyCandles[stock]
                    if not daily_candle.get("data") or not daily_candle.get("index"):
                        raise ValueError("daily candle is empty")
                    morning_cols = [str(c).strip().lower() for c in morningIntradayCandle[stock].get("columns", [])]
                    morning_row_raw = morningIntradayCandle[stock]["data"][0]
                    morning_by_col = dict(zip(morning_cols, morning_row_raw))
                    daily_cols = [str(c).strip().lower() for c in daily_candle.get("columns", [])]
                    daily_close_idx = daily_cols.index("close") if "close" in daily_cols else 3
                    morningPrice = round(float(morning_by_col.get("close", morning_row_raw[3])), 2)
                    closePrice = round(float(daily_candle["data"][-1][daily_close_idx]), 2)
                    if not pd.notna(closePrice) or not pd.notna(morningPrice):
                        raise ValueError("daily or morning close is unavailable")
                    morning_index = morningIntradayCandle[stock].get("index")
                    if not morning_index:
                        raise ValueError("morning candle timestamp is unavailable")
                    morning_index_value = PKMarketOpenCloseAnalyser._normalizeIstTimestamp(
                        morning_index[-1]
                    )
                    morning_date = morning_index_value.date()
                    priceDict["Stock"] = stock
                    priceDict["Morning"] = morningPrice
                    priceDict["EoD"] = closePrice
                    listPriceDict.append(priceDict)
                    # We basically need to replace today's candle with a single candle that has data from market open to the time
                    # when we are taking as reference point in the morning. This is how it would have looked when running the scan 
                    # in the morning hours.
                    daily_index = [
                        PKMarketOpenCloseAnalyser._normalizeIstTimestamp(index)
                        for index in daily_candle["index"]
                    ]
                    if len(daily_index) == 0 or daily_index[-1].date() != morning_date:
                        raise ValueError(
                            f"latest daily candle date {daily_index[-1].date() if len(daily_index) else 'missing'} "
                            f"does not match morning intraday date {morning_date}"
                        )
                    if daily_cols:
                        aligned_morning_row = [
                            morning_by_col.get(
                                col,
                                morning_by_col.get("close") if col == "adj close" else daily_candle["data"][-1][idx],
                            )
                            for idx, col in enumerate(daily_cols)
                        ]
                    else:
                        aligned_morning_row = morning_row_raw
                    daily_candle["data"] = daily_candle["data"][:-1] + [aligned_morning_row]
                    original_daily_indexes = daily_candle["index"]
                    original_morning_indexes = morningIntradayCandle[stock]["index"]
                    all_string_indexes = all(
                        isinstance(index, str) for index in original_daily_indexes
                    ) and all(isinstance(index, str) for index in original_morning_indexes)
                    naive_string_indexes = all_string_indexes and all(
                        pd.Timestamp(index).tzinfo is None
                        for index in original_daily_indexes + original_morning_indexes
                    )
                    if naive_string_indexes:
                        daily_candle["index"] = (
                            original_daily_indexes[:-1] + original_morning_indexes
                        )
                    else:
                        daily_candle["index"] = daily_index[:-1] + [
                            PKMarketOpenCloseAnalyser._normalizeIstTimestamp(index)
                            for index in original_morning_indexes
                        ]
                else:
                    # We should ideally have all stocks from intraday and eod matching,
                    # but for whatever reason, if we don't have the stock, we should skip those
                    # stocks from analysis
                    del mutableAllDailyCandles[stock]
            except Exception as exc:
                del mutableAllDailyCandles[stock]
                default_logger().debug(
                    f"Excluded {stock} from morning-v-close simulation: {exc}"
                )
                if 'PKDevTools_Default_Log_Level' in os.environ.keys():
                    intradayChange = colorText.miniTabulator().tabulate(
                                        pd.DataFrame(listPriceDict),
                                        headers="keys",
                                        tablefmt=colorText.No_Pad_GridFormat,
                                        showindex=False
                                    ).encode("utf-8").decode(STD_ENCODING)
                    # default_logger().debug(intradayChange)
                continue
        return mutableAllDailyCandles

    def runScanForStocksFromMorningTrade(stockListFromMorningTrade,dailyCandleData):
        latest_daily_df = None
        return latest_daily_df

    def diffMorningCandleDataWithLatestDailyCandleData(screen_df,save_df, updatedCandleData, allDailyCandles,runOptionName=None,filteredListOfStocks=[]):
        save_df = save_df.copy()
        screen_df = screen_df.copy()
        if "Stock" not in save_df.columns:
            save_df.reset_index(inplace=True)
        if "Stock" not in screen_df.columns:
            screen_df.reset_index(inplace=True)
        save_df.drop("index", axis=1, inplace=True, errors="ignore")
        screen_df.drop("index", axis=1, inplace=True, errors="ignore")

        def canonical_symbol(value):
            symbol = str(value).strip().upper()
            for prefix in ("NSE%3A", "NSE:", "NSE-", "NSE"):
                if symbol.startswith(prefix):
                    symbol = symbol[len(prefix):]
                    break
            symbol = symbol.split(":")[0].split("-")[0].strip()
            return symbol

        def key_map(values):
            mapped = {}
            for key in values:
                mapped.setdefault(canonical_symbol(key), key)
            return mapped

        daily_key_map = key_map(allDailyCandles or {})
        intraday_key_map = key_map(PKMarketOpenCloseAnalyser.allIntradayCandles or {})
        updated_key_map = key_map(updatedCandleData or {})

        trading_date = PKDateUtilities.tradingDate()
        trading_date = trading_date.date() if hasattr(trading_date, "date") else trading_date
        # Timedelta (not string formatting) so e.g. 15 + 50 minutes rolls into the next hour.
        default_alert_time = pd.Timestamp(
            f"{trading_date} {MarketHours().openHour:02}:{MarketHours().openMinute:02}",
            tz="Asia/Kolkata",
        ) + pd.Timedelta(
            minutes=int(PKMarketOpenCloseAnalyser.configManager.morninganalysiscandlenumber)
        )

        filtered_stocks = [canonical_symbol(stock) for stock in filteredListOfStocks]
        if "Stock" not in save_df.columns:
            raise ValueError("Scan result rows do not contain a Stock column")
        save_df["_AnalysisSymbol"] = save_df["Stock"].apply(canonical_symbol)
        save_df = save_df[
            save_df["_AnalysisSymbol"].isin(filtered_stocks)
        ].copy()
        # Only stocks that actually appear in the scan results are analysed, in scan
        # order. The remaining filtered stocks were simply not selected by the scan.
        scanned_stocks = [
            stock for stock in dict.fromkeys(save_df["_AnalysisSymbol"])
            if stock in set(filtered_stocks)
        ]
        screen_df = screen_df.assign(
            _AnalysisSymbol=screen_df["Stock"].apply(canonical_symbol)
        )
        # Same row order as the save results so downstream code that pairs the two
        # frames by position (analysisFinalResults) labels every row correctly.
        screen_rows = [
            screen_df[screen_df["_AnalysisSymbol"] == stock] for stock in scanned_stocks
        ]
        screen_df = pd.concat(screen_rows, axis=0) if screen_rows else screen_df.iloc[0:0]
        default_logger().debug(
            f"Morning-v-close analysis for {len(scanned_stocks)} scanned stocks "
            f"(of {len(filtered_stocks)} in the simulated universe)"
        )

        results = []
        intraday_candles = PKMarketOpenCloseAnalyser.allIntradayCandles or {}
        for stock in scanned_stocks:
            save_row = save_df[save_df["_AnalysisSymbol"] == stock]
            daily_key = daily_key_map.get(stock)
            intraday_key = intraday_key_map.get(stock)
            updated_key = updated_key_map.get(stock)
            if save_row.empty:
                continue
            if daily_key is None:
                default_logger().debug(
                    f"Excluded {stock}: removed before final report "
                    "(missing from or rejected by morning-v-close simulation)"
                )
                continue
            try:
                daily = allDailyCandles[daily_key]
                daily_indexes = daily.get("index", [])
                daily_eod_valid = False
                if daily_indexes:
                    try:
                        daily_latest = PKMarketOpenCloseAnalyser._normalizeIstTimestamp(
                            daily_indexes[-1]
                        )
                        if pd.isna(daily_latest):
                            daily_eod_valid = True
                        else:
                            daily_eod_valid = (
                                daily_latest.hour == 0
                                and daily_latest.minute == 0
                            )
                    except (TypeError, ValueError):
                        daily_eod_valid = True
                eod_ltp = None
                if daily_eod_valid:
                    daily_cols = [str(c).strip().lower() for c in daily.get("columns", [])]
                    daily_close_idx = daily_cols.index("close") if "close" in daily_cols else 3
                    eod_ltp = float(daily["data"][-1][daily_close_idx])
                elif intraday_key is not None:
                    intraday = intraday_candles[intraday_key]
                    intraday_df = pd.DataFrame(
                        data=intraday["data"],
                        columns=intraday["columns"],
                        index=intraday["index"],
                    )
                    intraday_df.columns = [
                        str(column).strip().lower() for column in intraday_df.columns
                    ]
                    intraday_df.index = pd.to_datetime(intraday_df.index)
                    if intraday_df.index.tz is None:
                        intraday_df.index = intraday_df.index.tz_localize("Asia/Kolkata")
                    else:
                        intraday_df.index = intraday_df.index.tz_convert("Asia/Kolkata")
                    if not intraday_df.empty:
                        eod_ltp = float(intraday_df["close"].iloc[-1])
                if eod_ltp is None:
                    raise ValueError("daily close and intraday fallback close unavailable")

                morning_ltp = None
                alert_time = default_alert_time
                if updatedCandleData and updated_key is not None:
                    morning = updatedCandleData[updated_key]
                    morning_cols = [str(c).strip().lower() for c in morning.get("columns", [])]
                    morning_close_idx = morning_cols.index("close") if "close" in morning_cols else 3
                    if morning.get("data") and len(morning["data"][-1]) > morning_close_idx:
                        morning_ltp = float(morning["data"][-1][morning_close_idx])
                    if morning.get("index") and morning["index"][-1] is not None:
                        alert_time = pd.to_datetime(morning["index"][-1])
                        if alert_time.tzinfo is None:
                            alert_time = alert_time.tz_localize("Asia/Kolkata")
                        else:
                            alert_time = alert_time.tz_convert("Asia/Kolkata")
                if morning_ltp is None or not pd.notna(morning_ltp):
                    default_logger().debug(
                        f"Excluded {stock}: morning alert candle/price unavailable"
                    )
                    continue

                day_high = None
                day_high_time = None
                market_close_time = None
                if intraday_key is not None:
                    intraday = intraday_candles[intraday_key]
                    df = pd.DataFrame(
                        data=intraday["data"],
                        columns=intraday["columns"],
                        index=intraday["index"],
                    )
                    df.columns = [
                        str(column).strip().lower() for column in df.columns
                    ]
                    df.index = pd.to_datetime(df.index)
                    if df.index.tz is None:
                        df.index = df.index.tz_localize("Asia/Kolkata")
                    else:
                        df.index = df.index.tz_convert("Asia/Kolkata")
                    # alert_time is the label of the last morning candle, which closes at
                    # alert_time + 1 candle. Only candles strictly after it trade after the
                    # alert; including it would credit pre-alert prices as achievable outcome.
                    post_alert = df[df.index > alert_time]
                    if not post_alert.empty:
                        day_high = float(post_alert["high"].max())
                        day_high_time = post_alert["high"].idxmax()
                    if not df.empty:
                        market_close_time = df.index[-1]
                if day_high is None or not pd.notna(day_high):
                    # No candle after the alert: the daily high would include pre-alert
                    # prices, so the best honest outcome is the larger of alert and EoD price.
                    day_high = max(morning_ltp, eod_ltp)
                    day_high_time = None

                if day_high >= eod_ltp:
                    sqr_off_ltp = day_high
                    sqr_off_time = day_high_time
                else:
                    sqr_off_ltp = eod_ltp
                    sqr_off_time = market_close_time
                    if sqr_off_time is None:
                        daily_index = pd.to_datetime(daily.get("index", []))
                        sqr_off_time = daily_index[-1] if len(daily_index) else None

                if not pd.notna(morning_ltp) or not pd.notna(day_high) or not pd.notna(eod_ltp):
                    raise ValueError("required alert/high/EOD prices are unavailable")

                high_worked, eod_worked, outcome = PKMarketOpenCloseAnalyser.classifyOutcome(
                    morning_ltp, day_high, eod_ltp)
                results.append({
                    "Stock": stock,
                    "LTP@Alert": round(morning_ltp, 2),
                    "AlertTime": alert_time.strftime("%H:%M"),
                    "Outcome": outcome,
                    "HighWorked": "Y" if high_worked else "N",
                    "EoDWorked": "Y" if eod_worked else "N",
                    "SqrOff": sqr_off_time.strftime("%H:%M") if sqr_off_time is not None else "N/A",
                    "SqrOffLTP": round(sqr_off_ltp, 2),
                    "SqrOffDiff": round(sqr_off_ltp - morning_ltp, 2),
                    "DayHighTime": day_high_time.strftime("%H:%M") if day_high_time is not None else "N/A",
                    "DayHigh": round(day_high, 2),
                    "DayHighDiff": round(day_high - morning_ltp, 2),
                    "DayHighReturnPct": round(100 * (day_high - morning_ltp) / morning_ltp, 2) if morning_ltp else "",
                    "EoDLTP": round(eod_ltp, 2),
                    "EoDDiff": round(eod_ltp - morning_ltp, 2),
                    "EoDReturnPct": round(100 * (eod_ltp - morning_ltp) / morning_ltp, 2) if morning_ltp else "",
                })
            except Exception as exc:
                default_logger().warning(
                    f"Excluded {stock}: unable to calculate reliable morning/high/EOD outcome: {exc}"
                )

        if not results:
            raise ValueError("No stocks had reliable morning/high/EOD analysis data")

        analysis_df = pd.DataFrame(results).set_index("Stock")
        alert_total = analysis_df["LTP@Alert"].sum()
        high_diff_total = analysis_df["DayHighDiff"].sum()
        eod_diff_total = analysis_df["EoDDiff"].sum()
        basket = pd.Series("", index=analysis_df.columns)
        basket["LTP@Alert"] = round(alert_total, 2)
        basket["DayHigh"] = round(analysis_df["DayHigh"].sum(), 2)
        basket["DayHighDiff"] = round(high_diff_total, 2)
        basket["DayHighReturnPct"] = round(100 * high_diff_total / alert_total, 2) if alert_total else ""
        basket["SqrOffLTP"] = round(analysis_df["SqrOffLTP"].sum(), 2)
        basket["SqrOffDiff"] = round(analysis_df["SqrOffDiff"].sum(), 2)
        basket["SqrOff"] = ""
        basket["EoDLTP"] = round(analysis_df["EoDLTP"].sum(), 2)
        basket["EoDDiff"] = round(eod_diff_total, 2)
        basket["EoDReturnPct"] = round(100 * eod_diff_total / alert_total, 2) if alert_total else ""
        basket["AlertTime"] = f"{len(analysis_df)} stocks"
        stocks_only = analysis_df.drop(index="BASKET", errors="ignore")
        n_high = int((stocks_only["HighWorked"] == "Y").sum())
        n_eod = int((stocks_only["EoDWorked"] == "Y").sum())
        n_total = len(stocks_only)
        basket["HighWorked"] = n_high  # number of alerts whose day high exceeded the alert price
        basket["EoDWorked"] = n_eod    # number of alerts that closed above the alert price
        basket["Outcome"] = f"{n_eod}/{n_total} worked"
        basket["DayHighTime"] = ""
        basket["Pattern"] = runOptionName if runOptionName is not None else ""
        analysis_df.loc["BASKET"] = basket

        analysis_columns = [
            "LTP@Alert", "AlertTime", "Outcome", "HighWorked", "EoDWorked", "SqrOff", "SqrOffLTP", "SqrOffDiff",
            "DayHighTime", "DayHigh", "DayHighDiff", "DayHighReturnPct", "EoDLTP", "EoDDiff", "EoDReturnPct",
        ]
        base_save = save_df.drop(columns=["_AnalysisSymbol"], errors="ignore").set_index("Stock").copy()
        if "LTP" in base_save.columns and "EoDLTP" in base_save.columns:
            base_save.drop(columns=["EoDLTP"], inplace=True)
        if "LTP" in base_save.columns:
            base_save.rename(columns={"LTP": "EoDLTP"}, inplace=True)
        elif "EoDLTP" not in base_save.columns:
            base_save["EoDLTP"] = ""
        base_save.drop(
            [
                column for column in analysis_columns
                if column != "EoDLTP" and column in base_save.columns
            ],
            axis=1,
            inplace=True,
        )
        base_save["EoDLTP"] = base_save.index.map(
            analysis_df["EoDLTP"].drop(index="BASKET", errors="ignore").to_dict()
        )
        output_save = base_save.join(
            analysis_df.drop(index="BASKET", errors="ignore").drop(
                columns=["EoDLTP"], errors="ignore"
            ),
            how="inner",
        )
        basket_row = analysis_df.loc["BASKET"].to_dict()
        output_save.loc["BASKET"] = ""
        for column, value in basket_row.items():
            if column in output_save.columns:
                output_save.loc["BASKET", column] = value
        if "BASKET" in output_save.index:
            basket_save = output_save.loc[["BASKET"]].copy()
            output_save = pd.concat(
                [output_save.drop(index="BASKET"), basket_save],
                axis=0,
            )

        valid_stocks = [
            stock for stock in scanned_stocks
            if stock in analysis_df.index
        ]
        # Exact symbol match: substring matching let "BAJAJ" claim "BAJAJFINSV" rows.
        output_screen = screen_df[
            screen_df["_AnalysisSymbol"].isin(valid_stocks)
        ].copy()
        if "LTP" in output_screen.columns and "EoDLTP" in output_screen.columns:
            output_screen.drop(columns=["EoDLTP"], inplace=True)
        if "LTP" in output_screen.columns:
            output_screen.rename(columns={"LTP": "EoDLTP"}, inplace=True)
        elif "EoDLTP" not in output_screen.columns:
            output_screen["EoDLTP"] = ""
        for column in analysis_columns:
            output_screen[column] = ""
        for index, screen_row in output_screen.iterrows():
            stock_match = screen_row["_AnalysisSymbol"]
            if stock_match not in analysis_df.index:
                continue
            for column in analysis_columns:
                output_screen.at[index, column] = analysis_df.at[stock_match, column]
        output_screen.drop(columns=["_AnalysisSymbol"], inplace=True, errors="ignore")
        output_screen.loc["BASKET"] = ""
        for column, value in basket_row.items():
            if column in output_screen.columns:
                output_screen.loc["BASKET", column] = value
        if "BASKET" in output_screen.index:
            basket_screen = output_screen.loc[["BASKET"]].copy()
            output_screen = pd.concat(
                [output_screen.drop(index="BASKET"), basket_screen],
                axis=0,
            )
        return output_save, output_screen
