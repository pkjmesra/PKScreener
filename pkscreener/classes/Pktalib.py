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
import warnings
from time import sleep

import numpy as np

warnings.simplefilter("ignore", DeprecationWarning)
warnings.simplefilter("ignore", FutureWarning)
import pandas as pd
from PKDevTools.classes.ColorText import colorText
from PKDevTools.classes.OutputControls import OutputControls

from pkscreener import Imports

# VWAP, TriMA, ichimoku and supertrend use pandas-ta's function API, which
# TA-Lib does not have. pandas_ta_classic is not in requirements.txt (it needs
# numpy>=2.0.0, see the note there), so when it is missing use fin_primitives.ta,
# which has the same function names, parameters and output column names and
# works with numpy 1.26.4.
try:
    import pandas_ta_classic as pandas_ta
except Exception:  # pragma: no cover
    try:
        import fin_primitives.ta as pandas_ta
    except Exception:  # pragma: no cover
        pandas_ta = None

if Imports["talib"]:
    try:
        import talib
    except Exception as e: # pragma: no cover
        issueLink = "https://github.com/pkjmesra/PKScreener"
        issueLink = f"\x1b[97m\x1b]8;;{issueLink}\x1b\\{issueLink}\x1b]8;;\x1b\\\x1b[0m"
        taLink = "https://github.com/ta-lib/ta-lib-python"
        taLink = f"\x1b[97m\x1b]8;;{taLink}\x1b\\{taLink}\x1b]8;;\x1b\\\x1b[0m"
        OutputControls().printOutput(
                colorText.FAIL
                + f"  [+] 'TA-Lib' library is not installed. For best results, please install 'TA-Lib'! You may wish to follow instructions from\n  [+] {issueLink}"
                + colorText.END
            )
        try:
            if pandas_ta is None:
                raise ImportError("pandas_ta_classic")
            talib = pandas_ta
            OutputControls().printOutput(
                colorText.FAIL
                + f"  [+] TA-Lib is not installed. Falling back on {pandas_ta.__name__}.\n  [+] For full coverage(candle patterns), you may wish to follow instructions from\n  [+] {taLink}"
                + colorText.END
            )
        except: # pragma: no cover
            OutputControls().printOutput(
                colorText.FAIL
                + f"  [+] pandas_ta_classic is not installed. Falling back on pandas_ta_classic also failed.\n  [+] For full coverage(candle patterns), you may wish to follow instructions from\n  [+] {taLink}"
                + colorText.END
            )
            pass
        pass
else:
    try:
        if pandas_ta is None:
            raise ImportError("pandas_ta_classic")
        talib = pandas_ta
        OutputControls().printOutput(
            colorText.FAIL
            + f"  [+] TA-Lib is not installed. Falling back on {pandas_ta.__name__}.\n  [+] For full coverage(candle patterns), you may wish to follow instructions from\n  [+] https://github.com/ta-lib/ta-lib-python"
            + colorText.END
        )
        sleep(3)
    except Exception:  # pragma: no cover
        # default_logger().debug(e, exc_info=True)
        import talib


