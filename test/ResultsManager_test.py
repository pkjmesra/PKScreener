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

import pytest
import pandas as pd
import numpy as np
from unittest.mock import patch, MagicMock
import os
import tempfile


class TestResultsManager:
    """Test cases for ResultsManager class."""
    
    @pytest.fixture
    def mock_config_manager(self):
        """Create a mock config manager."""
        mock = MagicMock()
        mock.daysToLookback = 22
        mock.volumeRatio = 2.5
        mock.calculatersiintraday = True
        mock.periodsRange = [1, 2, 3, 5, 10, 15, 22, 30]
        return mock
    
    @pytest.fixture
    def mock_user_args(self):
        """Create mock user arguments."""
        mock = MagicMock()
        mock.options = "X:1:2"
        mock.monitor = None
        mock.backtestdaysago = None
        return mock
    
    @pytest.fixture
    def sample_screen_results(self):
        """Create sample screen results dataframe."""
        return pd.DataFrame({
            'Stock': ['SBIN', 'HDFC', 'INFY'],
            '%Chng': ['2.5', '-1.2', '0.8'],
            'volume': ['1.5', '2.0', '0.8'],
            'RSI': [65, 45, 55],
            'RSIi': [62, 48, 58],
            'Pattern': ['Bullish', 'Bearish', 'Neutral'],
            'Trend': ['Up', 'Down', 'Sideways']
        })
    
    @pytest.fixture
    def sample_save_results(self):
        """Create sample save results dataframe."""
        return pd.DataFrame({
            'Stock': ['SBIN', 'HDFC', 'INFY'],
            '%Chng': [2.5, -1.2, 0.8],
            'volume': ['1.5x', '2.0x', '0.8x'],
            'RSI': [65, 45, 55],
            'RSIi': [62, 48, 58],
            'Pattern': ['Bullish', 'Bearish', 'Neutral'],
            'Trend': ['Up', 'Down', 'Sideways']
        })
    
    def test_initialization(self, mock_config_manager, mock_user_args):
        """Test ResultsManager initialization."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        manager = ResultsManager(mock_config_manager, mock_user_args)
        
        assert manager.config_manager is mock_config_manager
        assert manager.user_passed_args is mock_user_args
    
    def test_initialization_without_user_args(self, mock_config_manager):
        """Test ResultsManager initialization without user args."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        manager = ResultsManager(mock_config_manager)
        
        assert manager.config_manager is mock_config_manager
        assert manager.user_passed_args is None
    
    def test_remove_unknowns(self, mock_config_manager):
        """Test removing rows with 'Unknown' values."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        manager = ResultsManager(mock_config_manager)
        
        screen_results = pd.DataFrame({
            'Stock': ['SBIN', 'HDFC', 'INFY'],
            'Pattern': ['Bullish', 'Unknown', 'Neutral'],
            'Trend': ['Up', 'Down', 'Unknown']
        })
        
        save_results = screen_results.copy()
        
        filtered_screen, filtered_save = manager.remove_unknowns(screen_results, save_results)
        
        # Only SBIN should remain (no Unknown values)
        assert len(filtered_screen) == 1
        assert filtered_screen['Stock'].iloc[0] == 'SBIN'
    
    def test_remove_unused_columns(self, mock_config_manager, mock_user_args):
        """Test removing unused columns."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        manager = ResultsManager(mock_config_manager, mock_user_args)
        
        save_results = pd.DataFrame({
            'Stock': ['SBIN', 'HDFC'],
            'LTP': [100, 200],
            'LTP1': [101, 201],
            'LTP2': [102, 202],
            'Growth1': [1.0, 0.5],
            'Growth2': [2.0, 1.0],
            'Date': ['2023-01-01', '2023-01-01']
        })
        
        screen_results = save_results.copy()
        
        summary = manager.remove_unused_columns(screen_results, save_results, ['Date'])
        
        # LTP1, LTP2, Growth1, Growth2, Date should be removed
        assert 'LTP1' not in save_results.columns
        assert 'Growth1' not in save_results.columns
        assert 'Date' not in save_results.columns
        assert 'LTP' in save_results.columns
        assert 'Stock' in save_results.columns
    
    def test_save_screen_results_encoded(self, mock_config_manager):
        """Test saving encoded screen results."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        with patch('pkscreener.classes.ResultsManager.Archiver') as mock_archiver:
            mock_archiver.get_user_outputs_dir.return_value = tempfile.gettempdir()
            
            manager = ResultsManager(mock_config_manager)
            
            test_text = "Test encoded results"
            result = manager.save_screen_results_encoded(test_text)
            
            # Result should contain UUID and timestamp
            assert '~' in result
            parts = result.split('~')
            assert len(parts) >= 2
    
    def test_read_screen_results_decoded(self, mock_config_manager):
        """Test reading decoded screen results."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        with patch('pkscreener.classes.ResultsManager.Archiver') as mock_archiver:
            mock_archiver.get_user_outputs_dir.return_value = tempfile.gettempdir()
            
            manager = ResultsManager(mock_config_manager)
            
            # Save some content first
            test_text = "Test content"
            encoded_name = manager.save_screen_results_encoded(test_text)
            filename = encoded_name.split('~')[0]
            
            # Read it back
            content = manager.read_screen_results_decoded(filename)
            
            assert content == test_text
    
    def test_format_table_results_empty(self, mock_config_manager):
        """Test formatting empty results."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        manager = ResultsManager(mock_config_manager)
        
        result = manager.format_table_results(None)
        assert result == ""
        
        result = manager.format_table_results(pd.DataFrame())
        assert result == ""
    
    
    
    def test_reformat_table_for_html_without_sorting(self, mock_config_manager):
        """Test HTML table reformatting without sorting."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        with patch('pkscreener.classes.ResultsManager.colorText') as mock_color:
            mock_color.BOLD = '\033[1m'
            mock_color.GREEN = '\033[92m'
            mock_color.FAIL = '\033[91m'
            mock_color.WARN = '\033[93m'
            mock_color.WHITE = '\033[97m'
            mock_color.END = '\033[0m'
            
            manager = ResultsManager(mock_config_manager)
            
            input_html = '<table border="1" class="dataframe"><tbody><tr></tr></tbody></table>'
            header_dict = {}
            summary = ""
            
            result = manager.reformat_table_for_html(summary, header_dict, input_html, sorting=False)
            
            # Check that table elements are removed
            assert '<table' not in result
            assert '<tbody>' not in result
    
    def test_get_latest_trade_datetime(self, mock_config_manager):
        """Test getting latest trade datetime."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        manager = ResultsManager(mock_config_manager)
        
        # Test with empty dict
        date, time_val = manager.get_latest_trade_datetime({})
        assert date is None
        assert time_val is None
        
        # Test with valid data
        stock_dict = {
            'SBIN': {
                'data': [[100, 200, 90, 195, 1000]],
                'columns': ['Open', 'High', 'Low', 'Close', 'Volume'],
                'index': [1704067200]  # 2024-01-01 00:00:00 UTC
            }
        }
        
        date, time_val = manager.get_latest_trade_datetime(stock_dict)
        
        assert date is not None
        assert time_val is not None


class TestResultsManagerSortKey:
    """Test cases for sort key determination."""
    
    @pytest.fixture
    def manager(self):
        """Create a ResultsManager instance."""
        mock_config = MagicMock()
        mock_config.daysToLookback = 22
        mock_config.volumeRatio = 2.5
        mock_config.periodsRange = [1, 2, 3, 5]
        
        from pkscreener.classes.ResultsManager import ResultsManager
        return ResultsManager(mock_config)
    
    def test_get_sort_key_default(self, manager):
        """Test default sort key."""
        save_results = pd.DataFrame({'volume': [1.0, 2.0]})
        screen_results = save_results.copy()
        
        sort_key, ascending = manager._get_sort_key(
            "Test Hierarchy", 0, None, False, save_results, screen_results
        )
        
        assert sort_key == ["volume"]
        assert ascending == [False]
    
    def test_get_sort_key_rsi(self, manager):
        """Test RSI sort key."""
        save_results = pd.DataFrame({'RSI': [50, 60], 'RSIi': [52, 58]})
        screen_results = save_results.copy()
        
        sort_key, ascending = manager._get_sort_key(
            "RSI Test", 0, None, True, save_results, screen_results
        )
        
        assert sort_key == "RSIi"
        assert ascending == [True]
    
    def test_get_sort_key_execute_option_21(self, manager):
        """Test sort key for execute option 21."""
        save_results = pd.DataFrame({'MFI': [50, 60]})
        screen_results = save_results.copy()
        
        sort_key, ascending = manager._get_sort_key(
            "Test", 21, 3, False, save_results, screen_results
        )
        
        assert sort_key == ["MFI"]
        assert ascending == [False]
    
    def test_get_sort_key_execute_option_31(self, manager):
        """Test sort key for DEEL Momentum (option 31)."""
        save_results = pd.DataFrame({'%Chng': [2.5, -1.0]})
        screen_results = save_results.copy()
        
        sort_key, ascending = manager._get_sort_key(
            "Test", 31, None, False, save_results, screen_results
        )
        
        assert sort_key == ["%Chng"]
        assert ascending == [False]






# =============================================================================
# Additional Coverage Tests for ResultsManager
# =============================================================================

class TestLabelDataForPrintingCoverage:
    """Test label_data_for_printing method coverage."""
    
    
    def test_label_data_none_results(self):
        """Test label data with None results."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        mock_config = MagicMock()
        manager = ResultsManager(mock_config)
        
        result = manager.label_data_for_printing(None, None, 2.5, 1, 1, "X", "")
        assert result == (None, None)


