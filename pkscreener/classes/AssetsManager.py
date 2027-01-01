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
from pkscreener.classes.PhaseTimer import phase_timer
import glob
import os
import pickle
import re
import shutil
import sys
import tempfile
import pandas as pd
import requests
import pytz
import time
import numpy as np
from PKDevTools.classes.PKHalo import PKHalo
import alive_progress
from datetime import datetime, timedelta


def alive_bar(*args, **kwargs):
    return alive_progress.alive_bar(*args, **kwargs)
# from yfinance import shared

from PKDevTools.classes import Archiver, log
from PKDevTools.classes.PKDateUtilities import PKDateUtilities


def default_logger():
    return log.default_logger()
from PKDevTools.classes.OutputControls import OutputControls
from PKDevTools.classes.ColorText import colorText
from PKDevTools.classes.MarketHours import MarketHours
from PKDevTools.classes.Committer import Committer
from PKDevTools.classes.SuppressOutput import SuppressOutput
from PKDevTools.classes.PKBackupRestore import start_backup

from pkscreener.classes.Fetcher import screenerStockDataFetcher
import pkscreener.classes.Fetcher as Fetcher
from pkscreener.classes.PKAnalytics import track_performance, report_http_error
from pkscreener.classes.PKTask import PKTask
from pkscreener.classes import Utility, ImageUtility
import pkscreener.classes.ConfigManager as ConfigManager
from pkscreener.classes.PKScheduler import PKScheduler