class pktalib:

    @classmethod
    def align_series(*series_list, fill_value=0):
        """
        Aligns multiple Pandas Series to have the same index and returns them.
        Missing values are filled with the given fill_value.
        """
        if all(isinstance(s, pd.Series) for s in series_list):
            aligned_series = pd.concat(series_list, axis=1).fillna(fill_value)
            return [aligned_series[col] for col in aligned_series.columns]
        return series_list

    @classmethod
    def AVWAP(self,df,anchored_date:pd.Timestamp):
        # anchored_date = pd.to_datetime('2022-01-30')
        # Choosing a meaningful anchor point is an essential part of using 
        # Anchored VWAP effectively. Traders may choose to anchor VWAP to 
        # a significant event that is likely to impact the stock’s price 
        # movement, such as an earnings announcement, product launch, or 
        # other news events. By anchoring VWAP to such events, traders 
        # can get a more meaningful reference point that reflects the 
        # sentiment of the market around that time. This can help traders 
        # identify potential areas of support and resistance more accurately 
        # and make better trading decisions.
        with pd.option_context('mode.chained_assignment', None):
            df["VWAP_D"] = pktalib.VWAP(high=df["high"],low=df["low"],close=df["close"],volume=df["volume"],anchor="D")
            # If we create a column 'typical_price', it should be identical with 'VWAP_D'
            df['typical_price'] = (df["high"] + df["low"] + df["close"])/3
            tpp_d = ((df["high"] + df["low"] + df["close"])*df["volume"])/3
            df['anchored_VWAP'] = tpp_d.where(df.index >= anchored_date).groupby(
                df.index >= anchored_date).cumsum()/df["volume"].where(
                    df.index >= anchored_date).groupby(
                        df.index >= anchored_date).cumsum()
        return df['anchored_VWAP']

    @classmethod
    def BBANDS(self, close, timeperiod,std=2, mamode=0):
        if hasattr(talib, "BBANDS") and callable(getattr(talib, "BBANDS")):
            try:
                return talib.BBANDS(close, timeperiod, std, std, mamode)
            except Exception:
                pass
        close_series = pd.Series(close)
        middle = close_series.rolling(timeperiod).mean()
        deviation = close_series.rolling(timeperiod).std(ddof=0)
        return middle + std * deviation, middle, middle - std * deviation
        
    @classmethod
    def EMA(self, close, timeperiod):
        if hasattr(talib, "EMA") and callable(getattr(talib, "EMA")):
            try:
                return talib.EMA(close, timeperiod)
            except Exception:
                pass
        if hasattr(talib, "ema") and hasattr(talib, "EMA"):
            try:
                return talib.ema(close, timeperiod)
            except Exception:
                pass
        close_series = pd.Series(close)
        return close_series.ewm(span=timeperiod, adjust=False).mean()

    @classmethod
    def VWAP(self, high, low, close, volume, anchor=None):
        try:
            # Aligning the series
            # high,low,close = pktalib.align_series(high, low, close, fill_value=0)
            return pandas_ta.vwap(high, low, close, volume, anchor=anchor)
        except Exception:  # pragma: no cover
            # Fallback to manual VWAP calculation
            try:
                import pandas as pd
                typical_price = (high + low + close) / 3
                vwap = (typical_price * volume).cumsum() / volume.cumsum()
                return pd.Series(vwap, name="VWAP")
            except Exception:
                return None
        
    @classmethod
    def KeltnersChannel(self, high, low, close, timeperiod=20):
        try:
            low_kel = None
            upp_kel = None
            # Aligning the series
            # high,low,close = pktalib.align_series(high, low, close, fill_value=0)
            tr = pktalib.TRUERANGE(high, low, close)
            atr = pktalib.ATR(high, low, close, timeperiod=timeperiod)
            sma = pktalib.SMA(close=close, timeperiod=timeperiod)
            low_kel = sma - atr * 1.5
            upp_kel = sma + atr * 1.5
            return low_kel, upp_kel
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return low_kel, upp_kel
        
    @classmethod
    def SMA(self, close, timeperiod):
        if hasattr(talib, "SMA") and callable(getattr(talib, "SMA")):
            try:
                return talib.SMA(close, timeperiod)
            except Exception:
                pass
        return pd.Series(close).rolling(timeperiod).mean()

    @classmethod
    def WMA(self, close, timeperiod):
        if hasattr(talib, "WMA") and callable(getattr(talib, "WMA")):
            try:
                return talib.WMA(close, timeperiod)
            except Exception:
                pass
        close_series = pd.Series(close)
        weights = pd.Series(range(1, timeperiod + 1), dtype=float)
        return close_series.rolling(timeperiod).apply(
            lambda values: np.dot(values, weights) / weights.sum(),
            raw=True,
        )
        
    @classmethod
    def ATR(self, high, low, close, timeperiod=14):
        if hasattr(talib, "ATR") and callable(getattr(talib, "ATR")):
            try:
                return talib.ATR(high, low, close, timeperiod=timeperiod)
            except Exception:
                pass
        high_series = pd.Series(high)
        low_series = pd.Series(low)
        close_series = pd.Series(close)
        previous_close = close_series.shift(1)
        true_range = pd.concat(
            [
                high_series - low_series,
                (high_series - previous_close).abs(),
                (low_series - previous_close).abs(),
            ],
            axis=1,
        ).max(axis=1)
        return true_range.ewm(
            alpha=1.0 / timeperiod, adjust=False, min_periods=timeperiod
        ).mean()
        
    @classmethod
    def TRUERANGE(self, high, low, close):
        if hasattr(talib, "TRANGE") and callable(getattr(talib, "TRANGE")):
            try:
                return talib.TRANGE(high, low, close)
            except Exception:
                pass
        high_series = pd.Series(high)
        low_series = pd.Series(low)
        close_series = pd.Series(close)
        previous_close = close_series.shift(1)
        return pd.concat(
            [
                high_series - low_series,
                (high_series - previous_close).abs(),
                (low_series - previous_close).abs(),
            ],
            axis=1,
        ).max(axis=1)

    @classmethod
    def MA(self, close, timeperiod):
        try:
            return talib.ma(close, timeperiod)
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.MA(close, timeperiod)

    @classmethod
    def TriMA(self, close,length=10):
        try:
            return pandas_ta.trima(close=close, length=length)
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return None

    @classmethod
    def MACD(self, close, fast, slow, signal):
        if hasattr(talib, "MACD") and callable(getattr(talib, "MACD")):
            try:
                return talib.MACD(close, fast, slow, signal)
            except Exception:
                pass
        close_series = pd.Series(close)
        fast_ema = close_series.ewm(span=fast, adjust=False).mean()
        slow_ema = close_series.ewm(span=slow, adjust=False).mean()
        macd = fast_ema - slow_ema
        macd_signal = macd.ewm(span=signal, adjust=False).mean()
        macd_histogram = macd - macd_signal
        return macd, macd_signal, macd_histogram

    @classmethod
    def MFI(self, high, low, close,volume, timeperiod=14):
        if hasattr(talib, "MFI") and callable(getattr(talib, "MFI")):
            try:
                return talib.MFI(high, low, close, volume, timeperiod=timeperiod)
            except Exception:
                pass
        high_series = pd.Series(high)
        low_series = pd.Series(low)
        close_series = pd.Series(close)
        volume_series = pd.Series(volume)
        typical = (high_series + low_series + close_series) / 3
        raw_money_flow = typical * volume_series
        positive_flow = raw_money_flow.where(typical.diff() > 0, 0)
        negative_flow = raw_money_flow.where(typical.diff() < 0, 0)
        positive_sum = positive_flow.rolling(timeperiod).sum()
        negative_sum = negative_flow.rolling(timeperiod).sum()
        money_ratio = positive_sum / negative_sum.replace(0, np.nan)
        return 100 - (100 / (1 + money_ratio))

    @classmethod
    def RSI(self, close, timeperiod):
        if hasattr(talib, "RSI") and callable(getattr(talib, "RSI")):
            try:
                return talib.RSI(close, timeperiod)
            except Exception:
                pass
        close_series = pd.Series(close)
        delta = close_series.diff()
        gains = delta.clip(lower=0)
        losses = -delta.clip(upper=0)
        average_gain = gains.ewm(alpha=1 / timeperiod, adjust=False).mean()
        average_loss = losses.ewm(alpha=1 / timeperiod, adjust=False).mean()
        relative_strength = average_gain / average_loss.replace(0, np.nan)
        return 100 - (100 / (1 + relative_strength))

    @classmethod
    def CCI(self, high, low, close, timeperiod):
        if hasattr(talib, "CCI") and callable(getattr(talib, "CCI")):
            try:
                return talib.CCI(high, low, close, timeperiod)
            except Exception:
                pass
        typical = (pd.Series(high) + pd.Series(low) + pd.Series(close)) / 3
        typical_mean = typical.rolling(timeperiod).mean()
        mean_deviation = typical.rolling(timeperiod).apply(
            lambda values: np.mean(np.abs(values - np.mean(values))),
            raw=True,
        )
        return (typical - typical_mean) / (0.015 * mean_deviation)

    @classmethod
    def Aroon(self, high, low, timeperiod):
        try:
            # Aligning the series
            # high,low = pktalib.align_series(high, low, fill_value=0)
            return talib.aroon(high, low, timeperiod)
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            aroon_down, aroon_up = talib.AROON(high, low, timeperiod)
            aroon_up.name = f"AROONU_{timeperiod}"
            aroon_down.name = f"AROOND_{timeperiod}"
            data = {
                aroon_down.name: aroon_down,
                aroon_up.name: aroon_up,
            }
            return pd.DataFrame(data)

    @classmethod
    def STOCHF(self, high, low, close, fastk_period, fastd_period, fastd_matype):
        # Aligning the series
        # high,low,close = pktalib.align_series(high, low, close, fill_value=0)
        fastk, fastd = talib.STOCHF(high,
                            low,
                            close,
                            fastk_period, 
                            fastd_period,
                            fastd_matype)
        return fastk, fastd
    
    @classmethod
    def STOCHRSI(self, close, timeperiod, fastk_period, fastd_period, fastd_matype):
        try:
            _name = "STOCHRSI"
            _props = f"_{timeperiod}_{timeperiod}_{fastk_period}_{fastd_period}"
            stochrsi_kname = f"{_name}k{_props}"
            stochrsi_dname = f"{_name}d{_props}"
            df = talib.stochrsi(
                close,
                length=timeperiod,
                rsi_length=timeperiod,
                k=fastk_period,
                d=fastd_period,
                mamode=fastd_matype,
            )
            return df[stochrsi_kname], df[stochrsi_dname]
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.STOCHRSI(
                close.values, timeperiod, fastk_period, fastd_period, fastd_matype
            )

    @classmethod
    def highest(self, df,columnName, timeperiod):
        return df.rolling(timeperiod, min_periods=1)[columnName].max()

    @classmethod
    def lowest(self, df,columnName, timeperiod):
        return df.rolling(timeperiod, min_periods=1)[columnName].min()
    
    @classmethod
    def RVM(self, high, low, close, timeperiod):
        # Aligning the series
        # high,low,close = pktalib.align_series(high, low, close, fill_value=0)
        # Relative Volatality Measure
        #Short-term ATRs
        short1    = pktalib.ATR(high, low, close,3)
        short2    = pktalib.ATR(high, low, close,5)
        short3    = pktalib.ATR(high, low, close,8)
        shortAvg  = (short1 + short2 + short3) / 3

        #Long-term ATRs
        long1   = pktalib.ATR(high, low, close,55)
        long2   = pktalib.ATR(high, low, close,89)
        long3   = pktalib.ATR(high, low, close,144)
        longAvg = (long1 + long2 + long3) / 3

        #Combined ATR value
        combinedATR = (shortAvg + longAvg) / 2

        #Highest and lowest combined ATR over lookback period
        df_catr = pd.DataFrame(data=combinedATR,columns=["combinedATR"])
        highestCombinedATR = pktalib.highest(df_catr,"combinedATR", timeperiod)
        lowestCombinedATR = pktalib.lowest(df_catr,"combinedATR", timeperiod)

        #RVM Calculation
        diffLowest = (combinedATR - lowestCombinedATR)
        diffLowest = [x for x in diffLowest if ~np.isnan(x)]
        diffHighLow = (highestCombinedATR - lowestCombinedATR)
        diffHighLow = [x for x in diffHighLow if ~np.isnan(x)]
        df_diff_lowest = pd.DataFrame(data=diffLowest,columns=["diffLowest"])
        df_diff_highLow = pd.DataFrame(data=diffHighLow,columns=["diffHighLow"])
        maxHighLow = max(df_diff_highLow["diffHighLow"])
        rvm =  df_diff_lowest["diffLowest"]/ maxHighLow * 100
        return round(rvm.tail(1),1)

    @classmethod
    def ichimoku(
        self, df, tenkan=None, kijun=None, senkou=None, include_chikou=True, offset=None
    ):
        ichimokudf = pandas_ta.ichimoku(
            df["high"], df["low"], df["close"], tenkan, kijun, senkou, False
        )
        if isinstance(ichimokudf, tuple):
            # pandas_ta_classic before 0.9.0 returns (ichimokudf, spandf)
            ichimokudf = ichimokudf[0]
        # Same as passing offset=26 to pandas_ta_classic
        return ichimokudf.shift(26)

    @classmethod
    def supertrend(self, df, length=7, multiplier=3):
        sti = pandas_ta.supertrend(
            df["high"], df["low"], df["close"], length=length, multiplier=multiplier
        )
        # trend, direction, long, short
        # SUPERT_7_3.0  SUPERTd_7_3.0  SUPERTl_7_3.0  SUPERTs_7_3.0
        return sti if sti is not None else {'SUPERT_7_3.0':np.nan}

    @classmethod
    def psar(self, high, low, acceleration=0.02, maximum=0.2):
        # Aligning the series
        # high,low = pktalib.align_series(high, low, fill_value=0)
        psar = talib.SAR(high, low, acceleration=acceleration, maximum=maximum)
        return psar

    # @classmethod
    # def momentum(self, df):
    #     df.loc[:,'MOM'] = talib.MOM(df.loc[:,"close"],2).apply(lambda x: round(x, 2))
    #     return df.loc[:,'MOM']

    # @classmethod
    # def get_dmi_df(self, df):
    #     df.loc[:,'DMI'] = talib.DX(df.loc[:,"high"],df.loc[:,"low"],df.loc[:,"close"],timeperiod=14)
    #     return df.loc[:,'DMI']

    # @classmethod
    # def get_macd_df(self, df):
    #     df.loc[:,'macd(12)'], df.loc[:,'macdsignal(9)'], df.loc[:,'macdhist(26)'] = talib.MACD(df.loc[:,"close"], fastperiod=12, slowperiod=26, signalperiod=9)
    #     df.loc[:,'macd(12)'] = df.loc[:,'macd(12)'].apply(lambda x: round(x, 3))
    #     df.loc[:,'macdsignal(9)']= df.loc[:,'macdsignal(9)'].apply(lambda x: round(x, 3))
    #     df.loc[:,'macdhist(26)'] = df.loc[:,'macdhist(26)'].apply(lambda x: round(x, 3))
    #     return df.loc[:,['macd(12)','macdsignal(9)', 'macdhist(26)']]

    # @classmethod
    # def get_sma_df(self, df):
    #     df.loc[:,'SMA(10)'] = talib.SMA(df.loc[:,"close"],10).apply(lambda x: round(x, 2))
    #     df.loc[:,'SMA(50)'] = talib.SMA(df.loc[:,"close"],50).apply(lambda x: round(x, 2))
    #     return df.loc[:,["close",'SMA(10)', 'SMA(50)']]

    # @classmethod
    # def get_ema_df(self, df):
    #     df.loc[:,'EMA(9)'] = talib.EMA(df.loc[:,"close"], timeperiod = 9).apply(lambda x: round(x, 2))
    #     return df.loc[:,["close",'EMA(9)']]

    # @classmethod
    # def get_adx_df(self, df):
    #     df.loc[:,'ADX'] = talib.ADX(df.loc[:,"high"],df.loc[:,"low"], df.loc[:,"close"], timeperiod=14).apply(lambda x: round(x, 2))
    #     return df.loc[:,'ADX']

    # @classmethod
    # def get_bbands_df(self, df):
    #     df.loc[:,'BBands-U'], df.loc[:,'BBands-M'], df.loc[:,'BBands-L'] = talib.BBANDS(df.loc[:,"close"], timeperiod =20)
    #     df.loc[:,'BBands-U'] = df.loc[:,'BBands-U'].apply(lambda x: round(x, 2))
    #     df.loc[:,'BBands-M'] = df.loc[:,'BBands-M'].apply(lambda x: round(x, 2))
    #     df.loc[:,'BBands-L'] = df.loc[:,'BBands-L'].apply(lambda x: round(x, 2))
    #     return df[["close",'BBands-U','BBands-M','BBands-L']]

    # @classmethod
    # def get_obv_df(self, df):
    #     if ("close" not in df.keys()) or ("volume" not in df.keys()):
    #         return np.nan
    #     df.loc[:,'OBV'] = talib.OBV(df.loc[:,"close"], df.loc[:,"volume"])
    #     return df.loc[:,'OBV']

    # @classmethod
    # def get_atr_df(self, df):
    #     df.loc[:,'ATR'] = talib.ATR(df.loc[:,"high"], df.loc[:,"low"], df.loc[:,"close"], timeperiod=14).apply(lambda x: round(x, 2))
    #     return df.loc[:,'ATR']

    # @classmethod
    # def get_natr_df(self, df):
    #     df.loc[:,'NATR'] = talib.NATR(df.loc[:,"high"], df.loc[:,"low"], df.loc[:,"close"], timeperiod=14).apply(lambda x: round(x, 2))
    #     return df.loc[:,'NATR']

    # @classmethod
    # def get_trange_df(self, df):
    #     df.loc[:,'TRANGE'] = talib.TRANGE(df.loc[:,"high"], df.loc[:,"low"], df.loc[:,"close"]).apply(lambda x: round(x, 2))
    #     return df.loc[:,'TRANGE']

    # @classmethod
    # def get_atr_extreme(self, df):
    #     """
    #     ATR Exterme: which is based on 《Volatility-Based Technical Analysis》
    #     TTI is 'Trading The Invisible'

    #     @return: fasts, slows
    #     """
    #     highs = df.loc[:,"high"]
    #     lows = df.loc[:,"low"]
    #     closes = df.loc[:,"close"]
    #     slowPeriod=30
    #     fastPeriod=3
    #     atr = self.get_atr_df(df)

    #     highsMean = talib.EMA(highs, 5)
    #     lowsMean = talib.EMA(lows, 5)
    #     closesMean = talib.EMA(closes, 5)

    #     atrExtremes = np.where(closes > closesMean,
    #                 ((highs - highsMean)/closes * 100) * (atr/closes * 100),
    #                 ((lows - lowsMean)/closes * 100) * (atr/closes * 100)
    #                 )
    #     fasts = talib.MA(atrExtremes, fastPeriod)
    #     slows = talib.EMA(atrExtremes, slowPeriod)
    #     return fasts, slows, np.std(atrExtremes[-slowPeriod:])

    # @classmethod
    # def get_atr_ratio(self, df):
    #     """
    #     ATR(14)/MA(14)
    #     """
    #     closes = df.loc[:,"close"]

    #     atr = self.get_atr_df(df)
    #     ma = talib.MA(closes, timeperiod=14)

    #     volatility = atr/ma

    #     s = pd.Series(volatility, index=df.index, name='volatility').dropna()
    #     pd.set_option('mode.chained_assignment', None)
    #     return pd.DataFrame({'volatility':round(s,2)})

    @classmethod
    def get_ppsr_df(self, high, low, close,pivotPoint=None):
        try:
            # Aligning the series
            # high,low,close = pktalib.align_series(high, low, close, fill_value=0)
            PSR = None
            if pivotPoint is None:
                return PSR
            PP = pd.Series((high + low + close) / 3)
            result = None
            if pivotPoint != "PP":
                if pivotPoint == "R1":
                    result = pd.Series(2 * PP - low)
                elif pivotPoint == "S1":
                    result = pd.Series(2 * PP - high)
                elif pivotPoint == "R2":
                    result = pd.Series(PP + high - low)
                elif pivotPoint == "S2":
                    result = pd.Series(PP - high + low)
                elif pivotPoint == "R3":
                    result = pd.Series(high + 2 * (PP - low))
                elif pivotPoint == "S3":
                    result = pd.Series(low - 2 * (high - PP))
            psr = {"close":close, 'PP':round(PP,2)}
            if pivotPoint != "PP" and result is not None:
                psr[pivotPoint] = round(result,2)
            with pd.option_context('mode.chained_assignment', None):
                PSR = pd.DataFrame(psr)
        except: # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            pass
        return PSR

    @classmethod
    def CDLMORNINGSTAR(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "morningstar")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDLMORNINGSTAR(open, high, low, close)

    @classmethod
    def CDLCUPANDHANDLE(self, open, high, low, close):
        if len(high) < 8:
            return False
        return (high.iloc[7] < high.iloc[6] and 
                high.iloc[7] < high.iloc[5] and 
                high.iloc[5] < high.iloc[4] and 
                high.iloc[5] < high.iloc[3] and 
                high.iloc[3] > high.iloc[2] and 
                high.iloc[0] > high.iloc[6])

    @classmethod
    def CDLMORNINGDOJISTAR(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "morningdojistar")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDLMORNINGDOJISTAR(open, high, low, close)

    @classmethod
    def CDLEVENINGSTAR(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "eveningstar")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDLEVENINGSTAR(open, high, low, close)

    @classmethod
    def CDLEVENINGDOJISTAR(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "eveningdojistar")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDLEVENINGDOJISTAR(open, high, low, close)

    @classmethod
    def CDLLADDERBOTTOM(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "ladderbottom")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDLLADDERBOTTOM(open, high, low, close)

    @classmethod
    def CDL3LINESTRIKE(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "3linestrike")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDL3LINESTRIKE(open, high, low, close)

    @classmethod
    def CDL3BLACKCROWS(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "3blackcrows")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDL3BLACKCROWS(open, high, low, close)

    @classmethod
    def CDL3INSIDE(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "3inside")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDL3INSIDE(open, high, low, close)

    @classmethod
    def CDL3OUTSIDE(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "3outside")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDL3OUTSIDE(open, high, low, close)

    @classmethod
    def CDL3WHITESOLDIERS(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "3whitesoldiers")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDL3WHITESOLDIERS(open, high, low, close)

    @classmethod
    def CDLHARAMI(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "harami")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDLHARAMI(open, high, low, close)

    @classmethod
    def CDLHARAMICROSS(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "haramicross")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDLHARAMICROSS(open, high, low, close)

    @classmethod
    def CDLMARUBOZU(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "marubozu")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDLMARUBOZU(open, high, low, close)

    @classmethod
    def CDLHANGINGMAN(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "hangingman")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDLHANGINGMAN(open, high, low, close)

    @classmethod
    def CDLHAMMER(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "hammer")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDLHAMMER(open, high, low, close)

    @classmethod
    def CDLINVERTEDHAMMER(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "invertedhammer")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDLINVERTEDHAMMER(open, high, low, close)

    @classmethod
    def CDLSHOOTINGSTAR(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "shootingstar")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDLSHOOTINGSTAR(open, high, low, close)

    @classmethod
    def CDLDRAGONFLYDOJI(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "dragonflydoji")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDLDRAGONFLYDOJI(open, high, low, close)

    @classmethod
    def CDLGRAVESTONEDOJI(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "gravestonedoji")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDLGRAVESTONEDOJI(open, high, low, close)

    @classmethod
    def CDLDOJI(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "doji")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDLDOJI(open, high, low, close)

    @classmethod
    def CDLENGULFING(self, open, high, low, close):
        try:
            # Aligning the series
            # open,high,low,close = pktalib.align_series(open,high, low, close, fill_value=0)
            return talib.cdl_pattern(open, high, low, close, "engulfing")
        except Exception:  # pragma: no cover
            # default_logger().debug(e, exc_info=True)
            return talib.CDLENGULFING(open, high, low, close)

    @classmethod
    def argrelextrema(self, data, comparator, axis=0, order=1, mode="clip"):
        """
        Calculate the relative extrema of `data`.

        Relative extrema are calculated by finding locations where
        ``comparator(data[n], data[n+1:n+order+1])`` is True.

        Parameters
        ----------
        data : ndarray
            Array in which to find the relative extrema.
        comparator : callable
            Function to use to compare two data points.
            Should take two arrays as arguments.
        axis : int, optional
            Axis over which to select from `data`. Default is 0.
        order : int, optional
            How many points on each side to use for the comparison
            to consider ``comparator(n,n+x)`` to be True.
        mode : str, optional
            How the edges of the vector are treated. 'wrap' (wrap around) or
            'clip' (treat overflow as the same as the last (or first) element).
            Default 'clip'. See numpy.take.

        Returns
        -------
        extrema : ndarray
            Boolean array of the same shape as `data` that is True at an extrema,
            False otherwise.

        See also
        --------
        argrelmax, argrelmin

        Examples
        --------
        >>> import numpy as np
        >>> testdata = np.array([1,2,3,2,1])
        >>> _boolrelextrema(testdata, np.greater, axis=0)
        array([False, False,  True, False, False], dtype=bool)

        """
        if (int(order) != order) or (order < 1):
            raise ValueError("Order must be an int >= 1")

        datalen = data.shape[axis]
        locs = np.arange(0, datalen)

        results = np.ones(data.shape, dtype=bool)
        main = data.take(locs, axis=axis, mode=mode)
        for shift in range(1, order + 1):
            plus = data.take(locs + shift, axis=axis, mode=mode)
            minus = data.take(locs - shift, axis=axis, mode=mode)
            results &= comparator(main, plus)
            results &= comparator(main, minus)
            if ~results.any():
                return results
        return np.nonzero(results)