class TestGetSortKeyCoverage:
    """Test _get_sort_key method coverage."""
    
    def test_get_sort_key_execute_21_reversal_3(self):
        """Test get_sort_key with execute_option 21 and reversal 3."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        mock_config = MagicMock()
        manager = ResultsManager(mock_config)
        
        save_results = pd.DataFrame({'MFI': [1, 2], 'volume': [100, 200]})
        screen_results = save_results.copy()
        
        sort_key, ascending = manager._get_sort_key(
            "X:12:1", 21, 3, False, save_results, screen_results
        )
        assert sort_key == ["MFI"]
    
    def test_get_sort_key_execute_7_reversal_3(self):
        """Test get_sort_key with execute_option 7 and reversal 3."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        mock_config = MagicMock()
        manager = ResultsManager(mock_config)
        
        save_results = pd.DataFrame({'SuperConfSort': [1, 2], 'volume': [100, 200]})
        screen_results = save_results.copy()
        
        sort_key, ascending = manager._get_sort_key(
            "X:12:1", 7, 3, False, save_results, screen_results
        )
        assert sort_key == ["SuperConfSort"]
    
    def test_get_sort_key_execute_23(self):
        """Test get_sort_key with execute_option 23."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        mock_config = MagicMock()
        manager = ResultsManager(mock_config)
        
        save_results = pd.DataFrame({'bbands_ulr_ratio_max5': [1, 2], 'volume': [100, 200]})
        screen_results = save_results.copy()
        
        sort_key, ascending = manager._get_sort_key(
            "X:12:1", 23, 1, False, save_results, screen_results
        )
        assert sort_key == ["bbands_ulr_ratio_max5"]
    
    def test_get_sort_key_execute_27(self):
        """Test get_sort_key with execute_option 27 (ATR)."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        mock_config = MagicMock()
        manager = ResultsManager(mock_config)
        
        save_results = pd.DataFrame({'ATR': [1, 2], 'volume': [100, 200]})
        screen_results = save_results.copy()
        
        sort_key, ascending = manager._get_sort_key(
            "X:12:1", 27, 1, False, save_results, screen_results
        )
        assert sort_key == ["ATR"]
    
    def test_get_sort_key_execute_31(self):
        """Test get_sort_key with execute_option 31 (DEEL Momentum)."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        mock_config = MagicMock()
        manager = ResultsManager(mock_config)
        
        save_results = pd.DataFrame({'%Chng': [1, 2], 'volume': [100, 200]})
        screen_results = save_results.copy()
        
        sort_key, ascending = manager._get_sort_key(
            "X:12:1", 31, 1, False, save_results, screen_results
        )
        assert sort_key == ["%Chng"]


class TestApplySortingCoverage:
    """Test _apply_sorting method coverage."""
    
    def test_apply_sorting_success(self):
        """Test successful sorting."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        mock_config = MagicMock()
        manager = ResultsManager(mock_config)
        
        screen_results = pd.DataFrame({'volume': [100, 300, 200]})
        save_results = screen_results.copy()
        
        manager._apply_sorting(screen_results, save_results, ["volume"], [False])
        assert screen_results['volume'].iloc[0] == 300


