#!/usr/bin/python3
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

"""
PKCliRunner - Refactored CLI Runner for PKScreener

This module handles the CLI application execution, including:
- Intraday analysis report generation
- Progress status updates
- Monitor and piped scan handling
- Configuration duration management

Classes:
    PKCliRunner: Main CLI runner for scan execution and result piping
    IntradayAnalysisRunner: Handles intraday analysis report generation
    CliConfigManager: Manages CLI-specific configuration and TOS validation
"""

import os
import re
import shutil
import sys
import traceback
from time import sleep

from PKDevTools.classes.ColorText import colorText
from PKDevTools.classes.log import default_logger
from pkscreener.classes import tui as pktui
from PKDevTools.classes.PKDateUtilities import PKDateUtilities
from PKDevTools.classes.OutputControls import OutputControls
from PKDevTools.classes import Archiver

import pkscreener.classes.ConfigManager as ConfigManager


class PKCliRunner:
    """
    Handles CLI execution flow including application running, piped scans, and monitor modes.
    
    This class manages the core execution logic for command-line operations including
    progress tracking, configuration updates, and chaining multiple scans together
    through pipe operations.
    """
    
    def __init__(self, config_manager, args):
        """
        Initialize the CLI runner with configuration and command line arguments.
        
        Args:
            config_manager: Configuration manager instance that holds application settings
            args: Parsed command line arguments from argparse
        """
        self.config_manager = config_manager
        self.args = args
        self.results = None
        self.result_stocks = None
        self.plain_results = None
        self.db_timestamp = None
        self.elapsed_time = 0
        self.start_time = None
    
    def update_progress_status(self, monitor_options=None):
        """
        Update progress status for display in the console or Telegram bot.
        
        This method generates a progress status string that shows which scan is
        currently running, formats the options appropriately, and updates the
        args object with the current progress information.
        
        Args:
            monitor_options: Optional string of monitor options. If provided,
                            these override the options from self.args.
        
        Returns:
            tuple: (args, choices) where args is the updated arguments object
                  and choices is a string representing the menu choices.
        """
        from pkscreener.classes.MenuOptions import PREDEFINED_SCAN_MENU_TEXTS, PREDEFINED_SCAN_MENU_VALUES
        
        choices = ""
        try:
            if self.args.systemlaunched or monitor_options is not None:
                options_to_use = self.args.options if monitor_options is None else monitor_options
                choices = f"--systemlaunched -a y -e -o '{options_to_use.replace('C:','X:').replace('D:','')}'"
                
                from pkscreener.classes.MenuOptions import INDICES_MAP
                search_choices = choices
                for index_key in INDICES_MAP.keys():
                    if index_key.isnumeric():
                        search_choices = search_choices.replace(f"X:{index_key}:", "X:12:")
                
                index_num = PREDEFINED_SCAN_MENU_VALUES.index(search_choices)
                selected_index_option = choices.split(":")[1]
                choices = f"P_1_{str(index_num + 1)}_{str(selected_index_option)}" if ">|" in choices else choices
                self.args.progressstatus = f"  [+] {choices} => Running {choices}"
                self.args.usertag = PREDEFINED_SCAN_MENU_TEXTS[index_num]
                self.args.maxdisplayresults = 5000
        except Exception as e:
            default_logger().debug(f"Error handling predefined scan: {e}")
            choices = ""
        
        return self.args, choices
    
    def check_intraday_component(self, monitor_option):
        """
        Check and handle intraday component in monitor option string.
        
        Parses the monitor option to detect intraday scan components and updates
        the configuration accordingly.
        
        Args:
            monitor_option: Monitor option string that may contain intraday indicators
        
        Returns:
            str: Modified monitor option with intraday component removed if present
        """
        last_component = monitor_option.split(":")[-1]
        if "i" not in last_component:
            possible_positions = monitor_option.split(":i")
            if len(possible_positions) > 1:
                last_component = f"i {possible_positions[1]}"
        
        if "i" in last_component:
            # Switch to intraday scan
            monitor_option = monitor_option.replace(last_component, "")
            self.args.intraday = last_component.replace("i", "").strip()
            self.config_manager.toggleConfig(candleDuration=self.args.intraday, clearCache=False)
        else:
            # Switch to daily scan
            self.args.intraday = None
            self.config_manager.toggleConfig(candleDuration='1d', clearCache=False)
        
        return monitor_option
    
    def update_config_durations(self):
        """
        Update configuration durations based on args options.
        
        Parses the options string to detect duration specifications and updates
        the configuration manager with appropriate candle duration settings for
        either daily or intraday scans.
        
        Returns:
            None
        """
        if self.args is None or self.args.options is None:
            return
        
        next_ones = self.args.options.split(">")
        if len(next_ones) > 1:
            monitor_option = next_ones[0]
            if len(monitor_option) == 0:
                return
            
            last_component = ":".join(monitor_option.split(":")[-2:])
            if "i" in last_component and "," not in last_component and " " in last_component:
                if "i" in last_component.split(":")[-2]:
                    last_component = last_component.split(":")[-2]
                else:
                    last_component = last_component.split(":")[-1]
                
                # Switch to intraday scan
                self.args.intraday = last_component.replace("i", "").strip()
                self.config_manager.toggleConfig(candleDuration=self.args.intraday, clearCache=False)
            else:
                # Switch to daily scan
                self.args.intraday = None
                self.config_manager.toggleConfig(candleDuration='1d', clearCache=False)
    
    def pipe_results(self, prev_output):
        """
        Pipe results from previous scan to next scan for chained analysis.
        
        This method enables chaining multiple scans together where the output
        of one scan becomes the input for the next scan. It parses the options
        string to determine the next scan configuration and prepares the input
        for the subsequent scan.
        
        Args:
            prev_output: Previous scan output dataframe containing stock data
        
        Returns:
            bool: True if piped scan should continue and has found stocks,
                 False if no piped scan is configured or no stocks found
        """
        if self.args is None or self.args.options is None:
            return False
        
        has_found_stocks = False
        next_ones = self.args.options.split(">")
        
        if len(next_ones) > 1:
            monitor_option = next_ones[1]
            if len(monitor_option) == 0:
                return False

            first_options = next_ones[0].strip().split(":")
            if (
                len(first_options) >= 4
                and first_options[2] == "51"
            ):
                from pkscreener.globals import (
                    _buildNewsOutlookSummaries,
                    sendMessageToTelegramChannel,
                )

                outlook_filter = {
                    "1": "positive",
                    "2": "negative",
                }.get(first_options[3])
                if outlook_filter is None:
                    message = "Invalid News Outlook sub-option in piped scan."
                    default_logger().warning(message)
                    OutputControls().printOutput(message)
                    return False
                matching_symbols = []
                if prev_output is not None and not prev_output.empty:
                    (
                        _,
                        _,
                        matching_symbols,
                    ) = _buildNewsOutlookSummaries(
                        prev_output,
                        is_news_scan=True,
                        outlook_filter=outlook_filter,
                        return_symbols=True,
                    )
                matching_symbols = {
                    str(symbol).strip().upper().split(".", 1)[0]
                    for symbol in matching_symbols
                }
                if prev_output is not None and not prev_output.empty:
                    stock_values = (
                        prev_output["Stock"].astype(str)
                        if "Stock" in prev_output.columns
                        else prev_output.index.astype(str)
                    )
                    normalized_stocks = stock_values.map(
                        lambda symbol: symbol.strip().upper().split(".", 1)[0]
                    )
                    prev_output = prev_output.loc[
                        normalized_stocks.isin(matching_symbols)
                    ].copy()
                if not matching_symbols or prev_output is None or prev_output.empty:
                    message = (
                        f"No volume-gainer stocks had a {outlook_filter} news outlook."
                    )
                    OutputControls().printOutput(message)
                    if self.args.user is not None:
                        sendMessageToTelegramChannel(
                            message=message, user=self.args.user
                        )
                    return False
            
            last_component = ":".join(monitor_option.split(":")[-2:])
            if "i" in last_component and "," not in last_component and " " in last_component:
                if "i" in last_component.split(":")[-2]:
                    last_component = last_component.split(":")[-2]
                else:
                    last_component = last_component.split(":")[-1]
                
                # Switch to intraday scan
                monitor_option = monitor_option.replace(last_component, "")
                self.args.intraday = last_component.replace("i", "").strip()
                self.config_manager.toggleConfig(candleDuration=self.args.intraday, clearCache=False)
            else:
                # Switch to daily scan
                self.args.intraday = None
                self.config_manager.toggleConfig(candleDuration='1d', clearCache=False)
            
            if monitor_option.startswith("|"):
                monitor_option = monitor_option.replace("|", "")
                monitor_options = monitor_option.split(":")
                
                if monitor_options[0].upper() in ["X", "C"] and monitor_options[1] != "0":
                    monitor_options[1] = "0"
                    monitor_option = ":".join(monitor_options)
                
                if "B" in monitor_options[0].upper() and monitor_options[1] != "30":
                    monitor_option = ":".join(monitor_options).upper().replace(
                        f"{monitor_options[0].upper()}:{monitor_options[1]}",
                        f"{monitor_options[0].upper()}:30:{monitor_options[1]}"
                    )
                
                # Pipe output from previous run
                if prev_output is not None and not prev_output.empty:
                    try:
                        prev_output.set_index("Stock", inplace=True)
                    except Exception:
                        pass  # Index may already be set or column may not exist
                    
                    prev_output_results = prev_output[~prev_output.index.duplicated(keep='first')]
                    prev_output_results = prev_output_results.index
                    has_found_stocks = len(prev_output_results) > 0
                    prev_output_results = ",".join(prev_output_results)
                    monitor_option = monitor_option.replace(":D:", ":")
                    monitor_option = f"{monitor_option}:{prev_output_results}"
            
            self.args.options = monitor_option.replace("::", ":")
            self.args.options = self.args.options + ":D:>" + ":D:>".join(next_ones[2:])
            self.args.options = self.args.options.replace("::", ":")
            return True and has_found_stocks
        
        return False
    
    def update_config(self):
        """
        Update configuration based on command line arguments.
        
        Applies settings from parsed arguments to the configuration manager,
        including intraday/daily scan settings and period/duration parameters.
        
        Returns:
            None
        """
        if self.args is None:
            return
        
        self.config_manager.getConfig(ConfigManager.parser)
        
        if self.args.intraday:
            self.config_manager.toggleConfig(candleDuration=self.args.intraday, clearCache=False)
            if (self.config_manager.candlePeriodFrequency not in ["d", "mo"] or 
                self.config_manager.candleDurationFrequency not in ["m"]):
                self.config_manager.period = "1d"
                self.config_manager.duration = self.args.intraday
                self.config_manager.setConfig(ConfigManager.parser, default=True, showFileCreatedText=False)
        elif (self.config_manager.candlePeriodFrequency not in ["y", "max", "mo"] or 
              self.config_manager.candleDurationFrequency not in ["d", "wk", "mo", "h"]):
            if self.args.answerdefault is not None or self.args.systemlaunched:
                self.config_manager.period = "1y"
                self.config_manager.duration = "1d"
                self.config_manager.setConfig(ConfigManager.parser, default=True, showFileCreatedText=False)