class PKAssetsManager:
    """
    PKAssetsManager - Centralized Asset and Data Management for PK Screener

    This class serves as the primary data management hub for the PK Screener application.
    It handles all aspects of financial data acquisition, caching, validation, and persistence.
    
    Key Responsibilities:
    ---------------------
    1. **Data Acquisition**: Downloads stock data from various sources (GitHub, PKBrokers, local cache)
    2. **Data Caching**: Manages local pickle file caching for performance optimization
    3. **Data Freshness Validation**: Ensures data is current and not stale using trading day calculations
    4. **Selective Data Loading**: Supports loading data for specific stocks or entire market
    5. **Real-time Tick Updates**: Integrates with PKBrokers for intraday tick data
    6. **Data Persistence**: Saves screened results to Excel and other formats
    7. **GitHub Actions Integration**: Downloads from actions-data-download branch for CI/CD pipelines
    
    Architecture:
    -------------
    - Uses singleton pattern for fetcher and configManager instances
    - Implements multi-source fallback (local cache → GitHub → PKBrokers → Origin)
    - Supports both daily and intraday data timeframes
    - Maintains data integrity with timestamp format preservation
    
    Data Flow:
    ----------
    1. `loadStockData()` - Primary entry point for loading stock data
    2. Checks local cache freshness → validates data quality
    3. Falls back to GitHub Actions data if local is stale
    4. Applies real-time ticks from PKBrokers during market hours
    5. Filters data based on requested stockCodes (selective loading)
    6. Returns filtered dictionary of stock data
    
    Attributes:
    -----------
    fetcher : StockDataFetcher
        Singleton fetcher instance for downloading raw stock data
    configManager : ConfigManager
        Singleton configuration manager for application settings
    """
    
    # Add cache at class level
    _freshCacheVerdicts = set()  # see loadStockData: skips re-unpickling just to check freshness
    _stock_code_cache = {}
    _stock_code_cache_time = {}
    _encrypted_manifest_cache = None
    _encrypted_failure_reason = None  # why the last encrypted load failed (shown to the user)
    _encrypted_manifest_time = 0.0
    _encrypted_data_cache = {} 
    # Historical intraday analysis: "YYYY-MM-DD" of the trading day to analyse (None = latest session).
    analysisDate = None
    # (isIntraday, latest_date, is_trial, has_paid_key) -> {symbol: split_dict}
     
    
    fetcher = Fetcher.screenerStockDataFetcher()
    configManager = ConfigManager.tools()
    configManager.getConfig(ConfigManager.parser)

    @staticmethod
    def get_cached_stock_codes(indexOption, force_refresh=False):
        """Get cached stock codes for an index option."""
        cache_key = f"stock_codes_{indexOption}"
        cache_ttl = 300  # 5 minute cache
        
        if (not force_refresh and 
            cache_key in PKAssetsManager._stock_code_cache and 
            cache_key in PKAssetsManager._stock_code_cache_time and
            time.time() - PKAssetsManager._stock_code_cache_time[cache_key] < cache_ttl):
            return PKAssetsManager._stock_code_cache[cache_key]
        
        # Fetch fresh
        
        fetcher = screenerStockDataFetcher()
        stock_codes = fetcher.fetchStockCodes(indexOption, stockCode=None)
        
        PKAssetsManager._stock_code_cache[cache_key] = stock_codes
        PKAssetsManager._stock_code_cache_time[cache_key] = time.time()
        return stock_codes

    @staticmethod
    def is_data_fresh(stock_data, max_stale_trading_days=1):
        """
        Check if stock data is fresh (within max_stale_trading_days).
        
        Uses PKDateUtilities to account for weekends and market holidays.
        Data is considered fresh if its date >= the last trading day.
        
        Args:
            stock_data: DataFrame or dict with stock data
                       Can be either:
                       - pd.DataFrame with DateTimeIndex
                       - dict with 'index' key (from to_dict("split"))
                       - dict with 'data' key for OHLCV values
            max_stale_trading_days: Maximum acceptable age in TRADING days (not calendar days)
                                    Default 1 means data from last trading day is acceptable
        
        Returns:
            tuple: (is_fresh: bool, data_date: date or None, trading_days_old: int)
                   - is_fresh: True if data is not stale
                   - data_date: The latest date in the data
                   - trading_days_old: Number of trading days since data_date
        
        Examples:
            >>> is_fresh, date, age = PKAssetsManager.is_data_fresh(df)
            >>> if not is_fresh:
            ...     print(f"Data is {age} trading days old from {date}")
        """
        try:
            # Fast path if we know it's from today
            # Check if data is from today quickly
            if isinstance(stock_data, dict) and 'index' in stock_data:
                index = stock_data['index']
                if index:
                    last_index = str(index[-1])
                    if len(last_index) >= 10:
                        today_str = PKDateUtilities.currentDateTime().strftime('%Y-%m-%d')
                        if last_index[:10] == today_str:
                            return True, datetime.strptime(today_str, '%Y-%m-%d').date(), 0
            # Get the last trading date (accounts for weekends and holidays)
            last_trading_date = PKDateUtilities.tradingDate()
            if isinstance(last_trading_date, datetime):
                last_trading_date = last_trading_date.date()
            
            last_date = None
            
            # Handle DataFrame input
            if isinstance(stock_data, pd.DataFrame) and not stock_data.empty:
                last_date = stock_data.index[-1]
                if hasattr(last_date, 'date'):
                    last_date = last_date.date()
                elif isinstance(last_date, str):
                    last_date = datetime.strptime(last_date[:10], '%Y-%m-%d').date()
            
            # Handle dict with 'index' key (from to_dict("split"))
            elif isinstance(stock_data, dict) and 'index' in stock_data:
                index = stock_data['index']
                if index:
                    last_date = index[-1]
                    if hasattr(last_date, 'date'):
                        last_date = last_date.date()
                    elif isinstance(last_date, str):
                        # Try multiple date formats
                        date_str = str(last_date)
                        # Remove timezone info if present
                        if 'T' in date_str:
                            date_str = date_str.split('T')[0]
                        elif '+' in date_str:
                            date_str = date_str.split('+')[0]
                        elif ' ' in date_str:
                            date_str = date_str.split(' ')[0]
                        # Try parsing
                        try:
                            last_date = datetime.strptime(date_str[:10], '%Y-%m-%d').date()
                        except:
                            # Try other formats
                            try:
                                last_date = pd.to_datetime(date_str).date()
                            except:
                                last_date = None
            
            if last_date is None:
                return True, None, 0  # Can't determine, assume fresh
            
            # Calculate trading days between data date and last trading date
            # Data is fresh if it's from the last trading day or more recent
            if last_date >= last_trading_date:
                return True, last_date, 0
            
            # Count trading days between last_date and last_trading_date
            trading_days_old = PKDateUtilities.trading_days_between(last_date, last_trading_date)
            is_fresh = trading_days_old <= max_stale_trading_days
            
            return is_fresh, last_date, trading_days_old
            
        except Exception as e:
            default_logger().debug(f"Error checking data freshness: {e}")
            return True, None, 0  # On error, assume fresh to not block

    @staticmethod
    def validate_data_freshness(stockDict, isTrading=False):
        """
        Validate freshness of stock data across all stocks and log warnings for stale data.
        
        This method iterates through all stocks in the dictionary, checks their data
        freshness using is_data_fresh(), and provides comprehensive statistics about
        data quality.
        
        Args:
            stockDict: Dictionary of stock data where keys are stock symbols and values
                      are either DataFrames or dicts with OHLCV data
            isTrading: Boolean indicating whether market is currently trading.
                      When True, stale data warnings are more prominent.
        
        Returns:
            tuple: (fresh_count, stale_count, oldest_date)
                   - fresh_count: Number of stocks with fresh data
                   - stale_count: Number of stocks with stale data
                   - oldest_date: The oldest data date found across all stocks
        
        Notes:
            - Logs warnings at WARNING level for stale data during trading hours
            - For small stale counts (<=5), logs individual stock details for debugging
            - Used primarily for monitoring data quality in production
        
        Examples:
            >>> fresh, stale, oldest = PKAssetsManager.validate_data_freshness(stockDict, isTrading=True)
            >>> if stale > 0:
            ...     print(f"Warning: {stale} stocks have stale data as of {oldest}")
        """
        
        fresh_count = 0
        stale_count = 0
        oldest_date = None
        stale_stocks = []
        
        for stock, data in stockDict.items():
            is_fresh, data_date, age_days = PKAssetsManager.is_data_fresh(data)
            
            if is_fresh:
                fresh_count += 1
            else:
                stale_count += 1
                stale_stocks.append((stock, data_date, age_days))
                
            if data_date and (oldest_date is None or data_date < oldest_date):
                oldest_date = data_date
        
        # Log warning for stale data during trading hours
        if isTrading and stale_count > 0:
            default_logger().warning(
                f"[DATA-FRESHNESS] {stale_count} stocks have stale data (older than last trading day). "
                f"Oldest data from: {oldest_date}. Consider fetching fresh tick data."
            )
            if stale_count <= 5:
                for stock, date, age in stale_stocks:
                    default_logger().warning(f"[DATA-FRESHNESS] {stock}: data from {date} ({age} trading days old)")
        
        return fresh_count, stale_count, oldest_date

    @staticmethod
    def _format_timestamp_to_match_original(dt: datetime, original_format: str, original_sample=None) -> any:
        """
        Format a datetime object to match the original timestamp format.
        
        This method ensures consistency in timestamp representation when updating
        stock data. It preserves the original format to maintain compatibility
        with existing code that expects specific timestamp formats.
        
        Args:
            dt (datetime): The datetime object to format
            original_format (str): The detected format of original timestamps:
                - 'iso_with_microseconds': ISO format with microseconds (e.g., "2026-05-03T15:30:00.123456")
                - 'iso': ISO format without microseconds (e.g., "2026-05-03T15:30:00")
                - 'datetime_string': Standard datetime string (e.g., "2026-05-03 15:30:00")
                - 'unix_timestamp': Unix timestamp (seconds since epoch as int/float)
                - 'datetime_object': Python datetime object
                - 'string': Generic string format (uses datetime_string as fallback)
            original_sample: Optional sample timestamp for reference (used for debugging)
        
        Returns:
            any: Formatted timestamp in the original format:
                - str: For string-based formats
                - int/float: For Unix timestamp
                - datetime: For datetime object format
        
        Examples:
            >>> dt = datetime(2026, 5, 3, 15, 30, 0, 123456)
            >>> PKAssetsManager._format_timestamp_to_match_original(dt, 'iso_with_microseconds')
            '2026-05-03T15:30:00.123456'
            
            >>> PKAssetsManager._format_timestamp_to_match_original(dt, 'iso')
            '2026-05-03T15:30:00'
            
            >>> PKAssetsManager._format_timestamp_to_match_original(dt, 'datetime_string')
            '2026-05-03 15:30:00'
            
            >>> PKAssetsManager._format_timestamp_to_match_original(dt, 'unix_timestamp')
            1746304200
        
        Notes:
            - Default format is 'datetime_string' if original_format is unknown
            - Microseconds are preserved in ISO format but may be truncated if original didn't have them
            - Returns datetime.min as int 0 if dt is invalid
        """
        if dt is None:
            dt = datetime.min
        
        if original_format == 'iso_with_microseconds':
            # ISO format with microseconds (e.g., "2026-05-03T15:30:00.123456")
            return dt.isoformat()
        
        elif original_format == 'iso':
            # ISO format without microseconds (e.g., "2026-05-03T15:30:00")
            return dt.isoformat().split('.')[0]
        
        elif original_format == 'datetime_string':
            # Standard datetime string (e.g., "2026-05-03 15:30:00")
            return dt.strftime('%Y-%m-%d %H:%M:%S')
        
        elif original_format == 'unix_timestamp':
            # Unix timestamp (seconds since epoch)
            return int(dt.timestamp())
        
        elif original_format == 'datetime_object':
            # Return as datetime object (naive, no timezone)
            if hasattr(dt, 'tzinfo') and dt.tzinfo is not None:
                dt = dt.replace(tzinfo=None)
            return dt
        
        else:
            # Default fallback: use datetime string format
            return dt.strftime('%Y-%m-%d %H:%M:%S')


    @staticmethod
    def deduplicate_stock_data(stock_data):
        """
        Remove duplicate rows from stock data keeping the latest timestamp per date.
        
        This method ensures data integrity by eliminating duplicate entries for the same
        trading day while preserving the most recent (latest timestamp) data point.
        It can be called independently to clean up existing stock data.
        
        Args:
            stock_data (dict): Stock data dictionary with the following structure:
                {
                    'data': list of OHLCV rows (each row is list/tuple of values),
                    'index': list of timestamps matching each row,
                    'columns': optional list of column names
                }
        
        Returns:
            dict: Cleaned stock_data dictionary with duplicates removed and sorted
                Returns original dict if structure is invalid or no duplicates found
        
        Algorithm:
            1. Groups entries by date (YYYY-MM-DD) regardless of time component
            2. For each date, keeps only the entry with the latest timestamp
            3. Sorts remaining entries chronologically (oldest first)
            4. Performs a final pass to remove exact duplicate timestamps
        
        Examples:
            >>> stock_data = {
            ...     'data': [[100, 105, 99, 104, 1000], [101, 106, 100, 105, 1100]],
            ...     'index': ['2026-05-03 09:15:00', '2026-05-03 15:30:00']
            ... }
            >>> cleaned = PKAssetsManager.deduplicate_stock_data(stock_data)
            >>> # Only the 15:30 entry remains for 2026-05-03
        
        Notes:
            - Preserves column structure (if 'columns' exists in input)
            - Maintains data type consistency
            - Logs warning if duplicates were found and removed
            - Safe to call even if no duplicates exist (returns quickly)
        """
        
        # Validate input structure
        if not isinstance(stock_data, dict) or 'data' not in stock_data or 'index' not in stock_data:
            default_logger().debug(f"deduplicate_stock_data: Invalid structure, returning original")
            return stock_data
        
        data_rows = stock_data.get('data', [])
        index_list = stock_data.get('index', [])
        
        if len(data_rows) != len(index_list):
            default_logger().warning(f"deduplicate_stock_data: Length mismatch: data={len(data_rows)}, index={len(index_list)}")
            return stock_data
        
        if len(data_rows) == 0:
            default_logger().debug(f"deduplicate_stock_data: Empty data, returning")
            return stock_data
        
        # Log before state
        original_count = len(data_rows)
        last_date_before = str(index_list[-1])[:10] if index_list else "N/A"
        default_logger().debug(f"deduplicate_stock_data: BEFORE - rows={original_count}, last_date={last_date_before}")
        
        # Group by date (YYYY-MM-DD), keep latest timestamp per date
        date_to_latest_entry = {}
        today_str = PKDateUtilities.currentDateTime().strftime('%Y-%m-%d')
        today_entries = []
        
        for idx, row in zip(index_list, data_rows):
            idx_str = str(idx)
            idx_date = idx_str[:10] if len(idx_str) >= 10 else idx_str
            
            if idx_date == today_str:
                today_entries.append((idx, row))
            
            if idx_date in date_to_latest_entry:
                existing_idx, existing_row = date_to_latest_entry[idx_date]
                try:
                    existing_time = PKAssetsManager._parse_timestamp_to_datetime(existing_idx)
                    current_time = PKAssetsManager._parse_timestamp_to_datetime(idx)
                    if current_time > existing_time:
                        date_to_latest_entry[idx_date] = (idx, row)
                except Exception:
                    if len(str(idx)) > len(str(existing_idx)):
                        date_to_latest_entry[idx_date] = (idx, row)
            else:
                date_to_latest_entry[idx_date] = (idx, row)
        
        # Log today's entries
        default_logger().debug(f"deduplicate_stock_data: Found {len(today_entries)} entries for today")
        for idx, row in today_entries[:3]:  # Log first 3
            default_logger().debug(f"  Today entry timestamp: {idx}")
        
        # Rebuild clean lists
        clean_rows = []
        clean_index = []
        for idx, row in date_to_latest_entry.values():
            clean_rows.append(row)
            clean_index.append(idx)
        
        # Sort by datetime
        if clean_index:
            try:
                sorted_pairs = sorted(
                    zip(clean_index, clean_rows),
                    key=lambda x: PKAssetsManager._parse_timestamp_to_datetime(x[0])
                )
                clean_index, clean_rows = zip(*sorted_pairs)
                clean_index = list(clean_index)
                clean_rows = list(clean_rows)
            except Exception as e:
                default_logger().debug(f"deduplicate_stock_data: Sorting failed: {e}")
        
        # Final deduplication
        seen = set()
        final_rows = []
        final_index = []
        for idx, row in zip(clean_index, clean_rows):
            idx_str = str(idx)
            if idx_str not in seen:
                seen.add(idx_str)
                final_rows.append(row)
                final_index.append(idx)
        
        # Log after state
        final_count = len(final_rows)
        last_date_after = str(final_index[-1])[:10] if final_index else "N/A"
        has_today_after = last_date_after == today_str
        
        default_logger().debug(f"deduplicate_stock_data: AFTER - rows={final_count}, last_date={last_date_after}, has_today={has_today_after}")
        
        if final_count < original_count:
            default_logger().debug(f"deduplicate_stock_data: Removed {original_count - final_count} duplicate entries")
        
        # Update the stock data
        stock_data['data'] = final_rows
        stock_data['index'] = final_index
        
        default_logger().debug(f"deduplicate_stock_data: END")
        
        return stock_data

    @staticmethod
    def _detect_timestamp_format(stock_data):
        """
        Detect the timestamp format used in stock data.
        
        This method analyzes a sample of timestamps to determine the format
        used throughout the dataset. This ensures consistency when updating
        or appending new data.
        
        Args:
            stock_data (dict): Stock data dictionary with 'index' key containing timestamps
        
        Returns:
            tuple: (format_type, sample_timestamp)
                - format_type (str): One of 'iso_with_microseconds', 'iso', 
                'datetime_string', 'unix_timestamp', 'datetime_object', 'string'
                - sample_timestamp: A sample timestamp from the data (for reference)
        
        Examples:
            >>> format_type, sample = PKAssetsManager._detect_timestamp_format(stock_data)
            >>> if format_type == 'iso_with_microseconds':
            ...     print("Data uses ISO format with microseconds")
        
        Notes:
            - Returns 'datetime_string' as default if format cannot be determined
            - Uses the last timestamp in the index for sampling (most recent)
        """
        if not isinstance(stock_data, dict) or 'index' not in stock_data:
            return 'datetime_string', None
        
        index_list = stock_data.get('index', [])
        if not index_list:
            return 'datetime_string', None
        
        # Use the last timestamp as sample (most recent)
        sample_timestamp = index_list[-1]
        
        # Detect format based on type and string patterns
        if isinstance(sample_timestamp, str):
            if '.' in sample_timestamp and 'T' in sample_timestamp:
                return 'iso_with_microseconds', sample_timestamp
            elif 'T' in sample_timestamp:
                return 'iso', sample_timestamp
            elif ' ' in sample_timestamp:
                return 'datetime_string', sample_timestamp
            else:
                return 'string', sample_timestamp
        elif isinstance(sample_timestamp, (int, float)):
            return 'unix_timestamp', sample_timestamp
        elif hasattr(sample_timestamp, 'strftime'):
            return 'datetime_object', sample_timestamp
        else:
            return 'datetime_string', sample_timestamp


    @staticmethod
    def _parse_timestamp_to_datetime(timestamp):
        """
        Safely convert any timestamp format to a timezone-naive datetime for comparison.
        Returns datetime.min if parsing fails.
        Parse various timestamp formats to datetime for comparison and sorting.
        
        This method handles multiple timestamp formats commonly found in financial data:
        - datetime objects (naive or timezone-aware)
        - pandas Timestamp objects
        - ISO format strings (with/without microseconds, with/without timezone)
        - Standard datetime strings ('YYYY-MM-DD HH:MM:SS')
        - Date-only strings ('YYYY-MM-DD')
        - Unix timestamps (seconds since epoch as int/float)
        
        Args:
            timestamp: Can be any of the following types:
                - datetime.datetime object
                - pandas.Timestamp object
                - str: ISO format, datetime string, or date string
                - int/float: Unix timestamp (seconds since epoch)
                - None: Returns datetime.min
        
        Returns:
            datetime.datetime: Parsed datetime object for comparison.
                            Returns datetime.min if parsing fails.
        
        Examples:
            >>> PKAssetsManager._parse_timestamp_to_datetime("2026-05-03T15:30:00.123456")
            datetime.datetime(2026, 5, 3, 15, 30, 0, 123456)
            
            >>> PKAssetsManager._parse_timestamp_to_datetime("2026-05-03 15:30:00")
            datetime.datetime(2026, 5, 3, 15, 30, 0)
            
            >>> PKAssetsManager._parse_timestamp_to_datetime(1746304200)
            datetime.datetime(2026, 5, 3, 15, 30, 0)
            
            >>> PKAssetsManager._parse_timestamp_to_datetime(pd.Timestamp('2026-05-03 15:30:00'))
            datetime.datetime(2026, 5, 3, 15, 30, 0)
        
        Notes:
            - Timezone-aware datetime objects are converted to naive (timezone removed)
            - Failed parsing returns datetime.min to avoid breaking comparisons
            - Microseconds are preserved when present in ISO format
        """

        if timestamp is None:
            return datetime.min

        # If it's already a datetime object
        if hasattr(timestamp, 'strftime'):
            if hasattr(timestamp, 'tzinfo') and timestamp.tzinfo is not None:
                timestamp = timestamp.replace(tzinfo=None)
            return timestamp

        # If it's a pandas Timestamp
        if hasattr(timestamp, 'to_pydatetime'):
            py_dt = timestamp.to_pydatetime()
            if hasattr(py_dt, 'tzinfo') and py_dt.tzinfo is not None:
                py_dt = py_dt.replace(tzinfo=None)
            return py_dt

        # If it's a string
        if isinstance(timestamp, str):
            # Try ISO format with 'T'
            if 'T' in timestamp:
                try:
                    dt = datetime.fromisoformat(timestamp.split('.')[0]) # Split to remove microseconds if any
                    return dt
                except:
                    pass
            # Try standard datetime string "YYYY-MM-DD HH:MM:SS"
            elif ' ' in timestamp:
                try:
                    return datetime.strptime(timestamp[:19], '%Y-%m-%d %H:%M:%S')
                except:
                    pass
            # Try date-only "YYYY-MM-DD"
            try:
                return datetime.strptime(timestamp[:10], '%Y-%m-%d')
            except:
                pass

        # If it's a numeric timestamp (seconds since epoch)
        if isinstance(timestamp, (int, float)):
            try:
                return datetime.fromtimestamp(timestamp)
            except:
                pass

        # Last resort
        try:
            dt = pd.to_datetime(timestamp)
            if hasattr(dt, 'to_pydatetime'):
                dt = dt.to_pydatetime()
            return dt
        except:
            return datetime.min

    @staticmethod
    def _deduplicate_by_date(index_list, data_rows):
        """
        Core deduplication logic: keeps the latest row for each unique date.
        Returns a tuple of (deduplicated_index_list, deduplicated_data_rows).
        """
        
        default_logger().debug(f"_deduplicate_by_date: START - input rows={len(index_list)}")
        
        date_to_latest_entry = {}
        duplicates_found = 0

        for idx, row in zip(index_list, data_rows):
            # Extract the date part (YYYY-MM-DD) for grouping
            idx_str = str(idx)
            # Handles timestamps with 'T', space, or just the date
            if 'T' in idx_str:
                idx_date = idx_str.split('T')[0]
            elif ' ' in idx_str:
                idx_date = idx_str.split(' ')[0]
            else:
                # Assume it's just the date or a short format
                idx_date = idx_str[:10] if len(idx_str) >= 10 else idx_str

            # Check if we already have an entry for this date
            if idx_date in date_to_latest_entry:
                duplicates_found += 1
                # Compare and keep the one with the later timestamp
                existing_idx, existing_row = date_to_latest_entry[idx_date]
                try:
                    # Parse both timestamps to naive datetime for comparison
                    existing_time = PKAssetsManager._parse_timestamp_to_datetime(existing_idx)
                    current_time = PKAssetsManager._parse_timestamp_to_datetime(idx)
                    
                    # CRITICAL FIX: If times are equal, prefer the one with timezone (more complete)
                    # or the one with longer string (more precise)
                    if current_time > existing_time:
                        default_logger().debug(f"_deduplicate_by_date: Replacing {existing_idx} with {idx} for date {idx_date} (current_time > existing_time)")
                        date_to_latest_entry[idx_date] = (idx, row)
                    elif current_time == existing_time:
                        # Times are equal - compare string length to decide
                        if len(str(idx)) > len(str(existing_idx)):
                            default_logger().debug(f"_deduplicate_by_date: Replacing {existing_idx} with {idx} for date {idx_date} (equal time, longer string)")
                            date_to_latest_entry[idx_date] = (idx, row)
                        else:
                            default_logger().debug(f"_deduplicate_by_date: Keeping {existing_idx} for date {idx_date} (equal time, existing has longer/equal string)")
                    else:
                        default_logger().debug(f"_deduplicate_by_date: Keeping {existing_idx} for date {idx_date} (current_time < existing_time)")
                except Exception as e:
                    default_logger().debug(f"_deduplicate_by_date: Comparison failed for {idx_date}: {e}")
                    # If comparison fails, keep the one with a longer/more detailed string
                    if len(str(idx)) > len(str(existing_idx)):
                        default_logger().debug(f"_deduplicate_by_date: Using {idx} due to longer string")
                        date_to_latest_entry[idx_date] = (idx, row)
            else:
                date_to_latest_entry[idx_date] = (idx, row)

        default_logger().debug(f"_deduplicate_by_date: Found {duplicates_found} duplicate dates, unique dates={len(date_to_latest_entry)}")

        # Unpack the unique entries
        new_index = []
        new_rows = []
        for idx, row in date_to_latest_entry.values():
            new_index.append(idx)
            new_rows.append(row)

        # Sort chronologically for consistency
        try:
            sorted_pairs = sorted(zip(new_index, new_rows), key=lambda x: PKAssetsManager._parse_timestamp_to_datetime(x[0]))
            if sorted_pairs:
                new_index, new_rows = zip(*sorted_pairs)
                new_index = list(new_index)
                new_rows = list(new_rows)
                default_logger().debug(f"_deduplicate_by_date: Sorted chronologically")
        except Exception as e:
            default_logger().debug(f"_deduplicate_by_date: Sorting failed: {e}")
            pass

        default_logger().debug(f"_deduplicate_by_date: END - output rows={len(new_index)}")
        
        # Log date range of output
        if new_index:
            first_date = str(new_index[0])[:10]
            last_date = str(new_index[-1])[:10]
            default_logger().debug(f"_deduplicate_by_date: Output date range: {first_date} to {last_date}")

        return new_index, new_rows

    @staticmethod
    def _ensure_timezone_aware(timestamp, default_timezone=None):
        """
        Ensure timestamp is timezone-aware, defaulting to IST if naive.
        
        Args:
            timestamp: Can be string, datetime, or pandas Timestamp
            default_timezone: pytz timezone object (defaults to Asia/Kolkata)
        
        Returns:
            timezone-aware datetime object
        """
        from datetime import datetime
        import pytz
        import pandas as pd
        
        if default_timezone is None:
            default_timezone = pytz.timezone("Asia/Kolkata")
        
        # If it's a pandas Timestamp
        if hasattr(timestamp, 'tzinfo'):
            if timestamp.tzinfo is None:
                # Naive pandas Timestamp - localize to IST
                return timestamp.tz_localize(default_timezone)
            else:
                # Already timezone-aware - convert to IST if needed
                return timestamp.tz_convert(default_timezone)
        
        # If it's a string
        if isinstance(timestamp, str):
            # Remove any existing timezone info
            if '+' in timestamp:
                timestamp = timestamp.split('+')[0]
            elif 'Z' in timestamp:
                timestamp = timestamp.replace('Z', '')
            elif ' ' in timestamp and len(timestamp) > 19:
                timestamp = timestamp[:19]
            
            # Parse to datetime
            try:
                dt = datetime.fromisoformat(timestamp)
            except:
                try:
                    dt = datetime.strptime(timestamp[:19], '%Y-%m-%d %H:%M:%S')
                except:
                    dt = datetime.now()
            
            # Localize to IST
            return default_timezone.localize(dt)
        
        # If it's a datetime object
        if isinstance(timestamp, datetime):
            if timestamp.tzinfo is None:
                return default_timezone.localize(timestamp)
            else:
                return timestamp.astimezone(default_timezone)
        
        # If it's a number (Unix timestamp)
        if isinstance(timestamp, (int, float)):
            dt = datetime.fromtimestamp(timestamp)
            return default_timezone.localize(dt)
        
        return default_timezone.localize(datetime.now())


    @staticmethod
    def _enforce_free_plan_cutoff(stockDict):
        """For Free/Trial users, strip any rows from the current/latest trading date (T)
        so only T-1 and earlier sessions are ever visible, regardless of data source."""
        if not stockDict:
            return stockDict
        try:
            from pkscreener.classes.PKUserRegistration import PKUserRegistration
            if PKUserRegistration.isTrustedRunner() or (
                PKUserRegistration.sessionValidated()
                and not PKUserRegistration.isTrialMode()
                and PKUserRegistration.hasPaidPlan()
            ):
                return stockDict
        except Exception:
            return stockDict

        latest_td = PKDateUtilities.tradingDate()
        cutoff_exclude_str = (
            latest_td.strftime("%Y-%m-%d")
            if hasattr(latest_td, "strftime")
            else str(latest_td)[:10]
        )
        trimmed_symbols = 0
        for sym, entry in list(stockDict.items()):
            if isinstance(entry, dict) and "index" in entry and "data" in entry:
                idx_list = entry.get("index") or []
                rows = entry.get("data") or []
                if len(idx_list) == len(rows) and idx_list:
                    kept_idx = []
                    kept_rows = []
                    for idx, row in zip(idx_list, rows):
                        if str(idx)[:10] < cutoff_exclude_str:
                            kept_idx.append(idx)
                            kept_rows.append(row)
                    if len(kept_idx) != len(idx_list):
                        entry["index"] = kept_idx
                        entry["data"] = kept_rows
                        trimmed_symbols += 1
            elif isinstance(entry, pd.DataFrame) and not entry.empty:
                mask = pd.to_datetime(entry.index, errors="coerce").strftime("%Y-%m-%d") < cutoff_exclude_str
                if not mask.all():
                    stockDict[sym] = entry.loc[mask]
                    trimmed_symbols += 1
        if trimmed_symbols > 0:
            default_logger().info(
                f"Free/Trial T-1 cutoff enforced: stripped rows >= {cutoff_exclude_str} for {trimmed_symbols} symbols."
            )
        return stockDict

    @staticmethod
    def _apply_fresh_ticks_to_data(stockDict, stockCodes=None):
        """
        Apply fresh tick data from PKBrokers to update stale stock data.
        All timestamps are normalized to timezone-aware IST format.
        """
        import requests
        import pytz
        from datetime import datetime
        from PKDevTools.classes.PKDateUtilities import PKDateUtilities
        from PKDevTools.classes.log import default_logger
        from PKDevTools.classes.OutputControls import OutputControls
        from PKDevTools.classes.ColorText import colorText
        from concurrent.futures import ThreadPoolExecutor, as_completed
        import threading
        
        if not stockDict:
            return stockDict
        try:
            from pkscreener.classes.PKUserRegistration import PKUserRegistration
            if not PKUserRegistration.isTrustedRunner() and (
                PKUserRegistration.isTrialMode()
                or not PKUserRegistration.sessionValidated()
                or not PKUserRegistration.hasPaidPlan()
            ):
                default_logger().debug(
                    "Skipping live data merge in Free/Trial or unvalidated session (T-1 data only)."
                )
                return stockDict
        except Exception:
            return stockDict
        isTrading = PKDateUtilities.isTradingTime() and (PKDateUtilities.wasTradedOn() or not PKDateUtilities.isTodayHoliday()[0])
        if not isTrading:
            return stockDict
        timezone = pytz.timezone("Asia/Kolkata")
        today_str = PKDateUtilities.currentDateTime().astimezone(timezone).strftime("%Y-%m-%d")
        
        # Determine which stocks to update
        symbols_to_check = list(stockDict.keys())
        if stockCodes and len(stockCodes) > 0:
            symbols_to_check = [s for s in stockCodes if s in stockDict]
            if not symbols_to_check:
                return stockDict

        symbols_to_update = symbols_to_check
        if not symbols_to_update:
            return stockDict
        
        # --- Download fresh ticks.json ---
        ticks_sources = [
            "https://raw.githubusercontent.com/pkjmesra/PKBrokers/main/pkbrokers/kite/examples/results/Data/ticks.json",
            "https://raw.githubusercontent.com/pkjmesra/PKScreener/actions-data-download/results/Data/ticks.json",
            "https://raw.githubusercontent.com/pkjmesra/PKScreener/actions-data-download/actions-data-download/ticks.json",
        ]

        ticks_data = None
        for url in ticks_sources:
            try:
                response = requests.get(url, timeout=5)
                if response.status_code == 200:
                    ticks_data = response.json()
                    if ticks_data and len(ticks_data) > 0:
                        default_logger().info(f"Downloaded {len(ticks_data)} ticks from {url}")
                        break
            except Exception as e:
                continue

        if not ticks_data:
            return stockDict

        # FIRST PASS: Normalize ALL existing timestamps to timezone-aware IST
        default_logger().debug("Normalizing existing timestamps to timezone-aware IST...")
        for symbol, stock_data in stockDict.items():
            if isinstance(stock_data, dict) and 'index' in stock_data:
                normalized_indices = []
                for idx in stock_data['index']:
                    try:
                        aware_dt = PKAssetsManager._ensure_timezone_aware(idx, timezone)
                        # Store as ISO string with timezone for consistency
                        normalized_indices.append(aware_dt.isoformat())
                    except Exception:
                        normalized_indices.append(idx)
                if normalized_indices:
                    stock_data['index'] = normalized_indices
        
        # Pre-process ticks into a dictionary for O(1) lookup
        # Build lookup dictionary: symbol -> tick_data
        tick_lookup = {}
        for instrument_token, tick_info in ticks_data.items():
            if not isinstance(tick_info, dict):
                continue
            symbol = tick_info.get('trading_symbol', '')
            ohlcv = tick_info.get('ohlcv', {})
            if symbol and ohlcv and symbol in symbols_to_update:
                try:
                    open_price = float(ohlcv.get('open', 0))
                    high_price = float(ohlcv.get('high', 0))
                    low_price = float(ohlcv.get('low', 0))
                    close_price = float(ohlcv.get('close', 0))
                    volume = int(ohlcv.get('volume', 0))
                    tick_timestamp = ohlcv.get('timestamp')
                    
                    if close_price > 0:
                        # If the tick payload doesn't include an explicit timestamp, use current time.
                        if not tick_timestamp:
                            timestamp_dt = datetime.now(timezone)
                        elif isinstance(tick_timestamp, (int, float)):
                            timestamp_dt = datetime.fromtimestamp(tick_timestamp, tz=timezone)
                        else:
                            timestamp_dt = datetime.fromisoformat(str(tick_timestamp).replace('Z', '+00:00'))
                            if timestamp_dt.tzinfo is None:
                                timestamp_dt = timezone.localize(timestamp_dt)
                            timestamp_dt = timestamp_dt.astimezone(timezone)

                        if timestamp_dt.strftime("%Y-%m-%d") != today_str:
                            continue
                        
                        # Store as ISO string with timezone
                        aware_ts = timestamp_dt.isoformat()
                        
                        tick_lookup[symbol] = {
                            'row': [open_price, high_price, low_price, close_price, volume],
                            'timestamp': aware_ts,
                            'date': aware_ts[:10] if len(aware_ts) >= 10 else aware_ts
                        }
                except Exception:
                    continue
        
        # Process stocks in parallel
        updated_count = 0
        failed_count = 0
        update_lock = threading.Lock()
        
        def process_stock(symbol):
            """Process a single stock - thread-safe"""
            stock_data = stockDict.get(symbol)
            if not isinstance(stock_data, dict) or 'data' not in stock_data or 'index' not in stock_data:
                return False
            
            tick_info = tick_lookup.get(symbol)
            if not tick_info:
                return False
            
            try:
                existing_index = stock_data.get('index', [])
                existing_rows = stock_data.get('data', [])
                columns = stock_data.get('columns', [])
                
                # Build today_row matching all columns (Adj Close + any extra fundamental columns)
                today_row = tick_info['row'].copy()
                if len(columns) > len(today_row):
                    prev_row = existing_rows[-1] if existing_rows else None
                    for col_idx in range(len(today_row), len(columns)):
                        col_name = str(columns[col_idx]).strip().lower()
                        if col_name == 'adj close':
                            today_row.append(tick_info['row'][3])
                        elif prev_row is not None and col_idx < len(prev_row):
                            today_row.append(prev_row[col_idx])
                        else:
                            today_row.append(None)
                # Check if today's date exists (using date string comparison)
                tick_date = tick_info['date']
                has_today = False
                
                # Quick check last few indices
                check_limit = min(5, len(existing_index))
                for i in range(-check_limit, 0):
                    if i >= len(existing_index):
                        continue
                    idx_str = str(existing_index[i])
                    if len(idx_str) >= 10:
                        idx_date = idx_str[:10]
                        if idx_date == tick_date:
                            has_today = True
                            break
                
                if has_today:
                    # Filter out today's old entries
                    new_index_list = []
                    new_rows_list = []
                    for idx, row in zip(existing_index, existing_rows):
                        idx_str = str(idx)
                        idx_date = idx_str[:10] if len(idx_str) >= 10 else idx_str
                        if idx_date != tick_date:
                            new_index_list.append(idx)
                            new_rows_list.append(row)
                    
                    new_index_list.append(tick_info['timestamp'])
                    new_rows_list.append(today_row)
                else:
                    # No today data - just append
                    new_index_list = existing_index + [tick_info['timestamp']]
                    new_rows_list = existing_rows + [today_row]
                
                # Deduplicate to keep latest per date
                final_index, final_data = PKAssetsManager._deduplicate_by_date_fast_aware(new_index_list, new_rows_list)
                
                # Update stock data
                stock_data['index'] = final_index
                stock_data['data'] = final_data
                stockDict[symbol] = stock_data
                
                with update_lock:
                    return True
                    
            except Exception as e:
                default_logger().debug(f"Error processing {symbol}: {e}")
                with update_lock:
                    return False
        
        # Use ThreadPoolExecutor for parallel processing
        if tick_lookup:
            max_workers = max(2,min(32, len(tick_lookup) // 10 + 1))

            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {executor.submit(process_stock, symbol): symbol for symbol in tick_lookup.keys()}

                for future in as_completed(futures):
                    if future.result():
                        updated_count += 1
                    else:
                        failed_count += 1
        
        # Final logging
        if updated_count > 0:
            default_logger().info(f"Applied fresh tick data to {updated_count} symbols. Failed: {failed_count}")
            OutputControls().printOutput(
                colorText.GREEN
                + f"\n  [+] Applied fresh tick data to {updated_count} stocks."
                + (f" ({failed_count} failed)" if failed_count > 0 else "")
                + colorText.END
            )

        # Normalize every loaded symbol, not only symbols changed by ticks.
        # This guarantees at most one row per date and, when a tick exists,
        # replaces older today's row(s) with the latest tick aggregate.
        for symbol, stock_data in stockDict.items():
            if not isinstance(stock_data, dict):
                continue
            indices = stock_data.get("index", [])
            rows = stock_data.get("data", [])
            if indices and rows and len(indices) == len(rows):
                final_index, final_data = (
                    PKAssetsManager._deduplicate_by_date_fast_aware(indices, rows)
                )
                stock_data["index"] = final_index
                stock_data["data"] = final_data
        
        return stockDict


    @staticmethod
    def _deduplicate_by_date_fast_aware(index_list, data_rows):
        """
        Fast deduplication for timezone-aware timestamps.
        Keeps the latest entry per date (by comparing timestamps).
        """
        if len(index_list) <= 1:
            return index_list, data_rows
        
        from datetime import datetime
        
        date_to_latest = {}
        
        for idx, row in zip(index_list, data_rows):
            idx_str = str(idx)
            # Extract date part (first 10 chars for YYYY-MM-DD)
            idx_date = idx_str[:10] if len(idx_str) >= 10 else idx_str
            
            if idx_date in date_to_latest:
                existing_idx = date_to_latest[idx_date][0]
                # Compare timestamps (string comparison works with ISO format)
                if idx_str > str(existing_idx):
                    date_to_latest[idx_date] = (idx, row)
            else:
                date_to_latest[idx_date] = (idx, row)
        
        # Unpack results
        new_index = []
        new_rows = []
        for idx, row in date_to_latest.values():
            new_index.append(idx)
            new_rows.append(row)
        
        # Sort chronologically (oldest first) for consistent data
        if len(new_index) > 1:
            sorted_pairs = sorted(zip(new_index, new_rows), key=lambda x: x[0])
            new_index, new_rows = zip(*sorted_pairs)
            new_index = list(new_index)
            new_rows = list(new_rows)
        
        return new_index, new_rows

    @staticmethod
    def _download_and_validate_pkl(url: str, output_path: str, min_rows_required: int = 100) -> tuple:
        """
        Download and validate a pickle file from a given URL.
        
        This helper method downloads a pickle file, validates its contents,
        and checks that it has sufficient data quality (minimum rows per stock).
        
        Args:
            url: The URL to download the pickle file from
            output_path: Local file path to save the downloaded pickle
            min_rows_required: Minimum average rows per stock required for validity
        
        Returns:
            tuple: (success, file_path, num_instruments, avg_rows)
                   - success: Boolean indicating if download and validation succeeded
                   - file_path: Path to the downloaded file (if successful)
                   - num_instruments: Number of stocks/instruments in the pickle
                   - avg_rows: Average number of rows per stock (data completeness metric)
        
        Notes:
            - Downloads to a temporary file first, then moves to final location
            - Validates using sample symbols (RELIANCE, TCS, INFY, HDFCBANK, SBIN)
            - Discards file if average rows < min_rows_required
        """
        
        try:
            default_logger().debug(f"Attempting to download from: {url}")
            response = requests.get(url, timeout=60)
            if response.status_code != 200:
                report_http_error(url, response.status_code, "AssetsManager.downloadPkl")
            
            if response.status_code == 200 and len(response.content) > 10000:
                temp_path = output_path + ".tmp"
                with open(temp_path, 'wb') as f:
                    f.write(response.content)
                
                with open(temp_path, 'rb') as f:
                    data = pickle.load(f)
                
                default_logger().debug(f"Loaded PKL file. Total items: {len(data) if data else 0}")
                if data:
                    default_logger().debug(f"Sample keys from PKL: {list(data.keys())[:5]}")

                if data and len(data) > 0:
                    rows_count = []
                    sample_symbols = ['RELIANCE', 'TCS', 'INFY', 'HDFCBANK', 'SBIN']
                    for sym in sample_symbols:
                        if sym in data:
                            item = data[sym]
                            current_rows = 0
                            if isinstance(item, pd.DataFrame):
                                current_rows = len(item)
                            elif isinstance(item, dict) and 'data' in item:
                                current_rows = len(item['data'])
                            
                            rows_count.append(current_rows)
                            default_logger().debug(f"Symbol {sym}: Found {current_rows} rows.")
                    
                    avg_rows = sum(rows_count) / len(rows_count) if rows_count else 0
                    
                    if avg_rows >= min_rows_required:
                        try:
                            shutil.move(temp_path, output_path)
                            return True, output_path, len(data), avg_rows
                        except Exception as e:
                            default_logger().error(f"Error moving file: {e}")
                    else:
                        default_logger().debug(f"Downloaded PKL has insufficient rows (avg {avg_rows:.1f} < {min_rows_required}). Discarding. Sampled symbols rows: {rows_count}")
                        os.remove(temp_path)
            
            return False, None, 0, 0
        except Exception as e:
            default_logger().debug(f"Failed to download or validate {url}: {e}")
            return False, None, 0, 0

    @staticmethod
    def download_fresh_pkl_from_github(intraday=False) -> tuple:
        """
        Download the latest pkl file from GitHub actions-data-download branch.
        
        This method tries multiple URLs and date formats to find the most recent
        stock_data_DDMMYYYY.pkl file. It prioritizes the exact filename
        returned by Archiver.afterMarketStockDataExists().
        
        Args:
            intraday (bool): Whether to look for intraday data (True) or daily data (False)
        
        Returns:
            tuple: (success, file_path, num_instruments)
                   - success: Boolean indicating if download succeeded
                   - file_path: Path to the downloaded file
                   - num_instruments: Number of stocks/instruments in the downloaded data
        
        Notes:
            - Searches for files up to 10 days back
            - Tests multiple date formats (DDMMYYYY and DMMYY)
            - Prioritizes files with highest average rows per stock
            - Falls back to interval-matched generic pickle names if dated files are unavailable
        """
        
        try:
            data_dir = Archiver.get_user_data_dir()
            MIN_ROWS_REQUIRED = 100 # Consistent with the existing logic
            
            # 1. First, try to download the exact file name expected by Archiver.afterMarketStockDataExists()
            _, expected_cache_file_name = Archiver.afterMarketStockDataExists(intraday=intraday)
            output_path = os.path.join(data_dir, expected_cache_file_name)
            expected_url_primary = f"https://raw.githubusercontent.com/pkjmesra/PKScreener/actions-data-download/actions-data-download/{expected_cache_file_name}"
            expected_url_fallback = f"https://raw.githubusercontent.com/pkjmesra/PKScreener/actions-data-download/results/Data/{expected_cache_file_name}"

            # Try primary URL first
            success, downloaded_path, num_instruments, avg_rows = PKAssetsManager._download_and_validate_pkl(
                expected_url_primary, output_path, MIN_ROWS_REQUIRED
            )
            if success:
                default_logger().info(f"Downloaded expected pkl from GitHub (primary URL): {expected_url_primary} ({num_instruments} instruments, avg {avg_rows:.1f} rows/stock)")
                OutputControls().printOutput(
                    colorText.GREEN
                    + f"  [+] Downloaded fresh data from GitHub ({num_instruments} instruments, {avg_rows:.0f} rows/stock)"
                    + colorText.END
                )
                return True, downloaded_path, num_instruments
            
            # If primary failed, try fallback URL
            success, downloaded_path, num_instruments, avg_rows = PKAssetsManager._download_and_validate_pkl(
                expected_url_fallback, output_path, MIN_ROWS_REQUIRED
            )
            if success:
                default_logger().info(f"Downloaded expected pkl from GitHub (fallback URL): {expected_url_fallback} ({num_instruments} instruments, avg {avg_rows:.1f} rows/stock)")
                OutputControls().printOutput(
                    colorText.GREEN
                    + f"  [+] Downloaded fresh data from GitHub ({num_instruments} instruments, {avg_rows:.0f} rows/stock)"
                    + colorText.END
                )
                return True, downloaded_path, num_instruments

            # 2. If the exact file is not found or valid, fall back to existing logic (trying multiple dated files and generic names)
            default_logger().info("Expected pkl not found or valid. Falling back to broader search.")

            today = datetime.now()
            urls_to_try = []
            
            for days_ago in range(0, 10):
                check_date = today - timedelta(days=days_ago)
                date_str_full = check_date.strftime('%d%m%Y')
                date_str_short = f"{int(check_date.strftime('%d'))}{check_date.strftime('%m%y')}"
                
                for date_str in [date_str_full, date_str_short]:
                    # Ensure we don't try the expected file again, if it was included in the date_str loop
                    current_file_name_full = f"stock_data_{date_str}.pkl"
                    current_file_name_intraday = f"intraday_stock_data_{date_str}.pkl"
                    
                    if intraday:
                        if current_file_name_intraday != expected_cache_file_name:
                            urls_to_try.extend([
                                f"https://raw.githubusercontent.com/pkjmesra/PKScreener/actions-data-download/actions-data-download/{current_file_name_intraday}",
                                f"https://raw.githubusercontent.com/pkjmesra/PKScreener/actions-data-download/results/Data/{current_file_name_intraday}",
                            ])
                    else:
                        if current_file_name_full != expected_cache_file_name:
                            urls_to_try.extend([
                                f"https://raw.githubusercontent.com/pkjmesra/PKScreener/actions-data-download/actions-data-download/{current_file_name_full}",
                                f"https://raw.githubusercontent.com/pkjmesra/PKScreener/actions-data-download/results/Data/{current_file_name_full}",
                            ])
            
            # Keep daily and intraday fallbacks separate.
            generic_names = (
                ("daily_candles.pkl", "stock_data.pkl")
                if not intraday
                else ("intraday_1m_candles.pkl", "intraday_stock_data.pkl")
            )
            for generic_name in generic_names:
                urls_to_try.extend([
                    f"https://raw.githubusercontent.com/pkjmesra/PKScreener/actions-data-download/actions-data-download/{generic_name}",
                    f"https://raw.githubusercontent.com/pkjmesra/PKScreener/actions-data-download/results/Data/{generic_name}",
                ])
            
            best_file = None
            best_url = None
            best_rows_per_stock = 0
            best_num_instruments = 0
            
            for url in urls_to_try:
                success, downloaded_path, num_instruments, avg_rows = PKAssetsManager._download_and_validate_pkl(
                    url, output_path, MIN_ROWS_REQUIRED
                )
                
                if success:
                    if avg_rows > best_rows_per_stock:
                        best_file = downloaded_path
                        best_url = url
                        best_rows_per_stock = avg_rows
                        best_num_instruments = num_instruments
                        default_logger().debug(f"Found better file: {url} ({num_instruments} instruments, avg {avg_rows:.1f} rows/stock)")
                    else: # Clean up less optimal download
                        os.remove(downloaded_path) # _download_and_validate_pkl already moves temp_path to output_path if successful
                
            # Use the best file found
            if best_file:
                default_logger().info(f"Downloaded best pkl from GitHub: {best_url} ({best_num_instruments} instruments, avg {best_rows_per_stock:.1f} rows/stock)")
                OutputControls().printOutput(
                    colorText.GREEN
                    + f"  [+] Downloaded fresh data from GitHub ({best_num_instruments} instruments, {best_rows_per_stock:.0f} rows/stock)"
                    + colorText.END
                )
                return True, best_file, best_num_instruments
            
            default_logger().warning("Could not download pkl from GitHub")
            return False, None, 0
            
        except Exception as e:
            default_logger().debug(f"Error downloading pkl from GitHub: {e}")
            return False, None, 0

    @staticmethod
    def download_exact_dated_branch_cache(intraday=False) -> tuple:
        """
        Download and validate the exact dated cache selected for the last
        market session. This method never substitutes an older or undated
        fallback cache.
        """
        try:
            data_dir = Archiver.get_user_data_dir()
            _, expected_cache_file_name = Archiver.afterMarketStockDataExists(
                intraday=intraday
            )
            local_path = os.path.join(data_dir, expected_cache_file_name)
            validation_path = local_path + ".branch-validation"
            urls = [
                "https://raw.githubusercontent.com/pkjmesra/PKScreener/"
                f"actions-data-download/actions-data-download/{expected_cache_file_name}",
                "https://raw.githubusercontent.com/pkjmesra/PKScreener/"
                f"actions-data-download/results/Data/{expected_cache_file_name}",
            ]

            for url in urls:
                success, downloaded_path, num_instruments, avg_rows = (
                    PKAssetsManager._download_and_validate_pkl(
                        url, validation_path, 100
                    )
                )
                if not success:
                    continue
                try:
                    local_count = 0
                    if os.path.exists(local_path):
                        with open(local_path, "rb") as local_file:
                            local_count = len(pickle.load(local_file) or {})
                    with open(downloaded_path, "rb") as branch_file:
                        branch_count = len(pickle.load(branch_file) or {})
                    default_logger().info(
                        "Validated dated branch cache versus local cache: "
                        f"branch instruments={branch_count}, "
                        f"local instruments={local_count}"
                    )
                except Exception as exc:
                    default_logger().debug(
                        f"Unable to compare branch and local cache metadata: {exc}"
                    )
                os.replace(downloaded_path, local_path)
                default_logger().info(
                    "Downloaded exact dated branch cache "
                    f"{expected_cache_file_name}: {url} "
                    f"({num_instruments} instruments, {avg_rows:.1f} rows/stock)"
                )
                return True, local_path, num_instruments

            default_logger().warning(
                "Exact dated branch cache unavailable: "
                f"{expected_cache_file_name}"
            )
            return False, None, 0
        except Exception as exc:
            default_logger().warning(
                f"Failed to download exact dated branch cache: {exc}"
            )
            return False, None, 0

    @staticmethod
    def trigger_history_download_workflow(missing_days: int = 1) -> bool:
        """
        Trigger the PKBrokers w1-workflow-history-data-child.yml workflow to download missing OHLCV data.
        
        When pkl data from actions-data-download is stale (latest date < last trading date),
        this method triggers a GitHub Actions workflow to download the missing history.
        
        Args:
            missing_days: Number of trading days of historical data to fetch
            
        Returns:
            True if workflow was triggered successfully, False otherwise
        
        Notes:
            - Requires GITHUB_TOKEN or CI_PAT environment variable
            - Triggers workflow on PKBrokers repository
            - Non-blocking: Workflow runs asynchronously
        """
        
        try:
            github_token = os.environ.get('GITHUB_TOKEN') or os.environ.get('CI_PAT')
            if not github_token:
                default_logger().warning("GITHUB_TOKEN or CI_PAT not found. Cannot trigger history download workflow.")
                return False
            
            # Trigger PKBrokers history workflow
            url = "https://api.github.com/repos/pkjmesra/PKBrokers/actions/workflows/w1-workflow-history-data-child.yml/dispatches"
            
            headers = {
                "Authorization": f"token {github_token}",
                "Accept": "application/vnd.github.v3+json"
            }
            
            payload = {
                "ref": "main",
                "inputs": {
                    "period": "day",
                    "pastoffset": str(missing_days),
                    "logLevel": "20"
                }
            }
            
            default_logger().info(f"Triggering history download workflow with past_offset={missing_days}")
            response = requests.post(url, headers=headers, json=payload, timeout=30)
            
            if response.status_code == 204:
                default_logger().info("Successfully triggered history download workflow")
                OutputControls().printOutput(
                    colorText.GREEN
                    + f"  [+] Triggered history download for {missing_days} missing trading days."
                    + colorText.END
                )
                return True
            else:
                default_logger().warning(f"Failed to trigger history workflow: {response.status_code} - {response.text}")
                return False
                
        except Exception as e:
            default_logger().debug(f"Error triggering history download workflow: {e}")
            return False

    @staticmethod
    def ensure_data_freshness(stockDict, trigger_download: bool = True) -> tuple:
        """
        Ensure downloaded pkl data is fresh. If stale, optionally trigger history download.
        
        This should be called after downloading data from actions-data-download to ensure
        the data is up-to-date before using it for scans.
        
        Args:
            stockDict: Dictionary of stock data
            trigger_download: If True, trigger history download workflow when data is stale
            
        Returns:
            tuple: (is_fresh, missing_trading_days)
                   - is_fresh: Boolean indicating if data is fresh
                   - missing_trading_days: Number of missing trading days (0 if fresh)
        """
        try:
            if not stockDict:
                return True, 0
            
            # Get the last trading date
            last_trading_date = PKDateUtilities.tradingDate()
            if hasattr(last_trading_date, 'date'):
                last_trading_date = last_trading_date.date()
            
            # Find the latest date across all stocks
            latest_data_date = None
            for stock, data in stockDict.items():
                is_fresh, data_date, _ = PKAssetsManager.is_data_fresh(data)
                if data_date and (latest_data_date is None or data_date > latest_data_date):
                    latest_data_date = data_date
            
            if latest_data_date is None:
                return True, 0
            
            # Check if data is fresh
            if latest_data_date >= last_trading_date:
                return True, 0
            
            # Calculate missing trading days
            missing_days = PKDateUtilities.trading_days_between(latest_data_date, last_trading_date)
            
            if missing_days > 0:
                default_logger().warning(
                    f"Data is stale by {missing_days} trading days. "
                    f"Latest data: {latest_data_date}, Last trading date: {last_trading_date}"
                )
                
                if trigger_download:
                    # Trigger history download workflow
                    PKAssetsManager.trigger_history_download_workflow(missing_days)
            
            return missing_days <= 0, missing_days
            
        except Exception as e:
            default_logger().debug(f"Error ensuring data freshness: {e}")
            return True, 0

    @staticmethod
    def make_hyperlink(value):
        """Create an Excel hyperlink to TradingView chart for a stock symbol."""
        url = "https://in.tradingview.com/chart?symbol=NSE:{}"
        return '=HYPERLINK("%s", "%s")' % (url.format(ImageUtility.PKImageTools.stockNameFromDecoratedName(value)), value)

    @staticmethod
    def promptSaveResults(sheetName, df_save, defaultAnswer=None, pastDate=None, screenResults=None):
        """
        Save screened results to an Excel file with multiple fallback locations.
        
        This method attempts to save a DataFrame to Excel, trying multiple locations
        in order of preference:
        1. Current working directory / results folder
        2. User's Desktop folder
        3. System temporary directory (last resort)
        
        Also creates a CSV version alongside the Excel file.
        
        Args:
            sheetName: Name of the Excel sheet (truncated to 31 chars)
            df_save: DataFrame to save (will be cleaned of color styles)
            defaultAnswer: Optional default user response for saving (Y/N)
            pastDate: Optional date string for filename (for date-range reports)
            screenResults: Optional additional results (currently unused)
            
        Returns:
            str or None: Path to saved file if successful, None otherwise
        
        Notes:
            - Creates hyperlinks for stock symbols
            - Removes color formatting before saving
            - Filename format: PKS_{sheetName}_{date_range?}_{timestamp}.xlsx
        """
        data = df_save.copy()
        try:
            data = data.fillna(0)
            
            # FIX: Handle Series vs DataFrame differently
            if isinstance(data, pd.Series):
                # For Series, use numpy where
                data = pd.Series(np.where(np.isinf(data), 0, data), index=data.index)
            else:
                # For DataFrame, handle column by column
                for col in data.select_dtypes(include=[np.number]).columns:
                    data[col] = data[col].replace([np.inf, -np.inf], 0)
            data = ImageUtility.PKImageTools.removeAllColorStyles(data)
        except KeyboardInterrupt:
            raise KeyboardInterrupt
        except Exception as e:
            default_logger().debug(e, exc_info=True)
            pass
        try:
            data.reset_index(inplace=True)
            with pd.option_context('mode.chained_assignment', None):
                data["Stock"] = data['Stock'].apply(PKAssetsManager.make_hyperlink)
            data.set_index("Stock", inplace=True)
        except: # pragma: no cover
            pass
        df = data
        isSaved = False
        try:
            if defaultAnswer is None:
                responseLegends = str(
                        OutputControls().takeUserInput(
                            colorText.WARN
                            + f"[>] Do you want to review legends used in the report above? [Y/N](Default:{colorText.END}{colorText.FAIL}N{colorText.END}): ", defaultInput="N"
                        ) or "N"
                    ).upper()
                if "Y" in responseLegends:
                    OutputControls().printOutput(ImageUtility.PKImageTools.getLegendHelpText(table=None).replace("***:",colorText.END+":").replace("***"," " +colorText.FAIL))
                if not PKAssetsManager.configManager.alwaysExportToExcel:
                    response = str(
                        input(
                            colorText.WARN
                            + f"[>] Do you want to save the results in excel file? [Y/N](Default:{colorText.END}{colorText.FAIL}N{colorText.END}): "
                        ) or "N"
                    ).upper()
                else:
                    response = "Y"
            else:
                response = defaultAnswer
        except Exception as e:  # pragma: no cover
            default_logger().debug(e, exc_info=True)
            response = "Y"
        if response is not None and str(response).upper() != "N":
            pastDateString = f"{pastDate}_to_" if pastDate is not None else ""
            filename = (
                f"PKS_{sheetName.strip()}_"
                + pastDateString
                + PKDateUtilities.currentDateTime().strftime("%d-%m-%y_%H.%M.%S")
                + ".xlsx"
            )
            # Excel forbids []:*?/\\ in sheet names (e.g. raw options like "c:12:9:_IA").
            excelSheetName = re.sub(r"[\[\]:*?/\\]", "_", str(sheetName))
            desktop = os.path.expanduser("~/Desktop")
            # # the above is valid on Windows (after 7) but if you want it in os normalized form:
            desktop = os.path.normpath(os.path.expanduser("~/Desktop"))
            filePath = ""
            try:
                filePath = os.path.join(Archiver.get_user_reports_dir(), filename)
                # Create a Pandas Excel writer using XlsxWriter as the engine.
                writer = pd.ExcelWriter(filePath, engine='xlsxwriter') # openpyxl throws an error exporting % sign.
                # Convert the dataframe to an XlsxWriter Excel object.
                df.to_excel(writer, sheet_name=excelSheetName[-31:]) # sheetname cannot be beyond 31 character
                # Close the Pandas Excel writer and output the Excel file.
                writer.close()
                if "RUNNER" not in os.environ.keys():
                    df.to_csv(filePath.replace(".xlsx",".csv"))
                isSaved = True
            except KeyboardInterrupt: # pragma: no cover
                raise KeyboardInterrupt
            except Exception as e:  # pragma: no cover
                default_logger().debug(e, exc_info=True)
                OutputControls().printOutput(
                    colorText.FAIL
                    + (
                        "  [+] Error saving file at %s"
                        % filePath
                    )
                    + colorText.END
                )
                try:
                    filePath = os.path.join(desktop, filename)
                    # Create a Pandas Excel writer using XlsxWriter as the engine.
                    writer = pd.ExcelWriter(filePath, engine='xlsxwriter') # openpyxl throws an error exporting % sign.
                    # Convert the dataframe to an XlsxWriter Excel object.
                    df.to_excel(writer, sheet_name=excelSheetName[-31:])
                    # Close the Pandas Excel writer and output the Excel file.
                    writer.close()
                    isSaved = True
                except KeyboardInterrupt: # pragma: no cover
                    raise KeyboardInterrupt
                except Exception as ex:  # pragma: no cover
                    default_logger().debug(ex, exc_info=True)
                    OutputControls().printOutput(
                        colorText.FAIL
                        + (
                            "  [+] Error saving file at %s"
                            % filePath
                        )
                        + colorText.END
                    )
                    try:
                        filePath = os.path.join(tempfile.gettempdir(), filename)
                        # Create a Pandas Excel writer using XlsxWriter as the engine.
                        writer = pd.ExcelWriter(filePath, engine='xlsxwriter') # openpyxl throws an error exporting % sign.
                        # Convert the dataframe to an XlsxWriter Excel object.
                        df.to_excel(writer, sheet_name=sheetName)
                        # Close the Pandas Excel writer and output the Excel file.
                        writer.close()
                        isSaved = True
                    except Exception as ex:  # pragma: no cover
                        pass
            OutputControls().printOutput(
                (colorText.GREEN if isSaved else colorText.FAIL)
                + (("  [+] Results saved to %s" % filePath) if isSaved else "  [+] Failed saving results into Excel file!")
                + colorText.END
            )
            return filePath
        return None

    @staticmethod
    def afterMarketStockDataExists(intraday=False, forceLoad=False):
        """
        Check if after-market stock data cache file exists.
        
        This is a wrapper around Archiver.afterMarketStockDataExists().
        
        Args:
            intraday: Whether to check for intraday data file
            forceLoad: Force check even if cache might be stale
        
        Returns:
            tuple: (exists, cache_file_name)
                   - exists: Boolean indicating if file exists
                   - cache_file_name: Name of the cache file
        """
        exists, cache_file = Archiver.afterMarketStockDataExists(intraday=intraday,
                                                                 forceLoad=forceLoad,
                                                                 date_suffix=True)
        return exists, cache_file

    @PKHalo(text='', spinner='dots')
    def saveStockData(stockDict, configManager, loadCount, intraday=None, downloadOnly=False, forceSave=False):
        """
        Save stock data to a pickle cache file.
        
        This method persists the stock dictionary to disk for future fast loading.
        
        Args:
            stockDict: Dictionary of stock data to save
            configManager: Configuration manager instance
            loadCount: Previous load count (used to determine if new data exists)
            intraday: Whether this is intraday data
            downloadOnly: If True, saves to actions-data-download directory
            forceSave: Force save even if cache already exists
        
        Returns:
            str: Path to the saved cache file
        
        Notes:
            - Uses highest pickle protocol for efficiency
            - In downloadOnly mode, clears existing patterns and commits to git
        """
        use_intraday = (
            configManager.isIntradayConfig()
            if intraday is None
            else bool(intraday)
        )
        exists, fileName = PKAssetsManager.afterMarketStockDataExists(use_intraday)
        outputFolder = Archiver.get_user_data_dir()
        if downloadOnly:
            outputFolder = outputFolder.replace(f"results{os.sep}Data","actions-data-download")
            if not os.path.isdir(outputFolder):
                try:
                    os.makedirs(os.path.dirname(f"{outputFolder}{os.sep}"), exist_ok=True)
                except: # pragma: no cover
                    pass
            configManager.deleteFileWithPattern(rootDir=outputFolder)
        if downloadOnly and not use_intraday:
            # The Nifty AI prediction (X:N:) reads the index from this pickle.
            PKAssetsManager.ensureNiftyIndexInStockDict(stockDict)
        cache_file = os.path.join(outputFolder, fileName)
        if not os.path.exists(cache_file) or forceSave or (loadCount >= 0 and len(stockDict) > (loadCount + 1)):
            try:
                with open(cache_file, "wb") as f:
                    pickle.dump(stockDict.copy(), f, protocol=pickle.HIGHEST_PROTOCOL)
                    OutputControls().printOutput(colorText.GREEN + "=> Done." + colorText.END)
                if downloadOnly:
                    # if "RUNNER" not in os.environ.keys():
                        # copyFilePath = os.path.join(Archiver.get_user_data_dir(), f"copy_{fileName}")
                        # cacheFileSize = os.stat(cache_file).st_size if os.path.exists(cache_file) else 0
                        # if os.path.exists(cache_file) and cacheFileSize >= 1024*1024*40:
                        #     shutil.copy(cache_file,copyFilePath) # copy is the saved source of truth

                    rootDirs = [Archiver.get_user_data_dir(),Archiver.get_user_indices_dir(),outputFolder]
                    patterns = ["*.csv","*.pkl"]
                    for dir in rootDirs:
                        for pattern in patterns:
                            for f in glob.glob(pattern, root_dir=dir, recursive=True):
                                OutputControls().printOutput(colorText.GREEN + f"=> {f}" + colorText.END)
                                if "RUNNER" in os.environ.keys():
                                    Committer.execOSCommand(f"git add {f} -f >/dev/null 2>&1")

            except pickle.PicklingError as e:  # pragma: no cover
                default_logger().debug(e, exc_info=True)
                OutputControls().printOutput(
                    colorText.FAIL
                    + "=> Error while Caching Stock Data."
                    + colorText.END
                )
            except KeyboardInterrupt: # pragma: no cover
                raise KeyboardInterrupt
            except Exception as e:  # pragma: no cover
                default_logger().debug(e, exc_info=True)
        else:
            OutputControls().printOutput(
                colorText.GREEN + "=> Already Cached." + colorText.END
            )
        if downloadOnly:
            OutputControls().printOutput(colorText.GREEN + f"[+] Download finished! Please check the files listed above and the main pkl file listed below:" + colorText.END)
            rootDirs = [Archiver.get_user_data_dir(),Archiver.get_user_indices_dir()]
            results_dir = f"results{os.sep}Data"
            OutputControls().printOutput(colorText.GREEN + f"=> {cache_file.replace('actions-data-download', results_dir)}" + colorText.END)
            dirs_str = '\n[+] '.join(rootDirs)
            OutputControls().printOutput(colorText.GREEN + f"[+] All files saved in directories:\n[+] {dirs_str}" + colorText.END)
            sys.exit(0) # Exit after download if cache already exists
        return cache_file

    NIFTY_INDEX_KEY = "NIFTY 50"

    @staticmethod
    def niftyIndexToStockDictEntry(df):
        """
        Convert an OHLCV DataFrame of the Nifty 50 index into the
        ``DataFrame.to_dict("split")`` shape used for every entry of the stock pickle.

        Returns None when df is unusable (None, empty or no Close column).
        """
        if df is None or not isinstance(df, pd.DataFrame) or df.empty:
            return None
        df = df.copy()
        df.columns = [str(c).capitalize() for c in df.columns]
        if "Close" not in df.columns:
            return None
        df = df[~df.index.duplicated(keep="last")].sort_index()
        return df.to_dict("split")

    @staticmethod
    def ensureNiftyIndexInStockDict(stockDict, fetcher=None):
        """
        Make sure stockDict carries the "NIFTY 50" index entry that the Nifty AI
        prediction (X:N:) reads from the stock pickle.

        No-op if the entry is already present with at least 2 rows. Never raises;
        returns True when the entry is present afterwards.
        """
        try:
            key = PKAssetsManager.NIFTY_INDEX_KEY
            existing = stockDict.get(key)
            if isinstance(existing, dict) and len(existing.get("data", [])) >= 2:
                return True
            fetcher = fetcher if fetcher is not None else PKAssetsManager.fetcher
            entry = PKAssetsManager.niftyIndexToStockDictEntry(fetcher.fetchNiftyIndexData())
            if entry is None or len(entry.get("data", [])) < 2:
                default_logger().warning("Could not add NIFTY 50 index data to the stock data")
                return False
            stockDict[key] = entry
            return True
        except Exception as e:  # pragma: no cover - never break a data download
            default_logger().debug(f"ensureNiftyIndexInStockDict failed: {e}", exc_info=True)
            return False

    @staticmethod
    def had_rate_limit_errors():
        """
        Check if there have been rate limit errors in previous requests.
        
        Currently returns False as this functionality is disabled.
        Previously used to detect Yahoo Finance rate limiting.
        
        Returns:
            bool: Always returns False
        """
        return False
        """Checks if any stored errors are YFRateLimitError."""
        err = "" #",".join(list(shared._ERRORS.values()))
        hitRateLimit = "YFRateLimitError" in err or "Too Many Requests" in err or "429" in err
        if hitRateLimit:
            OutputControls().printOutput(
                colorText.FAIL
                + "  [+] We hit a rate limit error in the previous request(s)!"
                + colorText.END
            )
        return hitRateLimit
    
    @PKHalo(text='  [+] Downloading fresh data from Data Providers...', spinner='dots')
    def downloadLatestData(stockDict,configManager,stockCodes=[],exchangeSuffix=".NS",downloadOnly=False,numStocksPerIteration=0):
        """
        Download latest data directly from data providers (origin source).
        
        This method bypasses caches and fetches fresh data from the primary source.
        Currently a placeholder - actual implementation would use multiprocessing.
        
        Args:
            stockDict: Dictionary to populate with downloaded data
            configManager: Configuration manager
            stockCodes: List of stock symbols to download
            exchangeSuffix: Exchange suffix (e.g., ".NS" for NSE)
            downloadOnly: If True, only downloads without processing
            numStocksPerIteration: Number of stocks per batch (0 = auto)
        
        Returns:
            tuple: (updated_stockDict, leftOutStocks)
        """
        """
        shared._ERRORS.clear()  # Clear previous errors
        # if numStocksPerIteration == 0:
        # maxParallelProcesses = 17
        numStocksPerIteration = 100 #(int(len(stockCodes)/int(len(stockCodes)/maxParallelProcesses)) if len(stockCodes) >= maxParallelProcesses else len(stockCodes)) + 1
        queueCounter = 0
        iterations = int(len(stockCodes)/numStocksPerIteration) + 1
        tasksList = []
        while queueCounter < iterations:
            stocks = []
            if queueCounter < iterations:
                stocks = stockCodes[numStocksPerIteration* queueCounter : numStocksPerIteration* (queueCounter + 1)]
            else:
                stocks = ["DUMMYStock"]#stockCodes[numStocksPerIteration* queueCounter :]
            fn_args = (stocks, configManager.period, configManager.duration,exchangeSuffix)
            task = PKTask(f"DataDownload-{queueCounter}",long_running_fn=PKAssetsManager.fetcher.fetchStockDataWithArgs,long_running_fn_args=fn_args)
            task.userData = stocks
            if len(stocks) > 0:
                tasksList.append(task)
            queueCounter += 1
        """
        processedStocks = []
        """
        if len(tasksList) > 0:
            # Suppress any multiprocessing errors/warnings
            with SuppressOutput(suppress_stderr=True, suppress_stdout=True):
                PKScheduler.scheduleTasks(tasksList=tasksList, 
                                        label=f"Downloading latest data [{configManager.period},{configManager.duration}] (Total={len(stockCodes)} records in {len(tasksList)} batches){'Be Patient!' if len(stockCodes)> 2000 else ''}",
                                        timeout=(5+2.5*configManager.longTimeout*(4 if downloadOnly else 1)), # 5 sec additional time for multiprocessing setup
                                        minAcceptableCompletionPercentage=(100 if downloadOnly else 100),
                                        showProgressBars=configManager.logsEnabled)
            for task in tasksList:
                if task.result is not None and isinstance(task.result,pd.DataFrame) and not task.result.empty:
                    for stock in task.userData:
                        taskResult = task.result.get(f"{stock}{exchangeSuffix}")
                        if taskResult is not None and isinstance(taskResult,pd.DataFrame) and not taskResult.empty:
                            stockDict[stock] = taskResult.to_dict("split")
                            processedStocks.append(stock)
        """
        leftOutStocks = list(set(stockCodes) - set(processedStocks)) if stockCodes else []
        # default_logger().debug(f"Attempted fresh download of {len(stockCodes)} stocks and downloaded {len(processedStocks)} stocks. {len(leftOutStocks)} stocks remaining/ignored.")
        return stockDict, leftOutStocks

    @staticmethod
    def _fetch_datakeys_turso_http(key_date: str = None):
        """Query (baseKey, paidKey) for key_date (or latest) from Turso over HTTPS.

        Returns ``(None, None)`` without any network call when ``PK_DB_PROVIDER=sqlite`` (the encrypted
        SQLite file is then the primary database and Turso must not be contacted).
        """
        if str(os.environ.get("PK_DB_PROVIDER", "")).strip().lower() == "sqlite":
            return None, None
        try:
            from PKDevTools.classes.Environment import PKEnvironment
            secrets = PKEnvironment().allSecrets or {}
            tdu = (os.environ.get("TDU") or secrets.get("TDU") or "").strip().strip("'\"")
            tat = (os.environ.get("TAT") or secrets.get("TAT") or "").strip().strip("'\"")
            if not tdu or not tat:
                return None, None
            http_url = tdu.replace("libsql://", "https://").rstrip("/") + "/v2/pipeline"
            if key_date:
                stmt = {
                    # Exact date only: another day's keys can never decrypt this day's files.
                    "sql": "SELECT baseKey, paidKey FROM datakeys WHERE keyDate = ? LIMIT 1",
                    "args": [{"type": "text", "value": str(key_date)}],
                }
            else:
                stmt = {
                    "sql": "SELECT baseKey, paidKey FROM datakeys ORDER BY keyDate DESC LIMIT 1"
                }
            payload = {
                "requests": [
                    {"type": "execute", "stmt": stmt},
                    {"type": "close"},
                ]
            }
            resp = requests.post(
                http_url,
                json=payload,
                headers={"Authorization": f"Bearer {tat}", "Content-Type": "application/json"},
                timeout=15,
            )
            if resp.status_code != 200:
                return None, None
            rows = resp.json().get("results", [{}])[0].get("response", {}).get("result", {}).get("rows", [])
            if rows and len(rows[0]) >= 2:
                return rows[0][0].get("value"), rows[0][1].get("value")
        except Exception as exc:
            default_logger().debug(f"Turso HTTP datakeys lookup failed: {exc}")
        return None, None

    @staticmethod
    def _resolve_session_data_keys(key_date: str = None):
        """Return (baseKey, paidKey, is_trial) from in-memory user PDF or DBManager (CI/dev)."""
        from pkscreener.classes.PKUserRegistration import PKUserRegistration
        if PKUserRegistration.isTrustedRunner():
            env_base = os.environ.get("PK_DATA_BASE_KEY")
            env_paid = os.environ.get("PK_DATA_PAID_KEY")
            if env_base or env_paid:
                return env_base, env_paid, False
            try:
                from PKDevTools.classes.DBManager import DBManager
                keys = DBManager().getDataKeys(key_date) or {}
                if keys.get("baseKey") or keys.get("paidKey"):
                    return keys.get("baseKey"), keys.get("paidKey"), False
            except Exception:
                pass
            base_k, paid_k = PKAssetsManager._fetch_datakeys_turso_http(key_date=key_date)
            return base_k, paid_k, False
        base_k, paid_k = PKUserRegistration.getDataKeys()
        if paid_k and key_date:
            # The plan PDF carries one paid key per recent day (historical intraday files).  A PDF
            # issued before key rings existed has none: only then may the single latest key stand in.
            # Otherwise a missing day must stay missing - another day's key can never decrypt it.
            ring = getattr(PKUserRegistration(), "_paidKeyring", None) or {}
            paid_k = PKUserRegistration.getPaidKeyForDate(key_date) or (None if ring else paid_k)
        if base_k or paid_k:
            return base_k, paid_k, PKUserRegistration.isTrialMode()
        # Local developer / maintainer fallback when admin keys or .env.dev TDU/TAT are explicitly present
        env_base = os.environ.get("PK_DATA_BASE_KEY")
        env_paid = os.environ.get("PK_DATA_PAID_KEY")
        if env_base or env_paid:
            return env_base, env_paid, False
        turso_base, turso_paid = PKAssetsManager._fetch_datakeys_turso_http(key_date=key_date)
        if turso_base or turso_paid:
            return turso_base, turso_paid, False
        return None, None, PKUserRegistration.isTrialMode()

    @staticmethod
    def _fetch_encrypted_blob(filename: str, forceRedownload: bool = False) -> bytes:
        """Cache and return encrypted .pkl.enc bytes from actions-data-download (never plaintext)."""
        data_dir = Archiver.get_user_data_dir()
        local_enc = os.path.join(data_dir, filename)
        if os.path.exists(local_enc) and not forceRedownload and os.path.getsize(local_enc) > 64:
            with open(local_enc, "rb") as f:
                return f.read()
        url = f"https://raw.githubusercontent.com/pkjmesra/PKScreener/actions-data-download/actions-data-download/{filename}"
        resp = requests.get(url, timeout=60)
        if resp.status_code != 200 or len(resp.content) <= 64:
            return b""
        tmp_path = local_enc + ".tmp"
        with open(tmp_path, "wb") as f:
            f.write(resp.content)
        os.replace(tmp_path, local_enc)
        return resp.content

    @staticmethod
    def _decrypt_day_payloads(base_blob: bytes, delta_blob: bytes, latest_date: str,
                              base_key: str, paid_key: str, is_trial: bool) -> dict:
        """Decrypt Base (T-1) and optionally Paid Delta (T) strictly in memory."""
        from PKDevTools.classes.PKDataCrypto import PKDataCrypto
        base_dict = PKDataCrypto.decryptPickle(
            base_blob, base_key, aad=f"{latest_date}:base".encode("utf-8")
        )
        if paid_key and not is_trial and delta_blob:
            delta_dict = PKDataCrypto.decryptPickle(
                delta_blob, paid_key, aad=f"{latest_date}:delta".encode("utf-8")
            )
            return PKDataCrypto.mergeBaseAndDelta(base_dict, delta_dict)
        return base_dict

    @staticmethod
    def _load_encrypted_market_data(stockDict, isIntraday=False, forceRedownload=False,
                                    stockCodes=None, isTrading=False):
        """Download and decrypt Base+Delta (daily) or Intraday .pkl.enc strictly in memory."""
        try:
            from PKDevTools.classes.PKDataCrypto import PKDataCrypto
            base_key, paid_key, is_trial = PKAssetsManager._resolve_session_data_keys()
            if not base_key and not paid_key:
                return stockDict, False
            now = time.time()
            PKAssetsManager._encrypted_failure_reason = None
            historical_intraday = bool(isIntraday and PKAssetsManager.analysisDate)
            if historical_intraday:
                # A past day is addressed by its own dated file and key: the manifest describes only
                # the LATEST day and may be absent/stale, so it must never gate a historical load.
                manifest = {}
            elif (
                not forceRedownload
                and PKAssetsManager._encrypted_manifest_cache is not None
                and (now - PKAssetsManager._encrypted_manifest_time) < 300
            ):
                manifest = PKAssetsManager._encrypted_manifest_cache
            else:
                manifest_url = "https://raw.githubusercontent.com/pkjmesra/PKScreener/actions-data-download/actions-data-download/data_manifest.json"
                mr = requests.get(manifest_url, timeout=30)
                if mr.status_code != 200:
                    return stockDict, False
                manifest = mr.json()
                PKAssetsManager._encrypted_manifest_cache = manifest
                PKAssetsManager._encrypted_manifest_time = now
            latest_date = manifest.get("latest_date", "")
            target_dmy = manifest.get("target_date_dmy", "")
            if latest_date:
                # Re-resolve date-matched keys for CI/dev runners when manifest date is known
                d_base, d_paid, d_trial = PKAssetsManager._resolve_session_data_keys(key_date=latest_date)
                if d_base or d_paid:
                    base_key, paid_key, is_trial = d_base, d_paid, d_trial
            cache_key = (bool(isIntraday), latest_date, bool(is_trial), bool(paid_key),
                         PKAssetsManager.analysisDate if isIntraday else None)
            cached_normalized = None if forceRedownload else PKAssetsManager._encrypted_data_cache.get(cache_key)
            if cached_normalized is not None:
                requested = set(stockCodes) if stockCodes else None
                for stock, split_dict in cached_normalized.items():
                    if requested is None or stock in requested:
                        stockDict[stock] = split_dict
                if isTrading and not isIntraday and paid_key and not is_trial and len(stockDict) > 0:
                    stockDict = PKAssetsManager._apply_fresh_ticks_to_data(stockDict, stockCodes=stockCodes)
                return stockDict, len(stockDict) > 0
            if isIntraday:
                if not paid_key or is_trial:
                    OutputControls().printOutput(
                        colorText.WARN
                        + "\n  [!] Intraday data requires an active Paid subscription."
                        + colorText.END
                    )
                    return stockDict, False
                # Try expected current trading date first (live market hours before manifest updates),
                # then manifest target_dmy, then generic intraday_1m_candles.pkl.enc.
                candidates = []
                analysis_ymd = PKAssetsManager.analysisDate
                if analysis_ymd:
                    # Historical day: exactly that day's file, never the latest/generic one.
                    analysis_dmy = datetime.strptime(analysis_ymd, "%Y-%m-%d").strftime("%d%m%Y")
                    candidates = [(f"intraday_stock_data_{analysis_dmy}.pkl.enc", analysis_ymd)]
                    expected_ymd = analysis_ymd
                try:
                    if analysis_ymd:
                        raise StopIteration
                    _, expected_cache = PKAssetsManager.afterMarketStockDataExists(intraday=True)
                    expected_dmy = expected_cache.replace("intraday_stock_data_", "").replace(".pkl", "")
                    expected_ymd = datetime.strptime(expected_dmy, "%d%m%Y").strftime("%Y-%m-%d")
                    if expected_dmy and expected_dmy != target_dmy:
                        candidates.append((f"intraday_stock_data_{expected_dmy}.pkl.enc", expected_ymd))
                except StopIteration:
                    pass
                except Exception:
                    expected_ymd = ""
                if not analysis_ymd:
                    if target_dmy and latest_date:
                        candidates.append((f"intraday_stock_data_{target_dmy}.pkl.enc", latest_date))
                    if expected_ymd and expected_ymd != latest_date:
                        candidates.append(("intraday_1m_candles.pkl.enc", expected_ymd))
                    if latest_date:
                        candidates.append(("intraday_1m_candles.pkl.enc", latest_date))

                stockData = None
                last_err = None
                file_seen = False
                no_key_for_day = False
                refresh_blob = bool(forceRedownload or isTrading)
                for enc_name, aad_date in candidates:
                    for attempt_refresh in ([True] if refresh_blob else [False, True]):
                        blob = PKAssetsManager._fetch_encrypted_blob(enc_name, forceRedownload=attempt_refresh)
                        if not blob:
                            break
                        file_seen = True
                        try:
                            key_to_use = paid_key
                            if aad_date != latest_date:
                                _, date_paid, _ = PKAssetsManager._resolve_session_data_keys(key_date=aad_date)
                                if date_paid:
                                    key_to_use = date_paid
                                elif historical_intraday:
                                    no_key_for_day = True
                                    last_err = f"{enc_name}: no key for {aad_date} in your plan"
                                    break
                            raw = PKDataCrypto.decryptBytes(
                                blob, key_to_use, aad=f"{aad_date}:intraday:minute".encode("utf-8")
                            )
                            parsed = pickle.loads(raw)
                            if isinstance(parsed, dict) and len(parsed) > 0:
                                stockData = parsed
                                break
                        except Exception as dec_err:
                            last_err = f"{enc_name} (aad={aad_date}): {dec_err}"
                            continue
                    if stockData is not None:
                        break
                if stockData is None:
                    if last_err:
                        default_logger().warning(f"Intraday encrypted data decrypt failed: {last_err}")
                    if no_key_for_day:
                        PKAssetsManager._encrypted_failure_reason = (
                            f"your plan file has no key for {candidates[0][1]} (it carries the last 90 days of keys). "
                            "Log in again or send /otp to the bot to refresh your plan file"
                        )
                    elif candidates and not file_seen:
                        PKAssetsManager._encrypted_failure_reason = (
                            f"{candidates[0][0]} was not found on the actions-data-download branch"
                        )
                    elif last_err:
                        PKAssetsManager._encrypted_failure_reason = (
                            "the file exists but could not be decrypted with your key for that day "
                            "(your plan PDF may not carry that day's key: re-issue it with /otp)"
                        )
                    return stockDict, False
            else:
                if not base_key:
                    return stockDict, False
                base_blob = PKAssetsManager._fetch_encrypted_blob(manifest["base_file"], forceRedownload=forceRedownload)
                if not base_blob:
                    return stockDict, False
                delta_blob = b""
                if paid_key and not is_trial and manifest.get("delta_file"):
                    delta_blob = PKAssetsManager._fetch_encrypted_blob(manifest["delta_file"], forceRedownload=forceRedownload)
                stockData = PKAssetsManager._decrypt_day_payloads(
                    base_blob, delta_blob, latest_date, base_key, paid_key, is_trial
                )
                if is_trial or not paid_key:
                    prev_session_str = f"before {latest_date}"
                    try:
                        for _df in stockData.values():
                            if isinstance(_df, pd.DataFrame) and not _df.empty:
                                prev_session_str = pd.to_datetime(_df.index).max().strftime("%d %b %Y (%Y-%m-%d)")
                                break
                    except Exception:
                        pass
                    OutputControls().printOutput(
                        colorText.WARN
                        + f"\n  [!] Free Plan: Showing scan results up to previous trading session ({prev_session_str})."
                        + f"\n      Today's ({latest_date}) scan results are available only for Premium/Paid users."
                        + colorText.END
                    )

            if not stockData:
                return stockDict, False
            normalized_all = {}
            ohlcv_cols = ["open", "high", "low", "close", "volume"]
            for stock, df_or_dict in stockData.items():
                if str(stock).isdigit():
                    continue
                if isinstance(df_or_dict, pd.DataFrame):
                    clean_df = pd.DataFrame(index=df_or_dict.index)
                    for col in ohlcv_cols:
                        lo, up = col, col.capitalize()
                        lo_s = (df_or_dict[lo].iloc[:, 0] if isinstance(df_or_dict[lo], pd.DataFrame) else df_or_dict[lo]) if lo in df_or_dict.columns else None
                        up_s = (df_or_dict[up].iloc[:, 0] if isinstance(df_or_dict[up], pd.DataFrame) else df_or_dict[up]) if up in df_or_dict.columns else None
                        if lo_s is not None and up_s is not None:
                            clean_df[col] = lo_s.fillna(up_s)
                        elif lo_s is not None:
                            clean_df[col] = lo_s
                        elif up_s is not None:
                            clean_df[col] = up_s
                    for col in df_or_dict.columns:
                        if col.lower() not in ohlcv_cols and col not in clean_df.columns:
                            clean_df[col] = df_or_dict[col]
                    df_or_dict = clean_df.to_dict("split")
                normalized_all[stock] = df_or_dict
            PKAssetsManager._encrypted_data_cache[cache_key] = normalized_all
            requested = set(stockCodes) if stockCodes else None
            for stock, split_dict in normalized_all.items():
                if requested is None or stock in requested:
                    stockDict[stock] = split_dict
            if isTrading and not isIntraday and paid_key and not is_trial and len(stockDict) > 0:
                stockDict = PKAssetsManager._apply_fresh_ticks_to_data(stockDict, stockCodes=stockCodes)
            return stockDict, len(stockDict) > 0
        except Exception as exc:
            default_logger().warning(f"Encrypted market data load fallback (isIntraday={isIntraday}): {exc}")
            return stockDict, False


    @track_performance("PKAssetsManager_loadStockData")
    @PKHalo(text='  [+] Downloading fresh instruments and their data from Data Providers...', spinner='dots')
    def loadStockData(
        stockDict,
        configManager,
        downloadOnly=False,
        defaultAnswer=None,
        retrial=False,
        forceLoad=False,
        stockCodes=[],
        exchangeSuffix=".NS",
        isIntraday = False,
        forceRedownload=False,
        userDownloadOption=None
    ):
        """
        Primary method for loading stock data from various sources with intelligent fallback.
        
        This is the main entry point for data loading. It implements a sophisticated
        multi-tier caching strategy with selective stock filtering.
        
        Data Source Priority:
        1. Local pickle cache (if fresh and has sufficient data)
        2. GitHub Actions data (actions-data-download branch)
        3. PKBrokers real-time ticks (during market hours)
        4. Origin data providers (fallback)
        
        NEW FEATURE: Selective Loading
        ---------------------------------
        If stockCodes is provided (non-empty list), this method will:
        - Only load data for the specified stocks from cache/sources
        - Only apply fresh ticks to the specified stocks
        - Return a filtered dictionary containing only requested stocks
        
        If stockCodes is empty or None, loads all available stocks.
        
        Args:
            stockDict: Dictionary to populate with loaded data (modified in-place)
            configManager: Configuration manager instance
            downloadOnly: If True, only downloads without processing
            defaultAnswer: Default user response for prompts
            retrial: Whether this is a retry attempt (prevents infinite recursion)
            forceLoad: Force load even if cache exists
            stockCodes: List of specific stock symbols to load (EMPTY = load all)
            exchangeSuffix: Exchange suffix for symbol matching (e.g., ".NS")
            isIntraday: Whether to load intraday data
            forceRedownload: Force redownload even if cache exists
            userDownloadOption: User preference for download source
        
        Returns:
            dict: Updated stockDict containing only requested stocks (filtered by stockCodes)
        
        Examples:
            >>> # Load all stocks
            >>> all_stocks = PKAssetsManager.loadStockData({}, configManager)
            >>> 
            >>> # Load only specific stocks
            >>> selected = PKAssetsManager.loadStockData({}, configManager, stockCodes=['RELIANCE', 'TCS'])
            >>> 
            >>> # During market hours with selective updates
            >>> intraday = PKAssetsManager.loadStockData({}, configManager, isIntraday=True, stockCodes=['INFY', 'HDFC'])
        """
        isIntraday = isIntraday or configManager.isIntradayConfig()
        exists, cache_file = PKAssetsManager.afterMarketStockDataExists(
            isIntraday, forceLoad=forceLoad
        )
        initialLoadCount = len(stockDict)
        # leftOutStocks = None
        # recentDownloadFromOriginAttempted = False
        srcFilePath = os.path.join(Archiver.get_user_data_dir(), cache_file)
        isTrading = PKDateUtilities.isTradingTime() and (PKDateUtilities.wasTradedOn() or not PKDateUtilities.isTodayHoliday()[0])
        # if isTrading or not os.path.exists(srcFilePath):
        #     try:
        #         from pkbrokers.kite.examples.externals import kite_fetch_save_pickle
        #         if kite_fetch_save_pickle():
        #             default_logger().info("pkl file update succeeded!")
        #     except Exception as e:
        #         default_logger().error(f"Error downloading latest file:{e}")
        #     isTrading = False
        if isTrading and not downloadOnly:
            branch_success, branch_path, _ = (
                PKAssetsManager.download_exact_dated_branch_cache(
                    intraday=isIntraday
                )
            )
            if branch_success:
                srcFilePath = branch_path
                exists = True
            else:
                default_logger().warning(
                    "Using local/other available cache because the exact "
                    f"{cache_file} branch cache could not be downloaded"
                )
        if userDownloadOption is not None and "B" in userDownloadOption: # Backtests
            isTrading = False
        # Check if NSEI data is requested
        # if configManager.baseIndex not in stockCodes:
        #     stockCodes.insert(0,configManager.baseIndex)
        # stockCodes is not None mandates that we start our work based on the downloaded data from yesterday
        # if (stockCodes is not None and len(stockCodes) > 0) and (isTrading or downloadOnly):
        #     recentDownloadFromOriginAttempted = True
        #     stockDict, leftOutStocks = PKAssetsManager.downloadLatestData(stockDict,configManager,stockCodes,exchangeSuffix=exchangeSuffix,downloadOnly=downloadOnly,numStocksPerIteration=len(stockCodes) if stockCodes is not None else 0)
        #     if len(leftOutStocks) > int(len(stockCodes)*0.05) and not PKAssetsManager.had_rate_limit_errors():
        #         # During live market hours, we may not really get additional data if we didn't
        #         # get it the first time
        #         # More than 5 % of stocks are still remaining
        #         stockDict, _ = PKAssetsManager.downloadLatestData(stockDict,configManager,leftOutStocks,exchangeSuffix=exchangeSuffix,downloadOnly=downloadOnly,numStocksPerIteration=len(leftOutStocks) if leftOutStocks is not None else 0)
            # return stockDict
        
        # Filter stockDict to only include requested stocks after download
        if stockCodes and len(stockCodes) > 0:
            # Create a filtered dictionary with only requested stocks
            filtered_stockDict = {}
            for code in stockCodes:
                if code in stockDict:
                    filtered_stockDict[code] = stockDict[code]
            stockDict = filtered_stockDict
            default_logger().debug(f"Pre-loaded data narrowed to {len(stockDict)} requested stocks")
        
        # if downloadOnly or isTrading:
        #     # We don't want to download from local stale pkl file or stale file at server
        #     if downloadOnly and stockDict:
        #         PKAssetsManager.saveStockData(stockDict, configManager, initialLoadCount, isIntraday, downloadOnly, forceSave=True)
        #     # start_backup()
        #     return stockDict
        
        default_logger().debug(
            f"Stock data cache file:{cache_file} exists ->{str(exists)}"
        )
        stockDataLoaded = False
        # Prefer encrypted Base (T-1) + Paid Delta (T) payloads decrypted strictly in memory
        stockDict, stockDataLoaded = PKAssetsManager._load_encrypted_market_data(
            stockDict,
            isIntraday=isIntraday,
            forceRedownload=forceRedownload,
            stockCodes=stockCodes,
            isTrading=isTrading,
        )
        if isIntraday and PKAssetsManager.analysisDate and not stockDataLoaded:
            OutputControls().printOutput(
                colorText.FAIL
                + f"\n  [+] Encrypted intraday data for {PKAssetsManager.analysisDate} is not available: "
                + (PKAssetsManager._encrypted_failure_reason
                   or "file missing, or your plan has no key for that day")
                + "."
                + colorText.END
            )
            return stockDict  # never substitute another day's data for a historical analysis
        # copyFilePath = os.path.join(Archiver.get_user_data_dir(), f"copy_{cache_file}")
        # if os.path.exists(copyFilePath):
        #     shutil.copy(copyFilePath,srcFilePath) # copy is the saved source of truth
        if not stockDataLoaded and os.path.exists(srcFilePath) and not forceRedownload:
            # Check if local cache is stale OR has insufficient data before loading
            is_local_stale = False
            has_insufficient_data = False
            MIN_ROWS_REQUIRED = 20  # Minimum rows needed for technical indicators (SMA20)
            # Unpickling the whole multi-hundred-MB cache just to inspect one sample
            # stock costs seconds on every scan of a multi-scan run. A positive verdict
            # is remembered per (file signature, trading state, day, sample stock).
            verdict_key = None
            try:
                file_stat = os.stat(srcFilePath)
                verdict_key = (
                    srcFilePath, file_stat.st_mtime_ns, file_stat.st_size, bool(isTrading),
                    stockCodes[0] if stockCodes and len(stockCodes) > 0 else None,
                    str(PKDateUtilities.currentDateTime().date()),
                )
            except OSError:
                pass
            try:
                with open(srcFilePath, "rb") as f:
                    sample_data = None if (verdict_key is not None and verdict_key in PKAssetsManager._freshCacheVerdicts) else pickle.load(f)
                    if sample_data and len(sample_data) > 0:
                        # Check freshness of first available stock
                        # If filtering by stockCodes, prioritize checking requested stocks
                        sample_stock = None
                        if stockCodes and len(stockCodes) > 0:
                            # Find first requested stock that exists in sample
                            for code in stockCodes:
                                if code in sample_data:
                                    sample_stock = code
                                    break
                        if not sample_stock:
                            sample_stock = list(sample_data.keys())[0]
                        
                        sample_stock_data = sample_data[sample_stock]
                        # During market hours, the previous market session is a valid
                        # historical base; today's ticks are merged after loading it.
                        max_stale_days = 1 if isTrading else 0
                        is_fresh, data_date, trading_days_old = PKAssetsManager.is_data_fresh(
                            sample_stock_data,
                            max_stale_trading_days=max_stale_days
                        )
                        if not is_fresh:
                            is_local_stale = True
                            default_logger().info(f"Local cache is stale (data_date={data_date}, trading_days_old={trading_days_old}), will download fresh data")
                            OutputControls().printOutput(
                                colorText.WARN
                                + f"  [!] Local cache is stale (data from {data_date}), downloading fresh data..."
                                + colorText.END
                            )
                        
                        # Check data quality (minimum rows per stock)
                        row_count = 0
                        if isinstance(sample_stock_data, pd.DataFrame):
                            row_count = len(sample_stock_data)
                        elif isinstance(sample_stock_data, dict) and 'data' in sample_stock_data:
                            row_count = len(sample_stock_data.get('data', []))
                        elif isinstance(sample_stock_data, dict) and 'index' in sample_stock_data:
                            row_count = len(sample_stock_data.get('index', []))
                        
                        if row_count < MIN_ROWS_REQUIRED:
                            has_insufficient_data = True
                            default_logger().info(f"Local cache has insufficient data ({row_count} rows < {MIN_ROWS_REQUIRED} required), will download fresh data")
                            OutputControls().printOutput(
                                colorText.WARN
                                + f"  [!] Local cache has insufficient data ({row_count} rows), downloading fresh data..."
                                + colorText.END
                            )
                    if (sample_data is not None and verdict_key is not None
                            and not is_local_stale and not has_insufficient_data):
                        PKAssetsManager._freshCacheVerdicts.add(verdict_key)
            except Exception as e:
                default_logger().debug(f"Error checking local cache freshness: {e}")
                # If we can't check, assume it's OK and try loading
            
            # Only load from local cache if it's fresh AND has sufficient data
            if not is_local_stale and not has_insufficient_data:
                result = PKAssetsManager.loadDataFromLocalPickle(
                    stockDict, configManager, downloadOnly, defaultAnswer,
                    exchangeSuffix, cache_file, isTrading, stockCodes
                )
                if isinstance(result, tuple) and len(result) == 2:
                    stockDict, stockDataLoaded = result
                else:
                    stockDict = result
                    stockDataLoaded = bool(stockDict)
            else:
                # Try to download fresh data from GitHub first
                success, github_path, num_instruments = PKAssetsManager.download_fresh_pkl_from_github(intraday=isIntraday)
                if success and github_path:
                    # Replace local cache with fresh GitHub data
                    try:
                        shutil.copy(github_path, srcFilePath)
                    except Exception as e:
                        pass
                        # default_logger().error(f"Error copying GitHub data to local cache: {e}")
                    default_logger().info(f"Replaced stale/insufficient local cache with fresh data from GitHub ({num_instruments} instruments)")
                    OutputControls().printOutput(
                        colorText.GREEN
                        + f"  [+] Downloaded and replaced cache with fresh data ({num_instruments} instruments)"
                        + colorText.END
                    )
                    # Now load from the updated local cache
                    result = PKAssetsManager.loadDataFromLocalPickle(
                        stockDict, configManager, downloadOnly, defaultAnswer,
                        exchangeSuffix, cache_file, isTrading, stockCodes
                    )
                    if isinstance(result, tuple) and len(result) == 2:
                        stockDict, stockDataLoaded = result
                    else:
                        stockDict = result
                        stockDataLoaded = bool(stockDict)
                else:
                    # If GitHub download failed, still try to load from local (might be better than nothing)
                    default_logger().warning("Failed to download fresh data from GitHub, using stale/insufficient local cache")
                    result = PKAssetsManager.loadDataFromLocalPickle(
                        stockDict, configManager, downloadOnly, defaultAnswer,
                        exchangeSuffix, cache_file, isTrading, stockCodes
                    )
                    if isinstance(result, tuple) and len(result) == 2:
                        stockDict, stockDataLoaded = result
                    else:
                        stockDict = result
                        stockDataLoaded = bool(stockDict)
        from pkscreener.classes.ConfigManager import default_period, default_duration
        default_non_intraday_period = default_period
        default_non_intraday_duration = default_duration
        default_intraday_period = "1d"
        default_intraday_duration = "1m"
        if (
            not stockDataLoaded
            and (
                forceRedownload
                or (
                    (not isIntraday
                     and configManager.period == default_non_intraday_period
                     and configManager.duration == default_non_intraday_duration)
                    or (
                        isIntraday
                        and configManager.period == default_intraday_period
                        and configManager.duration == default_intraday_duration
                    )
                )
            )
        ):
            stockDict, stockDataLoaded = PKAssetsManager.downloadSavedDataFromServer(
                stockDict, configManager, downloadOnly, defaultAnswer, retrial, 
                forceLoad, stockCodes, exchangeSuffix, isIntraday, forceRedownload, 
                cache_file, isTrading
            )
        if not stockDataLoaded and not retrial:
            # If exact dated file failed (e.g. partial/small file or missing), try broader GitHub fallback (incl. intraday_1m_candles.pkl)
            success, github_path, _ = PKAssetsManager.download_fresh_pkl_from_github(intraday=isIntraday)
            if success and github_path:
                try:
                    if os.path.abspath(github_path) != os.path.abspath(srcFilePath):
                        shutil.copy(github_path, srcFilePath)
                except Exception:
                    pass
                result = PKAssetsManager.loadDataFromLocalPickle(
                    stockDict, configManager, downloadOnly, defaultAnswer,
                    exchangeSuffix, cache_file, isTrading, stockCodes
                )
                stockDict, stockDataLoaded = result if (isinstance(result, tuple) and len(result) == 2) else (result, bool(result))
        if not stockDataLoaded:
            OutputControls().printOutput(
                colorText.FAIL
                + "  [+] Cache unavailable on pkscreener server, Continuing.."
                + colorText.END
            )
        # if not stockDataLoaded and not recentDownloadFromOriginAttempted and not PKAssetsManager.had_rate_limit_errors():
        #     stockDict, _ = PKAssetsManager.downloadLatestData(stockDict,configManager,stockCodes,exchangeSuffix=exchangeSuffix,downloadOnly=downloadOnly,numStocksPerIteration=len(stockCodes) if stockCodes is not None else 0)
        # See if we need to save stock data
        stockDataLoaded = stockDataLoaded or (len(stockDict) > 0 and (len(stockDict) != initialLoadCount))
        leftOutStocks = list(set(stockCodes)-set(list(stockDict.keys())))
        if leftOutStocks:
            # Symbols that the index list (e.g. NSE F&O) asked for but the data source
            # (pkbrokers pickle) does not contain. They can't be screened.
            default_logger().warning(
                f"{len(leftOutStocks)} of {len(stockCodes)} requested stocks have no data in the loaded cache "
                f"and will be skipped: {sorted(leftOutStocks)}"
            )
        # if len(leftOutStocks) > int(len(stockCodes)*0.05) and not PKAssetsManager.had_rate_limit_errors():
        #     # More than 5 % of stocks are still remaining
        #     stockDict, _ = PKAssetsManager.downloadLatestData(stockDict,configManager,leftOutStocks,exchangeSuffix=exchangeSuffix,downloadOnly=downloadOnly,numStocksPerIteration=len(leftOutStocks) if leftOutStocks is not None else 0)
        if stockDataLoaded and downloadOnly:
            PKAssetsManager.saveStockData(stockDict,configManager,initialLoadCount,isIntraday,downloadOnly, forceSave=stockDataLoaded)
        
        # Final filter to ensure only requested stocks are returned
        if stockCodes and len(stockCodes) > 0:
            filtered_final = {}
            for code in stockCodes:
                if code in stockDict:
                    filtered_final[code] = stockDict[code]
            stockDict = filtered_final
            default_logger().debug(f"Final filter: returning {len(stockDict)} of {len(stockCodes)} requested stocks")
        # Enforce T-1 data cutoff for Free/Trial users across all data-loading paths
        stockDict = PKAssetsManager._enforce_free_plan_cutoff(stockDict)
        # start_backup()
        return stockDict

    @track_performance("PKAssetsManager_loadDataFromLocalPickle")
    @PKHalo(text='  [+] Loading data from local cache...', spinner='dots')
    def loadDataFromLocalPickle(stockDict, configManager, downloadOnly, defaultAnswer, exchangeSuffix, cache_file, isTrading, stockCodes=None):
        """
        Load stock data from local pickle cache file.
        
        This method loads cached data and optionally filters to requested stocks.
        
        Args:
            stockDict: Dictionary to populate with loaded data
            configManager: Configuration manager instance
            downloadOnly: If True, only downloads without processing
            defaultAnswer: Default user response for prompts
            exchangeSuffix: Exchange suffix for symbol matching
            cache_file: Name of the cache file
            isTrading: Whether market is currently trading
            stockCodes: Optional list of stock symbols to load (None = load all)
        
        Returns:
            tuple: (updated_stockDict, stockDataLoaded)
                   - updated_stockDict: Dictionary with loaded data (filtered if stockCodes provided)
                   - stockDataLoaded: Boolean indicating successful load
        
        Notes:
            - Applies fresh ticks after loading if requested
            - Preserves existing MF/FII/FairValue data during trading hours
            - Handles DataFrame column duplication (lowercase/uppercase)
        """
        stockDataLoaded = False
        srcFilePath = os.path.join(Archiver.get_user_data_dir(), cache_file)

        try:
            with phase_timer("pickleLoad"):
                with open(srcFilePath, "rb") as f:
                    stockData = pickle.load(f)
            if not stockData or len(stockData) == 0:
                return stockDict, stockDataLoaded
            if not downloadOnly:
                OutputControls().printOutput(
                    colorText.GREEN
                    + f"\n  [+] Automatically Using [{len(stockData)}] Tickers' Cached Stock Data"
                    + (" due to After-Market hours" if not PKDateUtilities.isTradingTime() else "")
                    + colorText.END
                )
            multiIndex = stockData.keys()
            if isinstance(multiIndex, pd.MultiIndex):
                listStockCodes = sorted(set(multiIndex.get_level_values(0)))
            else:
                listStockCodes = list(stockData.keys())
            # if exchangeSuffix and any(exchangeSuffix in code for code in listStockCodes):
            #     listStockCodes_v1 = [x.replace(exchangeSuffix, "") for x in listStockCodes]
            #     listStockCodes = listStockCodes_v1
            # Filter out numeric keys (instrument tokens) - they have stale data
            # and the same stocks exist with proper symbol keys with fresh data
            listStockCodes_v2 = [code for code in listStockCodes if not str(code).isdigit()]
            listStockCodes = listStockCodes_v2
            # Apply stockCodes filter if provided
            if stockCodes and len(stockCodes) > 0:
                requested = set(stockCodes)
                listStockCodes = [code for code in listStockCodes if code in requested]
                default_logger().debug(f"Filtered local pickle to {len(listStockCodes)} requested stocks")
            
            _mergeTimer = phase_timer("mergeLocalPickle")
            _mergeTimer.__enter__()
            for stock in listStockCodes:
                df_or_dict = stockData.get(stock)
                # Handle DataFrame with duplicate lowercase/uppercase columns
                if isinstance(df_or_dict, pd.DataFrame):
                    # Merge lowercase and uppercase OHLCV columns
                    ohlcv_cols = ['open', 'high', 'low', 'close', 'volume']
                    clean_df = pd.DataFrame(index=df_or_dict.index)
                    for col in ohlcv_cols:
                        lower_col = col
                        upper_col = col.capitalize()
                        has_lower = lower_col in df_or_dict.columns
                        has_upper = upper_col in df_or_dict.columns
                        if has_lower and has_upper:
                            # Both exist - merge (fillna from lowercase with uppercase)
                            lower_data = df_or_dict[lower_col].iloc[:, 0] if isinstance(df_or_dict[lower_col], pd.DataFrame) else df_or_dict[lower_col]
                            upper_data = df_or_dict[upper_col].iloc[:, 0] if isinstance(df_or_dict[upper_col], pd.DataFrame) else df_or_dict[upper_col]
                            clean_df[col] = lower_data.fillna(upper_data)
                        elif has_lower:
                            clean_df[col] = df_or_dict[lower_col].iloc[:, 0] if isinstance(df_or_dict[lower_col], pd.DataFrame) else df_or_dict[lower_col]
                        elif has_upper:
                            clean_df[col] = df_or_dict[upper_col].iloc[:, 0] if isinstance(df_or_dict[upper_col], pd.DataFrame) else df_or_dict[upper_col]
                    # Copy other non-OHLCV columns
                    for col in df_or_dict.columns:
                        if col.lower() not in ohlcv_cols and col not in clean_df.columns:
                            clean_df[col] = df_or_dict[col]
                    df_or_dict = clean_df.to_dict("split")
                existingPreLoadedData = stockDict.get(stock)
                if existingPreLoadedData:
                    if isTrading:
                        for col in ["MF", "FII", "MF_Date", "FII_Date", "FairValue"]:
                            existingPreLoadedData[col] = df_or_dict.get(col)
                        stockDict[stock] = existingPreLoadedData
                    else:
                        stockDict[stock] = {**existingPreLoadedData, **df_or_dict}
                else: #if not isTrading:
                    stockDict[stock] = df_or_dict
            _mergeTimer.__exit__(None, None, None)
            stockDataLoaded = len(stockDict) > 0
            
            # Always try to apply fresh real-time data or update timestamps
            # During trading hours: use current time for latest timestamps
            # After market hours: update today's data to market close time (15:30) if it has early morning timestamps
            # After loading stockData, before applying fresh ticks
            if stockDict and len(stockDict) > 0:
                # Apply fresh ticks
                stockDict = PKAssetsManager._apply_fresh_ticks_to_data(stockDict, stockCodes=stockCodes)
            if stockDict and len(stockDict) > 0:                
                # Save updated stockDict back to PKL file if we're in downloadOnly mode or GitHub Actions
                # This ensures PKL files committed to actions-data-download branch contain the latest tick data
                if downloadOnly or ("RUNNER" in os.environ.keys()):
                    # Force save the updated data with fresh ticks
                    isIntraday = configManager.isIntradayConfig()
                    PKAssetsManager.saveStockData(stockDict, configManager, len(stockDict) if stockDict else 0, isIntraday, downloadOnly, forceSave=True)
                
                # Also validate and warn if still stale
                fresh_count, stale_count, oldest_date = PKAssetsManager.validate_data_freshness(
                    stockDict, isTrading=isTrading
                )
                if stale_count > 0:
                    default_logger().debug(
                        f"Warning: {stale_count} stocks still have stale data after applying fresh ticks (oldest: {oldest_date})"
                    )
        except (pickle.UnpicklingError, EOFError) as e:
            default_logger().debug(e, exc_info=True)
            OutputControls().printOutput(
                colorText.FAIL + "  [+] Error while Reading Stock Cache." + colorText.END
            )
            if PKAssetsManager.promptFileExists(defaultAnswer=defaultAnswer) == "Y":
                configManager.deleteFileWithPattern()
        except KeyboardInterrupt:
            raise
        return stockDict, stockDataLoaded

    @PKHalo(text='', spinner='dots')
    def downloadSavedDefaultsFromServer(cache_file):
        """
        Download default saved data from server (legacy method).
        
        This method is a simpler version of downloadSavedDataFromServer
        that only downloads without processing.
        
        Args:
            cache_file: Name of the cache file to download
        
        Returns:
            bool: True if download succeeded, False otherwise
        """
        fileDownloaded = False
        resp = Utility.tools.tryFetchFromServer(cache_file)
        if resp is not None:
            default_logger().debug(
                    f"Stock data cache file:{cache_file} request status ->{resp.status_code}"
                )
        if resp is not None and resp.status_code == 200:
            contentLength = resp.headers.get("content-length")
            serverBytes = int(contentLength) if contentLength is not None else 0
            KB = 1024
            MB = KB * 1024
            chunksize = MB if serverBytes >= MB else (KB if serverBytes >= KB else 1)
            filesize = int( serverBytes / chunksize)
            if filesize > 40: #Something definitely went wrong. It should be upward of 40bytes
                try:
                    with open(os.path.join(Archiver.get_user_data_dir(), cache_file),"w+",) as f: # .split(os.sep)[-1]
                        f.write(resp.text)
                    fileDownloaded = True
                except: # pragma: no cover
                    pass
        return fileDownloaded

    @staticmethod
    @track_performance("PKAssetsManager_downloadSavedDataFromServer")
    def downloadSavedDataFromServer(stockDict, configManager, downloadOnly, defaultAnswer, retrial, forceLoad, stockCodes, exchangeSuffix, isIntraday, forceRedownload, cache_file, isTrading):
        """
        Download saved data from PK Screener server as fallback.
        
        This method attempts to download pre-saved pickle files from the project server
        when local cache is unavailable or stale.
        
        Args:
            stockDict: Dictionary to populate with downloaded data
            configManager: Configuration manager instance
            downloadOnly: If True, only downloads without processing
            defaultAnswer: Default user response for prompts
            retrial: Whether this is a retry attempt
            forceLoad: Force load even if cache exists
            stockCodes: List of stock symbols to load
            exchangeSuffix: Exchange suffix for symbol matching
            isIntraday: Whether this is intraday data
            forceRedownload: Force redownload from server
            cache_file: Name of the cache file
            isTrading: Whether market is currently trading
        
        Returns:
            tuple: (updated_stockDict, stockDataLoaded)
        """
        stockDataLoaded = False
        resp = Utility.tools.tryFetchFromServer(cache_file)
        if resp is not None:
            default_logger().debug(
                    f"Stock data cache file:{cache_file} request status ->{resp.status_code}"
                )
        if resp is not None and resp.status_code == 200:
            contentLength = resp.headers.get("content-length")
            serverBytes = int(contentLength) if contentLength is not None else 0
            KB = 1024
            MB = KB * 1024
            chunksize = MB if serverBytes >= MB else (KB if serverBytes >= KB else 1)
            filesize = int( serverBytes / chunksize)
            min_mb = 5 if isIntraday else 20
            if filesize >= min_mb and chunksize == MB: # Saved data can't be in KBs.
                try:
                    bar, spinner = Utility.tools.getProgressbarStyle()
                except Exception:
                    bar, spinner = '|', 'dots'
                try:
                    f = open(
                            os.path.join(Archiver.get_user_data_dir(), cache_file),
                            "w+b",
                        )  # .split(os.sep)[-1]
                    dl = 0
                    with alive_bar(
                            filesize, bar=bar, spinner=spinner, manual=True
                        ) as progressbar:
                        for data in resp.iter_content(chunk_size=chunksize):
                            dl += 1
                            f.write(data)
                            progressbar(dl / filesize)
                            if dl >= filesize:
                                progressbar(1.0)
                    f.close()
                    with open(
                            os.path.join(Archiver.get_user_data_dir(), cache_file),
                            "rb",
                        ) as f:
                        stockData = pickle.load(f)
                    if len(stockData) > 0:
                        if all(isinstance(key, tuple) for key in stockData.keys()):
                            grouped_stock_data = {}
                            for key, value in stockData.items():
                                stock = key[0] if len(key) > 0 else None
                                if not stock:
                                    continue
                                if stock not in grouped_stock_data:
                                    grouped_stock_data[stock] = {}
                                if len(key) > 1:
                                    grouped_stock_data[stock][key[1]] = value
                                else:
                                    grouped_stock_data[stock] = value
                            stockData = grouped_stock_data
                        multiIndex = stockData.keys()
                        if isinstance(multiIndex, pd.MultiIndex):
                                # If we requested for multiple stocks from yfinance
                                # we'd have received a multiindex dataframe
                            listStockCodes = multiIndex.get_level_values(0)
                            listStockCodes = sorted(list(filter(None,list(set(listStockCodes)))))
                            if len(listStockCodes) > 0 and len(exchangeSuffix) > 0 and exchangeSuffix in listStockCodes[0]:
                                listStockCodes = [x.replace(exchangeSuffix,"") for x in listStockCodes]
                        else:
                            listStockCodes = list(stockData.keys())
                            if len(listStockCodes) > 0 and len(exchangeSuffix) > 0 and exchangeSuffix in listStockCodes[0]:
                                listStockCodes = [x.replace(exchangeSuffix,"") for x in listStockCodes]
                        
                        # Apply stockCodes filter if provided
                        if stockCodes and len(stockCodes) > 0:
                            listStockCodes = [code for code in listStockCodes if code in stockCodes]
                            default_logger().debug(f"Filtered server data to {len(listStockCodes)} requested stocks")
                        
                        for stock in listStockCodes:
                            df_or_dict = stockData.get(stock)
                            df_or_dict = df_or_dict.to_dict("split") if isinstance(df_or_dict,pd.DataFrame) else df_or_dict
                                # This will keep all the latest security data we downloaded
                                # just now and also copy the additional data like, MF/FII,FairValue
                                # etc. data, from yesterday's saved data.
                            try:
                                existingPreLoadedData = stockDict.get(stock)
                                if existingPreLoadedData is not None:
                                    if isTrading:
                                            # Only copy the MF/FII/FairValue data and leave the stock prices as is.
                                        cols = ["MF", "FII","MF_Date","FII_Date","FairValue"]
                                        for col in cols:
                                            existingPreLoadedData[col] = df_or_dict.get(col)
                                        stockDict[stock] = existingPreLoadedData
                                    else:
                                        stockDict[stock] = df_or_dict | existingPreLoadedData
                                else:
                                    if not isTrading:
                                        stockDict[stock] = df_or_dict
                            except: # pragma: no cover
                                    # Probably, the "stock" got removed from the latest download
                                    # and so, was not found in stockDict
                                continue
                        stockDataLoaded = True
                        
                        # Validate data freshness after server download
                        if stockDict and len(stockDict) > 0:
                            # Pass stockCodes for selective tick updates
                            stockDict = PKAssetsManager._apply_fresh_ticks_to_data(stockDict, stockCodes=stockCodes)
                            if isTrading:
                                PKAssetsManager.validate_data_freshness(stockDict, isTrading=isTrading)
                                PKAssetsManager.ensure_data_freshness(stockDict)
                        # Remove the progress bar now!
                        OutputControls().moveCursorUpLines(1)
                except KeyboardInterrupt: # pragma: no cover
                    raise KeyboardInterrupt
                except Exception as e:  # pragma: no cover
                    default_logger().debug(e, exc_info=True)
                    f.close()
                    OutputControls().printOutput("[!] Download Error - " + str(e))
            else:
                default_logger().debug(
                        f"Stock data cache file:{cache_file} on server has length ->{filesize} {'Mb' if chunksize >= MB else ('Kb' if chunksize >= KB else 'bytes')}"
                    )
            if not retrial and not stockDataLoaded:
                # Don't try for more than once.
                stockDict = PKAssetsManager.loadStockData(
                        stockDict,
                        configManager,
                        downloadOnly,
                        defaultAnswer,
                        retrial=True,
                        forceLoad=forceLoad,
                        stockCodes=stockCodes,
                        exchangeSuffix=exchangeSuffix,
                        isIntraday = isIntraday,
                        forceRedownload=forceRedownload
                    )
                
        return stockDict,stockDataLoaded

    @staticmethod
    def promptFileExists(cache_file="stock_data_*.pkl", defaultAnswer=None):
        """
        Prompt user for permission to overwrite existing file.
        
        Args:
            cache_file: Name or pattern of the cache file
            defaultAnswer: Optional default answer (Y/N)
        
        Returns:
            str: "Y" if user agrees to overwrite, "N" otherwise
        """
        try:
            if defaultAnswer is None:
                response = str(
                    input(
                        colorText.WARN
                        + "[>] "
                        + cache_file
                        + " already exists. Do you want to replace this? [Y/N] (Default: Y): "
                ) or "Y").upper()
            else:
                response = defaultAnswer
        except Exception as e:  # pragma: no cover
            default_logger().debug(e, exc_info=True)
            response = "Y"
        return "Y" if response != "N" else "N"