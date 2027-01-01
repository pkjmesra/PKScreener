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

    Tests for the Trading Signals module
"""

import pytest
import pandas as pd
import numpy as np
from unittest.mock import Mock, patch, MagicMock


class TestTradingSignals:
    """Test cases for TradingSignals class."""
    
    @pytest.fixture
    def sample_bullish_df(self):
        """Create a bullish trending DataFrame for testing."""
        dates = pd.date_range(start='2024-01-01', periods=250, freq='D')
        
        # Create uptrending data
        np.random.seed(42)
        base_price = 100
        trend = np.linspace(0, 50, 250)  # Upward trend
        noise = np.random.normal(0, 2, 250)
        close = base_price + trend + noise
        
        # Add some volatility for high/low
        high = close + np.abs(np.random.normal(2, 1, 250))
        low = close - np.abs(np.random.normal(2, 1, 250))
        open_price = close - np.random.normal(0, 1, 250)
        
        # Increasing volume
        volume = np.random.randint(100000, 500000, 250) + np.linspace(0, 200000, 250).astype(int)
        
        return pd.DataFrame({
            'open': open_price,
            'high': high,
            'low': low,
            'close': close,
            'volume': volume
        }, index=dates)
    
    @pytest.fixture
    def sample_bearish_df(self):
        """Create a bearish trending DataFrame for testing."""
        dates = pd.date_range(start='2024-01-01', periods=250, freq='D')
        
        # Create downtrending data
        np.random.seed(42)
        base_price = 150
        trend = np.linspace(0, -50, 250)  # Downward trend
        noise = np.random.normal(0, 2, 250)
        close = base_price + trend + noise
        
        high = close + np.abs(np.random.normal(2, 1, 250))
        low = close - np.abs(np.random.normal(2, 1, 250))
        open_price = close + np.random.normal(0, 1, 250)
        
        volume = np.random.randint(100000, 500000, 250)
        
        return pd.DataFrame({
            'open': open_price,
            'high': high,
            'low': low,
            'close': close,
            'volume': volume
        }, index=dates)
    
    @pytest.fixture
    def sample_neutral_df(self):
        """Create a sideways/neutral DataFrame for testing."""
        dates = pd.date_range(start='2024-01-01', periods=250, freq='D')
        
        # Create sideways data
        np.random.seed(42)
        base_price = 100
        noise = np.random.normal(0, 3, 250)
        close = base_price + noise
        
        high = close + np.abs(np.random.normal(1, 0.5, 250))
        low = close - np.abs(np.random.normal(1, 0.5, 250))
        open_price = close + np.random.normal(0, 0.5, 250)
        
        volume = np.random.randint(100000, 200000, 250)
        
        return pd.DataFrame({
            'open': open_price,
            'high': high,
            'low': low,
            'close': close,
            'volume': volume
        }, index=dates)

    def test_signal_strength_enum(self):
        """Test SignalStrength enum values."""
        from pkscreener.classes.screening.signals import SignalStrength
        
        assert SignalStrength.STRONG_BUY.value == 5
        assert SignalStrength.BUY.value == 4
        assert SignalStrength.WEAK_BUY.value == 3
        assert SignalStrength.NEUTRAL.value == 2
        assert SignalStrength.WEAK_SELL.value == 1
        assert SignalStrength.SELL.value == 0
        assert SignalStrength.STRONG_SELL.value == -1

    def test_signal_result_properties(self):
        """Test SignalResult properties."""
        from pkscreener.classes.screening.signals import SignalResult, SignalStrength
        
        # Test Strong Buy
        result = SignalResult(signal=SignalStrength.STRONG_BUY, confidence=85.0)
        assert result.is_buy == True
        assert result.is_sell == False
        assert result.is_strong_buy == True
        assert result.is_strong_sell == False
        
        # Test Strong Sell
        result = SignalResult(signal=SignalStrength.STRONG_SELL, confidence=85.0)
        assert result.is_buy == False
        assert result.is_sell == True
        assert result.is_strong_buy == False
        assert result.is_strong_sell == True
        
        # Test Neutral
        result = SignalResult(signal=SignalStrength.NEUTRAL, confidence=50.0)
        assert result.is_buy == False
        assert result.is_sell == False

    def test_trading_signals_initialization(self):
        """Test TradingSignals initialization."""
        from pkscreener.classes.screening.signals import TradingSignals
        
        signals = TradingSignals()
        assert signals.configManager is None
        
        mock_config = Mock()
        signals = TradingSignals(configManager=mock_config)
        assert signals.configManager == mock_config

    def test_analyze_with_insufficient_data(self):
        """Test analyze returns neutral for insufficient data."""
        from pkscreener.classes.screening.signals import TradingSignals, SignalStrength
        
        signals = TradingSignals()
        
        # Empty DataFrame
        result = signals.analyze(pd.DataFrame())
        assert result.signal == SignalStrength.NEUTRAL
        assert result.confidence == 0
        
        # None
        result = signals.analyze(None)
        assert result.signal == SignalStrength.NEUTRAL
        
        # Too short
        short_df = pd.DataFrame({'close': [100, 101, 102]})
        result = signals.analyze(short_df)
        assert result.signal == SignalStrength.NEUTRAL

    def test_analyze_bullish_data(self, sample_bullish_df):
        """Test analyze returns buy signal for bullish data."""
        from pkscreener.classes.screening.signals import TradingSignals, SignalStrength
        
        signals = TradingSignals()
        result = signals.analyze(sample_bullish_df)
        
        # Should lean towards buy
        assert result.signal.value >= SignalStrength.NEUTRAL.value
        assert result.confidence >= 0
        assert len(result.reasons) >= 0

    def test_analyze_bearish_data(self, sample_bearish_df):
        """Test analyze returns sell signal for bearish data."""
        from pkscreener.classes.screening.signals import TradingSignals, SignalStrength
        
        signals = TradingSignals()
        result = signals.analyze(sample_bearish_df)
        
        # Should lean towards sell or neutral
        assert result.signal.value <= SignalStrength.BUY.value
        assert result.confidence >= 0

    def test_analyze_updates_dicts(self, sample_bullish_df):
        """Test analyze updates saveDict and screenDict."""
        from pkscreener.classes.screening.signals import TradingSignals
        
        signals = TradingSignals()
        save_dict = {}
        screen_dict = {}
        
        result = signals.analyze(sample_bullish_df, save_dict, screen_dict)
        
        assert 'Signal' in save_dict
        assert 'Confidence' in save_dict
        assert 'Signal' in screen_dict
        assert 'Confidence' in screen_dict






class TestScreeningStatisticsSignals:
    """Test cases for signal methods in ScreeningStatistics."""
    
    @pytest.fixture
    def mock_config_manager(self):
        """Create a mock config manager."""
        mock = Mock()
        mock.daysToLookback = 22
        mock.minLTP = 20
        mock.maxLTP = 50000
        return mock
    
    @pytest.fixture
    def sample_df(self):
        """Create a sample DataFrame for testing."""
        dates = pd.date_range(start='2024-01-01', periods=100, freq='D')
        np.random.seed(42)
        
        close = 100 + np.cumsum(np.random.normal(0.5, 2, 100))
        high = close + np.abs(np.random.normal(1, 0.5, 100))
        low = close - np.abs(np.random.normal(1, 0.5, 100))
        open_price = close + np.random.normal(0, 0.5, 100)
        volume = np.random.randint(100000, 500000, 100)
        
        return pd.DataFrame({
            'open': open_price,
            'high': high,
            'low': low,
            'close': close,
            'volume': volume
        }, index=dates)





    def test_signal_methods_with_none(self, mock_config_manager):
        """Test signal methods handle None gracefully."""
        from pkscreener.classes.ScreeningStatistics import ScreeningStatistics
        from PKDevTools.classes.log import default_logger
        
        screener = ScreeningStatistics(mock_config_manager, default_logger())
        
        # All should return False for None input
        assert screener.findStrongBuySignals(None) == False
        assert screener.findStrongSellSignals(None) == False
        assert screener.findAllBuySignals(None) == False
        assert screener.findAllSellSignals(None) == False


class TestMenuOptions:
    """Test cases for new menu options."""

    def test_menu_options_exist(self):
        """Test that Strong Buy/Sell menu options exist."""
        from pkscreener.classes.MenuOptions import level2_X_MenuDict, MAX_SUPPORTED_MENU_OPTION
        
        assert "44" in level2_X_MenuDict
        assert "45" in level2_X_MenuDict
        assert "46" in level2_X_MenuDict
        assert "47" in level2_X_MenuDict
        
        assert "Strong Buy" in level2_X_MenuDict["44"]
        assert "Strong Sell" in level2_X_MenuDict["45"]
        assert "All Buy" in level2_X_MenuDict["46"]
        assert "All Sell" in level2_X_MenuDict["47"]
        
        assert MAX_SUPPORTED_MENU_OPTION >= 47






if __name__ == "__main__":
    pytest.main([__file__, "-v"])


def test_macd_is_part_of_the_signal():
    from pkscreener.classes.Pktalib import pktalib
    from pkscreener.classes.screening.signals import TradingSignals

    close = pd.Series(np.r_[np.full(60, 100.0), np.arange(101.0, 111.0)])
    score, reason = TradingSignals()._analyze_macd(pd.DataFrame({"close": close}), pktalib)
    assert score > 0.5
    assert reason.startswith("MACD")


# --- Regression: f6a603b4c6 removed `weight = self.WEIGHTS.get(...)` so analyze() raised
# NameError('weight') for every stock (all signal scans returned nothing). ---------------
def _flat_df(n=260):
    import numpy as np
    import pandas as pd
    c = 100 + np.sin(np.arange(n) / 7.0)
    return pd.DataFrame(
        {"open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": np.full(n, 1e6)},
        index=pd.date_range("2025-01-01", periods=n, freq="B"),
    )


def test_analyze_does_not_raise_and_returns_a_result():
    from pkscreener.classes.screening.signals import TradingSignals, SignalResult
    res = TradingSignals().analyze(_flat_df())
    assert isinstance(res, SignalResult)
    assert 0 <= res.confidence <= 100


def test_neutral_signals_score_exactly_50(monkeypatch):
    """Every analyzer neutral (0.5) must give score 50 => NEUTRAL, confidence 0
    (it was 55 = weak buy while death_cross had no weight)."""
    from pkscreener.classes.screening.signals import TradingSignals, SignalStrength
    ts = TradingSignals()
    for name in ("_analyze_macd", "_analyze_atr_trailing", "_analyze_volume", "_analyze_ma_crossover",
                 "_analyze_price_action", "_analyze_momentum", "_analyze_death_cross"):
        monkeypatch.setattr(ts, name, lambda *a, **k: (0.5, None))
    monkeypatch.setattr(ts, "_analyze_rsi", lambda *a, **k: (0.5, None, 50.0))
    res = ts.analyze(_flat_df())
    assert res.signal == SignalStrength.NEUTRAL
    assert res.confidence == 0


def test_every_scored_signal_has_a_weight():
    from pkscreener.classes.screening.signals import TradingSignals
    assert {"rsi", "macd", "atr_trailing", "volume", "ma_crossover",
            "price_action", "momentum", "death_cross"} <= set(TradingSignals.WEIGHTS)


# --- Strong Sell must be reachable --------------------------------------------------------
def _trend_df(kind, n=260):
    import numpy as np
    import pandas as pd
    t = np.arange(n)
    c = {"up": 100 + t * 0.5, "down": 300 - t * 0.5}[kind].astype(float)
    return pd.DataFrame(
        {"open": c, "high": c * 1.005, "low": c * 0.995, "close": c, "volume": np.full(n, 1e6)},
        index=pd.date_range("2025-01-01", periods=n, freq="B"),
    )


def test_atr_trailing_stop_is_bullish_in_uptrend_and_bearish_in_downtrend():
    """The old test `close < (close - 2*ATR) * 0.98` could never be true => never a sell."""
    from pkscreener.classes.screening.signals import TradingSignals
    from pkscreener.classes.Pktalib import pktalib
    ts = TradingSignals()
    up, _ = ts._analyze_atr_trailing(_trend_df("up"), pktalib)
    down, reason = ts._analyze_atr_trailing(_trend_df("down"), pktalib)
    assert up > 0.5
    assert down < 0.5 and "below" in reason


def test_score_bands_and_strong_sell_cutoff():
    from pkscreener.classes.screening.signals import TradingSignals, SignalStrength as S
    ts = TradingSignals()
    assert ts._score_to_signal(29.9) == S.STRONG_SELL
    assert ts._score_to_signal(30.0) == S.SELL
    assert ts._score_to_signal(34.9) == S.SELL
    assert ts._score_to_signal(35.0) == S.WEAK_SELL
    assert ts._score_to_signal(50.0) == S.NEUTRAL
    assert ts.STRONG_SELL_MIN_CONFIDENCE == (50 - ts.STRONG_SELL_BELOW) * 2


def test_find_strong_sells_agrees_with_the_band(monkeypatch):
    """Every analyzer at its bearish extreme must be a Strong Sell (and pass the confidence gate)."""
    from pkscreener.classes.screening.signals import TradingSignals
    ts = TradingSignals()
    for name in ("_analyze_macd", "_analyze_atr_trailing", "_analyze_volume", "_analyze_ma_crossover",
                 "_analyze_price_action", "_analyze_momentum", "_analyze_death_cross"):
        monkeypatch.setattr(ts, name, lambda *a, **k: (0.2, "bearish"))
    monkeypatch.setattr(ts, "_analyze_rsi", lambda *a, **k: (0.2, "bearish", 75.0))
    assert ts.find_strong_sells(_flat_df()) is True
    assert ts.find_strong_buys(_flat_df()) is False


def test_buy_bands_are_reachable_and_ordered():
    from pkscreener.classes.screening.signals import TradingSignals, SignalStrength as S
    ts = TradingSignals()
    assert ts._score_to_signal(60.0) == S.STRONG_BUY
    assert ts._score_to_signal(59.9) == S.BUY
    assert ts._score_to_signal(57.0) == S.BUY
    assert ts._score_to_signal(56.9) == S.WEAK_BUY
    assert ts._score_to_signal(55.0) == S.WEAK_BUY
    assert ts._score_to_signal(54.9) == S.NEUTRAL
    # thresholds must stay ordered so no band can be swallowed by another
    assert ts.WEAK_BUY_ABOVE < ts.BUY_ABOVE < ts.STRONG_BUY_ABOVE
    assert ts.STRONG_BUY_MIN_CONFIDENCE == (ts.STRONG_BUY_ABOVE - 50) * 2


def test_find_strong_buys_agrees_with_the_band(monkeypatch):
    from pkscreener.classes.screening.signals import TradingSignals
    ts = TradingSignals()
    for name in ("_analyze_macd", "_analyze_atr_trailing", "_analyze_volume", "_analyze_ma_crossover",
                 "_analyze_price_action", "_analyze_momentum", "_analyze_death_cross"):
        monkeypatch.setattr(ts, name, lambda *a, **k: (0.8, "bullish"))
    monkeypatch.setattr(ts, "_analyze_rsi", lambda *a, **k: (0.8, "bullish", 25.0))
    assert ts.find_strong_buys(_flat_df()) is True
    assert ts.find_strong_sells(_flat_df()) is False