class IntradayAnalysisRunner:
    """
    Handles intraday analysis report generation and management.
    
    This class is responsible for generating comprehensive intraday analysis
    reports for multiple scan configurations, managing piped scans, and
    producing final outcome summaries.
    """
    
    def __init__(self, config_manager, args):
        """
        Initialize the intraday analysis runner.
        
        Args:
            config_manager: Configuration manager instance for accessing settings
            args: Parsed command line arguments
        """
        self.config_manager = config_manager
        self.args = args
    
    def generate_reports(self):
        """
        Generate intraday analysis reports for all configured scans.
        
        This method orchestrates the complete intraday analysis process:
        1. Configures display settings
        2. Runs multiple scan configurations in sequence
        3. Handles piped scans between runs
        4. Processes results and generates final summaries
        5. Saves and sends final outcome reports
        
        Returns:
            None
        
        Raises:
            KeyboardInterrupt: If user interrupts the process
            Exception: Other exceptions are caught and logged
        """
        from pkscreener.globals import (
            main, isInterrupted, closeWorkersAndExit, 
            resetUserMenuChoiceOptions, showBacktestResults
        )
        from pkscreener.classes.MenuOptions import (
            menus, PREDEFINED_SCAN_MENU_TEXTS, 
            PREDEFINED_PIPED_MENU_ANALYSIS_OPTIONS, PREDEFINED_SCAN_MENU_VALUES
        )
        import pandas as pd
        from pkscreener.classes import Utility

        import uuid
        session_id = str(
            getattr(self.args, "triggertimestamp", None)
            or uuid.uuid4().hex
        )
        os.environ["PKSCREENER_ANALYSIS_SESSION_ID"] = session_id
        
        # Save and set max display results
        max_display_results = self.config_manager.maxdisplayresults
        self.config_manager.maxdisplayresults = 5000
        self.config_manager.setConfig(ConfigManager.parser, default=True, showFileCreatedText=False)
        
        run_options = []
        other_menus = []
        
        if len(self.args.options.split(":")) >= 4:
            run_options = [self.args.options]
        else:
            run_options = PREDEFINED_PIPED_MENU_ANALYSIS_OPTIONS
            if len(other_menus) > 0:
                run_options.extend(other_menus)
        
        optional_final_outcome_df = pd.DataFrame()
        cli_runner = PKCliRunner(self.config_manager, self.args)
        
        analysis_index = 1
        for run_option in run_options:
            run_option_name = f"--systemlaunched -a y -e -o '{run_option.replace('C:','X:').replace('D:','')}'"
            if run_option_name in PREDEFINED_SCAN_MENU_VALUES:
                index_num = PREDEFINED_SCAN_MENU_VALUES.index(run_option_name)
                run_option_name = f"P_1_{index_num + 1}"
            else:
                run_option_name = run_option
            
            self.args.progressstatus = f"  [+] {run_option_name} => Running Intraday Analysis: {analysis_index} of {len(run_options)}..."
            
            # Update analysis options
            analysis_options = run_option.split("|")
            analysis_options[-1] = analysis_options[-1].replace("X:", "C:")
            run_option = "|".join(analysis_options)
            self.args.options = run_option
            
            try:
                results, plain_results = main(userArgs=self.args, optionalFinalOutcome_df=optional_final_outcome_df)
                
                if self.args.pipedmenus is not None:
                    while self.args.pipedmenus is not None:
                        results, plain_results = main(
                            userArgs=self.args,
                            optionalFinalOutcome_df=optional_final_outcome_df,
                        )
                
                if isInterrupted():
                    closeWorkersAndExit()
                    return
                
                run_piped_scans = True
                while run_piped_scans:
                    run_piped_scans = cli_runner.pipe_results(plain_results)
                    if run_piped_scans:
                        self.args, _ = cli_runner.update_progress_status()
                        results, plain_results = main(
                            userArgs=self.args, 
                            optionalFinalOutcome_df=optional_final_outcome_df
                        )
                
                if (results is not None and
                    not results.empty and
                    len(results.columns) > 5):
                    if "%Chng" in results.columns and "EoDDiff" in results.columns:
                        if optional_final_outcome_df is None or optional_final_outcome_df.empty:
                            optional_final_outcome_df = results.copy()
                        else:
                            optional_final_outcome_df = pd.concat(
                                [optional_final_outcome_df, results],
                                axis=0,
                                ignore_index=False,
                            )
                        if "Pattern" in optional_final_outcome_df.columns:
                            optional_final_outcome_df.drop_duplicates(
                                subset=["Pattern", "Stock"],
                                keep="last",
                                inplace=True,
                            )
                
                optional_final_outcome_df = self._ensure_scan_row(optional_final_outcome_df, run_option_name)

                if (optional_final_outcome_df is not None and
                    "EoDDiff" not in optional_final_outcome_df.columns):
                    default_logger().warning(
                        "Intraday analysis did not produce EoDDiff; "
                        "retaining validated candle caches for this session"
                    )
                
                if isInterrupted():
                    break
                    
            except KeyboardInterrupt:
                closeWorkersAndExit()
                return
            except Exception as e:
                OutputControls().printOutput(e)
                if self.args.log:
                    traceback.print_exc()
            
            resetUserMenuChoiceOptions()
            analysis_index += 1
        
        # Restore settings
        self.config_manager.maxdisplayresults = max_display_results
        self.config_manager.setConfig(ConfigManager.parser, default=True, showFileCreatedText=False)
        
        # Save and send final outcome
        self._save_send_final_outcome(optional_final_outcome_df)

        session_dir = os.path.join(
            Archiver.get_user_data_dir(),
            ".pkscreener-analysis-sessions",
            session_id,
        )
        if os.path.isdir(session_dir):
            shutil.rmtree(session_dir)
        os.environ.pop("PKSCREENER_ANALYSIS_SESSION_ID", None)
    
    @staticmethod
    def _resolve_scan_name(name, fallback=""):
        """Map a "P_1_<n>" id (or a raw piped option) to the predefined scan's readable name."""
        from pkscreener.classes.MenuOptions import (
            PREDEFINED_PIPED_MENU_ANALYSIS_OPTIONS,
            PREDEFINED_SCAN_MENU_TEXTS,
        )
        value = "" if name is None or str(name).strip().lower() in ("nan", "none") else str(name).strip()
        if not value:
            return fallback
        match = re.search(r"P_1_(\d+)", value)
        if match:
            index = int(match.group(1)) - 1
            if 0 <= index < len(PREDEFINED_SCAN_MENU_TEXTS):
                return PREDEFINED_SCAN_MENU_TEXTS[index].strip()
        for index, piped_option in enumerate(PREDEFINED_PIPED_MENU_ANALYSIS_OPTIONS):
            c_segments = [seg.strip() for seg in piped_option.split("|") if seg.strip().startswith("C:")]
            if c_segments and any(seg in value for seg in c_segments) and index < len(PREDEFINED_SCAN_MENU_TEXTS):
                return PREDEFINED_SCAN_MENU_TEXTS[index].strip()
        return value

    @staticmethod
    def _ensure_scan_row(outcome_df, scan_name):
        """Make sure every analysed scan has a BASKET row, even when it produced no stocks."""
        import pandas as pd
        scan_name = str(scan_name).strip()
        if outcome_df is not None and not outcome_df.empty and {"Stock", "Pattern"} <= set(outcome_df.columns):
            present = (outcome_df["Stock"] == "BASKET") & (outcome_df["Pattern"].astype(str).str.strip() == scan_name)
            if present.any():
                return outcome_df
        placeholder = pd.DataFrame([{"Stock": "BASKET", "Pattern": scan_name}])
        if outcome_df is None or outcome_df.empty:
            return placeholder
        return pd.concat([outcome_df, placeholder], axis=0, ignore_index=True)

    def _build_scan_summary(self, outcome_df):
        """
        Build the cross-scan summary: one row per analysed scan, built from the same
        columns the individual scan analysis reports (basket value at alert / EOD /
        day-high, absolute and % gain, square-off result), best EOD performer first.
        """
        import pandas as pd
        if outcome_df is None or outcome_df.empty or "Stock" not in outcome_df.columns:
            return None
        baskets = outcome_df[outcome_df["Stock"] == "BASKET"].copy()
        if baskets.empty:
            return None
        if "Pattern" not in baskets.columns:
            baskets["Pattern"] = ""
        fallback_scan_name = str(getattr(self.args, "options", "") or "").replace("_", ":")
        baskets["Scan Name"] = [
            self._resolve_scan_name(p, f"{fallback_scan_name} (#{i + 1})")
            for i, p in enumerate(baskets["Pattern"])
        ]
        baskets = baskets.drop_duplicates(subset=["Scan Name"], keep="last")

        def numeric(column):
            return pd.to_numeric(baskets[column], errors="coerce") if column in baskets.columns else pd.Series(float("nan"), index=baskets.index)

        alert, eod, high = numeric("LTP@Alert"), numeric("EoDLTP"), numeric("DayHigh")
        summary = pd.DataFrame(index=baskets.index)
        summary["Scan Name"] = baskets["Scan Name"]
        # The scan's identifier exactly as stamped (e.g. P_1_36, P_1_2_12); blank if unknown.
        summary["Pattern"] = [
            "" if str(p).strip().lower() in ("nan", "none") else str(p).strip()
            for p in baskets["Pattern"]
        ]
        stocks = (baskets["AlertTime"].astype(str).str.extract(r"(\d+)\s+stocks")[0]
                  if "AlertTime" in baskets.columns else pd.Series(index=baskets.index, dtype=object))
        summary["Stocks"] = pd.to_numeric(stocks, errors="coerce").fillna(0).astype(int)
        summary["Basket Value@Alert"] = alert
        summary["Basket Value@EOD"] = eod
        summary["EoDDiff"] = numeric("EoDDiff")
        summary["EoD %"] = (100 * summary["EoDDiff"] / alert).round(2)
        summary["Basket Value@DayHigh"] = high
        summary["DayHighDiff"] = numeric("DayHighDiff")
        summary["DayHigh %"] = (100 * summary["DayHighDiff"] / alert).round(2)
        if "SqrOffDiff" in baskets.columns:
            summary["SqrOffDiff"] = numeric("SqrOffDiff")
        # Which alerts actually worked: price after the alert exceeded the alert-time price.
        total = summary["Stocks"].where(summary["Stocks"] > 0)
        high_ok, eod_ok = numeric("HighWorked"), numeric("EoDWorked")
        summary["Worked@High"] = [
            "" if pd.isna(n) or pd.isna(t) else f"{int(n)}/{int(t)}" for n, t in zip(high_ok, total)]
        summary["Worked@EoD"] = [
            "" if pd.isna(n) or pd.isna(t) else f"{int(n)}/{int(t)}" for n, t in zip(eod_ok, total)]
        summary["Outcome"] = [
            "" if pd.isna(e) else ("WORKED" if e > 0 else ("PARTIAL" if (not pd.isna(h) and h > 0) else "NOT WORKED"))
            for e, h in zip(numeric("EoDDiff"), numeric("DayHighDiff"))]
        summary = summary.sort_values(by="EoD %", ascending=False, na_position="last").reset_index(drop=True)
        # Scans that found no stocks stay listed (so the run is auditable) but show blanks, not NaN.
        return summary.astype(object).where(summary.notna(), "")

    def _save_send_final_outcome(self, optional_final_outcome_df):
        """
        Save and send final outcome dataframe as formatted report.
        
        This private method processes the aggregated results from all analyses,
        creates a grouped summary by stock, formats it as a table, and sends
        it via Telegram if configured.
        
        Args:
            optional_final_outcome_df: Final outcome dataframe containing aggregated
                                      results from all scan iterations
        
        Returns:
            None
        """
        import pandas as pd
        from pkscreener.classes import Utility
        from pkscreener.globals import sendQuickScanResult, showBacktestResults
        from pkscreener.classes.MenuOptions import (
            PREDEFINED_PIPED_MENU_ANALYSIS_OPTIONS,
            PREDEFINED_SCAN_MENU_TEXTS,
        )
        
        if optional_final_outcome_df is None or optional_final_outcome_df.empty:
            return
        
        final_df = self._build_scan_summary(optional_final_outcome_df)
        if final_df is None or final_df.empty:
            return
        # Persist one row per scan for the owner's Admin Panel report (never fails the analysis).
        try:
            from pkscreener.classes import AdminPanel
            from pkscreener.classes.PKMarketOpenCloseAnalyser import PKMarketOpenCloseAnalyser
            from PKDevTools.classes.DBManager import DBManager
            from PKDevTools.classes.PKDateUtilities import PKDateUtilities
            runDate = PKMarketOpenCloseAnalyser.getAnalysisDate() or PKDateUtilities.tradingDate().strftime("%Y-%m-%d")
            AdminPanel.recordScanSummary(DBManager(), final_df, runDate)
        except Exception as exc:
            from PKDevTools.classes.log import default_logger
            default_logger().debug(f"Intraday scan summary not recorded: {exc}", exc_info=True)

        mark_down = colorText.miniTabulator().tabulate(
            final_df,
            headers="keys",
            tablefmt=colorText.No_Pad_GridFormat,
            showindex=False
        ).encode("utf-8").decode(Utility.STD_ENCODING)
        
        # Same as any scan: the cross-scan summary tables belong to the Final Results window
        # (both calls are no-ops without the multi-window TUI).
        pktui.begin_final()
        showBacktestResults(final_df, optionalName="Intraday_Backtest_Result_Summary", choices="Summary")
        with pktui.results_channel():
            OutputControls().printOutput(mark_down)
        
        from PKDevTools.classes.Environment import PKEnvironment
        channel_id, _, _, _ = PKEnvironment().secrets
        
        if channel_id is not None and len(str(channel_id)) > 0:
            sendQuickScanResult(
                menuChoiceHierarchy="IntradayAnalysis (If you would have bought at alert time and sold at end of day or day high)",
                user=int(f"-{channel_id}"),
                tabulated_results=mark_down,
                markdown_results=mark_down,
                caption="Intraday Analysis Summary - Morning alert vs Market Close",
                pngName=f"PKS_IA_{PKDateUtilities.currentDateTime().strftime('%Y-%m-%d_%H:%M:%S')}",
                pngExtension=".png",
                forceSend=True
            )


