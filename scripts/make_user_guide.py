"""Build USER_GUIDE.txt - the plain-text guide shipped inside the zipped one-directory builds (and kept in docs/).

    python scripts/make_user_guide.py                      # rewrites docs/USER_GUIDE.txt
    python scripts/make_user_guide.py path/to/USER_GUIDE.txt

The scan list, the index list, the predefined piped scans and the table notations are generated from the
application's own tables (MenuOptions, tui.scandesc, tui.glossary), so the guide cannot drift from the program.
Everything else is the hand-written text below. Plain text on purpose: it opens in Notepad, less, TextEdit.
"""
import os
import re
import sys
import textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
WIDTH = 96

# One plain sentence per scan. They paraphrase the menu text; the exact thresholds (RSI range, volume multiple,
# look-back days ...) are asked when you run the scan or set under  E  (Edit user configuration).
SCAN_NOTES = {
    "0": "Lists every stock of the chosen index with its technical columns and applies no filter. Good for a first look.",
    "1": "Stocks that are close to breaking out of their recent consolidation but have not done so yet.",
    "2": "Stocks that broke out today.",
    "3": "Stocks trading in a narrow price range over the last N days (N is a setting).",
    "4": "Stocks whose volume is the lowest of the last N days: quiet before a possible move (early breakout detection).",
    "5": "Stocks whose RSI is inside the minimum/maximum you type (default 60 to 100).",
    "6": "Reversal signals. A sub-menu lets you pick the kind (moving averages, narrow range, a machine-learning signal ...).",
    "7": "Stocks making a chart pattern. A sub-menu lets you pick it (inside bar, VCP, confluence of averages, TTM squeeze, candlestick patterns ...).",
    "8": "Stocks whose CCI is outside the range you type (default below -150 or above 250).",
    "9": "Stocks trading on high volume: at least N times (default 2.5x) the average of the previous 7 sessions.",
    "10": "Stocks that closed at least 2% up over the last 3 days.",
    "11": "Short-term bullish by the Ichimoku indicator.",
    "12": "Intraday: price and volume breakout on N-minute candles.",
    "13": "Stocks where RSI and MACD are both bullish.",
    "14": "Stocks whose candle today has the narrowest range of the last 4 days (NR4): often followed by a bigger move.",
    "15": "Stocks that broke below their 52-week low today (a sell signal).",
    "16": "Stocks that broke below their 10-day low (a sell signal).",
    "17": "Stocks that broke above their 52-week high today.",
    "18": "Bullish Aroon(14) crossover.",
    "19": "MACD histogram crossing below zero (a sell signal).",
    "20": "Stocks that look bullish for the next trading day.",
    "21": "Stocks popular with mutual funds / institutional investors (FIIs). A sub-menu picks the list.",
    "22": "Shows how a stock has performed over several periods. A sub-menu picks the view.",
    "23": "Stocks that are breaking out right now.",
    "24": "Higher highs, higher lows and higher closes, with the SuperTrend indicator confirming.",
    "25": "Lower highs and lower lows: watch for a reversal.",
    "26": "Stocks with a stock split, bonus or dividend (a corporate action).",
    "27": "ATR cross: the price has crossed its ATR-based level.",
    "28": "Stocks that opened higher than the previous close (bullish higher opens).",
    "29": "Intraday: stocks with a build-up of buy or sell orders (bid/ask).",
    "30": "ATR trailing stops: the Buy/Sell state of an ATR trailing stop, for swing (paper) trading.",
    "31": "High momentum: RSI, MFI and CCI are all strong together.",
    "32": "Intraday breakout / breakdown setups.",
    "33": "Potentially profitable setups. A sub-menu picks the kind.",
    "34": "Bullish anchored VWAP.",
    "35": "Perfect short-sell candidates, for futures.",
    "36": "Probable short-sell candidates, for futures.",
    "37": "Short-sell candidates by the volume average.",
    "38": "Intraday short-sell candidates (Parabolic SAR and volume average).",
    "39": "IPO stocks with a bullish break from their first-day (listing day) level.",
    "40": "Price-action based screening.",
    "41": "Pivot points (support and resistance levels).",
    "42": "The biggest gainers.",
    "43": "The biggest losers.",
    "44": "Strong buy signals: several indicators agree.",
    "45": "Strong sell signals: several indicators agree.",
    "46": "All buy signals, of any strength.",
    "47": "All sell signals, of any strength.",
    "48": "Bullish breakout above the 10-day high.",
    "49": "Stocks approaching a breakout of their 52-week high.",
    "50": "Shows the results of the last scan again, without scanning.",
    "51": "News outlook. A sub-menu picks the view.",
}