class TestCleanupColumnsCoverage:
    """Test _cleanup_columns method coverage."""
    
    def test_cleanup_with_eod_diff(self):
        """Test cleanup with EoDDiff column."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        mock_config = MagicMock()
        manager = ResultsManager(mock_config)
        
        screen_results = pd.DataFrame({
            'Stock': ['A'],
            'EoDDiff': [1],
            'Trend': ['Up'],
            'Breakout': ['Yes'],
            'MFI': [50]
        })
        save_results = screen_results.copy()
        
        manager._cleanup_columns(screen_results, save_results, 1, 1, "X")
        assert 'MFI' not in save_results.columns
    
    def test_cleanup_with_super_conf_sort(self):
        """Test cleanup with SuperConfSort column."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        mock_config = MagicMock()
        manager = ResultsManager(mock_config)
        
        screen_results = pd.DataFrame({
            'Stock': ['A'],
            'SuperConfSort': [1]
        })
        save_results = screen_results.copy()
        
        manager._cleanup_columns(screen_results, save_results, 1, 1, "X")
        assert 'SuperConfSort' not in save_results.columns


    


    


    


    
    




# =============================================================================
# Additional Coverage Tests - Batch 2
# =============================================================================

    


    


class TestGetSortKeyMoreCoverage:
    """More coverage for _get_sort_key."""
    
    def test_get_sort_key_execute_21_reversal_6(self):
        """Test get_sort_key with execute_option 21 and reversal 6."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        mock_config = MagicMock()
        manager = ResultsManager(mock_config)
        
        save_results = pd.DataFrame({'MFI': [1, 2], 'volume': [100, 200]})
        screen_results = save_results.copy()
        
        sort_key, ascending = manager._get_sort_key(
            "X:12:1", 21, 6, False, save_results, screen_results
        )
        assert ascending == [True]
    
    def test_get_sort_key_execute_21_reversal_8(self):
        """Test get_sort_key with execute_option 21 and reversal 8."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        mock_config = MagicMock()
        manager = ResultsManager(mock_config)
        
        save_results = pd.DataFrame({'FVDiff': [1, 2], 'volume': [100, 200]})
        screen_results = save_results.copy()
        
        sort_key, ascending = manager._get_sort_key(
            "X:12:1", 21, 8, False, save_results, screen_results
        )
        assert sort_key == ["FVDiff"]
    
    def test_get_sort_key_execute_7_reversal_4(self):
        """Test get_sort_key with execute_option 7 and reversal 4."""
        from pkscreener.classes.ResultsManager import ResultsManager
        
        mock_config = MagicMock()
        manager = ResultsManager(mock_config)
        
        save_results = pd.DataFrame({'deviationScore': [1, 2], 'volume': [100, 200]})
        screen_results = save_results.copy()
        
        sort_key, ascending = manager._get_sort_key(
            "X:12:1", 7, 4, False, save_results, screen_results
        )
        assert sort_key == ["deviationScore"]


    
    
        # ScanOption should not be deleted for menu F


    
    


    


    




