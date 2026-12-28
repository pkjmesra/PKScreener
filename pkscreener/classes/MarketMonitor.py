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
import os
import re
import shutil
import sys
import threading
import time
import pandas as pd
import numpy as np
from time import sleep

from PKDevTools.classes.Singleton import SingletonType, SingletonMixin
from PKDevTools.classes.OutputControls import OutputControls
from PKDevTools.classes.ColorText import colorText
from PKDevTools.classes import Archiver
from PKDevTools.classes.SuppressOutput import SuppressOutput
from PKDevTools.classes.log import default_logger


class MarketMonitor(SingletonMixin, metaclass=SingletonType):
    """
    A singleton class for monitoring stock market data in real-time.
    
    This class manages a dashboard display of multiple stock screening monitors,
    with support for:
    - Grid-based display of multiple monitors
    - Pinned single monitor mode for focused tracking
    - Alert notifications for new stocks
    - Telegram integration for remote monitoring
    
    The monitor displays data in a matrix format, showing key metrics like
    LTP (Last Traded Price), change percentage, 52-week high, RSI, and volume.
    
    Attributes:
        monitors (list): List of monitor option strings
        monitorIndex (int): Current monitor index for cycling
        monitorPositions (dict): Grid positions for each monitor
        monitorResultStocks (dict): Cached stock results per monitor
        alertOptions (list): Monitor options that trigger alerts
        alertStocks (list): Newly detected stocks for alerting
        alertedStocks (dict): Already alerted stocks per monitor
        isPinnedSingleMonitorMode (bool): Whether in single monitor focus mode
    """
    
    # ========================================================================
    # Initialization
    # ========================================================================
    
    def __init__(
        self,
        monitors=None,
        maxNumResultsPerRow=3,
        maxNumColsInEachResult=6,
        maxNumRowsInEachResult=10,
        maxNumResultRowsInMonitor=2,
        pinnedIntervalWaitSeconds=30,
        alertOptions=None
    ):
        """
        Initialize the MarketMonitor.
        
        Args:
            monitors: List of monitor option strings to track
            maxNumResultsPerRow: Maximum monitors per row in grid
            maxNumColsInEachResult: Maximum columns per monitor widget
            maxNumRowsInEachResult: Maximum rows per monitor widget
            maxNumResultRowsInMonitor: Maximum rows of widgets
            pinnedIntervalWaitSeconds: Refresh interval for pinned mode
            alertOptions: Monitor options that should trigger alerts
        """
        super(MarketMonitor, self).__init__()
        
        monitors = monitors or []
        alertOptions = alertOptions or []
        
        if monitors is not None and len(monitors) > 0:
            self._initializeMonitorState(
                monitors, maxNumResultsPerRow, maxNumColsInEachResult,
                maxNumRowsInEachResult, maxNumResultRowsInMonitor,
                pinnedIntervalWaitSeconds, alertOptions
            )
    
    def _initializeMonitorState(
        self, monitors, maxNumResultsPerRow, maxNumColsInEachResult,
        maxNumRowsInEachResult, maxNumResultRowsInMonitor,
        pinnedIntervalWaitSeconds, alertOptions
    ):
        """Initialize internal state for monitor management."""
        # Any number of scans can be monitored: the dashboard has as many rows of widgets as it needs
        # (maxNumResultRowsInMonitor is kept for compatibility but no longer limits anything).
        self.monitors = list(monitors)
        
        # Monitor state tracking
        self.monitorIndex = 0
        self.monitorPositions = {}
        self.monitorResultStocks = {}
        self.alertOptions = alertOptions
        self.hiddenColumns = ""
        self.alertStocks = []
        self.alertedStocks = {}
        self.pinnedIntervalWaitSeconds = pinnedIntervalWaitSeconds
        
        # Grid configuration
        self.configuredResultsPerRow = maxNumResultsPerRow   # the most widgets per row the user allows
        self.focusLatest = True                              # latest widget: thick border + scrolled into view
        self.alertNewArrivals = True                         # a symbol new to a widget blinks and beeps
        self.newArrivalBeeps = 3
        self.blinkSeconds = 5.0                              # how long a new symbol's row blinks
        self.seenStocks = {}                                 # option -> symbols the widget has shown
        self.blinkRows = {}                                  # option -> {symbol: blink until}
        self.latestSpan = None                               # where the latest widget is in the rendered text
        self.lastBeepAt = 0.0
        self.beepSync = False                                # tests: ring in the calling thread
        self.widgetOrder = []                                # scans in the order they first had results
        self._fitWidth, self._fitCount = 0, 0                # what the last width fit saw (no flip-flopping)
        self.rawResults = {}                                 # option -> last results as the scan produced them
        self.widgets = {}                                    # option -> last prepared widget rows (for re-layout)
        self.activeOption = None                             # the scan being run right now (live updates)
        self.maxNumResultRowsInMonitor = maxNumResultRowsInMonitor
        self.maxNumRowsInEachResult = maxNumRowsInEachResult
        self.maxNumColsInEachResult = maxNumColsInEachResult
        self.maxNumResultsPerRow = maxNumResultsPerRow
        self.lines = 0
        
        # Calculate grid positions for each monitor
        self._calculateMonitorPositions()
        
        # Initialize DataFrame with grid columns
        self._initializeMonitorDataFrame()
        
        self.isPinnedSingleMonitorMode = len(self.monitorPositions.keys()) == 1
    
    def _calculateMonitorPositions(self):
        """Calculate grid positions for each monitor widget."""
        for monIndex, _ in enumerate(self.monitors):
            self.alertedStocks[str(monIndex)] = []
        self._computePositions()

    def _computePositions(self, filledOnly=False):
        """Grid position [row, col] of every widget for the current number of widgets per row.
        ``filledOnly``: only the scans that have results to show get a place (no empty widgets)."""
        self.monitorPositions = {}
        rowIndex = 0
        colIndex = 0
        maxColIndex = self.maxNumColsInEachResult * self.maxNumResultsPerRow - 1
        
        # A widget keeps the place it got when its first results arrived (arrival order, not scan order),
        # so a result arriving later never pushes the widgets already on screen to another place.
        if filledOnly:
            keys = [k for k in self.widgetOrder if k in self.widgets]
            keys += [k for k in self.widgets if k not in keys]
        else:
            keys = self.monitors
        for monitorKey in keys:
            self.monitorPositions[monitorKey] = [rowIndex, colIndex]
            
            colIndex += self.maxNumColsInEachResult
            if colIndex > maxColIndex:
                colIndex = 0
                rowIndex += self.maxNumRowsInEachResult
    
    def _initializeMonitorDataFrame(self):
        """Initialize the monitor DataFrame with proper columns."""
        maxColIndex = self.maxNumColsInEachResult * self.maxNumResultsPerRow - 1
        maxColIndex = min(maxColIndex, len(self.monitorPositions) * self.maxNumColsInEachResult - 1)
        columns = [f"A{i + 1}" for i in range(maxColIndex + 1)]
        self.monitor_df = pd.DataFrame(columns=columns)
        self._cells = {}
    
    # ========================================================================
    # Monitor Cycling
    # ========================================================================
    
    def currentMonitorOption(self):
        """
        Get the current monitor option and advance to the next.
        
        Returns:
            str or None: The current monitor option string
        """
        try:
            option = None
            maxIndex = len(self.monitors) - 1
            option = str(self.monitors[self.monitorIndex:self.monitorIndex + 1][0])
            self.activeOption = option
            self.monitorIndex += 1
            if self.monitorIndex > maxIndex:
                self.monitorIndex = 0
        except:
            pass
        return option
    
    # ========================================================================
    # Result Management
    # ========================================================================
    
    @staticmethod
    def _alertedStocksFile():
        """Today's file of already-alerted stocks (one per day, so yesterday's never suppresses today's)."""
        from PKDevTools.classes.PKDateUtilities import PKDateUtilities
        day = PKDateUtilities.currentDateTime().strftime("%Y-%m-%d")
        return os.path.join(Archiver.get_user_data_dir(), f"alerted_stocks_{day}.json")

    def _loadAlertedStocks(self, key):
        """Stocks already alerted today for this scan, read back after a monitor restart."""
        try:
            import json
            with open(self._alertedStocksFile(), "r") as f:
                return [str(x) for x in json.load(f).get(key, [])]
        except Exception:
            return []

    def _persistAlertedStocks(self, key):
        """Write this scan's alerted stocks to disk so a restarted monitor does not alert them again."""
        try:
            import glob
            import json
            path = self._alertedStocksFile()
            try:
                with open(path, "r") as f:
                    data = json.load(f)
            except Exception:
                data = {}
            data[key] = list(self.alertedStocks.get(key, []))
            tmp = f"{path}.{os.getpid()}.tmp"
            with open(tmp, "w") as f:
                json.dump(data, f)
            os.replace(tmp, path)
            for old in glob.glob(os.path.join(os.path.dirname(path), "alerted_stocks_*.json")):
                if os.path.abspath(old) != os.path.abspath(path):
                    os.remove(old)
        except Exception as e:  # pragma: no cover
            default_logger().debug(e, exc_info=True)

    def saveMonitorResultStocks(self, results_df, screenOptions=None):
        """
        Save and track stock results for alert detection.
        
        Compares new results with previously saved results to detect
        newly appearing stocks that should trigger alerts.
        
        Args:
            results_df: DataFrame of screening results
            screenOptions: the scan these results belong to. When given, the stocks
                already alerted today are kept per scan (not per rotating slot, which
                ``currentMonitorOption`` has already advanced by now) and persisted,
                so a monitor restart does not repeat the same list.
        """
        persist = screenOptions is not None
        key = str(screenOptions) if persist else str(self.monitorIndex)
        try:
            # Ensure alert storage exists for current monitor
            if key not in self.alertedStocks:
                self.alertedStocks[key] = self._loadAlertedStocks(key) if persist else []
            
            self.alertStocks = []
            lastSavedResults = self.monitorResultStocks.get(key, "")
            lastSavedResults = lastSavedResults.split(",") if lastSavedResults else []
        except:
            lastSavedResults = []
        
        # Extract current results
        if results_df is None or results_df.empty:
            prevOutput_results = "NONE"
        else:
            prevOutput_results = results_df[~results_df.index.duplicated(keep='first')]
            prevOutput_results = ",".join(prevOutput_results.index)
        
        # Preserve previous results if current is empty
        if (key in self.monitorResultStocks.keys() and
            len(self.monitorResultStocks[key]) > 0 and
            prevOutput_results == "NONE"):
            prevOutput_results = self.monitorResultStocks[key]
        
        # Detect newly added stocks
        addedStocks = list(set(prevOutput_results.split(',')) - set(lastSavedResults))
        if len(self.alertStocks) != len(addedStocks) and len(addedStocks) > 0:
            self.alertStocks = addedStocks
        
        # Filter out already alerted stocks
        diffAlerts = list(set(self.alertStocks) - set(self.alertedStocks[key]))
        if len(diffAlerts) > 0:
            self.alertStocks = diffAlerts
            self.alertedStocks[key].extend(diffAlerts)
            if persist:
                self._persistAlertedStocks(key)
        else:
            self.alertStocks = []
        
        # Update saved results
        if len(addedStocks) > 0:
            self.monitorResultStocks[key] = prevOutput_results
    
    # ========================================================================
    # Display Refresh
    # ========================================================================
    
    def refresh(
        self,
        screen_df: pd.DataFrame = None,
        screenOptions=None,
        chosenMenu="",
        dbTimestamp="",
        telegram=False,
        live=False
    ):
        """
        Refresh the monitor display with new data. ``live=True`` is a partial update while the scan is
        still running (multi-window UI): the widget is redrawn, but no alert or Telegram message is sent.
        
        Updates the dashboard with new screening results, handles
        alert detection, and manages display for both console and
        Telegram modes.
        
        Args:
            screen_df: DataFrame of screening results
            screenOptions: The screening option string
            chosenMenu: Human-readable menu path
            dbTimestamp: Timestamp of the data
            telegram: Whether running in Telegram bot mode
        """
        if screenOptions is None:
            return
        if screen_df is None or screen_df.empty:
            # a scan that finished with nothing gets no widget (and loses a live one it had)
            if not live:
                self.dropWidget(screenOptions, chosenMenu, dbTimestamp)
            return
        
        from pkscreener.classes import Utility, ImageUtility
        live = bool(live)
        
        highlightRows = []
        highlightCols = []
        telegram_df = None
        if not self.isPinnedSingleMonitorMode and screenOptions in self.monitors:
            if live:
                # a re-scan streaming in must not wipe what the widget already shows: update the rows that
                # came in, add new ones, keep the rest until the finished scan replaces the widget
                screen_df = self._mergeLive(screenOptions, screen_df)
                if screen_df is None:
                    return
            self.rawResults[screenOptions] = screen_df.copy()
            self._trackArrivals(screenOptions, screen_df)
        screen_monitor_df = screen_df.copy()
        if not live:
            self._alertSourceDf = screen_df.copy()
        monitorPosition = self.monitorPositions.get(screenOptions)
        
        # Update display based on mode
        if self.isPinnedSingleMonitorMode:
            telegram_df = self._refreshPinnedMode(screen_monitor_df, ImageUtility, telegram)
            if monitorPosition is not None:
                self._updatePinnedDisplay(ImageUtility)
        elif screenOptions in self.monitors:
            screen_monitor_df, telegram_df = self._prepareGridModeData(
                screen_monitor_df, ImageUtility, telegram
            )
            # Keep every widget already on the dashboard; insert or update only this one. Only scans that
            # have results are on the dashboard, so the grid is laid out over those alone.
            if screenOptions not in self.widgets and screenOptions not in self.widgetOrder:
                self.widgetOrder.append(screenOptions)
            self.widgets[screenOptions] = screen_monitor_df.copy()
            self._eraseClassicFrame()
            self.relayout(self.maxNumResultsPerRow)
            monitorPosition = self.monitorPositions.get(screenOptions)
        
        # Render output
        self.monitor_df = self.monitor_df.replace(np.nan, "", regex=True)
        self._displayMonitorOutput(
            screenOptions, chosenMenu, dbTimestamp, telegram, telegram_df,
            highlightRows, highlightCols, monitorPosition, ImageUtility, live=live
        )
    
    def _refreshPinnedMode(self, screen_monitor_df, ImageUtility, telegram):
        """Handle refresh for pinned single monitor mode."""
        screen_monitor_df = screen_monitor_df[screen_monitor_df.columns[:14]]
        self.monitor_df = screen_monitor_df
        
        if "RUNNER" in os.environ.keys():
            self.monitor_df.reset_index(inplace=True)
            with pd.option_context('mode.chained_assignment', None):
                self.monitor_df = self.monitor_df[[
                    "Stock", "LTP", "%Chng", "52Wk-H",
                    "RSI/i" if "RSI/i" in self.monitor_df.columns else "RSI",
                    "volume"
                ]]
                
                # Format columns
                self.monitor_df.loc[:, "%Chng"] = self.monitor_df.loc[:, "%Chng"].astype(str).apply(
                    lambda x: ImageUtility.PKImageTools.roundOff(
                        str(x).split("% (")[0] + colorText.END, 0
                    )
                )
                self.monitor_df.loc[:, "52Wk-H"] = self.monitor_df.loc[:, "52Wk-H"].astype(str).apply(
                    lambda x: ImageUtility.PKImageTools.roundOff(x, 0)
                )
                self.monitor_df.loc[:, "volume"] = self.monitor_df.loc[:, "volume"].astype(str).apply(
                    lambda x: ImageUtility.PKImageTools.roundOff(x, 0)
                )
                
                self.monitor_df.rename(columns={
                    "%Chng": "Ch%", "volume": "Vol",
                    "52Wk-H": "52WkH", "RSI": "RSI/i"
                }, inplace=True)
                
                telegram_df = self.updateDataFrameForTelegramMode(
                    telegram or "RUNNER" in os.environ.keys(),
                    self.monitor_df
                )
                self.monitor_df.set_index("Stock", inplace=True)
        
        return telegram_df if "RUNNER" in os.environ.keys() else None
    
    def _prepareGridModeData(self, screen_monitor_df, ImageUtility, telegram, maxRows=None):
        """Prepare data for grid display mode."""
        screen_monitor_df.reset_index(inplace=True)
        with pd.option_context('mode.chained_assignment', None):
            rsi_col = "RSI/i" if "RSI/i" in screen_monitor_df.columns else "RSI"
            screen_monitor_df = screen_monitor_df[[
                "Stock", "LTP", "%Chng", "52Wk-H", rsi_col, "volume"
            ]].head(self.maxNumRowsInEachResult - 1 if maxRows is None else maxRows)
            
            # Format columns
            screen_monitor_df.loc[:, "%Chng"] = screen_monitor_df.loc[:, "%Chng"].astype(str).apply(
                lambda x: ImageUtility.PKImageTools.roundOff(
                    str(x).split("% (")[0] + colorText.END, 0
                )
            )
            screen_monitor_df.loc[:, "52Wk-H"] = screen_monitor_df.loc[:, "52Wk-H"].astype(str).apply(
                lambda x: ImageUtility.PKImageTools.roundOff(x, 0)
            )
            screen_monitor_df.loc[:, "volume"] = screen_monitor_df.loc[:, "volume"].astype(str).apply(
                lambda x: ImageUtility.PKImageTools.roundOff(x, 0)
            )
            screen_monitor_df.rename(columns={
                "%Chng": "Ch%", "volume": "Vol",
                "52Wk-H": "52WkH", "RSI": "RSI/i"
            }, inplace=True)
        
        telegram_df = self.updateDataFrameForTelegramMode(
            telegram or "RUNNER" in os.environ.keys(),
            screen_monitor_df
        )
        
        return screen_monitor_df, telegram_df
    
    def _updatePinnedDisplay(self, ImageUtility):
        """Update display for pinned single monitor mode."""
        stocks = list(self.monitor_df.index)
        updatedStocks = []
        
        for stock in stocks:
            stockName = ImageUtility.PKImageTools.stockNameFromDecoratedName(stock)
            if stockName in self.alertStocks:
                stockName = f"{colorText.BOLD}{colorText.WHITE_FG_BRED_BG}{stock}{colorText.END}"
            else:
                stockName = stock
            updatedStocks.append(stockName)
        
        self.monitor_df.reset_index(inplace=True)
        with pd.option_context('mode.chained_assignment', None):
            self.monitor_df["Stock"] = updatedStocks
        self.monitor_df.set_index("Stock", inplace=True)
    
    def _updateGridDisplay(self, screen_monitor_df, screenOptions, monitorPosition, ImageUtility):
        """Update grid display with monitor widget."""
        if not self.monitor_df.empty and not self._inWindows():
            OutputControls().moveCursorUpLines(self.lines)    # classic console: repaint over the last dashboard
        return self._fillWidget(screen_monitor_df, screenOptions, monitorPosition, ImageUtility)

    def _flushCells(self):
        """Build the grid frame from the cells written so far: every row from 0 to the last, in order (a
        frame built by appending rows would print widgets in the order they arrived, not where they sit)."""
        if not self._cells:
            return
        columns = list(self.monitor_df.columns)
        last = max(r for r, _ in self._cells)
        self.monitor_df = pd.DataFrame(
            {name: [self._cells.get((r, c), "") for r in range(last + 1)] for c, name in enumerate(columns)},
            columns=columns, dtype=object)

    def _fillWidget(self, screen_monitor_df, screenOptions, monitorPosition, ImageUtility, flush=True):
        """Write one monitor widget into the grid frame; returns the rows/columns to highlight."""
        startRowIndex, startColIndex = monitorPosition
        highlightRows = [startRowIndex]
        highlightCols = []
        
        firstColIndex = startColIndex
        rowIndex = 0
        colIndex = 0
        blinking = self._blinking(screenOptions)
        rowBlink = False
        
        while rowIndex <= len(screen_monitor_df):
            for col in screen_monitor_df.columns:
                if rowIndex == 0:
                    # Column headers
                    cleanedScreenOptions = screenOptions.replace(":D", "")
                    widgetHeader = self._getWidgetHeader(cleanedScreenOptions, screenOptions)
                    
                    self._cells[(startRowIndex, startColIndex)] = (
                        colorText.HEAD +
                        (widgetHeader if startColIndex == firstColIndex else col) +
                        colorText.END
                    )
                    highlightCols.append(startColIndex)
                else:
                    # Data rows
                    if colIndex == 0:
                        stockNameDecorated = screen_monitor_df.iloc[rowIndex - 1, colIndex]
                        stockName = ImageUtility.PKImageTools.stockNameFromDecoratedName(stockNameDecorated)
                        rowBlink = stockName in blinking
                        if stockName in self.alertStocks:
                            stockName = (
                                f"{colorText.BOLD}{colorText.WHITE_FG_BRED_BG}"
                                f"{stockNameDecorated}{colorText.END}"
                            )
                        else:
                            stockName = stockNameDecorated
                        self._cells[(startRowIndex, startColIndex)] = self._blinkCell(stockName, rowBlink)
                    else:
                        self._cells[(startRowIndex, startColIndex)] = self._blinkCell(
                            screen_monitor_df.iloc[rowIndex - 1, colIndex], rowBlink
                        )
                    colIndex += 1
                
                startColIndex += 1
            
            _, startColIndex = monitorPosition
            rowIndex += 1
            colIndex = 0
            highlightRows.append(startRowIndex + 1)
            startRowIndex += 1
        
        if flush:
            self._flushCells()
        return highlightRows, highlightCols
    
    def _blinkCell(self, value, blink):
        if not blink:
            return value
        # a reset inside the cell would switch the blink off: switch it on again after every one
        text = str(value).replace(colorText.END, colorText.END + self.BLINK_ON)
        return f"{self.BLINK_ON}{text}{self.BLINK_OFF}"

    def _getWidgetHeader(self, cleanedScreenOptions, screenOptions):
        """Generate widget header text from screen options."""
        widgetHeader = self.getScanOptionName(cleanedScreenOptions)
        
        if len(widgetHeader) <= 0:
            if cleanedScreenOptions.startswith("|"):
                cleanedScreenOptions = cleanedScreenOptions.replace("|", "")
                pipedFrom = ""
                if cleanedScreenOptions.startswith("{"):
                    pipedFrom = cleanedScreenOptions.split("}")[0] + "}:"
                cleanedScreenOptions = pipedFrom + ":".join(cleanedScreenOptions.split(":")[2:])
                cleanedScreenOptions = cleanedScreenOptions.replace(">X:0:", "")
            
            widgetHeader = ":".join(cleanedScreenOptions.split(":")[:4])
            if "i " in screenOptions:
                widgetHeader = (
                    f'{":".join(widgetHeader.split(":")[:3])}:i:'
                    f'{cleanedScreenOptions.split("i ")[-1]}'
                )
        
        return widgetHeader
    
    # ------------------------------------------------------------------ fit to the window width
    _ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

    @staticmethod
    def availableWidth(default=180):
        """Columns the dashboard may use: the Final Results window of the multi-window UI, else the terminal."""
        try:
            from pkscreener.classes import tui
            ui = tui.get_ui()
            if ui is not None and ui.active:
                size = getattr(ui, "_pty_size", None)
                if size:
                    return max(20, int(size[1]))
        except Exception:
            pass
        try:
            return max(20, shutil.get_terminal_size((default, 24)).columns)
        except Exception:
            return default

    @classmethod
    def tableWidth(cls, tabulated):
        """Widest line of a rendered table in terminal cells (colour codes ignored)."""
        from rich.cells import cell_len
        return max([cell_len(cls._ANSI.sub("", line)) for line in str(tabulated).splitlines()] + [0])

    @staticmethod
    def _inWindows():
        try:
            from pkscreener.classes import tui
            return tui.is_active()
        except Exception:
            return False

    def _highlightFor(self, option):
        """Rows/columns to highlight for the widget of ``option`` at its current grid position."""
        position = self.monitorPositions.get(option)
        data = self.widgets.get(option)
        if position is None or data is None:
            return [], []
        startRow, startCol = position
        rows = [startRow] + [startRow + 1 + i for i in range(len(data) + 1)]
        return rows, list(range(startCol, startCol + len(data.columns)))

    BLINK_ON, BLINK_OFF = "\x1b[5m", "\x1b[25m"
    HEAVY = "\x1b[1;92m"

    def _trackArrivals(self, option, df):
        """A symbol that shows up in a widget for the first time blinks and rings (once per batch)."""
        from pkscreener.classes import ImageUtility
        try:
            names = [ImageUtility.PKImageTools.stockNameFromDecoratedName(str(x)) for x in df.index]
        except Exception:
            return
        seen = self.seenStocks.setdefault(option, set())
        new = [n for n in names if n not in seen]
        seen.update(names)
        if not new or not self.alertNewArrivals or "RUNNER" in os.environ:
            return                          # unattended runs: no blinking, no beeping - just the results, fast
        until = time.time() + max(0.0, float(self.blinkSeconds))
        blink = self.blinkRows.setdefault(option, {})
        for name in new:
            blink[name] = until
        self._beep()

    def _blinkRemaining(self):
        """Seconds until the last blinking row stops (0 when none blinks)."""
        now = time.time()
        return max([until - now for d in self.blinkRows.values() for until in d.values()] + [0.0])

    def _blinking(self, option=None):
        now = time.time()
        sources = [self.blinkRows.get(option, {})] if option else list(self.blinkRows.values())
        return {n for d in sources for n, until in d.items() if until > now}

    def _beep(self):
        """newArrivalBeeps quick beeps; never blocks the caller, never overlaps, never in unattended runs."""
        count = int(self.newArrivalBeeps or 0)
        now = time.time()
        if count <= 0 or "RUNNER" in os.environ or now - self.lastBeepAt < 1.0:
            return
        self.lastBeepAt = now

        def ring():
            from pkscreener.classes import tui
            for i in range(count):
                if not tui.bell():
                    try:
                        sys.stdout.write("\a")
                        sys.stdout.flush()
                    except Exception:
                        pass
                if i < count - 1:
                    time.sleep(0.12)
        if self.beepSync:
            ring()
        else:
            threading.Thread(target=ring, daemon=True, name="pk-monitor-beep").start()

    def _mergeLive(self, option, live_df):
        previous = self.rawResults.get(option)
        if previous is None or previous.empty:
            return live_df
        common = [c for c in live_df.columns if c in previous.columns]
        if not common:
            return None                      # live rows in another shape: keep showing the last results
        merged = previous.copy()
        known = live_df.index.intersection(previous.index)
        if len(known):
            merged.loc[known, common] = live_df.loc[known, common]
        fresh = live_df.loc[~live_df.index.isin(previous.index)].reindex(columns=previous.columns)
        return pd.concat([merged, fresh]) if len(fresh) else merged

    def _eraseClassicFrame(self):
        """Classic console: move back over the dashboard printed last time (it is repainted in place)."""
        if not self.monitor_df.empty and not self._inWindows():
            OutputControls().moveCursorUpLines(self.lines)
            try:
                sys.stdout.write("\x1b[J")      # and clear below: the new frame may be shorter
            except Exception:
                pass

    def dropWidget(self, option, chosenMenu="", dbTimestamp=""):
        """A scan ended with no results: remove its widget (if it had one, even a live one) and repaint."""
        if self.isPinnedSingleMonitorMode or option not in self.widgets:
            return False
        del self.widgets[option]
        if option in self.widgetOrder:
            self.widgetOrder.remove(option)
        self.rawResults.pop(option, None)
        self.seenStocks.pop(option, None)
        self.blinkRows.pop(option, None)
        self._eraseClassicFrame()
        self.relayout(self.maxNumResultsPerRow)
        from pkscreener.classes import ImageUtility
        self._displayMonitorOutput(option, chosenMenu or "", dbTimestamp or "", False, None, [], [], None,
                                   ImageUtility, live=True)
        return True

    def relayout(self, perRow):
        """Re-arrange the widgets with ``perRow`` per row, keeping what each widget last showed."""
        from pkscreener.classes import ImageUtility
        self.maxNumResultsPerRow = max(1, int(perRow))
        self._computePositions(filledOnly=True)
        self._initializeMonitorDataFrame()
        for option, data in self.widgets.items():
            position = self.monitorPositions.get(option)
            if position is not None:
                self._fillWidget(data, option, position, ImageUtility, flush=False)
        self._flushCells()

    def _occupied(self):
        """{(row, col)} of the grid cells that belong to a widget that has results."""
        cells = set()
        for option, (row, col) in self.monitorPositions.items():
            data = self.widgets.get(option)
            if data is None:
                continue
            for r in range(row, row + len(data) + 1):
                for c in range(col, col + len(data.columns)):
                    cells.add((r, c))
        return cells

    def _renderGrid(self, option):
        """
        The dashboard text. Only cells that belong to a widget with results are drawn - no grid for a
        widget that has nothing yet - and rows that stay empty are left out. The latest widget gets a
        thick bright border when ``focusLatest`` is on; ``latestSpan`` says where it is.
        """
        from pkscreener.classes import Utility
        from pkscreener.classes.tui.menu_model import strip_ansi
        from rich.cells import cell_len
        self.latestSpan = None
        occupied = self._occupied()
        if not occupied or self.monitor_df.empty:
            return ""
        raw = colorText.miniTabulator().tb.tabulate(
            self.monitor_df, tablefmt=colorText.No_Pad_GridFormat, headers=(), showindex=False,
            missingval="", maxcolwidths=Utility.tools.getMaxColumnWidths(self.monitor_df))
        position = self.monitorPositions.get(option)
        data = self.widgets.get(option)
        latest = None
        if self.focusLatest and position is not None and data is not None:
            latest = (position[0], position[0] + len(data), position[1], position[1] + len(data.columns) - 1)
        r0, r1, c0, c1 = latest or (-9, -9, -9, -9)
        heavy = self.HEAVY
        brand = "PKSCREENER"
        letter = 0
        out, span_lines = [], {}
        widths = None
        border = -1
        row = -1
        for line in raw.splitlines():
            if line.startswith("+"):
                border += 1
                segs = line.split("+")[1:-1]
                widths = widths or [len(x) for x in segs]
                text = ""
                for k in range(len(segs) + 1):
                    corner = any(cell in occupied for cell in
                                 ((border - 1, k - 1), (border - 1, k), (border, k - 1), (border, k)))
                    mark = brand[letter % len(brand)]
                    letter += 1
                    on_frame = latest is not None and c0 <= k <= c1 + 1 and r0 <= border <= r1 + 1 and (
                        border in (r0, r1 + 1) or k in (c0, c1 + 1))
                    text += (f"{heavy}{mark}{colorText.END}" if on_frame else mark) if corner else " "
                    if k < len(segs):
                        edge = (border - 1, k) in occupied or (border, k) in occupied
                        if not edge:
                            text += " " * len(segs[k])
                        elif latest is not None and c0 <= k <= c1 and border in (r0, r1 + 1):
                            text += f"{heavy}{'━' * len(segs[k])}{colorText.END}"
                        else:
                            text += segs[k]
                key = ("b", border)
            else:
                row += 1
                parts = line.split("|")
                n = len(parts) - 2
                if n < 1 or parts[0] or parts[-1]:
                    out.append(line)
                    continue
                text = ""
                for k in range(n + 1):
                    bar = (row, k - 1) in occupied or (row, k) in occupied
                    if not bar:
                        text += " "
                    elif latest is not None and r0 <= row <= r1 and k in (c0, c1 + 1):
                        text += f"{heavy}┃{colorText.END}"
                    else:
                        text += "|"
                    if k < n:
                        cell = parts[k + 1]
                        text += cell if (row, k) in occupied else " " * cell_len(strip_ansi(cell))
                key = ("r", row)
            if not strip_ansi(text).strip():
                continue                                    # nothing of any widget on this line
            text = re.sub(r" +$", "", text)
            span_lines[key] = len(out)
            out.append(text)
        if latest is not None and widths:
            top, bottom = span_lines.get(("b", r0)), span_lines.get(("b", r1 + 1))
            if top is not None and bottom is not None:
                self.latestSpan = {"top": top, "bottom": bottom,
                                   "left": sum(widths[:c0]) + c0, "right": sum(widths[:c1 + 1]) + c1 + 1}
        return "\n".join(out)

    def _tabulate(self, option, highlightRows, highlightCols):
        from pkscreener.classes import Utility
        if not self.isPinnedSingleMonitorMode:
            return self._renderGrid(option)
        return colorText.miniTabulator().tabulate(
            self.monitor_df,
            tablefmt=colorText.No_Pad_GridFormat,
            headers="keys" if self.isPinnedSingleMonitorMode else (),
            highlightCharacter=colorText.HEAD + "=" + colorText.END,
            showindex=self.isPinnedSingleMonitorMode,
            highlightedRows=highlightRows,
            highlightedColumns=highlightCols,
            maxcolwidths=Utility.tools.getMaxColumnWidths(self.monitor_df),
            missingval=""
        )

    def fitToWidth(self, option, highlightRows, highlightCols, width=None):
        """
        Render the dashboard so that no line is wider than the window: fewer widgets per row (the rest
        wrap to the next row) when it is too wide, more - up to the configured number - when there is
        room. The console font is never touched. Returns the rendered table.
        """
        width = width or self.availableWidth()
        tabulated = self._tabulate(option, highlightRows, highlightCols)
        if "RUNNER" in os.environ:
            return tabulated                # nobody looks at the layout: skip the fitting passes
        perRow = self.maxNumResultsPerRow
        cap = min(self.configuredResultsPerRow, max(1, len(self.widgets)))
        while self.tableWidth(tabulated) > width and perRow > 1:
            perRow -= 1
            self.relayout(perRow)
            tabulated = self._tabulate(option, highlightRows, highlightCols)
        # More widgets per row only when there is more room (a wider window) or one more widget to place -
        # not because this refresh happens to be narrower: that made widgets hop between rows and back.
        mayGrow = width > self._fitWidth or len(self.widgets) > self._fitCount
        self._fitWidth, self._fitCount = width, len(self.widgets)
        used = max(1, min(perRow, len(self.widgets)))
        widget_w = self.tableWidth(tabulated) / used
        while mayGrow and perRow < cap and widget_w * (perRow + 1) <= width:
            self.relayout(perRow + 1)
            wider = self._tabulate(option, highlightRows, highlightCols)
            if self.tableWidth(wider) > width:
                self.relayout(perRow)               # that one did not fit after all
                break
            perRow, tabulated = perRow + 1, wider
        return tabulated

    # ------------------------------------------------------------------ unattended prompts
    MAX_SAME_PROMPT = 3

    def activeStages(self):
        """Number of scans chained in the running monitor option (``A:>|B:>|C`` is 3); only the last one's
        stocks are the result that belongs in the widget."""
        return 1 + str(self.activeOption or "").count(">|")

    def defaultAnswer(self, prompt=""):
        """The answer to a question a scan asks while the monitor runs: nobody is there to type, so take the
        default (an empty answer; every prompt reads ``input() or default``). A question that is asked again
        and again, because it will not take the default, ends the scan (``EOFError``) instead of spinning.
        Before the first monitor scan has started (terms, login, OTP) a person is still needed: ``NotImplemented``
        tells the caller to ask normally."""
        if self.activeOption is None:
            return NotImplemented
        text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", str(prompt)).strip()
        if text and text == getattr(self, "_lastPrompt", None):
            self._promptRepeats = getattr(self, "_promptRepeats", 0) + 1
        else:
            self._lastPrompt, self._promptRepeats = text, 1
        default_logger().debug(f"Monitor mode: taking the default for prompt {text!r}")
        if self._promptRepeats > self.MAX_SAME_PROMPT:
            self._lastPrompt, self._promptRepeats = None, 0
            raise EOFError(f"monitor mode cannot answer: {text}")
        return ""

    def refreshLive(self, rows, option=None):
        """Partial update from the stocks found so far in the running scan (multi-window UI)."""
        option = option or self.activeOption
        if not rows or option is None or option not in self.monitors or self.isPinnedSingleMonitorMode:
            return False
        try:
            df = pd.DataFrame(list(rows))
            if "Stock" not in df.columns:
                return False
            self.refresh(screen_df=df.set_index("Stock"), screenOptions=option, chosenMenu="live scan",
                         dbTimestamp="live", telegram=False, live=True)
            return True
        except Exception as e:
            default_logger().debug(f"Live monitor update skipped: {e}")
            return False

    def _displayMonitorOutput(
        self, screenOptions, chosenMenu, dbTimestamp, telegram, telegram_df,
        highlightRows, highlightCols, monitorPosition, ImageUtility, live=False
    ):
        """Display the formatted monitor output."""
        from pkscreener.classes import Utility
        
        latestScanMenuOption = (
            f"  [+] {dbTimestamp} (Dashboard) > "
            f"{chosenMenu[:190]} [{screenOptions}]"
        )
        header, table, console = self._renderFrame(screenOptions, latestScanMenuOption, highlightRows,
                                                   highlightCols, Utility)
        from pkscreener.classes import tui
        span = None
        if self.latestSpan and self.focusLatest:         # +1: the header line above the table
            span = dict(self.latestSpan, top=self.latestSpan["top"] + 1, bottom=self.latestSpan["bottom"] + 1)
        if self._inWindows() and tui.show_dashboard(
                "" if table is None else f"{colorText.FAIL}{latestScanMenuOption[:200]}{colorText.END}\n{console}",
                span=span, blink=self._blinkRemaining()):
            pass            # multi-window UI: the Final window got the whole frame in one step
        elif table is not None:
            OutputControls().printOutput(
                colorText.FAIL + header[:200] + colorText.END, enableMultipleLineOutput=True)
            OutputControls().printOutput(console, enableMultipleLineOutput=True)
        if live:
            return
        # Handle alerts and Telegram updates
        self._handleAlertsAndTelegram(
            screenOptions, chosenMenu, dbTimestamp, telegram, telegram_df,
            self.lines, monitorPosition
        )

    def _renderFrame(self, screenOptions, latestScanMenuOption, highlightRows, highlightCols, Utility):
        """Build the dashboard: (header, table, text to print). ``table`` is None when no scan has results yet."""
        if not self.isPinnedSingleMonitorMode and not self.widgets:
            self.lines = 0
            return latestScanMenuOption, None, None
        # Render main table, no wider than the window
        if self.isPinnedSingleMonitorMode:
            tabulated_results = self._tabulate(screenOptions, highlightRows, highlightCols)
        else:
            tabulated_results = self.fitToWidth(screenOptions, highlightRows, highlightCols)
        
        # Render console output (with hidden columns removed)
        console_results = self._getConsoleResults(tabulated_results, Utility)
        self.lines = len(tabulated_results.splitlines())
        return (latestScanMenuOption, tabulated_results,
                tabulated_results if not self.isPinnedSingleMonitorMode else console_results)
    
    def _getConsoleResults(self, tabulated_results, Utility):
        """Get console results with hidden columns removed."""
        if not self.isPinnedSingleMonitorMode:
            return tabulated_results
        
        copyScreenResults = self.monitor_df.copy()
        hiddenColumns = self.hiddenColumns.split(",")
        
        for col in copyScreenResults.columns:
            if col in hiddenColumns:
                copyScreenResults.drop(col, axis=1, inplace=True, errors="ignore")
        
        try:
            return colorText.miniTabulator().tabulate(
                copyScreenResults,
                headers="keys",
                tablefmt=colorText.No_Pad_GridFormat,
                maxcolwidths=Utility.tools.getMaxColumnWidths(copyScreenResults)
            )
        except:
            return tabulated_results
    
    def _handleAlertsAndTelegram(
        self, screenOptions, chosenMenu, dbTimestamp, telegram, telegram_df,
        numRecords, monitorPosition
    ):
        """Handle alert sounds and Telegram updates."""
        from pkscreener.classes import Utility
        
        self._notifySubscribers(screenOptions, chosenMenu, dbTimestamp)
        shouldAlert = (
            (screenOptions in self.alertOptions and numRecords > 1) or
            len(self.alertStocks) > 0
        )
        
        if not telegram and shouldAlert:
            Utility.tools.alertSound(beeps=5)
        
        if not self.isPinnedSingleMonitorMode:
            if telegram:
                self.updateIfRunningInTelegramBotMode(
                    screenOptions, chosenMenu, dbTimestamp, telegram, telegram_df
                )
        else:
            pinnedAlertCondition = (
                (screenOptions in self.alertOptions and numRecords > 3) or
                len(self.alertStocks) > 0
            )
            
            if pinnedAlertCondition:
                self._handlePinnedModeAlert(
                    screenOptions, chosenMenu, dbTimestamp, telegram_df
                )
                Utility.tools.alertSound(beeps=5)
            
            sleep(self.pinnedIntervalWaitSeconds)
    
    def _handlePinnedModeAlert(self, screenOptions, chosenMenu, dbTimestamp, telegram_df):
        """Pinned single monitor mode: subscribers are alerted by _notifySubscribers for every mode."""
        return None

    def _notifySubscribers(self, screenOptions, chosenMenu, dbTimestamp):
        """
        Send the stocks that just appeared in this scan to everyone subscribed to it.

        Works in grid and pinned mode alike (the old path only ran in pinned mode on a CI
        runner). Does nothing unless SUBSCRIPTION_ENABLED and there are new stocks, so the DB
        is only queried when an alert is actually due.
        """
        if not self.alertStocks:
            return []
        try:
            import pkscreener.classes.AlertSubscriptions as AlertSubs
            if not AlertSubs.isSubscriptionEnabled():
                return []
            from pkscreener.classes import ImageUtility
            source = getattr(self, "_alertSourceDf", None)
            if source is None or source.empty:
                return []
            alerted = source.reset_index()
            keep = alerted["Stock"].apply(
                lambda x: ImageUtility.PKImageTools.stockNameFromDecoratedName(str(x)) in self.alertStocks)
            alerted = alerted[keep].set_index("Stock")
            if alerted.empty:
                return []
            _, notify_df = self._prepareGridModeData(alerted, ImageUtility, True, maxRows=50)
            if notify_df is None or len(notify_df) == 0:
                return []
            output = self.updateIfRunningInTelegramBotMode(
                screenOptions, chosenMenu, dbTimestamp, False, notify_df, maxcolwidths=None
            )
            if not output:
                return []
            from PKDevTools.classes.DBManager import DBManager
            return AlertSubs.notifySubscribers(
                DBManager(), self.getScanOptionName(screenOptions), output
            )
        except Exception as e:
            default_logger().debug(e, exc_info=True)
            return []

    # ========================================================================
    # Telegram Integration
    # ========================================================================
    
    def updateDataFrameForTelegramMode(self, telegram, screen_monitor_df):
        """
        Prepare DataFrame for Telegram display.
        
        Strips color codes and formats values for Telegram's text display.
        
        Args:
            telegram: Whether Telegram mode is active
            screen_monitor_df: The monitor DataFrame
            
        Returns:
            DataFrame formatted for Telegram, or None
        """
        if not telegram:
            return None
        
        telegram_df = screen_monitor_df[["Stock", "LTP", "Ch%", "Vol"]]
        
        try:
            # Clean stock names
            telegram_df.loc[:, "Stock"] = telegram_df.loc[:, "Stock"].apply(
                lambda x: x.split('\x1b')[3].replace('\\', '') if 'http' in x else x
            )
            
            # Clean color codes from numeric columns
            color_codes = [
                colorText.FAIL, colorText.GREEN, colorText.WARN,
                colorText.BOLD, colorText.END
            ]
            for col in ["LTP", "Ch%", "Vol"]:
                telegram_df.loc[:, col] = telegram_df.loc[:, col].apply(
                    lambda x: self._stripColorCodes(x, color_codes)
                )
            
            # Format values
            telegram_df.loc[:, "LTP"] = telegram_df.loc[:, "LTP"].apply(
                lambda x: str(int(round(float(x), 0)))
            )
            telegram_df.loc[:, "Ch%"] = telegram_df.loc[:, "Ch%"].apply(
                lambda x: f'{int(round(float(x.replace("%", "")), 0))}%'
            )
            telegram_df.loc[:, "Vol"] = telegram_df.loc[:, "Vol"].apply(
                lambda x: f'{int(round(float(x.replace("x", "")), 0))}x'
            )
            
            with SuppressOutput(suppress_stderr=True, suppress_stdout=True):
                for col in telegram_df.columns:
                    telegram_df[col] = telegram_df[col].astype(str)
        except:
            pass
        
        return telegram_df
    
    def _stripColorCodes(self, value, color_codes):
        """Strip color codes from a value."""
        result = value
        for code in color_codes:
            result = result.replace(code, "")
        return result
    
    def updateIfRunningInTelegramBotMode(
        self, screenOptions, chosenMenu, dbTimestamp, telegram, telegram_df,
        maxcolwidths=None
    ):
        """
        Generate output for Telegram bot mode.
        
        Creates formatted HTML output suitable for Telegram messages.
        
        Args:
            screenOptions: Current screen options string
            chosenMenu: Menu path chosen
            dbTimestamp: Data timestamp
            telegram: Whether to save to file
            telegram_df: DataFrame for Telegram
            maxcolwidths: Column width limits
            
        Returns:
            str: Formatted output string
        """
        maxcolwidths = maxcolwidths if maxcolwidths is not None else [None, None, 4, 3]
        result_output = ""
        telegram_df_tabulated = ""
        
        if telegram_df is not None:
            STD_ENCODING = sys.stdout.encoding if sys.stdout is not None else 'utf-8'
            
            try:
                telegram_df_tabulated = colorText.miniTabulator().tabulate(
                    telegram_df,
                    headers="keys",
                    tablefmt=colorText.No_Pad_GridFormat,
                    showindex=False,
                    maxcolwidths=maxcolwidths
                ).encode("utf-8").decode(STD_ENCODING)
                
                # Clean up formatting
                telegram_df_tabulated = self._cleanTelegramOutput(telegram_df_tabulated)
            except Exception as e:
                default_logger().debug(e, exc_info=True)
            
            # Build output string
            choiceSegments = chosenMenu.split(">")
            optionName = self.getScanOptionName(screenOptions)
            
            if len(choiceSegments) >= 4 or len(choiceSegments[-1]) <= 10:
                chosenMenu = f"{choiceSegments[-2]}>{choiceSegments[-1]}"
            else:
                chosenMenu = f"{choiceSegments[-1]}"
            
            if not telegram:
                result_output = (
                    f"Latest data as of {dbTimestamp}\n"
                    f"<b>[{optionName}] {chosenMenu}</b> [{screenOptions}]\n"
                    f"<pre>{telegram_df_tabulated}</pre>"
                )
            else:
                result_output = (
                                    f"🔔 {dbTimestamp} IST <b>[{optionName}]\n"
                                    f"{chosenMenu}</b>\n"
                                    f"<pre>{telegram_df_tabulated}</pre>"
                                )
            
            # Save to file if in Telegram mode
            if telegram:
                self._saveTelegramOutput(result_output)
        
        return result_output
    
    def _cleanTelegramOutput(self, text):
        """Clean up formatting in Telegram output."""
        replacements = [
            ("-K-----S-----C-----R", "-K-----S----C---R"),
            ("%  ", "% "),
            ("=K=====S=====C=====R", "=K=====S====C===R"),
            ("Vol  |", "Vol|"),
            ("x  ", "x"),
            ("-E-----N-----E-----R", "-E-----N----E---R"),
            ("=E=====N=====E=====R", "=E=====N====E===R"),
        ]
        
        result = text
        for old, new in replacements:
            result = result.replace(old, new)
        return result
    
    def _saveTelegramOutput(self, result_output):
        """Save Telegram output to file."""
        try:
            filePath = os.path.join(
                Archiver.get_user_data_dir(),
                f"monitor_outputs_{self.monitorIndex}.txt"
            )
            # Write to a temp file and swap it in, so that a reader (the bot) never sees
            # a half-written file.
            tmpPath = f"{filePath}.{os.getpid()}.tmp"
            try:
                with open(tmpPath, "w") as f:
                    f.write(result_output)
                os.replace(tmpPath, filePath)
            finally:
                if os.path.exists(tmpPath):
                    os.remove(tmpPath)
        except Exception:
            pass
    
    # ========================================================================
    # Utility Methods
    # ========================================================================
    
    def getScanOptionName(self, screenOptions):
        """
        Get a human-readable name for screen options.
        
        Looks up predefined scan names or generates a formatted name
        from the option string.
        
        Args:
            screenOptions: The screen options string
            
        Returns:
            str: Human-readable option name
        """
        from pkscreener.classes.MenuOptions import PREDEFINED_SCAN_MENU_VALUES
        
        if screenOptions is None:
            return ""
        
        baseIndex = 12
        baseIndices = str(screenOptions).split(":")
        if len(baseIndices) > 1:
            baseIndex = baseIndices[1]
        
        choices = (
            f"--systemlaunched -a y -e -o "
            f"'{str(screenOptions).replace('C:', 'X:').replace('D:', '')}'"
        )
        
        indexNum = -1
        try:
            indexNum = PREDEFINED_SCAN_MENU_VALUES.index(choices)
        except:
            pass
        
        optionName = str(screenOptions).replace(':D', '').replace(':', '_')
        
        if indexNum >= 0:
            if '>|' in choices:
                optionName = f"P_1_{indexNum + 1}_{baseIndex}"
        
        return optionName