def wrap(text, indent=0, first=None):
    pad = " " * indent
    return textwrap.fill(text, width=WIDTH, initial_indent=first if first is not None else pad,
                         subsequent_indent=pad, break_long_words=False)


def heading(title, char="="):
    return f"\n{title}\n{char * len(title)}\n"


HEAD = """PKScreener - command line program (pkscreenercli)  -  USER GUIDE
=================================================================

PKScreener screens the Indian (NSE) stock market with 50+ scans and shows the matching stocks in a table.
This folder is the ready-to-run program: nothing to install, no Python needed. This guide tells you how to
start it, how to run a scan, and what the notation in the results means.

NOT INVESTMENT ADVICE. A scan is a filter, not a recommendation. Results can be late, incomplete or wrong.
You are responsible for your own trades. Read Disclaimer.txt and LICENSE, next to this file.
"""

START = """
Start it - pick your system
---------------------------

Always start it from a terminal (a console window). If you double-click it, the window may close the moment
the program ends, before you can read the results.

WINDOWS 10 / 11
  1. Right-click the downloaded .zip > "Extract All..." (do not run it from inside the zip).
  2. Open the extracted "pkscreenercli" folder. In the address bar type  cmd  and press Enter (or open
     Windows Terminal / PowerShell and go to the folder with  cd).
  3. Run:        pkscreenercli.exe          (PowerShell:  .\\pkscreenercli.exe)
  If Windows SmartScreen says "Windows protected your PC": click "More info" > "Run anyway". The program is
  open source; releases carry a Sigstore signature (see the project's docs/SIGNING.md).
  The first start can take a few seconds while it loads (a small start-up window may be shown meanwhile).
  Windows Terminal gives the best display. The older single-window console is used by default on Windows;
  add  --tui  to try the multi-window screen.

LINUX
  1. Extract:    unzip pkscreenercli_linux_x64_onedir.zip        (arm64 machines: the _arm64_ file)
  2. Go in:      cd pkscreenercli
  3. Make sure it may run:   chmod +x pkscreenercli
  4. Run:        ./pkscreenercli
  Use a terminal at least 80 columns by 24 rows (bigger is better) and a UTF-8 locale.

macOS
  Ready-made macOS builds are not published at the moment. Use the Python package instead (Terminal):
       python3 -m pip install pkscreener
       pkscreener
  If a macOS zip is published later: extract it, open Terminal, then
       cd pkscreenercli
       chmod +x pkscreenercli
       xattr -dr com.apple.quarantine .        (removes the "downloaded from the internet" block)
       ./pkscreenercli
  If macOS still refuses ("cannot be opened because the developer cannot be verified"): System Settings >
  Privacy & Security > "Open Anyway" once, then run it again.

Stop at any time with Ctrl+C. Run the program with  -h  to list every command-line option.
Keep the whole folder together: the program needs the files next to it. To move it, move the folder.
"""

