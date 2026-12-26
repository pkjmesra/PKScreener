"""
    The MIT License (MIT)

    Copyright (c) 2023 pkjmesra

Comprehensive unit tests for PKCliRunner module targeting high coverage.
"""

import os
import sys
import pytest
import pandas as pd
from unittest.mock import MagicMock, patch, PropertyMock
from argparse import Namespace

import pkscreener.classes.ConfigManager as ConfigManager
from pkscreener.classes.cli.PKCliRunner import PKCliRunner, IntradayAnalysisRunner, CliConfigManager


# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture
def real_config():
    """Get real config manager."""
    return ConfigManager.tools()


@pytest.fixture
def mock_args():
    """Create a mock args object with all required attributes."""
    return Namespace(
        options="X:12:1",
        systemlaunched=False,
        intraday=None,
        answerdefault="Y",
        progressstatus=None,
        usertag=None,
        maxdisplayresults=None,
        pipedmenus=None,
        log=False,
        testbuild=False,
        prodbuild=False,
        download=False,
        user=None,
        monitor=None,
        runintradayanalysis=False
    )


# =============================================================================
# PKCliRunner Tests - Real Execution
# =============================================================================

class TestPKCliRunnerRealExecution:
    """Test PKCliRunner with real code execution."""
    
    def test_init_with_real_config(self, real_config, mock_args):
        """Test initialization with real config."""
        runner = PKCliRunner(real_config, mock_args)
        
        assert runner.config_manager == real_config
        assert runner.args == mock_args
        assert runner.results is None
        assert runner.elapsed_time == 0
    
    def test_init_with_none_args(self, real_config):
        """Test with None args."""
        runner = PKCliRunner(real_config, None)
        assert runner.args is None
    
    def test_update_progress_status_not_systemlaunched(self, real_config, mock_args):
        """Test update_progress_status when not system launched."""
        runner = PKCliRunner(real_config, mock_args)
        mock_args.systemlaunched = False
        
        args, choices = runner.update_progress_status()
        
        assert choices == ""
        assert args == mock_args
    
    
    
    
    def test_check_intraday_component_with_intraday(self, real_config, mock_args):
        """Test check_intraday_component with intraday option."""
        runner = PKCliRunner(real_config, mock_args)
        
        result = runner.check_intraday_component("X:12:1:i 5m")
        
        assert mock_args.intraday == "5m"
    
    def test_check_intraday_component_without_intraday(self, real_config, mock_args):
        """Test check_intraday_component without intraday."""
        runner = PKCliRunner(real_config, mock_args)
        
        result = runner.check_intraday_component("X:12:1:2")
        
        assert mock_args.intraday is None
    
    
        # Should not crash
    
        # Should not crash
    
        # Should not crash
    
        # Should not crash
    
    def test_update_config_durations_with_intraday(self, real_config, mock_args):
        """Test update_config_durations with intraday."""
        runner = PKCliRunner(real_config, mock_args)
        mock_args.options = "X:12:1:i 5m>X:12:2"
        runner.update_config_durations()
        
        assert mock_args.intraday == "5m"
    
        # Should return early
    
    def test_pipe_results_none_args(self, real_config):
        """Test pipe_results with None args."""
        runner = PKCliRunner(real_config, None)
        result = runner.pipe_results(pd.DataFrame())
        assert result == False
    
    def test_pipe_results_none_options(self, real_config, mock_args):
        """Test pipe_results with None options."""
        runner = PKCliRunner(real_config, mock_args)
        mock_args.options = None
        result = runner.pipe_results(pd.DataFrame())
        assert result == False
    
    def test_pipe_results_no_pipe(self, real_config, mock_args):
        """Test pipe_results without pipe."""
        runner = PKCliRunner(real_config, mock_args)
        mock_args.options = "X:12:1"
        result = runner.pipe_results(pd.DataFrame())
        assert result == False
    
    def test_pipe_results_empty_piped(self, real_config, mock_args):
        """Test pipe_results with empty piped option."""
        runner = PKCliRunner(real_config, mock_args)
        mock_args.options = "X:12:1>"
        result = runner.pipe_results(pd.DataFrame())
        assert result == False
    
    def test_pipe_results_empty_df(self, real_config, mock_args):
        """Test pipe_results with empty dataframe."""
        runner = PKCliRunner(real_config, mock_args)
        mock_args.options = "X:12:1>|X:12:2"
        result = runner.pipe_results(pd.DataFrame())
        assert result == False
    
    def test_pipe_results_valid_df(self, real_config, mock_args):
        """Test pipe_results with valid dataframe."""
        runner = PKCliRunner(real_config, mock_args)
        mock_args.options = "X:12:1>|X:12:2"
        
        # Stock column with string values
        df = pd.DataFrame({
            "Stock": ["SBIN", "ICICI"],
            "LTP": [100, 200]
        })
        
        result = runner.pipe_results(df)
        assert result == True
        assert "SBIN" in mock_args.options

    def test_pipe_results_filters_news_outlook_before_volume_scan(
        self, real_config, mock_args
    ):
        runner = PKCliRunner(real_config, mock_args)
        mock_args.options = "X:12:51:1:>|X:0:9:2.5:"
        results = pd.DataFrame(
            {"Stock": ["SBIN", "ICICI"], "LTP": [100, 200]}
        )

        with patch(
            "pkscreener.globals._buildNewsOutlookSummaries",
            return_value=("", "Positive outlook links", ["SBIN"]),
        ):
            assert runner.pipe_results(results)

        assert "SBIN" in mock_args.options
        assert "ICICI" not in mock_args.options
        assert mock_args.options.startswith("X:0:9:2.5:")
    
    def test_pipe_results_x_option_to_0(self, real_config, mock_args):
        """Test pipe_results changes X option to 0."""
        runner = PKCliRunner(real_config, mock_args)
        mock_args.options = "X:12:1>|X:15:2"
        
        df = pd.DataFrame({"Stock": ["SBIN"], "LTP": [100]})
        runner.pipe_results(df)
        
        assert "X:0:" in mock_args.options
    
    def test_pipe_results_c_option_to_0(self, real_config, mock_args):
        """Test pipe_results changes C option to 0."""
        runner = PKCliRunner(real_config, mock_args)
        mock_args.options = "X:12:1>|C:15:2"
        
        df = pd.DataFrame({"Stock": ["SBIN"], "LTP": [100]})
        runner.pipe_results(df)
        
        assert "C:0:" in mock_args.options
    
    def test_pipe_results_b_option_adds_30(self, real_config, mock_args):
        """Test pipe_results adds 30 to B option."""
        runner = PKCliRunner(real_config, mock_args)
        mock_args.options = "X:12:1>|B:15:2"
        
        df = pd.DataFrame({"Stock": ["SBIN"], "LTP": [100]})
        runner.pipe_results(df)
        
        assert "B:30:" in mock_args.options
    
    def test_pipe_results_with_intraday(self, real_config, mock_args):
        """Test pipe_results with intraday in piped option."""
        runner = PKCliRunner(real_config, mock_args)
        mock_args.options = "X:12:1>|X:12:i 5m:2"
        
        df = pd.DataFrame({"Stock": ["SBIN"], "LTP": [100]})
        runner.pipe_results(df)
        
        assert mock_args.intraday == "5m"
    
    def test_pipe_results_duplicates_removed(self, real_config, mock_args):
        """Test pipe_results removes duplicates."""
        runner = PKCliRunner(real_config, mock_args)
        mock_args.options = "X:12:1>|X:12:2"
        
        df = pd.DataFrame({
            "Stock": ["SBIN", "SBIN", "ICICI"],
            "LTP": [100, 110, 200]
        })
        
        result = runner.pipe_results(df)
        assert result == True
    
    def test_pipe_results_multiple_pipes(self, real_config, mock_args):
        """Test pipe_results with multiple pipes."""
        runner = PKCliRunner(real_config, mock_args)
        mock_args.options = "X:12:1>|X:12:2>|X:12:3"
        
        df = pd.DataFrame({"Stock": ["SBIN"], "LTP": [100]})
        runner.pipe_results(df)
        
        assert ":D:>" in mock_args.options
    
        # Should not crash
    
        # Should not crash
    
        # Should not crash


