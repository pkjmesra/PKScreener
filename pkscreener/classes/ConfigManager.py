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

import configparser
import glob
import os
import sys

from PKDevTools.classes import Archiver
from PKDevTools.classes.ColorText import colorText
from PKDevTools.classes.log import default_logger
from PKDevTools.classes.Singleton import SingletonType, SingletonMixin
from PKDevTools.classes.OutputControls import OutputControls
from PKDevTools.classes.MarketHours import MarketHours
from pkscreener.classes import VERSION
import re

parser = configparser.ConfigParser(strict=False)

# Default attributes for Downloading Cache from Git repo
default_period = "1y"
default_duration = "1d"
default_timeout = 2


# This Class manages read/write of user configuration
class tools(SingletonMixin, metaclass=SingletonType):
    def __init__(self):
        super(tools, self).__init__()
        self.appVersion = None
        self.userID = None
        self.otp = None
        self.alwaysHiddenDisplayColumns = ",52Wk-L,RSI,22-Pd,Consol.,Pattern,CCI"
        self.consolidationPercentage = 10
        self.otpInterval = 120
        self.prodScansTriggerTime = "27"  # HH:MM IST at which the bot triggers the prod scans workflow
        self.telegramImageFormat = "JPEG"
        self.telegramImageCompressionRatio = 0.6
        self.telegramImageQualityPercentage = 10

        self.barometerx = 240
        self.barometery = 305
        self.barometerwidth = 1010
        self.barometerheight = 630
        self.barometerwindowwidth = 1920
        self.barometerwindowheight = 1080

        self.volumeRatio = 25
        self.minLTP = 20.0
        self.maxLTP = 50000
        self.period = "1y"
        self.duration = "1d"
        self.shuffleEnabled = True
        self.alwaysExportToExcel = False
        self.cacheEnabled = True
        self.cupAndHandle_20EMARetestOrMomentum = True
        self.stageTwo = False
        self.useEMA = False
        self.strictMode = False
        self.showunknowntrends = True
        self.enablePortfolioCalculations = False
        self.logsEnabled = False
        self.showQrCode = False  # UPI QR code in the multi-window UI; hidden unless showQrCode = y
        self.showBanner = False  # ASCII-art banner + market status (classic and multi-window UI); hidden unless showBanner = y
        self.tosAccepted = False
        self.generalTimeout = 2
        self.defaultIndex = 12
        self.longTimeout = 4
        self.maxNetworkRetryCount = 10
        self.maxdisplayresults = 5000
        self.baseIndex = "^NSEI"
        self.backtestPeriod = 120
        self.marketOpen = "09:15"
        self.marketClose = "15:30"
        self.maxBacktestWindow = 30
        self.minVolume = 10000
        self.soundAlertForMonitorOptions = "|{5}X:0:5:0:35:~X:12:7:4:>|X:12:30:1:~"
        self.morninganalysiscandlenumber = 15 # 9:30am IST, since market opens at 9:15am IST
        self.morninganalysiscandleduration = '1m'
        self.pinnedMonitorSleepIntervalSeconds = 5
        self.logger = None
        self.showPastStrategyData = False
        self.showPinnedMenuEvenForNoResult = True
        self.atrTrailingStopSensitivity = 1
        self.atrTrailingStopConsecutiveConfirmationBars = 2 # Ideal is 1-3
        self.atrTrailingStopMinBarsBetweenSignals = 5 # Cooldown period between same-type signals (prevents overtrading)
        self.atrTrailingStopBuyThreshold = 2 # Minimum signal strength for buy (1-5, default: 2)
        self.atrTrailingStopSellThreshold = 1 # Minimum signal strength for sell (1-5, default: 2)
        self.atrTrailingStopMinStrengthForConfirmation = 2  # # Minimum signal strength for buy/sell (1-5, default: 2)
        self.atrTrailingStopMinimumConfidencePercentage = 50 # Minimum confidence percentage for signal confirmation (0-100, default: 50). For buy it should be 50. For sell, it should be stricter : 70%
        self.atrTrailingStopVolumeConfirmation = True
        self.atrTrailingStopPeriod = 10
        self.atrTrailingStopEMAPeriod = 200
        self.vcpRangePercentageFromTop = 20
        self.vcp321RulePullbackPercentage = 70
        self.vcpLegsToCheckForConsolidation = 3
        self.enableAdditionalVCPFilters = True
        self.enableAdditionalVCPEMAFilters = False
        self.enableAdditionalTrendFilters = False
        self.enableUsageAnalytics = True
        # Bot alert subscriptions (SUBSCRIPTION_ENABLED=1) are in test mode: only the bot's
        # OWNER_USER sees them. Set subscriptionsOwnerOnly = n to open them to every user.
        self.subscriptionsOwnerOnly = False
        # Database behind the bot's users/subscriptions: "turso" (remote, default) or "sqlite"
        # (our own SQLite file, synced with the actions-data-download branch).
        self.dbProvider = "turso"
        # Scans the alert monitor runs for All_Scans_* subscribers, comma separated scan ids such as
        # "P_1_1_12,X_12_9_2.5". Empty = every predefined piped scan on index 12.
        self.allScansCatalog = ""
        # This determines how many days apart the backtest calculations are run.
        # For example, for weekly backtest calculations, set this to 5 (5 days = 1 week)
        # For fortnightly, set this to 10 and so on (10 trading sessions = 2 weeks)
        self.backtestPeriodFactor = 1
        self.vcpVolumeContractionRatio = 0.4
        self.maxDashboardWidgetsPerRow = 7
        # Market monitor (-m): keep the widget that was rendered last in focus (thick border, scrolled into
        # view); make a symbol that shows up in a widget for the first time blink and beep.
        self.monitorAutoFocusLatestWidget = True
        self.monitorAlertOnNewArrivals = True
        self.monitorNewArrivalBeeps = 3
        self.monitorNewArrivalBlinkSeconds = 5
        # Console background: a colour name (black, navy, white ...), #rrggbb or rgb(r,g,b). Text colours
        # are adjusted for readability on whatever is chosen.
        self.consoleBackground = "black"
        self.maxNumResultRowsInMonitor = 3
        self.calculatersiintraday = False
        self.defaultMonitorOptions = "X:12:9:2.5:>|X:0:31:>|X:0:23:>|X:0:27:~X:12:9:2.5:>|X:0:31:>|X:0:27:~X:12:9:2.5:>|X:0:31:~X:12:9:2.5:>|X:0:27:~X:12:9:2.5:>|X:0:29:~X:12:9:2.5:>|X:0:27:>|X:12:30:1:~X:12:9:2.5:>|X:12:30:1:~X:12:27:>|X:0:31:~X:12:31:>|X:0:30:1:~X:12:27:>|X:0:30:1:~X:12:7:8:>|X:12:7:9:1:1:~X:12:7:4:>|X:12:7:9:1:1:~X:12:2:>|X:12:7:8:>|X:12:7:9:1:1:~X:12:30:1:>|X:12:7:8:~X:12:7:9:5:>|X:12:21:8:~X:12:7:4:~X:12:7:9:7:>|X:0:9:2.5:~X:12:7:9:7:>|X:0:31:>|X:0:30:1:~X:12:7:3:0.008:4:>|X:0:30:1:~X:12:7:3:0.008:4:>|X:12:7:9:7:>|X:0:7:3:0.008:4:~X:12:9:2.5~X:12:23~X:12:28~X:12:31~|{1}X:0:23:>|X:0:27:>|X:0:31:~|{2}X:0:31:~|{3}X:0:27:~X:12:7:3:.01:1~|{5}X:0:5:0:35:~X:12:7:6:1~X:12:11:~X:12:12:i 5m~X:12:17~X:12:24~X:12:6:7:1~X:12:6:3~X:12:6:8~X:12:6:9~X:12:2:>|X:12:7:8:>|X:12:7:9:1:1:~X:12:6:10:1~X:12:7:4:>|X:12:30:1:~X:12:7:3:.02:1~X:12:13:i 1m~X:12:2~|{1}X:0:29:"
        self.myMonitorOptions = ""
        self.minimumChangePercentage = 0
        self.daysToLookback = 22 * self.backtestPeriodFactor  # 1 month
        self.periods = [1,2,3,4,5,10,15,22,30]
        self.superConfluenceEMAPeriods = '8,21,55'
        self.superConfluenceMaxReviewDays = 3
        self.superConfluenceEnforce200SMA = True
        self.telegramSampleNumberRows = 5
        self.anchoredAVWAPPercentage = 100
        if self.maxBacktestWindow > self.periods[-1]:
            self.periods.extend(self.maxBacktestWindow)
        MarketHours().setMarketOpenHourMinute(self.marketOpen)
        MarketHours().setMarketCloseHourMinute(self.marketClose)

    @staticmethod
    def parseTriggerTime(value, default="09:27"):
        """Validate an HH:MM string; return it normalised as HH:MM, or default if invalid."""
        try:
            hour, minute = str(value).strip().split(":")
            hour, minute = int(hour), int(minute)
            if 0 <= hour <= 23 and 0 <= minute <= 59:
                return f"{hour:02d}:{minute:02d}"
        except (ValueError, AttributeError):
            pass
        return default

    @property
    def prodScansTriggerHourMinute(self):
        """(hour, minute) tuple in IST for the prod scans workflow trigger."""
        hour, minute = self.parseTriggerTime(self.prodScansTriggerTime).split(":")
        return int(hour), int(minute)

    @property
    def candleDurationInt(self):
        temp = re.compile("([0-9]+)([a-zA-Z]+)")
        try:
            res = temp.match(self.duration).groups()
        except: # pragma: no cover
            return self.duration
        return int(res[0])
    
    @property
    def candleDurationFrequency(self):
        temp = re.compile("([0-9]+)([a-zA-Z]+)")
        try:
            res = temp.match(self.duration).groups()
        except: # pragma: no cover
            return self.duration
        return res[1]

    @property
    def candlePeriodInt(self):
        temp = re.compile("([0-9]+)([a-zA-Z]+)")
        try:
            res = temp.match(self.period).groups()
        except: # pragma: no cover
            return self.period
        return int(res[0])
    
    @property
    def candlePeriodFrequency(self):
        temp = re.compile("([0-9]+)([a-zA-Z]+)")
        try:
            res = temp.match(self.period).groups()
        except: # pragma: no cover
            return self.period
        return res[1]

    @property
    def periodsRange(self):
        self._periodsRange = []
        if self.maxBacktestWindow > self.periods[-1]:
            self.periods.extend(self.maxBacktestWindow)
        for prd in self.periods:
            self._periodsRange.append(prd*self.backtestPeriodFactor)
        return self._periodsRange

    @property
    def effectiveDaysToLookback(self):
        return self.daysToLookback* self.backtestPeriodFactor
    
    @property
    def default_logger(self):
        return self.logger if self.logger is not None else default_logger()

    @default_logger.setter
    def default_logger(self, logger):
        self.logger = logger

    def deleteFileWithPattern(self, pattern=None, excludeFile=None, rootDir=None, recursive=True):
        if pattern is None:
            pattern = (
                f"{'intraday_' if self.isIntradayConfig() else ''}stock_data_*.pkl"
            )
        if rootDir is None:
            rootDir = [Archiver.get_user_outputs_dir(),Archiver.get_user_data_dir(), Archiver.get_user_outputs_dir().replace("results","actions-data-download")]
        else:
            rootDir = [rootDir]
        for dir in rootDir:
            for f in glob.glob(pattern, root_dir=dir, recursive=recursive):
                if excludeFile is not None:
                    if not f.endswith(excludeFile):
                        try:
                            os.remove(f if os.sep in f else os.path.join(dir,f))
                        except Exception as e: # pragma: no cover
                            self.default_logger.debug(e, exc_info=True)
                            pass
                else:
                    try:
                        os.remove(f if os.sep in f else os.path.join(dir,f))
                    except Exception as e: # pragma: no cover
                        self.default_logger.debug(e, exc_info=True)
                        pass

    # Handle user input and save config

    def setConfig(self, parser, default=False, showFileCreatedText=True):
        if default:
            try:
                parser.remove_section("config")
                parser.remove_section("filters")
            except Exception as e:  # pragma: no cover
                self.default_logger.debug(e, exc_info=True)
                pass
            parser.add_section("config")
            parser.add_section("filters")
            parser.set("config", "alwaysExportToExcel", "y" if self.alwaysExportToExcel else "n")
            parser.set("config", "alwaysHiddenDisplayColumns", str(self.alwaysHiddenDisplayColumns))
            parser.set("config", "anchoredAVWAPPercentage", str(self.anchoredAVWAPPercentage))
            parser.set("config", "appVersion", str(self.appVersion))
            parser.set("config", "atrtrailingstopemaperiod", str(self.atrTrailingStopEMAPeriod))
            parser.set("config", "atrtrailingstopperiod", str(self.atrTrailingStopPeriod))
            parser.set("config", "atrtrailingstopsensitivity", str(self.atrTrailingStopSensitivity))
            parser.set("config", "atrtrailingstopconsecutiveconfirmationbars", str(self.atrTrailingStopConsecutiveConfirmationBars))
            parser.set("config", "atrtrailingstopbuythreshold", str(self.atrTrailingStopBuyThreshold))
            parser.set("config", "atrtrailingstopsellthreshold", str(self.atrTrailingStopSellThreshold))
            parser.set("config", "atrtrailingstopminstrengthforconfirmation", str(self.atrTrailingStopMinStrengthForConfirmation))
            parser.set("config", "atrtrailingstopminimumconfidencepercentage", str(self.atrTrailingStopMinimumConfidencePercentage))
            parser.set("config", "atrtrailingstopminbarsbetweensignals", str(self.atrTrailingStopMinBarsBetweenSignals))
            parser.set("config", "backtestPeriod", str(self.backtestPeriod))
            parser.set("config", "backtestPeriodFactor", str(self.backtestPeriodFactor))
            parser.set("config", "barometerx", str(self.barometerx))
            parser.set("config", "barometery", str(self.barometery))
            parser.set("config", "barometerwidth", str(self.barometerwidth))
            parser.set("config", "barometerheight", str(self.barometerheight))
            parser.set("config", "barometerwindowwidth", str(self.barometerwindowwidth))
            parser.set("config", "barometerwindowheight", str(self.barometerwindowheight))
            parser.set("config", "baseIndex", str(self.baseIndex))
            parser.set("config", "cacheStockData", "y" if self.cacheEnabled else "n")
            parser.set("config", "cupAndHandle_20EMARetestOrMomentum", "y" if self.cupAndHandle_20EMARetestOrMomentum else "n")
            parser.set("config", "calculatersiintraday", "y" if self.calculatersiintraday else "n")
            parser.set("config", "daysToLookback", str(self.daysToLookback))
            parser.set("config", "defaultIndex", str(self.defaultIndex))
            parser.set("config", "defaultMonitorOptions", str(self.defaultMonitorOptions))
            parser.set("config", "duration", self.duration)
            parser.set("config", "enableAdditionalVCPEMAFilters", "y" if (self.enableAdditionalVCPEMAFilters) else "n")
            parser.set("config", "enableAdditionalTrendFilters", "y" if (self.enableAdditionalTrendFilters) else "n")
            parser.set("config", "enableAdditionalVCPFilters", "y" if (self.enableAdditionalVCPFilters) else "n")
            parser.set("config", "atrtrailingstopvolumeconfirmation", "y" if self.atrTrailingStopVolumeConfirmation else "n")
            parser.set("config", "enablePortfolioCalculations", "y" if self.enablePortfolioCalculations else "n")
            parser.set("config", "enableUsageAnalytics", "y" if self.enableUsageAnalytics else "n")
            parser.set("config", "subscriptionsOwnerOnly", "y" if self.subscriptionsOwnerOnly else "n")
            parser.set("config", "dbProvider", str(self.dbProvider))
            parser.set("config", "allScansCatalog", str(self.allScansCatalog))
            parser.set("config", "generalTimeout", str(self.generalTimeout))
            parser.set("config", "logsEnabled", "y" if (self.logsEnabled or "PKDevTools_Default_Log_Level" in os.environ.keys()) else "n")
            parser.set("config", "showQrCode", "y" if self.showQrCode else "n")
            parser.set("config", "showBanner", "y" if self.showBanner else "n")
            parser.set("config", "longTimeout", str(self.longTimeout))
            parser.set("config", "marketOpen", str(self.marketOpen))
            parser.set("config", "marketClose", str(self.marketClose))
            parser.set("config", "maxBacktestWindow", str(self.maxBacktestWindow))
            parser.set("config", "maxDashboardWidgetsPerRow", str(self.maxDashboardWidgetsPerRow))
            parser.set("config", "monitorAutoFocusLatestWidget", str(self.monitorAutoFocusLatestWidget))
            parser.set("config", "monitorAlertOnNewArrivals", str(self.monitorAlertOnNewArrivals))
            parser.set("config", "monitorNewArrivalBeeps", str(self.monitorNewArrivalBeeps))
            parser.set("config", "monitorNewArrivalBlinkSeconds", str(self.monitorNewArrivalBlinkSeconds))
            parser.set("config", "consoleBackground", str(self.consoleBackground))
            parser.set("config", "maxdisplayresults", str(self.maxdisplayresults))
            parser.set("config", "maxNetworkRetryCount", str(self.maxNetworkRetryCount))
            parser.set("config", "maxNumResultRowsInMonitor", str(self.maxNumResultRowsInMonitor))
            parser.set("config", "morninganalysiscandlenumber", str(self.morninganalysiscandlenumber))
            parser.set("config", "morninganalysiscandleduration", self.morninganalysiscandleduration)
            parser.set("config", "myMonitorOptions", str(self.myMonitorOptions))
            parser.set("config", "onlyStageTwoStocks", "y" if self.stageTwo else "n")
            parser.set("config", "otp", str(self.otp) if self.otp is not None and len(self.otp) >=1 else "")
            parser.set("config", "otpInterval", str(self.otpInterval))
            parser.set("config", "prodScansTriggerTime", str(self.prodScansTriggerTime))
            parser.set("config", "period", self.period)
            parser.set("config", "pinnedMonitorSleepIntervalSeconds", str(self.pinnedMonitorSleepIntervalSeconds))
            parser.set("config", "showPastStrategyData", "y" if self.showPastStrategyData else "n")
            parser.set("config", "showPinnedMenuEvenForNoResult", "y" if self.showPinnedMenuEvenForNoResult else "n")
            parser.set("config", "showunknowntrends", "y" if self.showunknowntrends else "n")
            parser.set("config", "shuffle", "y" if self.shuffleEnabled else "n")
            parser.set("config", "soundAlertForMonitorOptions", str(self.soundAlertForMonitorOptions))
            parser.set("config", "superConfluenceEMAPeriods", str(self.superConfluenceEMAPeriods))
            parser.set("config", "superConfluenceEnforce200SMA", "y" if (self.superConfluenceEnforce200SMA) else "n")
            parser.set("config", "superConfluenceMaxReviewDays", str(self.superConfluenceMaxReviewDays))
            
            parser.set("config", "telegramImageCompressionRatio", str(self.telegramImageCompressionRatio))
            parser.set("config", "telegramImageFormat", str(self.telegramImageFormat))
            parser.set("config", "telegramImageQualityPercentage", str(self.telegramImageQualityPercentage))
            parser.set("config", "telegramSampleNumberRows", str(self.telegramSampleNumberRows))
            parser.set("config", "tosAccepted", "y" if self.tosAccepted else "n")
            parser.set("config", "useEMA", "y" if self.useEMA else "n")
            parser.set("config", "userID", str(self.userID) if self.userID is not None and len(self.userID) >=1 else "")
            parser.set("config", "vcpLegsToCheckForConsolidation", str(self.vcpLegsToCheckForConsolidation))
            parser.set("config", "vcpRangePercentageFromTop", str(self.vcpRangePercentageFromTop))
            parser.set("config", "vcpVolumeContractionRatio", str(self.vcpVolumeContractionRatio))
            parser.set("config", "vcp321RulePullbackPercentage", str(self.vcp321RulePullbackPercentage))

            parser.set("filters", "consolidationPercentage", str(self.consolidationPercentage))
            parser.set("filters", "maxPrice", str(self.maxLTP))
            parser.set("filters", "minimumChangePercentage", str(self.minimumChangePercentage))
            parser.set("filters", "minimumVolume", str(self.minVolume))
            parser.set("filters", "minPrice", str(self.minLTP))
            parser.set("filters", "volumeRatio", str(self.volumeRatio))
            parser.set("filters", "strictmode", "y" if self.strictMode else "n")
            try:
                fp = open("pkscreener.ini", "w")
                parser.write(fp)
                fp.close()
                if showFileCreatedText:
                    OutputControls().printOutput(
                        colorText.GREEN
                        + "  [+] Default configuration generated as user configuration is not found!"
                        + colorText.END
                    )
                    OutputControls().takeUserInput("Press <Enter> to continue...")
                    return
            except IOError as e:  # pragma: no cover
                self.default_logger.debug(e, exc_info=True)
                OutputControls().printOutput(
                    colorText.FAIL
                    + "  [+] Failed to save user config. Exiting.."
                    + colorText.END
                )
                OutputControls().takeUserInput("Press <Enter> to continue...")
                sys.exit(1)
        else:
            parser = configparser.ConfigParser(strict=False)
            parser.add_section("config")
            parser.add_section("filters")
            OutputControls().printOutput("")
            OutputControls().printOutput(
                colorText.GREEN
                + "  [+] PKScreener User Configuration:"
                + colorText.END
            )
            try:
                self.period = OutputControls().takeUserInput(
                    f"  [+] Valid periods: 1d,5d,1mo,3mo,6mo,1y,2y,5y,10y,ytd,max\n  [+] Enter number of days for which stock data to be downloaded (Days).({colorText.GREEN}Optimal = 1y{colorText.END}, Current: {colorText.FAIL}{self.period}{colorText.END}): "
                ) or self.period
                self.daysToLookback = OutputControls().takeUserInput(
                    f"  [+] Number of recent trading periods (TimeFrame) to screen for Breakout/Consolidation (Days)({colorText.GREEN}Optimal = 22{colorText.END}, Current: {colorText.FAIL}{self.daysToLookback}{colorText.END}): "
                ) or self.daysToLookback
                self.duration = OutputControls().takeUserInput(
                    f"  [+] Valid intervals: 1m,2m,5m,15m,30m,60m,90m,1h,1d,5d,1wk,1mo,3mo\n  [+] Enter Duration of each candle (Days)({colorText.GREEN}Optimal = 1{colorText.END}, Current: {colorText.FAIL}{self.duration}{colorText.END}): "
                ) or self.duration
                self.minLTP = OutputControls().takeUserInput(
                    f"  [+] Minimum Price of Stock to Buy (in RS)({colorText.GREEN}Optimal = 20{colorText.END}, Current: {colorText.FAIL}{self.minLTP}{colorText.END}): "
                ) or self.minLTP
                self.maxLTP = OutputControls().takeUserInput(
                    f"  [+] Maximum Price of Stock to Buy (in RS)({colorText.GREEN}Optimal = 50000{colorText.END}, Current: {colorText.FAIL}{self.maxLTP}{colorText.END}): "
                ) or self.maxLTP
                self.volumeRatio = OutputControls().takeUserInput(
                    f"  [+] How many times the volume should be more than average for the breakout? (Number)({colorText.GREEN}Optimal = 2.5{colorText.END}, Current: {colorText.FAIL}{self.volumeRatio}{colorText.END}): "
                ) or self.volumeRatio
                self.consolidationPercentage = OutputControls().takeUserInput(
                    f"  [+] How much % the price should be in range, to consider it as consolidation? (Number)({colorText.GREEN}Optimal = 10{colorText.END}, Current: {colorText.FAIL}{self.consolidationPercentage}{colorText.END}): "
                ) or self.consolidationPercentage
                self.shuffle = str(
                    input(
                        f"  [+] Shuffle stocks rather than screening alphabetically? (Y/N, Current: {colorText.FAIL}{'y' if self.shuffleEnabled else 'n'}{colorText.END}): "
                    ) or ('y' if self.shuffleEnabled else 'n')
                ).lower()
                self.cacheStockData = str(
                    input(
                        f"  [+] Enable always exporting to Excel? (Y/N, Current: {colorText.FAIL}{('y' if self.alwaysExportToExcel else 'n')}{colorText.END}): "
                    ) or ('y' if self.alwaysExportToExcel else 'n')
                ).lower()
                self.cacheStockData = str(
                    input(
                        f"  [+] Enable High-Performance and Data-Saver mode? (This uses little bit more CPU but performs High Performance Screening) (Y/N, Current: {colorText.FAIL}{('y' if self.cacheEnabled else 'n')}{colorText.END}): "
                    ) or ('y' if self.cacheEnabled else 'n')
                ).lower()
                self.cupAndHandle_20EMARetestOrMomentum = str(
                    input(
                        f"  [+] For Cup and Handle pattern, consider it a valid pattern if there is a retest of 20 EMA after the breakout or if there is momentum after breakout? (Y/N, Current: {colorText.FAIL}{'y' if self.cupAndHandle_20EMARetestOrMomentum else 'n'}{colorText.END}): "
                    ) or ('y' if self.cupAndHandle_20EMARetestOrMomentum else 'n')
                ).lower()
                self.stageTwoPrompt = str(
                    input(
                        f"  [+] Screen only for Stage-2 stocks?\n     (What are the stages? => https://www.investopedia.com/articles/trading/08/stock-cycle-trend-price.asp)\n     (Y/N, Current: {colorText.FAIL}{'y' if self.stageTwo else 'n'}{colorText.END}): "
                    ) or ('y' if self.stageTwo else 'n')
                ).lower()
                self.useEmaPrompt = str(
                    input(
                        f"  [+] Use EMA instead of SMA? (EMA is good for Short-term & SMA for Mid/Long-term trades)[Y/N, Current: {colorText.FAIL}{'y' if self.useEMA else 'n'}{colorText.END}]: "
                    ) or ('y' if self.useEMA else 'n')
                ).lower()
                self.showunknowntrendsPrompt = str(
                    input(
                        f"  [+] Show even those results where trends are not known[Y/N] ({colorText.GREEN}Recommended Y{colorText.END}, Current: {colorText.FAIL}{'y' if self.showunknowntrends else 'n'}{colorText.END}): "
                    ) or ('y' if self.showunknowntrends else 'n')
                ).lower()
                self.logsEnabledPrompt = str(
                    input(
                        f"  [+] Enable Viewing logs? You can enable if you are having problems.[Y/N, Current: {colorText.FAIL}{'y' if self.logsEnabled else 'n'}{colorText.END}]: "
                    ) or ('y' if self.logsEnabled else 'n')
                ).lower()
                self.enablePortfolioCalculations = str(
                    input(
                        f"  [+] Enable calculating portfolio values? [Y/N, Current: {colorText.FAIL}{'y' if self.enablePortfolioCalculations else 'n'}{colorText.END}]: "
                    ) or ('y' if self.enablePortfolioCalculations else 'n')
                ).lower()
                self.showPastStrategyData = str(
                    input(
                        f"  [+] Enable showing past strategy data? [Y/N, Current: {colorText.FAIL}{'y' if self.showPastStrategyData else 'n'}{colorText.END}]: "
                    ) or ('y' if self.showPastStrategyData else 'n')
                ).lower()
                self.showPinnedMenuEvenForNoResult = str(
                    input(
                        f"  [+] Enable showing pinned menu even when there is no result? [Y/N, Current: {colorText.FAIL}{'y' if self.showPinnedMenuEvenForNoResult else 'n'}{colorText.END}]: "
                    ) or ('y' if self.showPinnedMenuEvenForNoResult else 'n')
                ).lower()
                self.calculatersiintraday = str(
                    input(
                        f"  [+] Calculate intraday RSI during trading hours? [Y/N, Current: {colorText.FAIL}{'y' if self.calculatersiintraday else 'n'}{colorText.END}]: "
                    ) or ('y' if self.calculatersiintraday else 'n')
                ).lower()
                self.generalTimeout = OutputControls().takeUserInput(
                    f"  [+] General network timeout (in seconds)({colorText.GREEN}Optimal = 2 for good networks{colorText.END}, Current: {colorText.FAIL}{self.generalTimeout}{colorText.END}): "
                ) or self.generalTimeout
                self.longTimeout = OutputControls().takeUserInput(
                    f"  [+] Long network timeout for heavier downloads(in seconds)({colorText.GREEN}Optimal = 4 for good networks{colorText.END}, Current: {colorText.FAIL}{self.longTimeout}{colorText.END}): "
                ) or self.longTimeout
                self.marketOpen = OutputControls().takeUserInput(
                    f"  [+] Market Open time({colorText.GREEN}Optimal = 09:15{colorText.END}, Current: {colorText.FAIL}{self.marketOpen}{colorText.END}): "
                ) or self.marketOpen
                self.marketClose = OutputControls().takeUserInput(
                    f"  [+] Market Close time({colorText.GREEN}Optimal = 15:30{colorText.END}, Current: {colorText.FAIL}{self.marketClose}{colorText.END}): "
                ) or self.marketClose
                self.maxdisplayresults = OutputControls().takeUserInput(
                    f"  [+] Maximum number of display results(number)({colorText.GREEN}Optimal = 100{colorText.END}, Current: {colorText.FAIL}{self.maxdisplayresults}{colorText.END}): "
                ) or self.maxdisplayresults
                self.maxNetworkRetryCount = OutputControls().takeUserInput(
                    f"  [+] Maximum number of retries in case of network timeout(in seconds)({colorText.GREEN}Optimal = 10 for slow networks{colorText.END}, Current: {colorText.FAIL}{self.maxNetworkRetryCount}{colorText.END}): "
                ) or self.maxNetworkRetryCount
                self.defaultIndex = OutputControls().takeUserInput(
                    f"  [+] Default Index({colorText.GREEN}NSE=12, NASDAQ=15{colorText.END}, Current: {colorText.FAIL}{self.defaultIndex}{colorText.END}): "
                ) or self.defaultIndex
                self.backtestPeriod = OutputControls().takeUserInput(
                    f"  [+] Number of days in the past for backtesting(in days)({colorText.GREEN}Optimal = 30{colorText.END}, Current: {colorText.FAIL}{self.backtestPeriod}{colorText.END}): "
                ) or self.backtestPeriod
                self.maxBacktestWindow = OutputControls().takeUserInput(
                    f"  [+] Number of days to show the results for backtesting(in days)({colorText.GREEN}Optimal = 1 to 30{colorText.END}, Current: {colorText.FAIL}{self.maxBacktestWindow}{colorText.END}): "
                ) or self.maxBacktestWindow
                self.morninganalysiscandlenumber = OutputControls().takeUserInput(
                    f"  [+] Candle number since the market open time({colorText.GREEN}Optimal = 15 to 60{colorText.END}, Current: {colorText.FAIL}{self.morninganalysiscandlenumber}{colorText.END}): "
                ) or self.morninganalysiscandlenumber
                self.morninganalysiscandleduration = OutputControls().takeUserInput(
                    f"  [+] Valid intervals: 1m,2m,5m,15m,30m,60m,90m,1h,1d,5d,1wk,1mo,3mo\n  [+] Enter Duration of each candle (minutes)({colorText.GREEN}Optimal = 1 to 5{colorText.END}, Current: {colorText.FAIL}{self.morninganalysiscandleduration}{colorText.END}): "
                ) or self.morninganalysiscandleduration
                self.minVolume = OutputControls().takeUserInput(
                    f"  [+] Minimum per day traded volume of any stock (number)({colorText.GREEN}Optimal = 100000{colorText.END}, Current: {colorText.FAIL}{self.minVolume}{colorText.END}): "
                ) or self.minVolume
                self.pinnedMonitorSleepIntervalSeconds = OutputControls().takeUserInput(
                    f"  [+] Minimum number of seconds to wait before refreshing the data again when in pinned monitor mode (seconds)({colorText.GREEN}Optimal = 30{colorText.END}, Current: {colorText.FAIL}{self.pinnedMonitorSleepIntervalSeconds}{colorText.END}): "
                ) or self.pinnedMonitorSleepIntervalSeconds
                self.backtestPeriodFactor = OutputControls().takeUserInput(
                    f"  [+] Factor for backtest periods. If you choose 5, 1-Pd would mean 5-Pd returns. (number)({colorText.GREEN}Optimal = 1{colorText.END}, Current: {colorText.FAIL}{self.backtestPeriodFactor}{colorText.END}): "
                ) or self.backtestPeriodFactor
                self.minimumChangePercentage = OutputControls().takeUserInput(
                    f"  [+] Minimun change in stock price (in percentage). (number)({colorText.GREEN}Optimal = 0{colorText.END}, Current: {colorText.FAIL}{self.minimumChangePercentage}{colorText.END}): "
                ) or self.minimumChangePercentage
                self.atrTrailingStopPeriod = OutputControls().takeUserInput(
                    f"  [+] ATR Trailing Stop Periods. (number)({colorText.GREEN}Optimal = 10{colorText.END}, Current: {colorText.FAIL}{self.atrTrailingStopPeriod}{colorText.END}): "
                ) or self.atrTrailingStopPeriod
                self.atrTrailingStopSensitivity = OutputControls().takeUserInput(
                    f"  [+] ATR Trailing Stop Sensitivity. (number)({colorText.GREEN}Optimal = 1{colorText.END}, Current: {colorText.FAIL}{self.atrTrailingStopSensitivity}{colorText.END}): "
                ) or self.atrTrailingStopSensitivity
                self.atrTrailingStopConsecutiveConfirmationBars = OutputControls().takeUserInput(
                    f"  [+] ATR Trailing Stop Consecutive Confirmation Bars. (number)({colorText.GREEN}Optimal = 2{colorText.END}, Current: {colorText.FAIL}{self.atrTrailingStopConsecutiveConfirmationBars}{colorText.END}): "
                ) or self.atrTrailingStopConsecutiveConfirmationBars
                self.atrTrailingStopMinBarsBetweenSignals = OutputControls().takeUserInput( 
                    f"  [+] ATR Trailing Stop Minimum bars between signals. (number)({colorText.GREEN}Optimal = 5 for Buy, 0 for Sell{colorText.END}, Current: {colorText.FAIL}{self.atrTrailingStopMinBarsBetweenSignals}{colorText.END}): "
                ) or self.atrTrailingStopMinBarsBetweenSignals
                self.atrTrailingStopBuyThreshold = OutputControls().takeUserInput(
                    f"  [+] ATR Trailing Stop Buy Threshold. (number)({colorText.GREEN}Optimal = 2{colorText.END}, Current: {colorText.FAIL}{self.atrTrailingStopBuyThreshold}{colorText.END}): "
                ) or self.atrTrailingStopBuyThreshold
                self.atrTrailingStopSellThreshold = OutputControls().takeUserInput(
                    f"  [+] ATR Trailing Stop Sell Threshold. (number)({colorText.GREEN}Optimal = 1{colorText.END}, Current: {colorText.FAIL}{self.atrTrailingStopSellThreshold}{colorText.END}): "
                ) or self.atrTrailingStopSellThreshold
                self.atrTrailingStopMinStrengthForConfirmation = OutputControls().takeUserInput(
                    f"  [+] ATR Trailing Stop Minimum strength for confirmation(number)({colorText.GREEN}Optimal = 2{colorText.END}, Current: {colorText.FAIL}{self.atrTrailingStopMinStrengthForConfirmation}{colorText.END}): "
                ) or self.atrTrailingStopMinStrengthForConfirmation
                self.atrTrailingStopMinimumConfidencePercentage = OutputControls().takeUserInput(
                    f"  [+] ATR Trailing Stop Minimum confidence percentage for confirmation(number)({colorText.GREEN}Optimal = 50{colorText.END}, Current: {colorText.FAIL}{self.atrTrailingStopMinimumConfidencePercentage}{colorText.END}): "
                ) or self.atrTrailingStopMinimumConfidencePercentage
                self.atrTrailingStopEMAPeriod = OutputControls().takeUserInput(
                    f"  [+] ATR Trailing Stop EMA Period. (number)({colorText.GREEN}Optimal = 1 to 200{colorText.END}, Current: {colorText.FAIL}{self.atrTrailingStopEMAPeriod}{colorText.END}): "
                ) or self.atrTrailingStopEMAPeriod
                self.otpInterval = OutputControls().takeUserInput(
                    f"  [+] OTP validity in seconds (number)({colorText.GREEN}Optimal = 30 to 120{colorText.END}, Current: {colorText.FAIL}{self.otpInterval}{colorText.END}): "
                ) or self.otpInterval
                self.vcpLegsToCheckForConsolidation = OutputControls().takeUserInput(
                    f"  [+] Number of consolidation legs to check for VCP. (number)({colorText.GREEN}Optimal = 2{colorText.END},[Recommended: 3], Current: {colorText.FAIL}{self.vcpLegsToCheckForConsolidation}{colorText.END}): "
                ) or self.vcpLegsToCheckForConsolidation
                self.vcpRangePercentageFromTop = OutputControls().takeUserInput(
                    f"  [+] Range percentage from the highest high(top) for VCP:[Recommended: 20] (number)({colorText.GREEN}Optimal = 20 to 60{colorText.END}, Current: {colorText.FAIL}{self.vcpRangePercentageFromTop}{colorText.END}): "
                ) or self.vcpRangePercentageFromTop
                self.vcp321RulePullbackPercentage = OutputControls().takeUserInput(
                    f"  [+] Pullback percentage for 3-2-1 rule in VCP. (number)({colorText.GREEN}Optimal = 70{colorText.END}, Current: {colorText.FAIL}{self.vcp321RulePullbackPercentage}{colorText.END}) (Set to 0 or 100 to disable): "
                ) or self.vcp321RulePullbackPercentage
                self.vcpVolumeContractionRatio = OutputControls().takeUserInput(
                    f"  [+] Ratio of volume of recent largest to pullback candles for VCP. (number)({colorText.GREEN}Optimal = 0.4{colorText.END}, Current: {colorText.FAIL}{self.vcpVolumeContractionRatio}{colorText.END}): "
                ) or self.vcpVolumeContractionRatio
                self.enableAdditionalVCPFilters = str(
                    input(
                        f"  [+] Enable additional VCP filters like range and consolidation? [Y/N, Current: {colorText.FAIL}{'y' if self.enableAdditionalVCPFilters else 'n'}{colorText.END}]: "
                    ) or ('y' if self.enableAdditionalVCPFilters else 'n')
                ).lower()
                self.atrTrailingStopVolumeConfirmation = str(
                    input(
                        f"  [+] Enable volume confirmation for ATR Trailing Stop? [Y/N, Current: {colorText.FAIL}{'y' if self.atrTrailingStopVolumeConfirmation else 'n'}{colorText.END}]: "
                    ) or ('y' if self.atrTrailingStopVolumeConfirmation else 'n')
                ).lower()
                self.enableAdditionalVCPEMAFilters = str(
                    input(
                        f"  [+] Enable additional 20/50-EMA filters? [Y/N, Current: {colorText.FAIL}{'y' if self.enableAdditionalVCPEMAFilters else 'n'}{colorText.END}]: "
                    ) or ('y' if self.enableAdditionalVCPEMAFilters else 'n')
                ).lower()
                self.enableAdditionalTrendFilters = str(
                    input(
                        f"  [+] Enable additional Trend filters? [Y/N, Current: {colorText.FAIL}{'y' if self.enableAdditionalTrendFilters else 'n'}{colorText.END}]: "
                    ) or ('y' if self.enableAdditionalTrendFilters else 'n')
                ).lower()
                self.enableUsageAnalytics = str(
                    input(
                        f"  [+] Enable usage analytics to be captured? [Y/N, Current: {colorText.FAIL}{'y' if self.enableUsageAnalytics else 'n'}{colorText.END}]: "
                    ) or ('y' if self.enableUsageAnalytics else 'n')
                ).lower()
                self.superConfluenceEMAPeriods = OutputControls().takeUserInput(
                    f"  [+] Comma separated EMA periods for super-confluence-checks. (numbers)({colorText.GREEN}Optimal = 8,21,55{colorText.END}, Current: {colorText.FAIL}{self.superConfluenceEMAPeriods}{colorText.END}): "
                ) or self.superConfluenceEMAPeriods
                self.superConfluenceMaxReviewDays = OutputControls().takeUserInput(
                    f"  [+] Max number of review days for super-confluence-checks. (number)({colorText.GREEN}Optimal = 3{colorText.END}, Current: {colorText.FAIL}{self.superConfluenceMaxReviewDays}{colorText.END}): "
                ) or self.superConfluenceMaxReviewDays
                self.superConfluenceEnforce200SMA = str(
                    input(
                        f"  [+] Enable enforcing SMA-200 check for super-confluence? When enabled, at least one of 8/21/55-EMA should be lower than SMA-200 [Y/N, Current: {colorText.FAIL}{'y' if self.superConfluenceEnforce200SMA else 'n'}{colorText.END}]: "
                    ) or ('y' if self.superConfluenceEnforce200SMA else 'n')
                ).lower()
            except Exception as e: # pragma: no cover
                default_logger().debug(e,exc_info=True)
                from time import sleep
                OutputControls().printOutput(colorText.FAIL + "Could not save configuration! Please check!" + colorText.END)
                sleep(3)
                pass
            try:
                parser.set("config", "alwaysHiddenDisplayColumns", str(self.alwaysHiddenDisplayColumns))
                parser.set("config", "anchoredAVWAPPercentage", str(self.anchoredAVWAPPercentage))
                parser.set("config", "appVersion", str(self.appVersion))
                parser.set("config", "atrtrailingstopemaperiod", str(self.atrTrailingStopEMAPeriod))
                parser.set("config", "atrtrailingstopperiod", str(self.atrTrailingStopPeriod))
                parser.set("config", "atrtrailingstopsensitivity", str(self.atrTrailingStopSensitivity))
                parser.set("config", "atrtrailingstopconsecutiveconfirmationbars", str(self.atrTrailingStopConsecutiveConfirmationBars))
                parser.set("config", "atrtrailingstopbuythreshold", str(self.atrTrailingStopBuyThreshold))
                parser.set("config", "atrtrailingstopsellthreshold", str(self.atrTrailingStopSellThreshold))
                parser.set("config", "atrtrailingstopminbarsbetweensignals", str(self.atrTrailingStopMinBarsBetweenSignals))
                parser.set("config", "atrtrailingstopminstrengthforconfirmation", str(self.atrTrailingStopMinStrengthForConfirmation))
                parser.set("config", "atrtrailingstopminimumconfidencepercentage", str(self.atrTrailingStopMinimumConfidencePercentage))
                parser.set("config", "backtestPeriod", str(self.backtestPeriod))
                parser.set("config", "backtestPeriodFactor", str(self.backtestPeriodFactor))
                parser.set("config", "barometerx", str(self.barometerx))
                parser.set("config", "barometery", str(self.barometery))
                parser.set("config", "barometerwidth", str(self.barometerwidth))
                parser.set("config", "barometerheight", str(self.barometerheight))
                parser.set("config", "barometerwindowwidth", str(self.barometerwindowwidth))
                parser.set("config", "barometerwindowheight", str(self.barometerwindowheight))
                parser.set("config", "baseIndex", str(self.baseIndex))
                parser.set("config", "cacheStockData", str(self.cacheStockData))
                parser.set("config", "calculatersiintraday", str(self.calculatersiintraday))
                parser.set("config", "daysToLookback", str(self.daysToLookback))
                parser.set("config", "defaultIndex", str(self.defaultIndex))
                parser.set("config", "defaultMonitorOptions", str(self.defaultMonitorOptions))
                if self.duration:
                    endDuration = str(self.duration)[-1].lower()
                    endDuration = "d" if endDuration not in ["m","h","d","k","o"] else ""
                parser.set("config", "duration", str(self.duration + endDuration))
                parser.set("config", "enableAdditionalVCPEMAFilters", str(self.enableAdditionalVCPEMAFilters))
                parser.set("config", "enableAdditionalTrendFilters", str(self.enableAdditionalTrendFilters))
                parser.set("config", "enableAdditionalVCPFilters", str(self.enableAdditionalVCPFilters))
                parser.set("config", "atrtrailingstopvolumeconfirmation", str(self.atrTrailingStopVolumeConfirmation))
                parser.set("config", "enablePortfolioCalculations", str(self.enablePortfolioCalculations))
                parser.set("config", "enableUsageAnalytics", str(self.enableUsageAnalytics))
                parser.set("config", "generalTimeout", str(self.generalTimeout))
                parser.set("config", "logsEnabled", str(self.logsEnabledPrompt))
                parser.set("config", "longTimeout", str(self.longTimeout))
                parser.set("config", "marketOpen", str(self.marketOpen))
                parser.set("config", "marketClose", str(self.marketClose))
                parser.set("config", "maxBacktestWindow", str(self.maxBacktestWindow))
                parser.set("config", "maxDashboardWidgetsPerRow", str(self.maxDashboardWidgetsPerRow))
                parser.set("config", "monitorAutoFocusLatestWidget", str(self.monitorAutoFocusLatestWidget))
                parser.set("config", "monitorAlertOnNewArrivals", str(self.monitorAlertOnNewArrivals))
                parser.set("config", "monitorNewArrivalBeeps", str(self.monitorNewArrivalBeeps))
                parser.set("config", "monitorNewArrivalBlinkSeconds", str(self.monitorNewArrivalBlinkSeconds))
                parser.set("config", "consoleBackground", str(self.consoleBackground))
                parser.set("config", "maxdisplayresults", str(self.maxdisplayresults))
                parser.set("config", "maxNetworkRetryCount", str(self.maxNetworkRetryCount))
                parser.set("config", "maxNumResultRowsInMonitor", str(self.maxNumResultRowsInMonitor))
                if self.morninganalysiscandleduration:
                    endMDuration = str(self.morninganalysiscandleduration)[-1].lower()
                    endMDuration = "d" if endMDuration not in ["m","h","d","k","o"] else ""
                parser.set("config", "morninganalysiscandleduration", str(self.morninganalysiscandleduration + endMDuration))
                parser.set("config", "morninganalysiscandlenumber", str(self.morninganalysiscandlenumber))
                parser.set("config", "myMonitorOptions", str(self.myMonitorOptions))
                parser.set("config", "onlyStageTwoStocks", str(self.stageTwoPrompt))
                parser.set("config", "otp", str(self.otp) if self.otp is not None and len(self.otp) >=1 else "")
                parser.set("config", "otpInterval", str(self.otpInterval))
                parser.set("config", "prodScansTriggerTime", str(self.prodScansTriggerTime))
                if self.period:
                    endPeriod = str(self.period)[-1].lower()
                    endPeriod = "d" if endPeriod not in ["d","o","y","x"] else ""
                parser.set("config", "period", str(self.period + endPeriod))
                parser.set("config", "pinnedMonitorSleepIntervalSeconds", str(self.pinnedMonitorSleepIntervalSeconds))
                parser.set("config", "showPastStrategyData", str(self.showPastStrategyData))
                parser.set("config", "showPinnedMenuEvenForNoResult", str(self.showPinnedMenuEvenForNoResult))
                parser.set("config", "showunknowntrends", str(self.showunknowntrendsPrompt))
                parser.set("config", "shuffle", str(self.shuffle))
                parser.set("config", "soundAlertForMonitorOptions", str(self.soundAlertForMonitorOptions))
                parser.set("config", "superConfluenceEMAPeriods", str(self.superConfluenceEMAPeriods))
                parser.set("config", "superConfluenceEnforce200SMA", str(self.superConfluenceEnforce200SMA))
                parser.set("config", "superConfluenceMaxReviewDays", str(self.superConfluenceMaxReviewDays))
                parser.set("config", "telegramImageCompressionRatio", str(self.telegramImageCompressionRatio))
                parser.set("config", "telegramImageFormat", str(self.telegramImageFormat))
                parser.set("config", "telegramImageQualityPercentage", str(self.telegramImageQualityPercentage))
                parser.set("config", "telegramSampleNumberRows", str(self.telegramSampleNumberRows))
                parser.set("config", "tosAccepted", str(self.tosAccepted))
                parser.set("config", "useEMA", str(self.useEmaPrompt))
                parser.set("config", "userID", str(self.userID) if self.userID is not None and len(self.userID) >=1 else "")
                parser.set("config", "vcpLegsToCheckForConsolidation", str(self.vcpLegsToCheckForConsolidation))
                parser.set("config", "vcpVolumeContractionRatio", str(self.vcpVolumeContractionRatio))
                parser.set("config", "vcpRangePercentageFromTop", str(self.vcpRangePercentageFromTop))
                parser.set("config", "vcp321RulePullbackPercentage", str(self.vcp321RulePullbackPercentage))

                parser.set("filters", "consolidationPercentage", str(self.consolidationPercentage))
                parser.set("filters", "maxPrice", str(self.maxLTP))
                parser.set("filters", "minimumChangePercentage", str(self.minimumChangePercentage))
                parser.set("filters", "minimumVolume", str(self.minVolume))
                parser.set("filters", "minPrice", str(self.minLTP))
                parser.set("filters", "volumeRatio", str(self.volumeRatio))
                parser.set("filters", "strictmode", str(self.strictMode))

            except Exception as e: # pragma: no cover
                default_logger().debug(e,exc_info=True)
                from time import sleep
                OutputControls().printOutput(colorText.FAIL + "Could not save configuration! Please check!" + colorText.END)
                sleep(3)
                pass

            # delete stock data due to config change
            self.deleteFileWithPattern()
            OutputControls().printOutput(
                colorText.FAIL
                + "  [+] Cached Stock Data Deleted."
                + colorText.END
            )

            try:
                fp = open("pkscreener.ini", "w")
                parser.write(fp)
                fp.close()
                self.getConfig(parser=parser)
                OutputControls().printOutput(
                    colorText.GREEN
                    + "  [+] User configuration saved."
                    + colorText.END
                )
                OutputControls().takeUserInput("Press <Enter> to continue...")
                return
            except IOError as e:  # pragma: no cover
                self.default_logger.debug(e, exc_info=True)
                OutputControls().printOutput(
                    colorText.FAIL
                    + "  [+] Failed to save user config. Exiting.."
                    + colorText.END
                )
                OutputControls().takeUserInput("Press <Enter> to continue...")
                sys.exit(1)

    # Load user config from file
    def getConfig(self, parser):
        if len(parser.read("pkscreener.ini")):
            try:
                try:
                    self.appVersion = parser.get("config", "appVersion")
                except: # pragma: no cover
                    pass
                self.tosAccepted = self.appVersion == VERSION
                self.userID = parser.get("config", "userID")
                self.otp = parser.get("config", "otp")
                self.alwaysHiddenDisplayColumns = parser.get("config", "alwaysHiddenDisplayColumns")
                self.duration = parser.get("config", "duration")
                self.period = parser.get("config", "period")
                self.pinnedMonitorSleepIntervalSeconds = int(parser.get("config", "pinnedMonitorSleepIntervalSeconds"))
                self.minLTP = float(parser.get("filters", "minprice"))
                self.maxLTP = float(parser.get("filters", "maxprice"))
                try:
                    self.strictMode = (
                            True
                            if "y" in str(parser.get("filters", "strictmode")).lower()
                            else False
                        )
                except:
                    self.strictMode = False
                self.volumeRatio = float(parser.get("filters", "volumeRatio"))
                self.consolidationPercentage = float(
                    parser.get("filters", "consolidationPercentage")
                )
                self.daysToLookback = int(parser.get("config", "daysToLookback"))
                self.shuffleEnabled = (
                    True
                    if "n" not in str(parser.get("config", "shuffle")).lower()
                    else False
                )
                self.alwaysExportToExcel = (
                    True
                    if "n" not in str(parser.get("config", "alwaysExportToExcel")).lower()
                    else False
                )
                self.cacheEnabled = (
                    True
                    if "n" not in str(parser.get("config", "cachestockdata")).lower()
                    else False
                )
                self.cupAndHandle_20EMARetestOrMomentum = (
                    True
                    if "n" not in str(parser.get("config", "cupAndHandle_20EMARetestOrMomentum")).lower()
                    else False
                )
                self.stageTwo = (
                    True
                    if "n"
                    not in str(parser.get("config", "onlyStageTwoStocks")).lower()
                    else False
                )
                self.useEMA = (
                    False
                    if "y" not in str(parser.get("config", "useEMA")).lower()
                    else True
                )
                self.showunknowntrends = (
                    False
                    if "y" not in str(parser.get("config", "showunknowntrends")).lower()
                    else True
                )
                self.logsEnabled = (
                    False
                    if "y" not in str(parser.get("config", "logsEnabled")).lower()
                    else True
                )
                self.showQrCode = "y" in str(parser.get("config", "showQrCode", fallback="n")).lower()
                self.showBanner = "y" in str(parser.get("config", "showBanner", fallback="n")).lower()
                self.enablePortfolioCalculations = (
                    False
                    if "y" not in str(parser.get("config", "enablePortfolioCalculations")).lower()
                    else True
                )
                self.showPastStrategyData = (
                    False
                    if "y" not in str(parser.get("config", "showPastStrategyData")).lower()
                    else True
                )
                self.showPinnedMenuEvenForNoResult = (
                    False
                    if "y" not in str(parser.get("config", "showPinnedMenuEvenForNoResult")).lower()
                    else True
                )
                self.calculatersiintraday = (
                    False
                    if "y" not in str(parser.get("config", "calculatersiintraday")).lower()
                    else True
                )
                self.atrTrailingStopEMAPeriod = int(parser.get("config", "atrtrailingstopemaperiod"))
                self.otpInterval = int(parser.get("config", "otpInterval"))
                # Optional key: use a fallback so older ini files are not reset to defaults
                self.prodScansTriggerTime = self.parseTriggerTime(
                    parser.get("config", "prodScansTriggerTime", fallback="09:27")
                )
                self.atrTrailingStopPeriod = int(parser.get("config", "atrtrailingstopperiod"))
                self.atrTrailingStopSensitivity = float(parser.get("config", "atrtrailingstopsensitivity"))
                self.atrTrailingStopConsecutiveConfirmationBars = int(parser.get("config", "atrtrailingstopconsecutiveconfirmationbars"))
                self.atrTrailingStopBuyThreshold = float(parser.get("config", "atrtrailingstopbuythreshold"))
                self.atrTrailingStopSellThreshold = float(parser.get("config", "atrtrailingstopsellthreshold"))
                self.atrTrailingStopMinBarsBetweenSignals = int(parser.get("config", "atrtrailingstopminbarsbetweensignals"))
                self.atrTrailingStopMinStrengthForConfirmation = int(parser.get("config", "atrtrailingstopminstrengthforconfirmation"))
                self.atrTrailingStopMinimumConfidencePercentage = int(parser.get("config", "atrtrailingstopminimumconfidencepercentage"))
                self.generalTimeout = float(parser.get("config", "generalTimeout"))
                self.defaultIndex = int(parser.get("config", "defaultIndex"))
                self.enableAdditionalVCPEMAFilters = (
                    False
                    if "y" not in str(parser.get("config", "enableAdditionalVCPEMAFilters")).lower()
                    else True
                )
                self.enableAdditionalTrendFilters = (
                    False
                    if "y" not in str(parser.get("config", "enableAdditionalTrendFilters")).lower()
                    else True
                )
                self.enableAdditionalVCPFilters = (
                    False
                    if "y" not in str(parser.get("config", "enableAdditionalVCPFilters")).lower()
                    else True
                )
                self.atrTrailingStopVolumeConfirmation = (
                    False
                    if "y" not in str(parser.get("config", "atrtrailingstopvolumeconfirmation")).lower()
                    else True
                )
                self.enableUsageAnalytics = (
                    False
                    if "y" not in str(parser.get("config", "enableUsageAnalytics")).lower()
                    else True
                )
                self.subscriptionsOwnerOnly = (
                    "n" not in str(parser.get("config", "subscriptionsOwnerOnly", fallback="y")).strip().lower()
                )
                self.dbProvider = str(parser.get("config", "dbProvider", fallback="turso")).strip().lower() or "turso"
                self.allScansCatalog = str(parser.get("config", "allScansCatalog", fallback="")).strip()
                self.longTimeout = float(parser.get("config", "longTimeout"))
                self.maxdisplayresults = int(parser.get("config", "maxdisplayresults"))
                self.maxNetworkRetryCount = int(parser.get("config", "maxNetworkRetryCount"))
                self.backtestPeriod = int(parser.get("config", "backtestPeriod"))
                self.maxBacktestWindow = int(parser.get("config", "maxBacktestWindow"))
                self.morninganalysiscandlenumber = int(parser.get("config", "morninganalysiscandlenumber"))
                self.morninganalysiscandleduration = parser.get("config", "morninganalysiscandleduration")
                self.minVolume = int(parser.get("filters", "minimumVolume"))
                self.minimumChangePercentage = float(parser.get("filters", "minimumchangepercentage"))
                self.backtestPeriodFactor = int(parser.get("config", "backtestPeriodFactor"))
                self.barometerx = int(parser.get("config", "barometerx"))
                self.barometery = int(parser.get("config", "barometery"))
                self.barometerwidth = int(parser.get("config", "barometerwidth"))
                self.barometerheight = int(parser.get("config", "barometerheight"))
                self.barometerwindowwidth = int(parser.get("config", "barometerwindowwidth"))
                self.barometerwindowheight = int(parser.get("config", "barometerwindowheight"))
                self.defaultMonitorOptions = str(parser.get("config", "defaultMonitorOptions"))
                self.marketOpen = str(parser.get("config", "marketOpen"))
                self.marketClose = str(parser.get("config", "marketClose"))
                self.maxDashboardWidgetsPerRow = int(parser.get("config", "maxDashboardWidgetsPerRow"))
                self.monitorAutoFocusLatestWidget = self._flag(parser, "monitorAutoFocusLatestWidget", True)
                self.monitorAlertOnNewArrivals = self._flag(parser, "monitorAlertOnNewArrivals", True)
                try:
                    self.monitorNewArrivalBeeps = max(0, int(parser.get("config", "monitorNewArrivalBeeps", fallback="3")))
                except ValueError:
                    self.monitorNewArrivalBeeps = 3
                try:
                    self.monitorNewArrivalBlinkSeconds = max(0, float(parser.get("config", "monitorNewArrivalBlinkSeconds", fallback="5")))
                except ValueError:
                    self.monitorNewArrivalBlinkSeconds = 5
                self.consoleBackground = str(parser.get("config", "consoleBackground", fallback="black")).strip() or "black"
                self.maxNumResultRowsInMonitor = int(parser.get("config", "maxNumResultRowsInMonitor"))
                self.myMonitorOptions = str(parser.get("config", "myMonitorOptions"))
                self.vcpLegsToCheckForConsolidation = int(parser.get("config", "vcpLegsToCheckForConsolidation"))
                self.vcpVolumeContractionRatio = float(parser.get("config", "vcpVolumeContractionRatio"))
                self.vcpRangePercentageFromTop = float(parser.get("config", "vcpRangePercentageFromTop"))
                self.vcp321RulePullbackPercentage = float(parser.get("config", "vcp321RulePullbackPercentage"))
                self.soundAlertForMonitorOptions = str(parser.get("config", "soundAlertForMonitorOptions"))
                self.superConfluenceEMAPeriods = str(parser.get("config", "superConfluenceEMAPeriods"))
                self.baseIndex = str(parser.get("config", "baseIndex"))
                self.superConfluenceEnforce200SMA = (
                    False
                    if "y" not in str(parser.get("config", "superConfluenceEnforce200SMA")).lower()
                    else True
                )
                self.superConfluenceMaxReviewDays = str(parser.get("config", "superConfluenceMaxReviewDays"))
                self.telegramImageCompressionRatio = float(parser.get("config", "telegramImageCompressionRatio"))
                self.telegramImageFormat = str(parser.get("config", "telegramImageFormat"))
                self.telegramImageQualityPercentage = int(parser.get("config", "telegramImageQualityPercentage"))
                self.anchoredAVWAPPercentage = int(parser.get("config", "anchoredAVWAPPercentage"))
                self.telegramSampleNumberRows = int(parser.get("config", "telegramSampleNumberRows"))
                MarketHours().setMarketOpenHourMinute(self.marketOpen)
                MarketHours().setMarketCloseHourMinute(self.marketClose)
            except configparser.NoOptionError as e:# pragma: no cover
                self.default_logger.debug(e, exc_info=True)
                # input(colorText.FAIL +
                #       '  [+] pkscreener requires user configuration again. Press enter to continue..' + colorText.END)
                parser.remove_section("config")
                parser.remove_section("filters")
                self.setConfig(parser, default=True, showFileCreatedText=False)
            except Exception as e:  # pragma: no cover
                self.default_logger.debug(e, exc_info=True)
                # input(colorText.FAIL +
                #       '  [+] pkscreener requires user configuration again. Press enter to continue..' + colorText.END)
                parser.remove_section("config")
                parser.remove_section("filters")
                self.setConfig(parser, default=True, showFileCreatedText=False)
        else:
            self.setConfig(parser, default=True, showFileCreatedText=False)

    @staticmethod
    def _flag(parser, key, default):
        """A y/n/true/false option that is allowed to be missing from an older ini file."""
        value = str(parser.get("config", key, fallback="")).strip().lower()
        if value in ("y", "yes", "true", "1", "on"):
            return True
        if value in ("n", "no", "false", "0", "off"):
            return False
        return default

    # Toggle the duration and period for use in intraday and swing trading
    def toggleConfig(self, candleDuration, clearCache=True):
        from pkscreener.classes.MenuOptions import CANDLE_PERIOD_DICT, CANDLE_DURATION_DICT
        if candleDuration is None:
            candleDuration = self.duration.lower()
        self.getConfig(parser)
        if candleDuration in CANDLE_DURATION_DICT.keys():
            self.duration = candleDuration
            self.period = CANDLE_DURATION_DICT[candleDuration]
        else:
            if candleDuration[-1] in ["d"]:
                self.period = "1y"
                self.duration = candleDuration
                self.cacheEnabled = True
            if candleDuration[-1] in ["m", "h"]:
                self.period = "1d"
                self.duration = candleDuration
                self.cacheEnabled = True
        if self.isIntradayConfig():
            self.duration = candleDuration if candleDuration[-1] in ["m", "h"] else "1m"
            candleType = candleDuration.replace("m","").replace("h","")
            lookback = self.daysToLookback
            if candleDuration[-1] in ["m"]:
                lookback = int(60/int(candleType)) * 6 # 6 hours
            elif candleDuration[-1] in ["h"]:
                lookback = (int(24/int(candleType)) + 1 )*2 #  at least 24 hours
            self.daysToLookback = lookback  # At least the past 6 to 24 hours
        else:
            self.duration = candleDuration if candleDuration[-1] in ["d","h","wk","mo"] else "1d"
            self.daysToLookback = 22  # At least the past 1.5 month
        self.setConfig(parser, default=True, showFileCreatedText=False)
        if clearCache:
            # Delete any cached *.pkl data
            self.deleteFileWithPattern()
            # Delete any cached session data
            self.restartRequestsCache()

    def restartRequestsCache(self):
        import requests_cache
        try:
            if requests_cache.is_installed():
                requests_cache.clear()
        except Exception as e:  # pragma: no cover
            # self.default_logger.debug(e, exc_info=True)
            pass

    def isIntradayConfig(self):
        return self.duration.endswith("m") or self.duration.endswith("h")

    # Print config file
    def showConfigFile(self, defaultAnswer=None):
        try:
            prompt = "  [+] PKScreener User Configuration:"
            f = open("pkscreener.ini", "r")
            OutputControls().printOutput(colorText.GREEN + prompt + colorText.END)
            configData = f.read()
            f.close()
            OutputControls().printOutput("\n" + configData)
            if defaultAnswer is None:
                OutputControls().takeUserInput("Press <Enter> to continue...")
            return f"{prompt}\n{configData}"
        except Exception as e:  # pragma: no cover
            self.default_logger.debug(e, exc_info=True)
            OutputControls().printOutput(
                colorText.FAIL
                + "  [+] User Configuration not found!"
                + colorText.END
            )
            OutputControls().printOutput(
                colorText.WARN
                + "  [+] Configure the limits to continue."
                + colorText.END
            )
            self.setConfig(parser, default=True, showFileCreatedText=False)

    # Check if config file exists
    def checkConfigFile(self):
        try:
            f = open("pkscreener.ini", "r")
            f.close()
            self.getConfig(parser)
            return True
        except FileNotFoundError as e:  # pragma: no cover
            self.default_logger.debug(e, exc_info=True)
            self.setConfig(parser, default=True, showFileCreatedText=False)