FIRST_SCAN = """
Your first scan, step by step
-----------------------------

The program shows a menu. Type the letter or number of an item and press Enter (or move with the arrow
keys and press Enter). In every sub-menu  M  goes back to the main menu.

  1. Main menu:  X  (Scanners)
  2. Choose the stocks to scan, for example  12  (Nifty - All Stocks)  or  1  (Nifty 50).
  3. Choose the scan, for example  9  (Volume gainers). Some scans ask a question, such as the volume
     multiple; press Enter to accept the default shown.
  4. Wait while it downloads the prices and scans. Progress is shown as it goes.
  5. The matching stocks appear as a table. In the multi-window screen they stay on screen; scroll with
     the mouse wheel or the arrow keys.
  6. Pick another scan, or  Z  to exit.

Typing a whole choice at once is allowed:  X:12:9  means Scanners : Nifty (All Stocks) : Volume gainers.
The same text works on the command line:

       pkscreenercli -o X:12:9 -e         (run it, then exit)

Settings (which days, price limits, volume multiple, saving to Excel ...) are under  E  (Edit user
configuration);  Y  shows what is set now.

Main menu letters
"""

COMMAND_LINE = """
Command-line options you may want
---------------------------------

  -o X:12:9        run this menu choice straight away (same text you would type in the menus, with :)
  -e               exit after the run instead of going back to the menu
  -a Y             answer every question with its default (no waiting for you; handy for repeating scans)
  -i 5m            use 5-minute candles instead of daily ones (1m, 5m, 15m, 1h ...) for intraday scans
  --stocklist A,B  scan only these symbols
  --minprice N / --maxprice N   only stocks between these prices
  -m               market monitor: a live dashboard of intraday scans
  -d               only download the price data
  -l               write a debug log (shown in the Debug window of the multi-window screen)
  --classic        use the single-window console even where the multi-window screen is available
  --tui            Windows only: use the multi-window screen
  -h               help: every option

Example, a piped scan (see below) on all stocks, without questions, then exit:
       pkscreenercli -a Y -e -o "X:12:9:2.5:>|X:0:31:>|X:0:27:"
"""

PIPED_INTRO = """
Piped scans: what they are
--------------------------

A single scan gives a long list. A PIPED scan feeds the result of one scan into the next, so each step
narrows the list - like a sieve with finer and finer meshes. Only the stocks that pass ALL the steps remain.

Example: scan 1 = "volume gainers", scan 2 = "high momentum", scan 3 = "ATR cross". Piped, you see only
stocks with high volume AND high momentum AND an ATR cross.

How it is written:

       X:12:9:2.5:>|X:0:31:>|X:0:27:

  X:12:9:2.5   step 1: Scanners, index 12 (all Nifty stocks), scan 9 (volume gainers), setting 2.5 (x volume)
  >            "pass the result on to the next step"
  |            separates the steps
  X:0:31:      step 2: index 0 means "the stocks coming from the previous step", scan 31 (high momentum)
  X:0:27:      step 3: the same, scan 27 (ATR cross) - the last step, so its stocks are the final result

Run a piped scan from the menu:  P  (Piped Scanners)
  1  Predefined Piped Scanners - ready-made chains (listed below)
  2  Define my custom Piped Scanner - build your own chain
  3  Run Piped Scans Saved So Far
  4  Predefined Piped Scanners for My Watchlist
  5  Profitable & Realistic Scanners
or from the command line, for example  -o P:1:1:12  (predefined chain 1 on index 12).

You will see codes such as  P_1_1_12  in the results: P = piped, 1 = predefined, 1 = which chain
(chain number 1 below), 12 = the stock index. Rest the mouse pointer on such a code in the multi-window
screen and it explains itself.

In the list below the first step always names an index (usually 12, all stocks). A later step written with
index 0 works on the stocks left by the step before it; a few chains write a later step with the index spelled
out (for example X:12:30:1) - read those as the next step of the same chain.

Option  C  (Analyse morning vs close outcomes) compares what a scan showed in the morning with how those
stocks did by the close - a way to see how good a scan or chain has been.
"""

