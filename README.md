![Title](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/logos/Logo8_1.png)

# PKScreener (# 1 Stock screener/scanner for NSE India)
| [![MADE-IN-INDIA][MADE-IN-INDIA-badge]][MADE-IN-INDIA] | [![GitHub release (latest by date)][GitHub release (latest by date)-badge]][GitHub release (latest by date)] | [![Downloads][Downloads-badge]][Downloads] | ![latest download][Latest-Downloads-badge]  | [![Docker Pulls][Docker Pulls-badge]][Docker Status] |
| :-------------: | :-----------------: | :-----------------: | :-----------------: | :-----------------: |
| Platforms | [![Windows][Windows-badge]][Windows] | [![Linux(x64)][Linux-badge_x64]][Linux_x64] [![Linux(arm64)][Linux-badge_arm64]][Linux_arm64] | [![Mac OS(x64)][Mac OS-badge_x64]][Mac OS_x64] [![Mac OS(arm64)][Mac OS-badge_arm64]][Mac OS_arm64] | [![Docker Status][Docker Status-badge]][Docker Status] |
| Package / Docs | [![Documentation][Documentation-badge]][Documentation] [![OpenSSF Best Practices][OpenSSF-Badge]][OpenSSF-pkscreener]  | [![PyPI][pypi-badge]][pypi] | [![is wheel][wheel-badge]][pypi] | ![github license][github-license] |
| Tests/Code-Quality | [![CodeFactor][Codefactor-badge]][Codefactor] | [![Coverage](https://coveralls.io/repos/github/pkjmesra/PKScreener/badge.svg?branch=main)](https://coveralls.io/github/pkjmesra/PKScreener?branch=main) | [![codecov][codecov-badge]][codecov] | [![After Market][After Market-badge]][After Market] |

## 🚀 What is PKScreener?

**PKScreener is India's #1 open-source stock screening and analysis platform for NSE traders and investors.**

### ✨ Key Features at a Glance

| 🎯 **Smart Scanning** | 📊 **Technical Analysis** | 🤖 **AI-Powered** | 📱 **Telegram Integration** |
|:------------------:|:---------------------:|:---------------:|:------------------------:|
| 40+ built-in scanners | RSI, MACD, CCI, ATR | Nifty prediction | Real-time alerts |
| VCP (Mark Minervini) | Chart pattern detection | ML-based signals | On-demand bot |
| Custom piped scanners | Volume analysis | Trend forecasting | Scheduled scans |

### 💹 Trading Signals & Analysis

| **Buy Signals** | **Sell Signals** | **Momentum** | **Patterns** |
|:---------------:|:----------------:|:------------:|:------------:|
| Bullish crossovers | Bearish divergence | High RSI/MFI/CCI | Head & Shoulders |
| Breakout detection | Death crossover | Volume breakouts | Double Top/Bottom |
| Support bounces | 52-week lows | Momentum gainers | Cup & Handle |
| Golden cross | Trend reversal | ATR expansion | Inside Bar |

### 📈 Comprehensive Market Coverage

| Telegram Alerts | Nifty AI Prediction | Scheduling Cron Jobs | On-Demand Telegram Bot | Backtesting / Growth of 10k|
| :-------------: | :-----------------: | :------------------: | :--------------------: | :-----------: |
| Nifty screening | Volume scanners | Breakout detection | Consolidating stocks | Reversal Signals |
| Chart Patterns | CCI scanners | 2% scanners | Short-term bulls | NR4 / NR7 | Daily Releases |
| Fair Value | Mutual funds, FII data | TTM Squeeze | Golden Crossover | Death Crossover|
| RSI screening | MACD scanners | IPO Stocks | Momentum Gainers | Watchlist screening |
| Stock Performance | 52Wk-H/L Breakouts | 10 days low breakouts | Aroon Crossover | Next Day Bullish Stocks|
| Today's Breakouts | Breaking out now | Popular stocks by Mutual Funds / FIIs | Higher Highs | Lower Lows|
| F&O Stocks screening | Live 5-EMA Index Scan | Logging | Telegram Channel | Early Breakouts |
| ATR Cross | ATR Trailing Stops | Intraday Bid/Ask Build-up | Quick Backtest | Morning vs Day-close profit analysis |
| Multiple period/duration support | Daily OHLCV | Intraday OHLCV | Auomated Software Updates| NASDAQ Index Support |
| Nifty 50 | Nifty Next 50 | Nifty 100 | Nifty 200| Nifty 500 |
| Nifty Smallcap 50 | Nifty Smallcap 250 | Nifty Midcap 50 | Nifty Midcap 100| Nifty Midcap 150 |
| Nifty All 2000 | Nifty Newly Listed (IPOs in last 2 Year) | Nifty F&O Stocks | View Stock Performance| High Momentum(RSI,MFI,CCI) |
| Intraday Monitor | Scanner pinning | Stock list Pinning | VCP (Volatility Contraction Pattern)| VCP  (Mark Minervini) |
| Moving Average Signals | Candle-stick Patterns | Trendline Support Stocks | Bullish/Bearish Inside Bar | Volume Spread Analysis |
| Narrow Range (NRx) Reversal | Lorentzian Classifier | PSAR and RSI reversal | Rising RSI | RSI MA Reversal |
| Upcoming CA stocks | High Dividend Stocks | Fair Value Buy Opportunities | Shareholding by number of Mutual Funds/FIIs | Bullish for next day |

### 🏆 Why Choose PKScreener?

- **🆓 100% Free & Open Source** - No subscription fees for free tier, no hidden costs. High value in subscription tiers and real-time alerts for strong buy-sell signals.
- **🇮🇳 Made in India** - Focused on NSE/BSE workflows, with selected NASDAQ index support
- **⚡ Real-time Analysis** - Get live market data and instant alerts
- **📱 Multi-platform** - Works on Windows, macOS, Linux, and Docker
- **🤖 Telegram Bot** - Get alerts on your phone anytime, anywhere
- **📈 Backtesting** - Validate strategies with historical data
- **🔧 Highly Customizable** - Configure everything to match your trading style

### A Python-based stock screener for NSE, India.

**pkscreener** is an advanced stock screener to find potential breakout stocks from NSE and tell it's possible breakout values. It also helps to find the stocks which are consolidating and may breakout, or the particular chart patterns that you're looking specifically to make your decisions.
pkscreener is totally customizable and it can screen stocks with the settings that you have provided.

### How the projects fit together

PKScreener is the user-facing application in a set of separately published Python projects:

```text
Trader / Telegram command
          |
          v
PKScreener: CLI menus, scanners, results, backtests and bot handlers
   |                  |                       |
   v                  v                       v
PKDevTools        PKNSETools               PKBrokers
shared runtime    NSE/NASDAQ data tools    Kite Connect, ticks and candles
and data provider                         (also integrated by PKDevTools)
```

| Project | Role in the application |
|---|---|
| [PKDevTools](https://github.com/pkjmesra/pkdevtools) | Shared logging, configuration/environment access, date and market-hours utilities, HTTP/cache helpers, Telegram/GitHub integration, and the `PKDataProvider` used by the screener. Its provider can read broker real-time candles when PKBrokers is available, then use local or remote cached data. |
| [PKNSETools](https://github.com/pkjmesra/pknsetools) | NSE index constituents and market/data helpers, the direct NSE API wrapper, company and intraday data modules, Morningstar-derived data, and selected NASDAQ index support. PKScreener calls these modules for data and market features. |
| [PKBrokers](https://github.com/pkjmesra/PKBrokers) | Zerodha Kite authentication, instruments, WebSocket ticks, candle aggregation/storage, and historical data. It also provides the standalone `pkkite` command and optional real-time data used through PKDevTools. |

These are separate repositories and PyPI packages, not Git submodules. A normal PKScreener install gets the published dependencies from `requirements.txt`; developers can check out the sibling repositories to work on their integration.

You can get daily scan results/alerts at scheduled times by subscribing to the following Telegram channel:
|    Purpose     |                                                                                                                   Description/link                                                                                                                    | QR Code                                                                                                                                          |
| :------------: | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------: | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| Alerts Channel | https://t.me/PKScreener > You wil receive all the major alerts on this telegram channel. These alerts are sent for all major strategy scans daily around 9:30am-10:15am and then around 4pm. You will also receive the next day's market predictions. | <img src="https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/Telegram_Channel_Prod.jpg" alt="Telegram Channel" width="500"/> |
| Discussion Channel | https://t.me/PKScreeners > You can discuss with other traders and community members. | <img src="https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/PKScreeners_Group.jpg" alt="Telegram Discussion Channel" width="500"/> |

![telegram](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/telegram.png)

## Receiving Scheduled Scan results
If you would like to receive the scan results, please join the telegram channel and group above. 
You may receive the following scan results:
1. [![1. Next day Nifty/Market AI prediction](https://github.com/pkjmesra/PKScreener/actions/workflows/w4-workflow-prod-scans_1.yml/badge.svg)](https://github.com/pkjmesra/PKScreener/actions/workflows/w4-workflow-prod-scans_1.yml) by 4pm IST, Monday - Friday
2. For all Nifty stocks at/by 9:45-10:15am and by 4pm IST, Monday - Friday

   * Certain selected but configurable alerts for specific scan types

### Subscribed scan alerts (bot)
- While the market is open the bot keeps a separate alert-monitor process running for every scan someone subscribed to. A watchdog checks it every minute, restarts it if it died and stops it after the close, so a subscription made before the open starts alerting at the open even if the bot was started much earlier. Its output goes to `subscription_monitor.log` in the user data directory, not the bot console.
- The first alert of the day lists the stocks that match; after that only stocks that newly appear are sent. The already-alerted stocks are kept in `alerted_stocks_<date>.json` (user data directory), so a restarted monitor does not repeat them. That file is local: if the whole bot moves to a new machine mid-day, the first alert there can repeat the list.
- At the open every subscribed user gets one message listing the alerts they have today (once per user per day, also across bot restarts; tracked in the `opennotices` table with a local file as fallback). Users who subscribe during market hours are not sent it.
- A manual scan of a scan you already get alerts for says so instead of offering the plans again.

## Receiving On-Demand Scan results
Open [@nse_pkscreener_bot](https://t.me/nse_pkscreener_bot) in Telegram and send `/start` to open the interactive menu. Choose a scan category, index/universe, and scan option; send `/help` to see the commands currently available to the bot. Hosted bot availability and scan access can depend on the service and its configured subscriptions.

You can also run `pkscreenerbot` locally or use the `pkbot` console entry point after installing the package. A self-hosted bot needs your own Telegram bot token and chat configuration; see [Creating your own Telegram channel](#creating-your-own-telegram-channel-to-receive-your-own-alerts) for the local environment-file setup.

![bot](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/bot.gif)

## Scanners

Screening options to choose from:

```
     X > Scanners
     M > Monitor Intraday
     S > Strategies
     B > Backtests
     G > Growth of 10k
     C > Analyse morning vs close outcomes

     P > Piped Scanners

     T > Toggle between long-term (Default) [Current (1y, 1d)] and Intraday user configuration


     D > Download Daily OHLC Data for the Past Year
     I > Download Intraday OHLC Data for the Last Trading Day

     E > Edit user configuration
     Y > View your user configuration

     U > Check for software update

     L > Collect Logs for Debugging
     H > Help / About Developer
```

Multiple Indices to choose from:

```
     W > Screen stocks from my own Watchlist
     N > Nifty Prediction using Artifical Intelligence (Use for Gap-Up/Gap-Down/BTST/STBT)
     E > Live Index Scan : 5 EMA for Intraday

     S > Sectoral Indices

     0 > Screen stocks by the stock names
     1 > Nifty 50          	2 > Nifty Next 50     	3 > Nifty 100         
     4 > Nifty 200         	5 > Nifty 500         	6 > Nifty Smallcap 50 
     7 > Nifty Smallcap 100	8 > Nifty Smallcap 250	9 > Nifty Midcap 50   
    10 > Nifty Midcap 100	11 > Nifty Midcap 150 	12 > Nifty (All Stocks)
    13 > Newly Listed (IPOs in last 2 Year)           	14 > F&O Stocks Only

     15 > NASDAQ

```

> **Nifty prediction data (`X:N:`)**: the prediction reads the `NIFTY 50` index entry from the stock-data pickle. The data-download job (`-d`) now writes that entry into the daily pickle. If a pickle lacks it, the app falls back to `fetchLatestNiftyDaily()`, then `^NSEI` through the fetcher, then yfinance `^NSEI`.

> **Global context for `X:N:`** ([MarketContext.py](pkscreener/classes/MarketContext.py)): next to the AI prediction, the reply shows a rule-based *global context* and *gap outlook* built from S&P 500, Nasdaq, Brent crude, USD/INR, US 10Y yield, India VIX, gold and a market-headline tone (India VIX comes from the PKBrokers ticks feed with yfinance as fallback; the rest via yfinance / Google News RSS). These are heuristics, not backtested and not investment advice; they never change the AI model's output, and any source that fails is simply omitted. Results are cached per day in `results/Data/market_context_<YYYYMMDD>.json` (6h TTL after market hours, 15 min while NSE is trading), which the workflows already restore/save with the stock-data cache.

> **Telegram card for `X:N:`** ([NiftyPredictionCard.py](pkscreener/classes/NiftyPredictionCard.py)): the bot sends the result as an HTML message using only Telegram-supported tags. The model direction and confidence bar come first, then the global context with a bearish-to-bullish gauge, gap outlook and one emoji-coded line per factor (🟢 positive / 🟡 neutral / 🔴 negative tilt, with ▲/▼ and the % change), expandable headlines, and a note when the model and the cues disagree. Telegram has no CSS colours, so emoji carry the colour. All external text is HTML-escaped, and the message is kept under the transport's size budget; if the card cannot be built, the plain-text message is sent instead.

> **Bot response styling** ([TelegramUI.py](pkscreener/classes/TelegramUI.py)): every user-facing bot response (`/start`, `/help`, `/otp`, `/check`, the scanner menus, scan-request confirmations, premium-required notices, backtest links, alert-subscription prompts, the goodbye and error messages, and "no results" notices) is built by one shared module as a Telegram HTML card: bold titled header, dividers, an icon per kind of line, and tappable commands (kept as plain text so Telegram still links them). All dynamic values are HTML-escaped, long command lists are trimmed instead of cut mid-tag, and `sanitiseTexts` never leaves a broken tag. The alert-subscription notices (reversal/refund, plan lapsed/renewed/expired, market-open, already-subscribed, renew choice) and the owner housekeeping screens use the same cards. The `/y` and `/h` dumps are sent as titled `<pre>` cards split by *encoded* length (PKDevTools truncates the URL-encoded text at 4096). Scan result captions (max 1024 chars) show the scan title once, a short stats line such as `🔎 6 stocks · ⏱ 2s · 🕒 14s queue`, the sample table in `<pre>`, and always keep the links to @nse_pkscreener_bot, Disclaimer and TOS; the optional "open attachments / share" hint and then extra table rows are dropped first when space is short. Attachments (Kite basket, news, results spreadsheet, backtest, corporate actions) carry short captions that do not repeat the scan title. Valid entities such as `&amp;` are preserved (`legacy_amp` replaces only a bare `&`). Not converted: the not-yet-live class-based `TelegramNotifier`/`MenuManager` path and admin-channel notices.


Followin scanners are already implemented. 
```
     0 > Full Screening (Shows Technical Parameters without any criterion)
     1 > Probable Breakouts/Breakdowns   	2 > Today's Breakouts/Breakdowns
     3 > Consolidating stocks            	4 > Lowest Volume in last N-days (Early Breakout Detection)
     5 > RSI screening                   	6 > Reversal Signals
     7 > Stocks making Chart Patterns    	8 > CCI outside of the given range
     9 > Volume gainers                  	10 > Closing at least 2% up since last 3 days
    11 > Short term bullish (Ichimoku)  	12 > N-Minute Price & Volume breakout(Intraday)
    13 > Bullish RSI & MACD             	14 > NR4 Daily Today
    15 > 52 week low breakout(today)(Sell)	16 > 10 days low breakout(Sell)
    17 > 52 week high breakout(today)     	18 > Bullish Aroon(14) Crossover
    19 > MACD Histogram x below 0 (Sell) 	20 > Bullish for next day
    21 > MF/FIIs Popular Stocks         	22 > View Stock Performance         
    23 > Breaking out now               	24 > Higher Highs,Lows & Close (SuperTrend)
    25 > Lower Highs,Lows (Watch for Rev.)	26 > Stocks with stock-split/bonus/dividends
    27 > ATR Cross                      	28 > Bullish Higher Opens           
    29 > Intraday Bid/Ask Build-up      	30 > ATR Trailing Stops(Swing Paper Trading)
    31 > High Momentum(RSI,MFI,CCI)     	32 > Intraday Breakout/Breakdown setup     
    33 > Potential Profitable setups

     42 > Show Last Screened Results   
           	
```
## Running Piped Scanners

https://github.com/pkjmesra/PKScreener/assets/1358101/9e579371-1035-400a-9f65-139d8407f6c7

Predefined piped scanners (`P:`) run as a child PKScreener. If you started without `-a`, the child waits for you at
"Press Enter to Continue" and at the results menu; with `-a Y` (or from the bot / a monitor) it uses the default answers.

## Running Intraday analysis of Piped Scanners

https://github.com/user-attachments/assets/5f6e2774-a8e5-4a99-9f7c-aa5850f9707d


Multiple pre-defined piped scanners

```
     1 > Volume Scanners | High Momentum | Breaking Out Now | ATR Cross     	2 > Volume Scanners | High Momentum | ATR Cross
     3 > Volume Scanners | High Momentum                                    	4 > Volume Scanners | ATR Cross
     5 > Volume Scanners | High Bid/Ask Build Up                            	6 > Volume Scanners | ATR Cross | ATR Trailing Stops
     7 > Volume Scanners | ATR Trailing Stops                               	8 > High Momentum | ATR Cross
     9 > High Momentum | ATR Trailing Stop                                  	10 > ATR Cross | ATR Trailing Stop
    11 > TTM Sqeeze Buy | Intraday RSI b/w 0 to 54                          	12 > Volume Scanners | High Momentum | Breaking Out Now | ATR Cross | Intraday RSI b/w 0 to 54
    13 > Volume Scanners | ATR Cross | Intraday RSI b/w 0 to 54             	14 > VCP (Mark Minervini) | Chart Patterns | MA Support
    15 > VCP | Chart Patterns | MA Support                                  	16 > Already Breaking out | VCP (Minervini) | Chart Patterns | MA Support
    17 > ATR Trailing Stops | VCP (Minervini)                               	18 > VCP | ATR Trailing Stops
    19 > Nifty 50,Nifty Bank | VCP | ATR Trailing Stops                     	20 > Volume Scanners | High Momentum | Breaking Out Now | ATR Cross | VCP | ATR Trailing Stops
    21 > BullCross-MA | Fair Value Buy Opportunities                    

```

### How the morning-vs-close analysis (`C:12:...` / `--runintradayanalysis`) works

For each stock the scan selects, the analysis rebuilds the daily candle as it looked at the alert time
(`morninganalysiscandlenumber` 1-minute candles from market open, 15 by default => 9:15-9:29) and compares it with
what actually happened afterwards, using `intraday_stock_data_<date>.pkl` and `stock_data_<date>.pkl`:

- `LTP@Alert` is the close of the last morning candle; `EoDLTP` is the close of the day.
- `DayHigh`/`DayHighTime` are taken only from candles *after* the morning window, so pre-alert prices never count as an outcome.
- `SqrOff*` is the best hindsight exit: the day high when it is above the EoD price, otherwise the EoD price. It is an upper bound, not a tradable result; use `EoDDiff`/`EoDReturnPct` for the realistic outcome.
- Options are case-insensitive (`c:12:9:` and `C:12:9:` behave the same).

While the analysis runs, the morning-simulated candles are written over `results/Data/stock_data_<date>.pkl` after a
byte-for-byte baseline (`stock_data_<date>.pkl.premorningsim`) is taken. The real file is restored when the analysis ends,
whether it succeeds, finds nothing or fails; if a run is killed, the next run restores it before doing anything else.
If you ever see a `.premorningsim` file next to the daily pkl, it means a run was interrupted and will be repaired automatically.

### Final cross-scan summary

When every predefined scan has been analysed, the run ends with "Overall Summary of (correctness of) Strategy Prediction
Positive outcomes": one row per scan, best end-of-day performer first, with `Scan Name`, `Pattern` (the scan id, e.g. `P_1_36`), `Stocks`, `Basket Value@Alert`,
`Basket Value@EOD`, `EoDDiff`, `EoD %`, `Basket Value@DayHigh`, `DayHighDiff`, `DayHigh %` and `SqrOffDiff` (the same
columns as each scan's own analysis). Scans that found no stocks stay listed with `Stocks = 0` and blank values, so the
run can be audited. Each scan's BASKET row is stamped with the scan id (`P_1_<n>`) when the scan finishes; previously a
blank id made all scans collapse into a single summary row.

If Morningstar (fair value / MF-FII ownership) is unreachable, those look-ups are skipped for 5 minutes after the first
failure instead of retrying per stock (which stalled the run for minutes and flooded the log with tracebacks).

### Running the unit tests

`pytest` is configured by `pytest.ini` (30 s hard timeout per test) and `test/conftest.py`, which blocks all non-local
network access and caps `time.sleep` for every test. A unit test that needs HTTP/Telegram/Morningstar/yfinance must mock
it; set `PK_TEST_ALLOW_NETWORK=1` only when deliberately debugging against live services. Tests that only call code to
raise coverage without asserting behaviour are not accepted.

Test guidelines: keep only tests that assert a feature's behaviour; mock every network/database dependency; a test that
takes more than 2-3 seconds is discarded or rewritten with mocks, so the whole suite runs in a couple of minutes.
Tests that need the native TA-Lib library are skipped (not failed) on machines where it is not installed.

## How to use on your own local Windows/Linux/Macbook laptop?

# Using docker, running within docker container
* Download and install docker desktop: https://docs.docker.com/get-docker/
* After installation, launch/run docker desktop and if it asks, login using your docker credentials.
* Launch any command line (for example, cmd on windows or terminal on Mac) and type 
```
docker pull pkjmesra/pkscreener:latest
```
Then type 
```
docker run -it pkjmesra/pkscreener:latest
```
The option `-i` will open the `pkscreener` in interactive mode within docker. `-t` will allocate a pseudo terminal for you so you can begin to use `pkscreener`

# Special notes on vulnerabilities shown in the docker image/container
Please keep in mind that only because the container/image shows a vulnerability, it does not mean that it exists in this particular image.
1. If you see a critical vulnerability being shown for git, it's ONLY IF we use git with v2.13 or below AND we use git submodule. In case of PKScreener, both are false. We use git >= 2.45 and we DO NOT use git submodules. See https://nvd.nist.gov/vuln/detail/CVE-2024-32002
2. If you see high severity vulnerability for pip, it's ONLY IF we use a private indexed repository. In our case, we only use PyPi - a public python library repository. See https://nvd.nist.gov/vuln/detail/CVE-2018-20225.
3. If you see high severity vulnerability for usage of library Pillow, it's ONLY IF we try to generate an image containing text that can uncontrollably lengthy. In PKScreener, the image is NEVER generated locally on your laptop or docker container. It is generated only when running in telegram-bot for morning/afternoon analysis alerts. Additionally, there are checks to ensure we never go beyond the maximum size of the number of columns in the analysis tables. To conclude, the image generation module never gets activated on docker/locally on your laptop. See https://nvd.nist.gov/vuln/detail/CVE-2023-44271

The story is similar for other low severity vulnerabilities that docker might show. If you're genuinely concerned, you can search with the respective CVE # in the NIST database to understand more or create an issue https://github.com/pkjmesra/PKScreener/issues . We keep reviewing all vulnerabilties regularly and fix those immediately if at all they are likely to impact us or our users.

# Installing the latest version from PyPi.
* Go ahead and install using `pip install pkscreener`. The releases page also has the latest wheels for multiple platforms.
* This should install all of the major dependencies, except maybe, TA-Lib.
* This app can still run without TA-Lib, but if you need to install TA-Lib for technical indicators (which otherwise is used from `pandas_ta_classic` in the absence of TA-Lib), you can do this: Head to `.github/dependencies/` under this repo. Download the respective TA-Lib file/whl file and install either from the .whl file or from source. Check out any of the workflow files for steps to install TA-Lib.

For example:

For `Windows`: See https://github.com/pkjmesra/PKScreener/blob/c1e94ba3137915cb781161fa2d5fb69129940fd3/.github/workflows/w1-workflow-build-matrix.yml#L91-L101 

For `Mac`: Run `brew install ta-lib` assuming you have homebrew installed.

For `Ubuntu/Linux`: See https://github.com/pkjmesra/PKScreener/blob/main/.github/workflows/w1-workflow-build-matrix.yml#L121-L132

* Now launch your favorite command line CLI and issue `pkscreener`. This will launch the pkscreener executable.

# Building from source repo
Use Python 3.12, which is the version targeted by the current dependency set and release workflows.

```bash
git clone https://github.com/pkjmesra/PKScreener.git
cd PKScreener
python3.12 -m venv .venv
source .venv/bin/activate              # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python pkscreener/pkscreenercli.py
```

To develop against local checkouts of all four projects, install the main requirements first, then link the sibling repositories without resolving their published dependency versions over the checked-out code:

```bash
python -m pip install --no-deps -e ../pkdevtools
python -m pip install --no-deps -e ../pknsetools/pknsetools
python -m pip install --no-deps -e ../PKBrokers
```

The paths above assume the repositories are siblings under the same `codes` directory. The regular CLI runs without Kite or Telegram credentials. Broker features and a personal Telegram bot need their respective credentials; keep credentials in a local environment file and never commit them. TA-Lib is optional for some indicators; consult the OS-specific build workflow before installing it. For the installed console command use `pkscreener`; `python pkscreener/pkscreenercli.py -h` lists CLI options.

# Running the executables
* Download the suitable file according to your OS.
* Linux & Mac users should make sure that the `pkscreenercli_x64.bin or pkscreenercli_x64.run` is having `execute` permission. (`chmod +x pkscreenercli_x64.run`)

* **Run** the file. Following window will appear.


* **Configure** the parameters as per your requirement using `Option > E`.

![config](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/config.png)

* **Scanner Menus** the scanner menus for each level/sub-level
  ![menulevel1](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/menu.png)
  ![menulevel2](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/menu_level2.png)
  ![menulevel3](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/menu_level3.png)


* Following are the screenshots of screening and output results.

![screening](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/screening.png)

Results :

![results](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/results.png)

It also shows you how the chosen scan option has fared in the past. 1-Pd, 2-Pd means 1 day, 2 days from the date of scan in the past when those stocks came into the results of the chosen scan option.

![results](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/result_analysis.png)
* Once done, you can also save the results in an excel file.

## Growth of 10k

You can see the performance of your stocks and/or at portfolio level using "Growth of 10k".

![G10k](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/G10k.png)

It also summarises the Growth of 10k at portfolio level for the last quarter so that you know which filters worked best in the past:

![G10k_Sum](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/G10k_Sum.png)

## Backtests
You can now use the *Backtests* menu to backtest any of the selected strategies. See https://pkjmesra.github.io/PKScreener/BacktestReports.html

![backtest](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/backtest.png)

* Once done, you can also view the output html file saved at the same location from where you launched the app.

## Scanning as a scheduled job once or at regular intervals
* Running it once with pre-defined inputs
  You can also run it as a one time job in any scheduler with pre-defined options. For example `./pkscreenercli.py -a Y -o X:12:10 -e` (or `pkscreenercli.exe -a Y -o X:12:10 -e` if you're executing with the exe) will run the scanner for all Nifty stocks and find all stocks matching CCI filter, save the results in xlsx file and exit. `./pkscreenercli.py -a Y -o X:12:9:2.5 -e` will run the scanner (menu option `X`) for all Nifty stocks (menu option `12`) to find volume gainers (menu option `9`) with at least the volume multiplier of 2.5 (input variable `2.5`), save the results in xlsx file and exit (menu option `-e`). Passing in the `-p` option for example `pkscreenercli.py -a Y -p -o X:12:6:1 -e` will also silence all command line prints/outputs and just run silently for the given options, save results and exit. Try and see all options with `./pkscreenercli.py -h`.

* Running it at regular intervals
  If you want to runn it at regular intervals, you can just pass the interval in `-c` command line option. For example, `./pkscreenercli.py -a Y -o X:12:6:1 -c 180` will run it every `180` seconds with console outputs also being printed. If you'd just like it to run as a cron job without console outputs, you may also pass the `-p` parameter. For example, `./pkscreenercli.py -a Y -p -o X:12:6:1 -c 180`

## Understanding the Result Table:

The Result table contains a lot of different parameters which can be pretty overwhelming to the new users, so here's the description and significance of each parameter.

| Sr  |       Parameter       | Description                                                                                                                                                                                                                  | Example                                                                                  |
| :-: | :-------------------: | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------- |
|  1  |       **Stock**       | This is a NSE scrip symbol. If your OS/Terminal supports unicode, You can directly open **[TradingView](https://in.tradingview.com/)** charts by pressing `Ctrl+Click` on the stock name.                                    | [TATAMOTORS](https://in.tradingview.com/chart?symbol=NSE%3ATATAMOTORS)                   |
|  2  |   **Consolidating**   | It gives the price range in which stock is trading since last `N` days. `N` is configurable and can be modified by executing `Edit User Configuration` option.                                                               | If stock is trading between price 100-120 in last 30 days, Output will be `Range:20.0 %` |
|  3  | **Breakout (N Days)** | This is pure magic! The `BO` is Breakout level in last N days while `R` is the next resistance level if available. Investor should consider both BO & R level to decide entry/exits in their trades.                         | `B:302, R:313`(Breakout level is 100 & Next resistance is 102)                           |
|  4  |        **LTP**        | LTP is the Last Traded Price of an asset traded on NSE.                                                                                                                                                                      | `298.7` (Stock is trading at this price)                                                 |
|  5  |      **Volume**       | Volume shows the relative volume of the recent candle with respect to 20 period MA of Volume. It could be `Unknown` for newly listed stocks.                                                                                 | if 20MA(Volume) is 1M and todays Volume is 2.8M, then `Volume = 2.8x`                    |
|  6  |     **MA-Signal**     | It describes the price trend of an asset by analysing various 50-200 MA/EMA crossover strategies.                                                                                                                            | `200MA-Support`,`BullCross-50MA` etc                                                     |
|  7  |        **RSI**        | For the momentum traders, it describes 14-period RSI for quick decision making about their trading plans                                                                                                                     | `0 to 100`                                                                               |
|  8  |       **Trend**       | By using advance algorithms, the average trendlines are computed for `N` days and their strenght is displayed depending on steepness of trendlines. (This does NOT show any trendline on chart, it is calculated internally) | `Strong Up`, `Weak Down` etc.                                                            |
|  9  |      **Pattern**      | If the chart or the candle itself forming any important pattern in the recent timeframe or as per the selected screening option, various important patterns will be indicated here.                                          | `Momentum Gainer`, `Inside Bar (N)`,`Bullish Engulfing` etc.                             |

## Hack it your way:
Feel free to Edit the parameters in the `pkscreener.ini` file which will be generated by the application.

The time (IST, `HH:MM`, 24h) at which the Telegram bot triggers the production scans workflow (`w7-workflow-prod-scans-trigger.yml`) is set by `prodScansTriggerTime` under `[config]` (default `09:27`). Invalid or missing values fall back to `09:27`. Restart the bot after changing it.
```
[config]
period = 1y
daystolookback = 22
duration = 1d
minprice = 20.0
maxprice = 50000.0
volumeratio = 2.5
consolidationpercentage = 10.0
shuffle = y
cachestockdata = y
onlystagetwostocks = y
useema = n
showunknowntrends = y
logsenabled = n
generaltimeout = 2.0
longtimeout = 4.0
maxnetworkretrycount = 10
backtestperiod = 60
minimumvolume = 10000
```
Try to tweak this parameters as per your trading styles. For example, If you're comfortable with weekly charts, make `duration=5d` and so on. For intraday, you can set `period=1d and duration=5m` if you would like to calculate with 5minute candles. Set the duration to `15m` or whatever value you desire, but keep the period to `1d`. This tool, however, works best for short/mid term instead of intraday, but some scans like momentum/volume/NR4 etc can be used for screening stocks for intraday as well. You can use the toggle menu option `T` to toggle between long term and intraday config before you begin the scanners.

## Creating your own Telegram channel to receive your own alerts:
You can create your own telegram channel to receive alerts wherenevr you run it locally on your laptop either from a command line interface console or run it as a scheduler. Simply, go ahead and
1. Create a bot for yourself, then a channel and get their IDs. Follow the steps in https://medium.com/codex/using-python-to-send-telegram-messages-in-3-simple-steps-419a8b5e5e2 and https://www.siteguarding.com/en/how-to-get-telegram-bot-api-token
2. After you have created the bot using `botFather` and have received/verified your bot id/token and channel ID using `get id bot`, simply go to `pkscreener` folder in the source code directory and create a `.env.dev` file with the following (If you are instead using the .exe or .bin or .run file from release, just create this file in the same folder where the executable (.exe or .bin or .run) is placed.)
```
CHAT_ID=Your_Channel_Id_Here_Without_A_Hyphen_or_Minus_Sign
TOKEN=Your_Bot_Token_Here
chat_idADMIN=Your_Own_ID_Here
```
3. From now on, you will begin to receive your own alerts on your telegram channel.
   ![alerts](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/alerts.png)

## Troubleshooting and Logs:
If you are having issues running the program, you can just launch a command line interface (On windows> Start > Run > cmd) and then launch PKScreener with a command line option of `-l`. For example, `python pkscreenercli.py -l`. This will show you the path where the program will save all the log outputs from this run. Copy that path and go ahead and run the application. Altenatively, you can just go ahead and modify the `logsEnabled` value to `y`, save & close it and then run `python pkscreenercli.py`.

After you have finished the run, go to that copied path, zip the contents of the file `pkscreener-logs.txt` and create an issue at https://github.com/pkjmesra/PKScreener/issues. Please do not forget to attach the log files in the issue.

## Performance diagnostics:
Phase timing is silent by default. Run with `-l` and `PKSCREENER_PHASE_TIMING=1` to write debug logs, where each major phase of a scan logs one line like
`PHASE_TIMING loadStockData took 6.10s (t+18.40s)` (`t+` is seconds since start). Phases currently
logged: `loadStockData`, `loadLargeDeals`, `scan`. In a GitHub workflow log run `grep PHASE_TIMING` to get a timeline.
Do not run file-lock-using work in background threads while scan workers are forked: newer `filelock`
versions fail the fork with "os.fork is unsafe while filelock is changing descriptor ownership".

Piped scans (`>|`): the first step loads the stock cache once; every later step screens only the stocks the
previous step found, reusing the already loaded in-memory data instead of re-reading and re-merging the whole
cache (about 3s per step on a 2,600-stock cache, plus a cache re-download per step during market hours). The data is
reloaded when a step needs a different candle config (e.g. a `i 5m` intraday step) or a stock that is not loaded.
Consequence: all steps of one chain see the same data snapshot, taken when the chain started.

Monitor mode (`-m`): the stock data loaded by the first cycle is kept in memory and reused by every later cycle
(keyed by candle config and trading date), so a cycle no longer re-downloads, re-reads and re-merges the cache.
During market hours live ticks are re-applied at most every 2 minutes (`MONITOR_TICK_REFRESH_SECONDS` in
`globals.py`); after hours the data loaded at the start is used as is. Scan workers are forked once and cannot see
data assigned to them later, so they are recreated only when the kept data actually changed (ticks changed a
candle, or a monitor option needed stocks not loaded yet); otherwise they are reused. A new trading day or a
different candle config triggers a normal load.

Bot alert subscriptions (`SUBSCRIPTION_ENABLED=1`): users subscribe to a scan (single scans such as `X_12_9_2.5` or
`X_12_23`, and piped scans such as `P_1_1_12`) from the bot. The charge (31, or 40 for piped scans) and the
registration (and the plan record) are one atomic DB transaction, so a user without enough balance is never subscribed or charged and a double
tap never charges twice. Subscriptions live in the remote DB (`alertsubscriptions`, `scannerjobs`, `alertssummary`),
so they survive a bot restart. Packages (bot buttons; prices in `AlertSubscriptions.py`):

| Package | Price | Covers |
|---|---|---|
| One_Regular_Scan_Alerts_1_Day | ₹ 31 | one regular scan, today |
| One_Piped_Scan_Alerts_1_Day | ₹ 40 | one piped scan, today |
| Auto-renew (credits) | ₹ 31 / ₹ 40 per day | one scan; one day's price is taken from the balance at each market open for as long as the balance lasts, then it stops and the user is told |
| All_Scans_1_Day | ₹ 130 | every alert, 1 day |
| All_Scans_1_Week | ₹ 600 | every alert, 7 days |
| All_Scans_1_Month | ₹ 2000 | every alert, 30 days |
| All_Scans_6_Months | ₹ 11000 | every alert, 182 days |
| All_Scans_1_Year | ₹ 22000 | every alert, 365 days |

**What each plan may do on the bot** ([ScanEntitlements.py](pkscreener/classes/ScanEntitlements.py)): basic scans (`X_0`, `X_N`, `X_1_`) are free for everyone, on the console and on the bot. For every other scan the bot checks the plan against *that* scan before launching it: `One_Reg_Scan_Alerts_1_Day` (₹ 31) and `One_Piped_Scan_Alerts_1_Day` (₹ 40) cover only the single scan subscribed to for the day, and a second scan (regular or piped) is refused until the user buys an All_Scans package; `All_Scans_*` (a package in `alertsubscriptions`, or a PKDevTools subscription model of ₹ 130 or more that has not expired) covers any number of regular and piped scans. A DB failure denies paid scans (basic ones still run). The checks use only `DBManager` methods, so they behave the same with Turso and with the local SQLite file (`dbProvider = sqlite`). Login stays the Telegram userID + OTP. Running scans locally on the console is gated by that login, not by the plan's scan.

**Console login and the signed plan claim.** Console users still log in with the Telegram userID + OTP; the OTP opens the password-protected PDF the Sub Data workflow (`w18`, hourly and after every alert purchase) publishes on the `SubData` branch. That PDF now carries a *signed plan claim* (userid, plan value, valid-until, subscribed scans) in its document info (PKDevTools `PlanClaim`, Ed25519). The console verifies the signature with a public key, checks the userid and the expiry date, and refuses an edited, forged, missing, other-user's or expired claim (`ValidationResult.PlanInvalid`). It is a signature rather than "encrypted details plus the key" because anything the console can decrypt it could also forge; only the private key (CI secret `PK_PLAN_SIGNING_KEY`) can create a claim. One-time setup: run `python -m PKDevTools.classes.PlanClaim keygen`, store the private line as the `PK_PLAN_SIGNING_KEY` repository secret and put the public line in `PK_PLAN_PUBLIC_KEY` (or `PUBLIC_KEY_B64` in PKDevTools). Until a public key is configured, claims are not enforced (an openable PDF is enough, as before). Users who paid through the alerts balance (one scan, or an All_Scans package) get the matching subscription model from the alert tables when the workflow runs, so they get a PDF and can run any scan locally; the PDF disappears when the plan lapses. Needs a PKDevTools release containing `PlanClaim`. A user can still patch the open-source console, so local enforcement is a deterrent; the bot-side checks above are the real enforcement.

**Intraday Monitor button**: shown (and usable) to `OWNER_USER` at any time, and to other users only during NSE trading hours while they hold an alert subscription valid today (one scan or an All_Scans package; the check is cached for a minute).

**Auto-renew works with any package**: the package list shows one button per package; tapping an All_Scans package asks a follow-up, "Just this once" or "Renew automatically" (one scan + auto-renew is the credits plan above). At the first market open after the validity ends, the same price is deducted from the alerts balance and the package is extended by another term; if the balance is short it stops and the user is told. It can be turned off from the Subscriptions view (the package then runs to its end). The OTP reply's plan list (with the auto-renew explanation) is sent to `OWNER_USER` only while `subscriptionsOwnerOnly = y`. **Charges that bought no alert are reversed, once.** (1) If a user stops a subscription before any alert was sent to them since the charge, and it was their only subscription, the charge is returned. (2) After the close, a one-day charge (a one-scan day pass, an auto-renew day, All_Scans_1_Day) is returned if the user was sent no alert at all that day; a single alert on the day, for any of their subscriptions, keeps all of their charges for it. Longer All_Scans packages are not reversed at the close. A charge is reversed at most once: the DB guards it, so a settlement followed by the user stopping the plan (or the reverse) returns the money only the first time. Either way the user is messaged with the reason, their current alerts balance and the scans they remain subscribed to. The bot settles a couple of minutes after the close (`settleRefundsAndNotify`), and the daily reset settles first as well, so no reversal is lost if the bot is down (but users are only messaged when the bot does it). One-scan day passes are cleared by the daily reset; the All_Scans packages (stored under the scan id `ALL`) are kept by it until their last day, and an active package means single scans are never charged again. Stopping from the Subscriptions button never refunds unused days. "All scans" means the scans the alert monitor runs for package holders: every scan someone subscribed to individually, plus the catalog in `allScansCatalog` in `pkscreener.ini` (comma separated scan ids; empty = every predefined piped scan on index 12). Plans are stored in the PKDevTools `standingsubscriptions` table (needs a PKDevTools release with `DBManager.subscribeToScan`; older versions only offer the one-day single-scan pass). At
market open (and at bot start during market hours) the bot starts one headless `-m` monitor for every scan that has
a subscriber, read from the DB, and restarts it when a new scan is subscribed. When new stocks appear in a scan, every
subscriber of that scan is sent the new stocks (grid and pinned monitor mode alike). The user's Telegram username
and name are stored and kept up to date; `/otp` still produces the PDF-password OTP for users who have no paid
subscription PDF. **Test mode:** while `subscriptionsOwnerOnly = y` (the default, in `pkscreener.ini`), the Subscriptions button, plan buttons, subscribe/stop and standing-plan listing are offered only to the bot's `OWNER_USER`; set `subscriptionsOwnerOnly = n` to open them to everyone (OTP/PDF login is unaffected). **Database:** `dbProvider = turso` (default) keeps users and subscriptions in the remote Turso DB; `dbProvider = sqlite` (or `PK_DB_PROVIDER=sqlite`, which wins) uses our own SQLite file instead. With `sqlite`, the file (`PK_SQLITE_PATH`, default `results/Data/pkscreener_data.db`) is downloaded from the `actions-data-download` branch if missing (stored there zipped as `pkscreener_data.db.zip` and unzipped after download), created with the schema if not there either, and re-uploaded there zipped (debounced, after committed transactions, and on shutdown) when `GITHUB_TOKEN` is set. A zip over 50MB (`PK_SQLITE_MAX_PART_MB`; GitHub rejects 100MB+ files) is split into `.zip.001`, `.002`... parts plus a `.zip.parts.json` manifest with a SHA-256, written last; downloads recombine and verify them. The local file wins whenever it exists. None of this touches the tick/instrument/stock-data path (`DB_TICKS`, `DB_TYPE` belong to PKBrokers).

The generic scan workflow (`w8-workflow-alert-scan_generic.yml`) caches the raw executable keyed by
release version (no gzip layer, no stale `restore-keys` fallback), so a cache hit skips the ~850MB download.

## Contributing:
Please open an issue for bugs or proposed changes and follow the [contribution guidelines](https://github.com/pkjmesra/PKScreener/blob/main/CONTRIBUTING.md) before opening a pull request.

For a focused local test run:

```bash
pytest test/
ruff check pkscreener test
```

The main code is under `pkscreener/`, automated tests under `test/`, and user/developer documentation is in [`docs/`](docs/). Useful starting points are the [developer guide](docs/DEVELOPER_GUIDE.md), [architecture](docs/ARCHITECTURE.md), [scan workflows](docs/SCAN_WORKFLOWS.md), and [testing guide](docs/docs/book/src/TESTING.md).

### GitHub Actions

The workflows in [`.github/workflows/`](.github/workflows/) cover distinct hosted tasks: CI/lint and menu validation; cross-platform executable and PyPI builds; Docker and documentation deployment; scheduled or manually triggered scan/Telegram jobs; and market-data download, warm-up, publishing, and worker-pool jobs. The hosted data, alert, and bot workflows rely on repository secrets and are not required to run an ordinary local scan. Check the workflow's inputs and secrets before dispatching one.

## Disclaimer:
* DO NOT use the results provided by the software 'solely' to make your trading decisions.
* Always backtest and analyze the stocks manually before you trade.
* The Author(s), the software and any related/unrelated entity will not be held liable for your own investing decisions or losses. The authors or this softfware does not make any claim about the correctness of the results.
* This screener began as a [fork](https://github.com/pranjal-joshi/Screeni-py) but has since added a lot of additional scanners, backtesting, Telegram bots, Alerts and a number of modifications and improvements.

## Product, Marketing & Finance Interns:
If you are a 3rd year or final year engineering graduate or pursuing masters in technology/engineering, have an eye for detail into product marketing, like building features and socialising about it and are looking for an internship opportunity, please reach out to PKScreener[dot]In[at]gmail[dot]com

## Star History

[![Star History Chart](https://star-history.dera.page/svg?repos=pkjmesra/pkscreener&type=Date)](https://star-history.dera.page/#pkjmesra/pkscreener&Date)

[MADE-IN-INDIA-badge]: https://img.shields.io/badge/MADE%20WITH%20%E2%9D%A4%20IN-INDIA-orange
[MADE-IN-INDIA]: https://en.wikipedia.org/wiki/India
[Windows-badge]: https://img.shields.io/badge/Windows-0078D6?logo=windows&logoColor=white
[Windows]: https://github.com/pkjmesra/PKScreener/releases/download/0.46.20261224.957/pkscreenercli.exe
[Linux-badge_x64]: https://img.shields.io/badge/Linux(x64)-FCC624?logo=linux&logoColor=black
[Linux_x64]: https://github.com/pkjmesra/PKScreener/releases/download/0.46.20261224.957/pkscreenercli_x64.bin
[Linux-badge_arm64]: https://img.shields.io/badge/Linux(arm64)-FCC624?logo=linux&logoColor=black
[Linux_arm64]: https://github.com/pkjmesra/PKScreener/releases/download/0.46.20261224.957/pkscreenercli_arm64.bin
[Mac OS-badge_x64]: https://img.shields.io/badge/mac%20os(x64)-D3D3D3?logo=apple&logoColor=000000
[Mac OS_x64]: https://github.com/pkjmesra/PKScreener/releases/download/0.46.20261224.957/pkscreenercli_x64.run
[Mac OS-badge_arm64]: https://img.shields.io/badge/mac%20os(arm64)-D3D3D3?logo=apple&logoColor=000000
[Mac OS_arm64]: https://github.com/pkjmesra/PKScreener/releases/download/0.46.20261224.957/pkscreenercli_arm64.run
[GitHub release (latest by date)-badge]: https://img.shields.io/github/v/release/pkjmesra/PKScreener
[GitHub release (latest by date)]: https://github.com/pkjmesra/PKScreener/releases/latest
[pypi-badge]: https://img.shields.io/pypi/v/pkscreener.svg?style=flat-square
[pypi]: https://pypi.python.org/pypi/pkscreener
[wheel-badge]: https://img.shields.io/pypi/wheel/pkscreener.svg?style=flat-square
[GitHub all releases]: https://img.shields.io/github/downloads/pkjmesra/PKScreener/total?color=Green&label=Downloads&style=for-the-badge
[License-badge]: https://img.shields.io/github/license/pkjmesra/PKScreener?style=for-the-badge
[License]: https://github.com/pkjmesra/PKScreener/blob/main/LICENSE
[Codefactor-badge]: https://www.codefactor.io/repository/github/pkjmesra/PKScreener/badge
[Codefactor]: https://www.codefactor.io/repository/github/pkjmesra/PKScreener
[PR-Guidelines-badge]: https://img.shields.io/badge/PULL%20REQUEST-GUIDELINES-red?style=for-the-badge
[PR-Guidelines]: https://github.com/pkjmesra/PKScreener/blob/new-features/CONTRIBUTING.md
[github-license]: https://img.shields.io/github/license/pkjmesra/pkscreener
[Downloads-badge]: https://static.pepy.tech/personalized-badge/pkscreener?period=total&units=international_system&left_color=black&right_color=brightgreen&left_text=Total%20Downloads
[Downloads]: https://pepy.tech/project/pkscreener
[Latest-Downloads-badge]: https://img.shields.io/github/downloads-pre/pkjmesra/pkscreener/latest/total?logo=github
[Coverage-Status-badge]: https://coveralls.io/repos/github/pkjmesra/PKScreener/badge.svg?kill_cache=1
[Coverage-Status]: https://coveralls.io/github/pkjmesra/PKScreener?branch=main
[codecov-badge]: https://codecov.io/gh/pkjmesra/PKScreener/branch/main/graph/badge.svg
[codecov]: https://codecov.io/gh/pkjmesra/PKScreener
[Documentation-badge]: https://readthedocs.org/projects/pkscreener/badge/?version=latest
[Documentation]: https://pkscreener.readthedocs.io/en/latest/?badge=latest
[Docker Status-badge]: https://img.shields.io/docker/automated/pkjmesra/pkscreener.svg
[Docker Status]: https://hub.docker.com/repository/docker/pkjmesra/pkscreener
[Docker Pulls-badge]: https://img.shields.io/docker/pulls/pkjmesra/pkscreener.svg
[Prod Scan Tests-badge]: https://github.com/pkjmesra/PKScreener/actions/workflows/w5-workflow-prod-scans_Tests.yml/badge.svg
[Prod Scan Tests]: https://github.com/pkjmesra/PKScreener/actions/workflows/w5-workflow-prod-scans_Tests.yml
[After Market-badge]: https://github.com/pkjmesra/PKScreener/actions/workflows/w9-workflow-download-data.yml/badge.svg
[After Market]: https://github.com/pkjmesra/PKScreener/actions/workflows/w9-workflow-download-data.yml
[New Features-badge]: https://github.com/pkjmesra/PKScreener/actions/workflows/w10-workflow-features-test.yml/badge.svg
[New Features]: https://github.com/pkjmesra/PKScreener/actions/workflows/w10-workflow-features-test.yml
[New Release-badge]: https://github.com/pkjmesra/PKScreener/actions/workflows/w1-workflow-build-matrix.yml/badge.svg
[New Release]: https://github.com/pkjmesra/PKScreener/actions/workflows/w1-workflow-build-matrix.yml
[Docker-Build-badge]: https://github.com/pkjmesra/PKScreener/actions/workflows/w15-docker-image.yml/badge.svg
[Docker-Build]: https://github.com/pkjmesra/PKScreener/actions/workflows/w15-docker-image.yml
[OpenSSF-Badge]:https://www.bestpractices.dev/projects/10011/badge
[OpenSSF-pkscreener]: https://www.bestpractices.dev/projects/10011

<!-- [![Docker Build][Docker-Build-badge]][Docker-Build] [![PKScreener Test - New Features][New Features-badge]][New Features] [![w9. After-Market Data Gen][After Market-badge]][After Market] [![1. PKScreener Build - New Release][New Release-badge]][New Release] [![Documentation][Documentation-badge]][Documentation]

[![GitHub all releases][GitHub all releases]](#) [![GitHub][License-badge]][License] [![BADGE][PR-Guidelines-badge]][PR-Guidelines]
 [![w5. Production Scan Tests On Dev][Prod Scan Tests-badge]][Prod Scan Tests] 
-->

<!--      |                                                                                                                    Discussions []                                                                                                                     | https://t.me/PKScreeners > For any discussion related to PKScreener, you may like to join this related Telegram group                            | <img src="https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/PKScreeners_Group.jpg" alt="Telegram Group" width="100"/> | --> 