# =============================================================================
# IntradayAnalysisRunner Tests
# =============================================================================

class TestIntradayAnalysisRunnerRealExecution:
    """Test IntradayAnalysisRunner."""
    
    def test_init(self, real_config, mock_args):
        """Test initialization."""
        runner = IntradayAnalysisRunner(real_config, mock_args)
        
        assert runner.config_manager == real_config
        assert runner.args == mock_args
    
    
    
    
    
                    # sendQuickScanResult may or may not be called depending on code path
                    # Just verify no exception was raised
    
    
    
    


# =============================================================================
# CliConfigManager Tests
# =============================================================================

class TestCliConfigManagerRealExecution:
    """Test CliConfigManager."""
    
    def test_init(self, real_config, mock_args):
        """Test initialization."""
        cli_config = CliConfigManager(real_config, mock_args)
        
        assert cli_config.config_manager == real_config
        assert cli_config.args == mock_args
    
    
    def test_remove_old_instances_with_files(self):
        """Test remove_old_instances with files."""
        with patch('glob.glob', return_value=['pkscreenercli_old']):
            with patch('os.remove') as mock_remove:
                with patch('os.getcwd', return_value='/test'):
                    with patch.object(sys, 'argv', ['pkscreenercli_new']):
                        CliConfigManager.remove_old_instances()
                        mock_remove.assert_called()
    
    
    def test_validate_tos_already_accepted(self, real_config, mock_args):
        """Test validate_tos when already accepted."""
        real_config.tosAccepted = True
        cli_config = CliConfigManager(real_config, mock_args)
        
        result = cli_config.validate_tos_acceptance()
        assert result == True
    
    def test_validate_tos_rejected_with_n(self, real_config, mock_args):
        """Test validate_tos rejected with -a N."""
        real_config.tosAccepted = False
        mock_args.answerdefault = "N"
        cli_config = CliConfigManager(real_config, mock_args)
        
        with patch('pkscreener.classes.cli.PKCliRunner.sleep'):
            result = cli_config.validate_tos_acceptance()
        
        assert result == False
    
    def test_validate_tos_accepted_via_truthy_arg(self, real_config, mock_args):
        """Test validate_tos accepted via truthy arg."""
        real_config.tosAccepted = False
        mock_args.answerdefault = None
        mock_args.testbuild = True
        cli_config = CliConfigManager(real_config, mock_args)
        
        with patch('pkscreener.classes.cli.PKCliRunner.sleep'):
            result = cli_config.validate_tos_acceptance()
        
        assert result == True
    
    def test_validate_tos_user_accepts(self, real_config, mock_args):
        """Test validate_tos user accepts."""
        real_config.tosAccepted = False
        for attr in vars(mock_args):
            setattr(mock_args, attr, None if not isinstance(getattr(mock_args, attr), bool) else False)
        mock_args.answerdefault = None
        cli_config = CliConfigManager(real_config, mock_args)
        
        with patch('pkscreener.classes.cli.PKCliRunner.OutputControls') as mock_output:
            mock_output.return_value.takeUserInput.return_value = "Y"
            result = cli_config.validate_tos_acceptance()
        
        assert result == True
    
    def test_validate_tos_user_rejects(self, real_config, mock_args):
        """Test validate_tos user rejects."""
        real_config.tosAccepted = False
        for attr in vars(mock_args):
            setattr(mock_args, attr, None if not isinstance(getattr(mock_args, attr), bool) else False)
        mock_args.answerdefault = None
        cli_config = CliConfigManager(real_config, mock_args)
        
        with patch('pkscreener.classes.cli.PKCliRunner.OutputControls') as mock_output:
            mock_output.return_value.takeUserInput.return_value = "N"
            with patch('pkscreener.classes.cli.PKCliRunner.sleep'):
                result = cli_config.validate_tos_acceptance()
        
        assert result == False


# =============================================================================
# Module Tests
# =============================================================================

    


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