COLOURS = """
Colours and the other notation in the result tables
---------------------------------------------------

Colours carry meaning. The program draws on a black background; keep your terminal dark.

  green     favourable: a rise, a level reached, a condition met
  red       unfavourable: a fall, a level not reached, a condition not met
  yellow /  neutral or caution (flat, close to a threshold)
  orange
  white     a plain value
  Stock name in RED: the stock is not in stage two (its price is below twice its 52-week low and more
            than 25% below its 52-week high). White: it passes that test or has too little history.

Words you will see in the Trend column: Strong Up, Weak Up, Strong Down, Weak Down and Sideways (see below).
Time column: the date and time of the price (LTP) shown in that row. Daily data has no time of day, so such a
candle shows the market close, 15:30.
Deal markers: Ⓑ bulk deal, Ⓛ block deal, Ⓢ short deal, followed by (B) bought or (S) sold and the quantity, for
example (S)(1M) = sold, 1 million.

In the multi-window screen, rest the mouse pointer on (or click) any of the items below to get the same
explanation as a tooltip.
"""


def _scans():
    from pkscreener.classes.MenuOptions import level2_X_MenuDict
    out = [heading("What each scan means (menu  X  third choice)"),
           wrap("The number is what you type. The text after the number is the menu name. Settings that a scan "
                "asks for have a default; Y shows them and E changes them.") + "\n"]
    for key, name in level2_X_MenuDict.items():
        if key in ("M", "Z"):
            continue
        name = re.sub(r"\s+", " ", str(name)).strip()
        out.append(wrap(f"{name}", 2, f"  {key:>2}  "))
        note = SCAN_NOTES.get(key)
        if note:
            out.append(wrap(note, 8))
    return "\n".join(out) + "\n"


def _menus():
    from pkscreener.classes.MenuOptions import INDICES_MAP, level0MenuDict
    out = []
    for key, name in level0MenuDict.items():
        name = re.sub(r"\s+", " ", str(name)).strip()
        if name and name != "~":
            out.append(f"  {key}   {name}")
    out.append(heading("Stocks you can scan (menu X, second choice)", "-"))
    out.append("  0   Only the stock names you type (comma separated)")
    out.append("  W   Your own watchlist")
    for key, name in INDICES_MAP.items():
        if key not in ("M", "Z"):
            out.append(f"  {key:>2}  {name}")
    return "\n".join(out) + "\n"


def _predefined():
    from pkscreener.classes.MenuOptions import PREDEFINED_SCAN_MENU_TEXTS, PREDEFINED_SCAN_MENU_VALUES
    from pkscreener.classes.tui import scandesc
    out = [heading("The predefined piped scans (menu  P > 1)"),
           wrap("Chain number, what it combines, and the exact option text. The names are the scan names "
                "from the list above; 'RSI b/w 0 to 54' on 1-minute candles is an intraday check. Chain 3 "
                "can be run on index 12 as  -o P:1:3:12.") + "\n"]
    for i, (text, value) in enumerate(zip(PREDEFINED_SCAN_MENU_TEXTS, PREDEFINED_SCAN_MENU_VALUES), start=1):
        text = re.sub(r"\s+", " ", text).strip()
        chain = value.split("-o ")[-1].strip().strip("'\"")
        out.append(wrap(text, 8, f"  {i:>2}  "))
        out.append(f"        {chain}")
    return "\n".join(out) + "\n"


def _notations():
    from pkscreener.classes.tui import glossary
    seen, out = set(), [COLOURS]
    for _, title, text in glossary._RULES:
        if title in seen:
            continue
        seen.add(title)
        out.append(wrap(f"{title}: {text}", 6, "  - "))
    return "\n".join(out) + "\n"


def build():
    from pkscreener.classes.MenuOptions import level0MenuDict  # noqa: F401  (fails early when the app cannot be imported)
    parts = [HEAD, START, FIRST_SCAN, _menus(), _scans(), COMMAND_LINE, PIPED_INTRO, _predefined(), _notations(),
             heading("Where to get help"),
             wrap("Project and issues: https://github.com/pkjmesra/PKScreener  -  Telegram channels and the bot are "
                  "listed in the project README. Run with  -l  and attach the log when you report a problem.") + "\n"]
    return "\n".join(p.rstrip("\n") + "\n" for p in parts)


def main(out=None):
    out = out or os.path.join(ROOT, "docs", "USER_GUIDE.txt")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(build())
    return out


if __name__ == "__main__":
    print(main(sys.argv[1] if len(sys.argv) > 1 else None))
