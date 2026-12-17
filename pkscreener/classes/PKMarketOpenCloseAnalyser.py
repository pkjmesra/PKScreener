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
    
    def getStockDataForSimulation(sliceWindowDatetime=None,listStockCodes=[]):
        int_exists, int_cache_file, stockDictInt = PKMarketOpenCloseAnalyser.ensureIntradayStockDataExists(listStockCodes=listStockCodes)
        daily_exists, daily_cache_file, stockDict = PKMarketOpenCloseAnalyser.ensureDailyStockDataExists(listStockCodes=listStockCodes)
        updatedCandleData = PKMarketOpenCloseAnalyser.updatedCandleData
        allDailyCandles = PKMarketOpenCloseAnalyser.allDailyCandles
        if updatedCandleData is not None and len(updatedCandleData) < 1:
            updatedCandleData = None
        if allDailyCandles is not None and len(allDailyCandles) < 1:
            allDailyCandles = None
        if  ((int_exists or len(stockDictInt) > 0) and (daily_exists or len(stockDict) > 0)) and (updatedCandleData is None or allDailyCandles is None):
            allDailyCandles = PKMarketOpenCloseAnalyser.getLatestDailyCandleData(daily_cache_file,stockDict)
            morningIntradayCandle = PKMarketOpenCloseAnalyser.getIntradayCandleFromMorning(int_cache_file,sliceWindowDatetime=sliceWindowDatetime,stockDictInt=stockDictInt)
            updatedCandleData = PKMarketOpenCloseAnalyser.combineDailyStockDataWithMorningSimulation(allDailyCandles,morningIntradayCandle)
            PKMarketOpenCloseAnalyser.updatedCandleData = updatedCandleData
            PKMarketOpenCloseAnalyser.allDailyCandles = allDailyCandles
            AssetsManager.PKAssetsManager.saveStockData(updatedCandleData,PKMarketOpenCloseAnalyser.configManager,1,False,False, True)
        return updatedCandleData, allDailyCandles

    @PKHalo(text='  [+] Running final analysis...', spinner='dots')
    def runOpenCloseAnalysis(updatedCandleData,allDailyCandles,screen_df,save_df,runOptionName=None,filteredListOfStocks=[]):
        # stockListFromMorningTrade,morningIntraday_df = PKMarketOpenCloseAnalyser.simulateMorningTrade(updatedCandleData)
        # latest_daily_df = PKMarketOpenCloseAnalyser.runScanForStocksFromMorningTrade(stockListFromMorningTrade,allDailyCandles)
        try:
            shouldSuppress = not OutputControls().enableMultipleLineOutput
            with SuppressOutput(suppress_stderr=shouldSuppress, suppress_stdout=shouldSuppress):
                save_df, screen_df = PKMarketOpenCloseAnalyser.diffMorningCandleDataWithLatestDailyCandleData(screen_df,save_df, updatedCandleData, allDailyCandles,runOptionName=runOptionName,filteredListOfStocks=filteredListOfStocks)
        except Exception as exc:
            default_logger().error(
                "Morning vs close analysis failed; no partial/zeroed outcome "
                f"was reported: {exc}",
                exc_info=True,
            )
            raise
        AssetsManager.PKAssetsManager.saveStockData(allDailyCandles,PKMarketOpenCloseAnalyser.configManager,1,False,False, True)
        return save_df, screen_df

    @PKHalo(text='  [+] Getting intraday data...', spinner='dots')
    def ensureIntradayStockDataExists(listStockCodes=[]):
        # Ensure that the intraday_stock_data_<date>.pkl file exists
        exists, cache_file = AssetsManager.PKAssetsManager.afterMarketStockDataExists(intraday=True)
        copyFilePath = os.path.join(Archiver.get_user_data_dir(), f"copy_{cache_file}")
        srcFilePath = os.path.join(Archiver.get_user_data_dir(), cache_file)
        srcFileSize = os.stat(srcFilePath).st_size if os.path.exists(srcFilePath) else 0
        stockDict = None
        if exists and srcFileSize < 1024*1024*40:
             # File less than 30MB ? Must have been corrupted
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
            OutputControls().printOutput(f"  [+] {colorText.FAIL}{cache_file}{colorText.END} not found under {Archiver.get_user_data_dir()} !")
            OutputControls().printOutput(f"  [+] {colorText.GREEN}Trying to download {cache_file}{colorText.END}. Please wait ...")
            if os.path.exists(copyFilePath) and not isTrading:
                copyFileSize = os.stat(copyFilePath).st_size if os.path.exists(copyFilePath) else 0
                if copyFileSize >= 1024*1024*40:
                    shutil.copy(copyFilePath,srcFilePath) # copy is the saved source of truth
                    PKMarketOpenCloseAnalyser.configManager.period = savedPeriod
                    PKMarketOpenCloseAnalyser.configManager.duration = savedDuration
                    PKMarketOpenCloseAnalyser.configManager.setConfig(parser, default=True, showFileCreatedText=False)
                    return True, cache_file, stockDict
            stockDict = AssetsManager.PKAssetsManager.loadStockData(stockDict={},configManager=PKMarketOpenCloseAnalyser.configManager,downloadOnly=False,defaultAnswer='Y',retrial=False,forceLoad=False,stockCodes=listStockCodes,isIntraday=True)
            exists, cache_file = AssetsManager.PKAssetsManager.afterMarketStockDataExists(intraday=True)
            PKMarketOpenCloseAnalyser.configManager.period = savedPeriod
            PKMarketOpenCloseAnalyser.configManager.duration = savedDuration
            PKMarketOpenCloseAnalyser.configManager.setConfig(parser, default=True, showFileCreatedText=False)
            if not exists and len(stockDict) <= 0:
                OutputControls().printOutput(f"  [+] {colorText.FAIL}{cache_file}{colorText.END} not found under {Archiver.get_user_data_dir()}/ !")
                OutputControls().printOutput(f"  [+] Please run {colorText.FAIL}pkscreener{colorText.END}{colorText.GREEN} -a Y -e -d -i 1m{colorText.END} and then run this menu option again.")
                OutputControls().takeUserInput("Press any key to continue...")
        try:
            if os.path.exists(copyFilePath) and exists:
                shutil.copy(copyFilePath,srcFilePath) # copy is the saved source of truth
            if not os.path.exists(copyFilePath) and exists: # Let's make a copy of the original one
                shutil.copy(srcFilePath,copyFilePath)
        except: # pragma: no cover
            pass
        return exists, cache_file, stockDict

    @PKHalo(text='  [+] Getting daily data...', spinner='dots')
    def ensureDailyStockDataExists(listStockCodes=[]):
        # Ensure that the stock_data_<date>.pkl file exists
        exists, cache_file = AssetsManager.PKAssetsManager.afterMarketStockDataExists(intraday=False)
        copyFilePath = os.path.join(Archiver.get_user_data_dir(), f"copy_{cache_file}")
        srcFilePath = os.path.join(Archiver.get_user_data_dir(), cache_file)
        srcFileSize = os.stat(srcFilePath).st_size if os.path.exists(srcFilePath) else 0
        stockDict = None
        if exists and srcFileSize < 1024*1024*40:
             # File less than 30MB ? Must have been corrupted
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
            OutputControls().printOutput(f"  [+] {colorText.FAIL}{cache_file}{colorText.END} not found under {Archiver.get_user_data_dir()} !")
        # We should download a fresh copy anyways because we may have altered the existing copy in
        # the previous run. -- !!!! Not required if we saved at the end of last operation !!!!
            OutputControls().printOutput(f"  [+] {colorText.GREEN}Trying to download {cache_file}{colorText.END}. Please wait ...")
            if os.path.exists(copyFilePath) and not isTrading:
                copyFileSize = os.stat(copyFilePath).st_size if os.path.exists(copyFilePath) else 0
                if copyFileSize >= 1024*1024*40:
                    shutil.copy(copyFilePath,srcFilePath) # copy is the saved source of truth
                    PKMarketOpenCloseAnalyser.configManager.period = savedPeriod
                    PKMarketOpenCloseAnalyser.configManager.duration = savedDuration
                    PKMarketOpenCloseAnalyser.configManager.setConfig(parser, default=True, showFileCreatedText=False)
                    return True, cache_file, stockDict
            stockDict = AssetsManager.PKAssetsManager.loadStockData(stockDict={},configManager=PKMarketOpenCloseAnalyser.configManager,downloadOnly=False,defaultAnswer='Y',retrial=False,forceLoad=False,stockCodes=listStockCodes,isIntraday=False,forceRedownload=True)
            exists, cache_file = AssetsManager.PKAssetsManager.afterMarketStockDataExists(intraday=False)
            PKMarketOpenCloseAnalyser.configManager.period = savedPeriod
            PKMarketOpenCloseAnalyser.configManager.duration = savedDuration
            PKMarketOpenCloseAnalyser.configManager.setConfig(parser, default=True, showFileCreatedText=False)
            if not exists and len(stockDict) <= 0:
                OutputControls().printOutput(f"  [+] {colorText.FAIL}{cache_file}{colorText.END} not found under {Archiver.get_user_data_dir()}/ !")
                OutputControls().printOutput(f"  [+] Please run {colorText.FAIL}pkscreener{colorText.END}{colorText.GREEN} -a Y -e -d{colorText.END} and then run this menu option again.")
                OutputControls().takeUserInput("Press any key to continue...")
        try:
            if os.path.exists(copyFilePath) and exists:
                shutil.copy(copyFilePath,srcFilePath) # copy is the saved source of truth
            if not os.path.exists(copyFilePath) and exists: # Let's make a copy of the original one
                shutil.copy(srcFilePath,copyFilePath)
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
        allDailyCandles = None
        if stockDict is not None and len(stockDict) > 0:
            return stockDict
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
        return allDailyCandles
    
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
                df.index = pd.to_datetime(df.index)
                if df.index.tz is None:
                    df.index = df.index.tz_localize("Asia/Kolkata")
                else:
                    df.index = df.index.tz_convert("Asia/Kolkata")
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
                    adjClose = df["Adj Close"][-1] if "Adj Close" in df.columns else close
                    combinedCandle = {"open":PKMarketOpenCloseAnalyser.getMorningOpen(df), "high":max(df["high"]), 
                                    "low":min(df["low"]),"close":close,
                                    "Adj Close":adjClose,"volume":sum(df["volume"])}
                    tradingDate = df.index[-1]
                    timestamp = tradingDate.to_pydatetime().replace(tzinfo=None)
                    df = pd.DataFrame([combinedCandle], columns=df.columns, index=[timestamp])
                    morningIntradayCandle[stock] = df.to_dict("split")
            except KeyboardInterrupt: # pragma: no cover
                raise KeyboardInterrupt
            except Exception as e: # pragma: no cover
                OutputControls().printOutput(f"{stock}:    {e}")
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
                    morningPrice = round(morningIntradayCandle[stock]["data"][0][3],2)
                    closePrice = round(daily_candle["data"][-1][3],2)
                    if not pd.notna(closePrice) or not pd.notna(morningPrice):
                        raise ValueError("daily or morning close is unavailable")
                    morning_index = morningIntradayCandle[stock].get("index")
                    if not morning_index:
                        raise ValueError("morning candle timestamp is unavailable")
                    morning_index_value = pd.to_datetime(morning_index[-1])
                    morning_date = (
                        morning_index_value.tz_convert("Asia/Kolkata").date()
                        if morning_index_value.tzinfo is not None
                        else morning_index_value.date()
                    )
                    priceDict["Stock"] = stock
                    priceDict["Morning"] = morningPrice
                    priceDict["EoD"] = closePrice
                    listPriceDict.append(priceDict)
                    # We basically need to replace today's candle with a single candle that has data from market open to the time
                    # when we are taking as reference point in the morning. This is how it would have looked when running the scan 
                    # in the morning hours.
                    daily_index = pd.to_datetime(daily_candle["index"], utc=True)
                    if len(daily_index) == 0 or daily_index[-1].date() != morning_date:
                        raise ValueError(
                            f"latest daily candle date {daily_index[-1].date() if len(daily_index) else 'missing'} "
                            f"does not match morning intraday date {morning_date}"
                        )
                    daily_candle["data"] = daily_candle["data"][:-1] + [morningIntradayCandle[stock]["data"][0]]
                    daily_candle["index"] = daily_candle["index"][:-1] + morningIntradayCandle[stock]["index"]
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
                    default_logger().debug(intradayChange)
                continue
        return mutableAllDailyCandles

    def runScanForStocksFromMorningTrade(stockListFromMorningTrade,dailyCandleData):
        latest_daily_df = None
        return latest_daily_df

    def diffMorningCandleDataWithLatestDailyCandleData(screen_df,save_df, updatedCandleData, allDailyCandles,runOptionName=None,filteredListOfStocks=[]):
        save_df = save_df.copy()
        screen_df = screen_df.copy()
        save_df.reset_index(drop=True, inplace=True)
        screen_df.reset_index(drop=True, inplace=True)
        save_df.drop("index", axis=1, inplace=True, errors="ignore")
        screen_df.drop("index", axis=1, inplace=True, errors="ignore")

        trading_date = PKDateUtilities.tradingDate()
        trading_date = trading_date.date() if hasattr(trading_date, "date") else trading_date
        default_alert_time = pd.Timestamp(
            f"{trading_date} {MarketHours().openHour:02}:"
            f"{MarketHours().openMinute + PKMarketOpenCloseAnalyser.configManager.morninganalysiscandlenumber:02}",
            tz="Asia/Kolkata",
        )

        filtered_stocks = [str(stock) for stock in filteredListOfStocks]
        save_df = save_df[save_df["Stock"].astype(str).isin(filtered_stocks)].copy()
        screen_rows = []
        for stock in filtered_stocks:
            matches = screen_df[
                screen_df["Stock"].astype(str).str.contains(
                    rf"NSE%3A{stock}(?:$|[^A-Za-z0-9])", regex=True
                )
            ]
            screen_rows.append(matches)
        screen_df = pd.concat(screen_rows, axis=0) if screen_rows else screen_df.iloc[0:0]

        results = []
        intraday_candles = PKMarketOpenCloseAnalyser.allIntradayCandles or {}
        for stock in filtered_stocks:
            save_row = save_df[save_df["Stock"].astype(str) == stock]
            if save_row.empty or stock not in allDailyCandles:
                default_logger().warning(f"Excluded {stock}: scan row or daily candles unavailable")
                continue
            try:
                daily = allDailyCandles[stock]
                eod_ltp = float(daily["data"][-1][3])

                morning_ltp = None
                alert_time = default_alert_time
                if updatedCandleData and stock in updatedCandleData:
                    morning = updatedCandleData[stock]
                    if morning.get("data") and len(morning["data"][-1]) > 3:
                        morning_ltp = float(morning["data"][-1][3])
                    if morning.get("index") and morning["index"][-1] is not None:
                        alert_time = pd.to_datetime(morning["index"][-1])
                        if alert_time.tzinfo is None:
                            alert_time = alert_time.tz_localize("Asia/Kolkata")
                        else:
                            alert_time = alert_time.tz_convert("Asia/Kolkata")
                if morning_ltp is None or not pd.notna(morning_ltp):
                    morning_ltp = float(save_row["LTP"].iloc[0])

                day_high = None
                day_high_time = None
                market_close_time = None
                if stock in intraday_candles:
                    intraday = intraday_candles[stock]
                    df = pd.DataFrame(
                        data=intraday["data"],
                        columns=intraday["columns"],
                        index=intraday["index"],
                    )
                    df.index = pd.to_datetime(df.index)
                    if df.index.tz is None:
                        df.index = df.index.tz_localize("Asia/Kolkata")
                    else:
                        df.index = df.index.tz_convert("Asia/Kolkata")
                    post_alert = df[df.index >= alert_time]
                    if not post_alert.empty:
                        day_high = float(post_alert["high"].max())
                        day_high_time = post_alert["high"].idxmax()
                    if not df.empty:
                        market_close_time = df.index[-1]
                if day_high is None or not pd.notna(day_high):
                    day_high = float(daily["data"][-1][1])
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

                results.append({
                    "Stock": stock,
                    "LTP@Alert": round(morning_ltp, 2),
                    "AlertTime": alert_time.strftime("%H:%M"),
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
        basket["DayHighTime"] = ""
        basket["Pattern"] = runOptionName if runOptionName is not None else ""
        analysis_df.loc["BASKET"] = basket

        analysis_columns = [
            "LTP@Alert", "AlertTime", "SqrOff", "SqrOffLTP", "SqrOffDiff",
            "DayHighTime", "DayHigh", "DayHighDiff", "DayHighReturnPct", "EoDLTP", "EoDDiff", "EoDReturnPct",
        ]
        base_save = save_df.set_index("Stock").copy()
        base_save.drop(
            [column for column in analysis_columns if column in base_save.columns],
            axis=1,
            inplace=True,
        )
        output_save = base_save.join(
            analysis_df.drop(index="BASKET", errors="ignore"),
            how="inner",
        )
        basket_row = analysis_df.loc["BASKET"].to_dict()
        output_save.loc["BASKET"] = ""
        for column, value in basket_row.items():
            if column in output_save.columns:
                output_save.loc["BASKET", column] = value

        valid_stocks = [
            stock for stock in filtered_stocks
            if stock in analysis_df.index
        ]
        output_screen = screen_df[
            screen_df["Stock"].astype(str).apply(
                lambda value: any(stock in value for stock in valid_stocks)
            )
        ].copy()
        for column in analysis_columns:
            output_screen[column] = ""
        for index, screen_row in output_screen.iterrows():
            stock_match = next(
                (stock for stock in valid_stocks if stock in str(screen_row["Stock"])),
                None,
            )
            if stock_match is None or stock_match not in analysis_df.index:
                continue
            for column in analysis_columns:
                output_screen.at[index, column] = analysis_df.at[stock_match, column]
        output_screen.loc["BASKET"] = ""
        for column, value in basket_row.items():
            if column in output_screen.columns:
                output_screen.loc["BASKET", column] = value
        PKMarketOpenCloseAnalyser.allIntradayCandles = None
        return output_save, output_screen