class CliConfigManager:
    """
    Manages CLI-specific configuration and initialization.
    
    This class handles CLI-specific tasks including removing old instance files,
    validating Terms of Service acceptance, and initializing the CLI environment.
    """
    
    def __init__(self, config_manager, args):
        """
        Initialize CLI config manager with configuration and arguments.
        
        Args:
            config_manager: Configuration manager instance for accessing settings
            args: Parsed command line arguments
        """
        self.config_manager = config_manager
        self.args = args
    
    @staticmethod
    def remove_old_instances():
        """
        Remove old CLI instance files to prevent conflicts.
        
        Scans the current directory for files matching the pattern "pkscreenercli*"
        and removes any that are not the current running instance. This helps
        prevent conflicts from multiple simultaneous CLI instances.
        
        Returns:
            None
        """
        import glob
        pattern = "pkscreenercli*"
        this_instance = sys.argv[0]
        
        for f in glob.glob(pattern, root_dir=os.getcwd(), recursive=True):
            file_to_delete = (f if (os.sep in f and f.startswith(this_instance[:10])) 
                            else os.path.join(os.getcwd(), f))
            if not file_to_delete.endswith(this_instance):
                try:
                    os.remove(file_to_delete)
                except OSError:
                    pass  # File may be in use or already deleted
    
    def validate_tos_acceptance(self):
        """
        Validate Terms of Service acceptance before allowing use of the software.
        
        This method checks whether the user has accepted the Terms of Service
        and Disclaimer. If not, it prompts for acceptance or rejects usage.
        For automated/system-launched modes, it may infer acceptance from
        command line arguments.
        
        The method displays links to the Disclaimer and Terms of Service and
        requires explicit user confirmation.
        
        Returns:
            bool: True if TOS accepted and validation passes, False otherwise
            
        Note:
            If validation fails, the method prints error messages and the
            program should exit.
        """
        user_acceptance = self.config_manager.tosAccepted
        
        if not self.config_manager.tosAccepted:
            if (self.args is not None and 
                self.args.answerdefault is not None and 
                str(self.args.answerdefault).lower() == "n"):
                OutputControls().printOutput(
                    f"{colorText.FAIL}You seem to have passed disagreement to the Disclaimer and Terms Of Service of PKScreener by passing in {colorText.END}"
                    f"{colorText.WARN}--answerdefault N or -a N{colorText.END}. Exiting now!"
                )
                sleep(5)
                return False
            
            all_args = self.args.__dict__
            disclaimer_link = '\x1b[97m\x1b]8;;https://pkjmesra.github.io/PKScreener/Disclaimer.txt\x1b\\https://pkjmesra.github.io/PKScreener/Disclaimer.txt\x1b]8;;\x1b\\\x1b[0m'
            tos_link = '\x1b[97m\x1b]8;;https://pkjmesra.github.io/PKScreener/tos.txt\x1b\\https://pkjmesra.github.io/PKScreener/tos.txt\x1b]8;;\x1b\\\x1b[0m'
            
            for arg_key in all_args.keys():
                arg = all_args[arg_key]
                if arg is not None and arg:
                    user_acceptance = True
                    OutputControls().printOutput(
                        f"{colorText.GREEN}By using this Software and passing a value for [{arg_key}={arg}], you agree to\n"
                        f"[+] having read through the Disclaimer{colorText.END} ({disclaimer_link})\n"
                        f"[+]{colorText.GREEN} and accept Terms Of Service {colorText.END}({tos_link}){colorText.GREEN} of PKScreener. {colorText.END}\n"
                        f"[+] {colorText.WARN}If that is not the case, you MUST immediately terminate PKScreener by pressing Ctrl+C now!{colorText.END}"
                    )
                    if "RUNNER" not in os.environ.keys():
                        sleep(2)
                    break
        
        if (not user_acceptance and 
            ((self.args is not None and self.args.answerdefault is not None and str(self.args.answerdefault).lower() != "y") or 
             (self.args is not None and self.args.answerdefault is None))):
            disclaimer_link = '\x1b[97m\x1b]8;;https://pkjmesra.github.io/PKScreener/Disclaimer.txt\x1b\\https://pkjmesra.github.io/PKScreener/Disclaimer.txt\x1b]8;;\x1b\\\x1b[0m'
            tos_link = '\x1b[97m\x1b]8;;https://pkjmesra.github.io/PKScreener/tos.txt\x1b\\https://pkjmesra.github.io/PKScreener/tos.txt\x1b]8;;\x1b\\\x1b[0m'
            
            user_acceptance = OutputControls().takeUserInput(
                f"{colorText.WARN}By using this Software, you agree to\n"
                f"[+] having read through the Disclaimer {colorText.END}({disclaimer_link}){colorText.WARN}\n"
                f"[+] and accept Terms Of Service {colorText.END}({tos_link}){colorText.WARN} of PKScreener ? {colorText.END}"
                f"(Y/N){colorText.GREEN} [Default: {colorText.END}{colorText.FAIL}N{colorText.END}{colorText.GREEN}] :{colorText.END}",
                defaultInput="N",
                enableUserInput=True
            ) or "N"
            
            if str(user_acceptance).lower() != "y":
                OutputControls().printOutput(
                    f"\n{colorText.WARN}You seem to have\n"
                    f"    [+] passed disagreement to the Disclaimer and \n"
                    f"    [+] not accepted Terms Of Service of PKScreener.\n{colorText.END}"
                    f"{colorText.FAIL}[+] You MUST read and agree to the disclaimer and MUST accept the Terms of Service to use PKScreener.{colorText.END}\n\n"
                    f"{colorText.WARN}Exiting now!{colorText.END}"
                )
                sleep(5)
                return False
        
        return True