# =============================================================================
# Additional Coverage Tests - Batch 3
# =============================================================================

    
    


    


    


class TestFilterStaleTimeData:
    """Test cases for filter_stale_time_data method."""
    
    @pytest.fixture
    def manager(self):
        """Create a ResultsManager instance."""
        from pkscreener.classes.ResultsManager import ResultsManager
        mock_config = MagicMock()
        return ResultsManager(mock_config)
    
    def test_filter_stale_time_data_with_none_results(self, manager):
        """Test with None results."""
        screen, save = manager.filter_stale_time_data(None, None)
        assert screen is None
        assert save is None
    
    def test_filter_stale_time_data_with_empty_results(self, manager):
        """Test with empty dataframes."""
        screen = pd.DataFrame()
        save = pd.DataFrame()
        result_screen, result_save = manager.filter_stale_time_data(screen, save)
        assert len(result_screen) == 0
        assert len(result_save) == 0
    
    def test_filter_stale_time_data_without_time_column(self, manager):
        """Test when Time column doesn't exist."""
        screen = pd.DataFrame({'Stock': ['A', 'B'], 'LTP': [100, 200]})
        save = pd.DataFrame({'Stock': ['A', 'B'], 'LTP': [100, 200]})
        result_screen, result_save = manager.filter_stale_time_data(screen, save)
        assert len(result_screen) == 2
        assert len(result_save) == 2
    
    def test_filter_stale_time_data_filters_old_dates(self, manager):
        """Test that old dates are filtered out."""
        from PKDevTools.classes.PKDateUtilities import PKDateUtilities
        
        trading_date = PKDateUtilities.tradingDate()
        current_pattern = f"{trading_date.day}/{trading_date.month}"
        
        screen = pd.DataFrame({
            'Time': [f'{current_pattern} 10:27', '17/11 4:47', f'{current_pattern} 11:30', '15/10 9:15'],
            'LTP': [100, 200, 300, 400]
        }, index=['SBIN', 'ICICI', 'HDFC', 'AXIS'])
        
        save = screen.copy()
        
        result_screen, result_save = manager.filter_stale_time_data(screen, save)
        
        # Only rows with current trading date should remain
        assert len(result_save) == 2
        assert 'SBIN' in result_save.index
        assert 'HDFC' in result_save.index
        assert 'ICICI' not in result_save.index
        assert 'AXIS' not in result_save.index
    
    def test_filter_stale_time_data_keeps_all_current_dates(self, manager):
        """Test that all current date rows are kept."""
        from PKDevTools.classes.PKDateUtilities import PKDateUtilities
        
        trading_date = PKDateUtilities.tradingDate()
        current_pattern = f"{trading_date.day}/{trading_date.month}"
        
        screen = pd.DataFrame({
            'Time': [f'{current_pattern} 10:27', f'{current_pattern} 11:30', f'{current_pattern} 14:45'],
            'LTP': [100, 200, 300]
        }, index=['A', 'B', 'C'])
        
        save = screen.copy()
        
        result_screen, result_save = manager.filter_stale_time_data(screen, save)
        
        assert len(result_save) == 3
    
    def test_filter_stale_time_data_handles_exception(self, manager):
        """Test exception handling."""
        screen = pd.DataFrame({'Time': ['invalid'], 'LTP': [100]}, index=['A'])
        save = screen.copy()
        
        with patch('PKDevTools.classes.PKDateUtilities.PKDateUtilities.tradingDate', side_effect=Exception("Test error")):
            result_screen, result_save = manager.filter_stale_time_data(screen, save)
            # Should return original dataframes on exception
            assert len(result_save) == 1


class TestResultsLabelerFilterStaleTimeData:
    """Test filter_stale_time_data in ResultsLabeler."""
    
    @pytest.fixture
    def labeler(self):
        """Create a ResultsLabeler instance."""
        from pkscreener.classes.ResultsLabeler import ResultsLabeler
        mock_config = MagicMock()
        return ResultsLabeler(mock_config)
    
    def test_filter_stale_time_data_basic(self, labeler):
        """Test basic filtering."""
        from PKDevTools.classes.PKDateUtilities import PKDateUtilities
        
        trading_date = PKDateUtilities.tradingDate()
        current_pattern = f"{trading_date.day}/{trading_date.month}"
        
        screen = pd.DataFrame({
            'Time': [f'{current_pattern} 10:27', '1/11 4:47'],
            'LTP': [100, 200]
        }, index=['A', 'B'])
        
        save = screen.copy()
        
        result_screen, result_save = labeler.filter_stale_time_data(screen, save)
        
        assert len(result_save) == 1
        assert 'A' in result_save.index


