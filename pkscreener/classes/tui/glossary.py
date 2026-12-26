"""
Tooltips for the short codes in result tables and monitor widgets that are not industry standard: ``BO: 12.5 R: 13``,
``2.5x`` in a volume column, ``Strong Up``, ``NR4``, ``T:▲`` and the column headers ``Ch%``, ``52WkH``, ``RSI/i`` ...

The wording follows ``ImageUtility.getLegendHelpText`` (the legend printed under every report), which is the app's own
definition of these columns. ``entry_at(line, col)`` finds the entry under a character column of a plain-text line.
"""
import re

_D = r"[|\u2502\u2503]"              # cell separators of the result tables / the monitor grid
# (regex, title, text). A rule with a capture group points at that group (the cell value, not its separators).
# The most specific (longest) match under the pointer wins.
_RULES = [
    # ---- column headers
    (r"(?<![\w])Stock(?![\w])", "Stock", "NSE symbol (ticker) of the company. Red means the stock is not in stage two."),
    (r"(?<![\w])LTP(?![\w@])", "LTP", "Last traded price: the latest (or closing) price. Green/red: the price rose/fell since the last session. "
     "(1.5%, 1.3%) beside it are the gains of the last 1, 2 .. sessions."),
    (r"(?<![\w])(?:%Chng|Ch%)(?![\w])", "Ch% / %Chng", "Change in price, in percent, against the previous session's close. Green: rose. Red: fell."),
    (r"(?<![\w])52Wk-?H(?![\w])", "52WkH", "52-week high price. Its colour shows how close the price is to it (red, yellow or green)."),
    (r"(?<![\w])52Wk-?L(?![\w])", "52WkL", "52-week low price. Its colour shows how close the price is to it."),
    (r"(?<![\w])RSI/i(?![\w])", "RSI/i", "Relative Strength Index (14 periods) as daily/intraday. 80/41 means the daily RSI is 80 and the intraday RSI is 41. "
     "Below 30 is oversold, above 80 is overbought."),
    (r"(?<![\w/])RSI(?![\w/])", "RSI", "Relative Strength Index, 14 periods: a momentum gauge. Below 30 is oversold, above 80 is overbought."),
    (r"(?<![\w])(?:volume|Vol)(?![\w])", "Volume (ratio)", "Today's volume (all of the day's trading so far) divided by the average daily volume of the previous 7 sessions: "
     "8.5x means 8.5 times that average. Green: at least your volume ratio (2.5x by default). Red: less. "
     "A value such as P95 is a volume percentile instead (scans run with a percentile)."),
    (r"(?<![\w])MA-Signal(?![\w])", "MA-Signal", "Price trend from 50/200 moving or exponential average strategies. Green is bullish, red is bearish."),
    (r"(?<![\w])Trend\(\d+Prds\)", "Trend", "Direction of the average trendline over the last N sessions, and how steep it is. T:▲ / t:▼ show the 200 / 50 "
     "day moving-average trend; MFI:▲ shows fund ownership went up."),
    (r"(?<![\w])Consol\.", "Consol.", "Consolidation: the price range (high to low, in percent) the stock traded in over the lookback window, 22 sessions by default (Range: x%). A small range means a tight base."),
    (r"(?<![\w])Breakout(?:\(\d+Prds\))?", "Breakout", "BO is the breakout level, the highest close of the lookback window (22 sessions by default) before today; R is the resistance, the highest high. Green BO: the latest close is at or above BO (broken out). Red BO: not yet."),
    (r"(?<![\w])Pattern(?![\w])", "Pattern", "The chart or candlestick pattern the stock is forming, as per the scan you chose."),
    (r"(?<![\w])CCI(?![\w])", "CCI", "Commodity Channel Index: price against its average. Below -100 is oversold, above 100 overbought. "
     "Green when beyond those levels in an up trend."),
    (r"(?<![\w])\d+-Pd(?:-%|-10k)?(?![\w])", "N-Pd", "Backtest result N sessions after the signal: how often the scan was right, or the gain/loss (green/red) "
     "in percent (or the value of 10,000 invested)."),
    (r"(?<![\w])FairValue(?![\w])", "FairValue", "Morningstar fair value of the stock as of the last trading day."),
    (r"(?<![\w])MCapWt%", "MCapWt%", "Market-cap weighted portfolio weight to consider investing."),
    (r"(?<![\w])MFI(?![\w:])", "MFI", "Mutual fund / institutional ownership: top 5 mutual funds and top 5 institutions, as on the last month-end (Morningstar)."),
    # ---- values
    (r"BO:\s*[\d.]+\s*R:\s*[\d.]+", "BO / R", "BO: breakout level, the highest close of the lookback window (22 sessions by default) before today. R: resistance, the highest high of that window. A green BO means the latest close is at or above it (already broken out), red means it is yet to break out. A green R means the close is at or above R too."),
    (r"(?<![\w.])\d+(?:\.\d+)?x(?![\w])", "Volume ratio", "Today's volume is this many times the average daily volume of the previous 7 sessions (2.5x = 2.5 times). "
     "Green: at least your volume ratio (default 2.5x), red: lower."),
    (r"(?:[Tt]|MFI):[\u25b2\u25bc]", "Trend arrows", "T is the 200-day moving-average trend, t the 50-day one, MFI fund ownership: "
     "\u25b2 means up / rising, \u25bc down / falling."),
    (rf"(?:^|{_D})\s*(Strong Up|Weak Up)\s*(?=$|{_D})", "Trend: up", "Strong / Weak Up: the trendline of the last sessions is rising steeply / gently. Demand is higher."),
    (rf"(?:^|{_D})\s*(Strong Down|Weak Down)\s*(?=$|{_D})", "Trend: down", "Strong / Weak Down: the trendline of the last sessions is falling steeply / gently. Demand is lower."),
    (rf"(?:^|{_D})\s*(Sideways)\s*(?=$|{_D})", "Trend: sideways", "Price is moving horizontally: supply and demand are nearly equal."),
    (rf"(?:^|{_D})\s*(Bullish|Bearish|Neutral)\s*(?=$|{_D})", "MA-Signal", "Direction from the moving-average strategies: Bullish (buy bias), Bearish (sell bias), Neutral."),
    (r"Range:\s*[\d.]+%", "Consol. range", "The stock's high-to-low range, in percent, over the lookback window (22 sessions by default)."),
    (r"(?:Buy-|Sell-)?NR\d+", "NRx", "Narrow Range: the candle body (open to close) is the smallest of the last x candles, often followed by a bigger move. Buy- / Sell- says the current candle is moving up / down from it."),
    (r"TTM-SQZ(?:-Buy|-Sell)?", "TTM squeeze", "TTM squeeze (volatility squeeze): TTM-SQZ means the last 3 candles were all in a squeeze. -Buy / -Sell means it has just come out of one, with the close nearer the upper (Buy) or lower (Sell) Bollinger band."),
    (r"VCP\s*\((?:Minervini|BO:[^)]*)\)|VCP(?![\w])", "VCP", "Volatility Contraction Pattern: pullbacks get shallower while volume dries up, before a breakout. "
     "BO is the breakout level, Cons. the successive pullback sizes."),
    (r"Inside Bar\s*\(\d+\)", "Inside bar", "Inside bar: since the candle this many days back, no high, low, open or close has gone outside that candle's range."),
    (r"Lorentzian-(?:Buy|Sell)", "Lorentzian", "Signal of a machine-learning (Lorentzian distance) classifier: Buy or Sell."),
    (r"PSAR-RSI-Rev", "PSAR-RSI-Rev", "Reversal indicated by Parabolic SAR together with RSI."),
    (r"IPO Base\s*\([\d.]+\s*%?\)", "IPO base", "A recent IPO trading in a base around its listing price (the first day's open). The number is how far, in percent, the latest close is from that price; the all-time high must still be within 30% of it."),
    (r"Momentum Gainer", "Momentum Gainer", "Rising momentum: the last 3 candles are all green, and their open, close and volume are each higher than the day before; each day also opened at or above the previous close."),
    (r"Trendline-Support", "Trendline-Support", "The price is buying at a rising trendline support."),
    (r"Supply Drought|Demand Rise", "Supply / Demand", "Candle patterns showing sellers drying up (Supply Drought) or buyers appearing (Demand Rise)."),
    (r"SuperGoldenConf(?:\([^)]*\))?", "Super-Golden Confluence", "Super-Confluence: the 8 EMA crossed above the 21 EMA and the short EMAs crossed above the 200 SMA. The date in brackets is when it was found (day/month)."),
    (r"SilverCrossConf\.?(?:\([^)]*\))?", "Silver-Cross Confluence", "The 8 EMA crossed above both the 21 and 55 EMA and the 21 EMA crossed above the 55 EMA. The date in brackets is when it was found (day/month)."),
    (r"(?:Bull|Bear)Cross-\w+", "MA cross", "BullCross / BearCross: price (or the short average) has crossed above / below that moving average."),
    (r"\w+-(?:Support|Resist)(?![\w])", "MA support / resist", "Price is finding support at / being resisted by that moving average."),
    (r"Reversal-\[[^\]]*\](?:EMA|MA)", "MA reversal", "Price reversed at the listed moving averages (EMA or simple MA)."),
    (r"[\u24b7\u24c1\u24c8]|\((?:B|S)\)\(\d+[MK]?\)", "Deals", "\u24b7 bulk deal, \u24c1 block deal, \u24c8 short deal. (B) bought, (S) sold; (1M) / (1K) is the quantity."),
    (r"\u2b50", "Quality: high", "VCP quality score is good or excellent."),
    (r"\u26a0\ufe0f?", "Quality: acceptable", "VCP quality score is only acceptable."),
    (r"\u274c", "Quality: poor", "VCP quality score is poor."),
    (r"[\u2713\u2717]", "Check", "\u2713 the test passed (the leg tightened enough), \u2717 it failed."),
]
_COMPILED = [(re.compile(rx), title, text) for rx, title, text in _RULES]


def entry_at(plain_line, col):
    """(title, text, (start, end)) of the glossary entry under character column ``col`` of ``plain_line``, or None."""
    best = None
    for rx, title, text in _COMPILED:
        for m in rx.finditer(plain_line):
            start, end = (m.start(1), m.end(1)) if rx.groups else (m.start(), m.end())
            if start <= col < end and (best is None or end - start > best[2][1] - best[2][0]):
                shown = f"{m.group(0)}: " if title == "Volume ratio" else ""
                best = (title, shown + text, (start, end))
    return best
