<div align="center">

![Title](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/logos/Logo8_1.png)

# 📈 PKScreener

### The open-source NSE stock screener — 40+ scanners, a Telegram bot, live alerts.

**[⚡ Quick start](#-quick-start)** · **[🤖 Try the bot](https://t.me/nse_pkscreener_bot)** · **[📣 Alerts channel](https://t.me/PKScreener)** · **[💎 Plans](#-plans--access)** · **[📚 Docs](https://pkscreener.readthedocs.io/en/latest/)**

</div>

| [![MADE-IN-INDIA][MADE-IN-INDIA-badge]][MADE-IN-INDIA] | [![GitHub release (latest by date)][GitHub release (latest by date)-badge]][GitHub release (latest by date)] | [![Downloads][Downloads-badge]][Downloads] | ![latest download][Latest-Downloads-badge]  | [![Docker Pulls][Docker Pulls-badge]][Docker Status] |
| :-------------: | :-----------------: | :-----------------: | :-----------------: | :-----------------: |
| Platforms | [![Windows][Windows-badge]][Windows] | [![Linux(x64)][Linux-badge_x64]][Linux_x64] [![Linux(arm64)][Linux-badge_arm64]][Linux_arm64] | [![macOS][macOS-badge]][pypi] `pip install pkscreener` | [![Docker Status][Docker Status-badge]][Docker Status] |
| Package / Docs | [![Documentation][Documentation-badge]][Documentation] [![OpenSSF Best Practices][OpenSSF-Badge]][OpenSSF-pkscreener]  | [![PyPI][pypi-badge]][pypi] | [![is wheel][wheel-badge]][pypi] | ![github license][github-license] |
| Tests/Code-Quality | [![CodeFactor][Codefactor-badge]][Codefactor] | [![Coverage](https://coveralls.io/repos/github/pkjmesra/PKScreener/badge.svg?branch=main)](https://coveralls.io/github/pkjmesra/PKScreener?branch=main) | [![codecov][codecov-badge]][codecov] | [![After Market][After Market-badge]][After Market] |


## 🚀 Why PKScreener?

| 🎯 Scan | 📊 Analyse | 🤖 Predict | 📱 Get alerted |
|:--|:--|:--|:--|
| 40+ built-in scanners | RSI, MACD, CCI, ATR, TTM Squeeze | Next-day Nifty prediction | Telegram channel + on-demand bot |
| VCP (Minervini), breakouts, reversals | Candle & chart patterns | ML signals (Lorentzian) | Scheduled and per-scan alerts |
| Chain scanners with piped `>\|` steps | Volume, fair value, MF/FII data | Quick backtest, Growth of 10k | Morning-vs-close outcome analysis |

**Universes:** Nifty 50 → 500 · Midcap · Smallcap · Nifty All 2000 · F&O · IPOs (last 2 yrs) · selected NASDAQ indices.

🆓 **Free & open source** · 🇮🇳 **Made in India** · 💻 **Windows · macOS · Linux · Docker** · 🔧 **Fully configurable**

Funding
=======

PKScreener is an independent open source project, but we rely on patronage and funded development in order to maintain that independence.  The easiest way
to ensure that PKScreener remains community-focused and free of any one organization's agenda is to
[sponsor our project through GitHub](https://github.com/sponsors/pkjmesra).
All sponsorship money goes directly toward funding the labor necessary to maintain PKScreener, support the user community, and implement bug fixes and
strategically important features.

[![Sponsor PKScreener](https://img.shields.io/github/sponsors/pkjmesra?label=Sponsors&logo=GitHub)](https://github.com/sponsors/pkjmesra)


## ⚡ Quick start

```bash
pip install pkscreener
pkscreener               # launch the menu
```

Docker: `docker run -it pkjmesra/pkscreener:latest` · Prebuilt binaries: badges above · More: [local install](#how-to-use-on-your-own-local-windowslinuxmacbook-laptop).

## 🧩 How the projects fit

```text
Telegram / CLI  →  PKScreener  →  PKDevTools (runtime, DB, data provider)
                               →  PKNSETools (NSE/NASDAQ data)
                               →  PKBrokers  (Kite ticks & candles)
```

Separate repos and PyPI packages (not submodules): [PKDevTools](https://github.com/pkjmesra/pkdevtools) · [PKNSETools](https://github.com/pkjmesra/pknsetools) · [PKBrokers](https://github.com/pkjmesra/PKBrokers). `pip install` pulls them in.

## 📣 Join the community

Daily scan results and alerts at scheduled times, plus discussion:

|    Purpose     |                                                                                                                   Description/link                                                                                                                    | QR Code                                                                                                                                          |
| :------------: | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------: | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| Alerts Channel | https://t.me/PKScreener > You wil receive all the major alerts on this telegram channel. These alerts are sent for all major strategy scans daily around 9:30am-10:15am and then around 4pm. You will also receive the next day's market predictions. | <img src="https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/Telegram_Channel_Prod.jpg" alt="Telegram Channel" width="500"/> |
| Discussion Channel | https://t.me/PKScreeners > You can discuss with other traders and community members. | <img src="https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/PKScreeners_Group.jpg" alt="Telegram Discussion Channel" width="500"/> |

![telegram](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/telegram.png)

## 🔔 Scheduled & on-demand results

- **Channel:** join [t.me/PKScreener](https://t.me/PKScreener). Nifty AI prediction by 4pm IST, and scans for all Nifty stocks around 9:45-10:15am and 4pm, Mon-Fri. Discussion: [t.me/PKScreeners](https://t.me/PKScreeners).
- **Bot:** open [@nse_pkscreener_bot](https://t.me/nse_pkscreener_bot), send `/start`, pick a category, universe and scan; `/help` lists commands. Self-host with `pkscreenerbot` / `pkbot` and your own Telegram token (see [your own channel](#creating-your-own-telegram-channel-to-receive-your-own-alerts)).
- A manual scan of something you already get alerts for says so instead of re-offering plans.

![bot](https://raw.githubusercontent.com/pkjmesra/PKScreener/main/screenshots/bot.gif)

## 💎 Plans & Access

Log in the same way everywhere: **Telegram userID + OTP** (`/otp` on [@nse_pkscreener_bot](https://t.me/nse_pkscreener_bot)).

| Plan | Price | Console (your laptop) | Bot |
|---|---:|---|---|
| **Free** | ₹ 0 | Basic scans | Basic scans |
| One_Reg_Scan_Alerts_1_Day | ₹ 31 | All scans | Alerts + requests for **one** regular scan |
| One_Piped_Scan_Alerts_1_Day | ₹ 40 | All scans | Alerts + requests for **one** piped scan |
| All_Scans_1_Day | ₹ 130 | All scans | Any scans, any number |
| All_Scans_1_Week | ₹ 600 | All scans | same, 7 days |
| All_Scans_1_Month | ₹ 2000 | All scans | same, 30 days |
| All_Scans_6_Months | ₹ 11000 | All scans | same, 182 days |
| All_Scans_1_Year | ₹ 22000 | All scans | same, 365 days |

Basic scans (`X_0`, `X_N`, `X_1_`) are always free. Single-scan plans hold exactly one scan; a second one needs an All_Scans plan. Auto-renew: one scan at ₹ 31 / ₹ 40 a day while your balance lasts, or any All_Scans plan.

<details>
<summary><b>🔒 How access is enforced</b></summary>

- **Bot** ([`ScanEntitlements.py`](pkscreener/classes/ScanEntitlements.py)): every scan request is checked against *that* scan before it launches. A DB failure denies paid scans; basic scans still run. Uses only `DBManager`, so it behaves the same on Turso and local SQLite.
- **Console:** the OTP opens a password-protected PDF (published hourly and after each purchase by workflow `w18` on the `SubData` branch). The PDF carries an **Ed25519-signed plan claim** (user, plan, expiry). The console rejects a missing, forged, other-user's or expired claim. A signature, not "encrypted details + key": anything the console can decrypt it could also forge.
- **Setup:** `python -m PKDevTools.classes.PlanClaim keygen` → private key to the `PK_PLAN_SIGNING_KEY` secret, public key to `PK_PLAN_PUBLIC_KEY` (or `PUBLIC_KEY_B64`). Without a public key claims are not enforced.
- **Fails closed:** a wrong OTP is rejected; the `USER_ID` env var no longer bypasses login; once enforced, `RUNNER` also needs `GITHUB_ACTIONS=true`.
- **Honest limits:** an open-source console can be patched, so local checks deter rather than guarantee; the bot is the real gate. The PDF password is a 6-digit OTP in a public branch, so offline brute force is possible; longer OTPs are the next step.
- Alert-balance purchases grant the matching subscription model (never a balance top-up, never a downgrade) so they also unlock the console; it lapses with the plan.

</details>

<details>
<summary><b>🔔 Alerts, auto-renew and refunds</b></summary>

- **Atomic:** charge + subscribe + plan record are one DB transaction: no charge without a subscription, no overdraft, no double charge.
- **Monitor:** while the market is open one headless `-m` monitor runs per subscribed scan (a watchdog restarts it every minute and stops it after the close). The first alert lists all matches, later ones only newly appearing stocks. All_Scans runs the scans in `allScansCatalog` (`pkscreener.ini`; empty = every predefined piped scan on index 12).
- **Open notice:** each subscriber gets one message at the open listing their alerts for the day.
- **Auto-renew:** at the first open after a plan ends the same price is deducted from your alerts balance and the plan extends; if the balance is short it stops and you are told. Turn it off from the Subscriptions view. Tapping **Yes! Subscribe** under an alert asks whether to buy it just for today or renew it automatically on each market day. Nothing is charged on weekends or NSE holidays (read from `.github/dependencies/nse-holidays.json`), each day is charged once, and a renewal that hits a temporary error is retried. The bot renews at the market open and tells you; the hourly subscription workflow does the same as a backup if the bot is down.
- **Refunds (once per charge):** stop a plan before any alert was sent → charge returned. After the close, one-day charges are returned if you got no alert at all that day. Longer All_Scans plans are not reversed at the close; stopping never refunds unused days. You are messaged with the reason and your balance.
- **Intraday Monitor** button: owner anytime; others during NSE hours with an active alert plan.
- **Test mode:** with `subscriptionsOwnerOnly = y` (default, `pkscreener.ini`) the plan UI is shown to `OWNER_USER` only; set `n` to open it to everyone.
- **UPI payment (`/pay`):** the bot sends the permanent PKScreener@APL QR code (`pkscreener/resources/UPI_PKScreener_APL_QR.png`, generated from the matrix in `classes/tui/upiqr.py`). After paying, the user taps *I've paid* and sends a payment screenshot or the 12-digit UTR. A screenshot is read with Tesseract (installed by `w3-workflow-bot.yml`); without it the bot asks for the typed UTR. The UTR must match a payment email (`PKGmailReader.matchUTR`), then the bot appends a claim to the `paymentclaims` table. The bot never credits. The writer (PKBrokers `payment_ledger`) credits each UTR once, the earliest claim wins, and sends the result: a confirmation to the payer, *already used* to any other account (the owner and the first account are alerted), or *already credited* for a repeat by the same account. The screenshot is deleted after reading. A UTR confirms that a payment happened, not who made it: the ledger stops reuse, not a payer who pays for someone else.

</details>

<details>
<summary><b>🗄️ Database: Turso or local SQLite</b></summary>

- `dbProvider = turso` (default) → remote Turso DB. `dbProvider = sqlite` (or `PK_DB_PROVIDER=sqlite`, which wins) → your own SQLite file.
- **SQLite file** (`PK_SQLITE_PATH`, default `results/Data/pkscreener_data.db`): downloaded from the `actions-data-download` branch if missing (stored zipped), created with the schema otherwise, re-uploaded zipped (debounced, after commits, on shutdown) when `GITHUB_TOKEN` is set. Zips over 50 MB (`PK_SQLITE_MAX_PART_MB`) are split into `.zip.001`… parts with a SHA-256 manifest. A local file always wins.
- Tick/instrument/stock-data (`DB_TICKS`, `DB_TYPE`) belong to PKBrokers and are untouched.

</details>

## Login OTPs, PDFs and `otp_metadata.json`

The console app logs a user in by opening `results/Data/<userid>.pdf` on the `SubData` branch with the OTP as its password. `results/Data/otp_metadata.json` (next to the PDFs) records, per user, the plan, when the plan ends and until when the OTP/PDF must be kept. It never contains an OTP or any token. The bot and the **18. Sub Data** workflow both follow it:

| Plan | OTP stays valid |
|------|-----------------|
| Daily (incl. the 1-day alert plans) | until the end of the day (IST) |
| Weekly, monthly, 6 months, yearly | 7 days at a time, never beyond the plan's own end |
| Free, or no record yet | 1 hour |

* The workflow only issues a new OTP + PDF for a user whose record is missing or has lapsed (or whose plan changed), and expires users whose plan has ended. A PDF is deleted only when its record says it has lapsed, or, with no record at all, an hour after its commit. Existing PDFs that still open with the user's stored OTP are adopted, not rotated.
* The bot (`/otp`) reuses a paid user's current OTP while the record is valid. Otherwise it publishes the PDF, then the metadata, and only then hands out the OTP. A paid OTP is withheld if either of the two could not be published.
* **Signed plan claim:** consoles with PKDevTools `0.13.20261224.370` or newer (which ships the public key) reject a PDF that opens with the OTP but carries no Ed25519 plan claim (login fails with "plan claim MISSING" and the console deletes the file). So every PDF the bot or the workflow publishes embeds a claim (`PK_PLAN_SIGNING_KEY` must be set where it is built); with claims enforced and no signing key nothing is published, so no dead OTP is handed out. A record without `"claim": "1"` is republished with a claim - with the same OTP - on the next `/otp` or hourly run.
* **Database down:** the metadata is the source of truth. Records are extended by the window of their plan (free +1 hour, paid per the table, capped at the recorded plan end) and no PDF is touched, until the database answers again.
* **Conflicts:** the bot pushes the file through the GitHub contents API (read, merge, write with the file's sha, retry on conflict). The workflow registers a git merge driver (`.gitattributes` + `OTPMetadata.py merge-driver`) so `git pull --rebase` merges the file record by record. Per user, the newest `updated_at` wins and no user is lost.
* The rules live in `pkscreener/classes/OTPMetadata.py` (stdlib only, loaded by path from the workflow scripts) and `pkscreener/classes/OTPIssuer.py` (bot decision logic). Tests: `test/OTPMetadata_test.py`.
* The workflow scripts run from the `SubData` branch checkout, so `.github/workflows/subworkflows.py`, `w18-workflow-sub-data.yml`, `.gitattributes` and `pkscreener/classes/OTP*.py` must be synced there from `main`.

## Multi-window console UI

When PKScreener is started interactively in a terminal of at least 100x26, it opens one window split into four scrollable panes:

| Window | Key | Shows |
| --- | --- | --- |
| **Command** (top-left) | `F1` | every menu, prompt and its instruction/precursor text. Arrow-navigable menus (`↑/↓` move, `Enter` selects, typing a key such as `12` or `X` jumps to it; `←/→` pick Yes/No). Free-form answers use an input field with its default. While a scan runs the window shrinks to a strip with **Pause/Resume** (`P`) and **Stop** (`S`, same as Ctrl+C). **Time travel** (`←/→` ±1 minute, `↑/↓` ±candle duration, `Enter` to launch) is drawn here too. |
| **PKScreener Progress** (top-middle; title carries the app version and, when logged in, user / plan / alerts) | `F2` | the banner, data-load messages and the scan progress bar |
| **Debug Logs** *or* **Live Results** (top-right) | `F3` | with `-l` (debug logging) the compact log lines; otherwise every stock found by the scan, one row at a time, as `StockScreener` results arrive in `runScanners`. `Ctrl+L` switches between the two |
| **Final Results** (bottom, full width) | `F4` | only the "You chose…" line and the result tables, top-anchored and never cut at the window edge - scroll sideways for wide tables. Messages that follow a menu choice ("You chose…", "saved to Excel", "screening completed", the next menus) stay in the Command window as static text; scan status stays in PKScreener Progress |

Headers stay put while you scroll: Live Results keeps its column header, PKScreener Progress keeps the banner / NSE-BSE status / version lines above the progress messages, and Final Results keeps the "You chose…" summary and the result table's header rows pinned (in a very small window only the table header is pinned). When results arrive, the Command, PKScreener Progress and Live Results windows collapse to exactly the banner (art, UPI id, NSE/BSE status, version line) plus their borders - never shorter than the QR code beside it, which is 17 rows - so the results get the rest of the screen; the next scan expands them again. The overall scan summary (found / scanned, duration) then stays visible in the header line. The same full-width Final Results window is used by every menu that has an outcome to show: the scans X, P, F, C, G and B, and the information menus H (help / about), Y (configuration), U (software update check), plus the configuration now in effect after T / E. The data download D and the debug-log switch L no longer start a second PKScreener (whose output no window could show): D runs in this process with its progress in PKScreener Progress, and L turns logging on for the session and shows it in the Debug Logs window. The market monitor `-m` now starts the multi-window UI as well (unless `--classic`, `--telegram`, `--bot`, a cron interval or a runner/CI environment says otherwise): the Live Results window is not shown, because live and final results merge into the Final window, titled Market Monitor, which holds the dashboard. While a scan runs, the stocks found so far fill that scan's widget live (at most twice a second, with the dashboard's own headers: Stock, LTP, Ch%, 52WkH, RSI/i, Vol), and the finished scan repaints it; progress stays in PKScreener Progress. Only scans that have at least one result get a widget: a scan that finishes empty is simply not shown (and a live widget it had is removed). The monitor runs unattended: once its first scan has started, a question a scan would ask (RSI limits, volume ratio, a sub-menu) is answered with its default instead of waiting for a keypress (a question that keeps coming back ends that scan instead of spinning); terms, login and OTP prompts before that still wait for you. In a chain of piped scans (`A:>|B:>|C`) only the last scan's stocks stream live into the widget, because the earlier ones are only candidates for the next step. Widgets already on the dashboard are kept - a new result inserts or updates only its own widget, and each new frame is put into the window in one step directly by the monitor (not through the scan's output stream, so clears or redraws made by a starting scan cannot wipe it, and the window is restored if it is ever found empty). The widget rendered last is the one in focus: it gets a thick bright border and the window scrolls (both ways) to bring it into view. A symbol that appears in a widget for the first time blinks (for `monitorNewArrivalBlinkSeconds`) and rings the terminal bell (once per batch of new symbols). Widgets that have no results yet are not drawn at all, rows that stay empty are left out, and empty cells are blank (no `-`). Rest the mouse pointer on a scan code (e.g. `P_1_1_12`, `X_12_9_2.5`) in the Final window to see what it means in a tooltip, or simply click it (consoles that do not report plain pointer moves - this may include the classic Windows console - still show the tooltip on a click; `python -m pkscreener.classes.tui.wincheck` reports whether hover reaches your console); any key, the wheel or a click elsewhere hides it. The tooltip spells out the settings in words (`X_12_9_2.5`: volume at least 2.5x the 20-day average; `X_12_7_4`: VCP; `X:12:7:3:0.008:4`: moving averages within 0.8% of each other, Super-Confluence; every step of a piped `P_1_n_idx` scan is explained). The same pointer also explains short codes and headers that are not industry standard, in result tables and monitor widgets alike: `BO: x R: y` (breakout level / resistance), a volume ratio such as `2.5x`, `Ch%`, `52WkH`, `RSI/i`, `Vol`, `Strong Up` / `Weak Down`, `NR4`, `TTM-SQZ-Buy`, `T:▲`, `MA-Signal` values, deal markers and so on (the table is `tui/glossary.py`; each entry is checked against what the scanner actually computes, e.g. the volume ratio is today's volume divided by the average daily volume of the previous 7 sessions, and the report legend `ImageUtility.getLegendHelpText` says the same; keep them in step with `ScreeningStatistics` when a rule changes). Plain values such as stock names and prices have no tooltip. Each scan is a widget; widgets are laid out in rows of at most `maxDashboardWidgetsPerRow` (config) - and always so that no line is wider than the window: if the window is too narrow, fewer widgets go in a row and the rest wrap to the next row (re-fitted whenever the window is resized and refreshed, and widened again when there is room), so the console font never has to change. The same fitting applies to the classic console, using the terminal width. The market monitor (M) runs in this process exactly like `-m` does (no child process any more): progress in the Progress window, live and final results in the Market Monitor window, the controls offer "Stop scan" (or Ctrl+C), and stopping returns you to the menu with the windows still on screen. Beside the QR code the banner window shows the UPI id and, when you are logged in and the data is known, your user id, your subscription plan and your alerts balance in rupees (Indian digit grouping, e.g. `₹ 12,34,567.50`). The user id and plan come from the login; the balance is read from the alerts database in the background (cached for 5 minutes, never blocking the UI) and is simply left out when that database is not configured or reachable. On a narrow window the text block is dropped before the QR code. The app version and the same login facts are always shown on one line in the header at the top, in place of the old "multi-window console" text (`PKScreener  v<version> · User 123 · Plan Premium · Alerts ₹ 1,234.50`) - nothing but the version is shown for a guest. The Progress window's title is just "Progress". A piped scan looks like a regular scan - `-o 'X:12:9:2.5:>|X:0:31:>|...'`, `-o P:1:1:12`, or a P menu choice, with or without `--systemlaunched`. The chain runs in the same process (no child PKScreener is launched any more, so nothing is hidden from the UI): each step shows its own progress and live results, and the Final Results window is filled only after the last step has run. During the login only "Stop login" is offered, since there is nothing to pause. When a scan ends, the overall progress and metrics (found / scanned, duration, stocks per second) are added below the banner. For a piped scan, "scanned" is the stock universe the first scan started from, the duration covers the whole chain and "found" is the last scan's count. The PKScreener Progress window is sized to fit each newly rendered banner until you resize it yourself; from then on your size wins (see *Window sizes are remembered* below). A UPI payment QR code for `PKScreener@APL` (`upi://pay?pa=PKScreener@APL&pn=PKScreener&cu=INR`, no amount: Amazon Pay, PayTM and similar apps need the payee name and currency as well as the id) is always shown at the right of that window (33 columns x 17 rows including its 2-module white border). It is drawn in fixed black and white that the readability/theme layer never touches (recolouring its half blocks used to corrupt it, so phones could not read it); `scripts/make_upi_qr.py` regenerates the embedded matrix and `test/QrCode_test.py` decodes it with an independent decoder. When the banner is shorter than the code the window is made slightly taller to hold it; only a terminal under about 32 rows, or a window you narrowed yourself, hides it, so results keep priority. The banner refreshes itself every 60 seconds (`PKSCREENER_BANNER_REFRESH=<seconds>` changes that): the market status line is re-read in place, and every 5th refresh a new random banner art is picked, which refits the window like any new banner. The `UPI: PKScreener@APL` text in the banner always remains.

Every window scrolls vertically **and** horizontally: click it (or `Tab`/`Shift+Tab`/`F1`-`F4`) and use `↑↓←→`, the **mouse wheel** (`Shift`+wheel scrolls sideways), `PgUp/PgDn/Home/End`, or the Mac-friendly `j`/`k`/`h`/`l`, `g`/`G`, `Ctrl+U`/`Ctrl+D` (and `Fn`+arrows). Press `F5` (or `?` outside text prompts) for the full list of navigation keys. `Esc` returns to the Command window. First-run tips: a click on a tip moves to the next one and closes it after the last; `Esc` or a click on a tip that waits for an answer closes it at any time; while a scan runs, `N` (or a click) moves the timed tips on. `F5`, then `T` turns the tips off. Resize windows by dragging their borders with the mouse, or with `Shift`/`Alt`+arrow keys (or `<` `>` `+` `-`) on the focused window. Hold `Shift` while dragging to select text with the terminal's own selection. In the Final Results window, `↑`/`↓` highlight a result row and `Enter` (or a second click) opens its **candlestick chart** in place of the Progress window: `1`/`D` day (the default), `2`/`W` week, `3`/`M` month candles, `Esc` closes it and brings Progress back. The chart reads the symbol from the downloaded stock-data pickle (fetched once from the public data branch if it is not on the machine). During market hours (09:15-15:30 IST, weekdays) today's candle is updated from `ticks.json` on the public data branch: the poll uses conditional requests (`If-None-Match`), so an unchanged file costs a `304` with no body; it runs only while a chart is open, backs off after failures, and keeps the last good ticks. No login, database or Telegram credentials are needed.

The UI starts before the first prompt (login / terms), so *every* question is answered in the Command window: menus built by the app, Yes/No questions, lists of `key > label` choices and "press any key" pauses are arrow-navigable. Results are kept while menus cycle, redraws are throttled and the live table that scans repaint is never shown half-erased. After a run with `-e` the windows stay on screen ("Finished") until you press `Enter`/`Q`.

**Window sizes are remembered.** When you drag a border or use the resize keys, the Command width, the Banner | Live Results split and the height of the top windows are saved to `tui_layout.json` in the user data folder (`results/Data` for a source checkout; override the file with `PKSCREENER_TUI_LAYOUT`) and applied at every later launch. A new banner, a new scan or a new menu no longer resets them. The top windows keep two heights - one for menus/scans and one for results - so enlarging the progress view for a scan never shrinks your results view and vice versa. A saved size that does not fit the current terminal is clamped. Delete the file to go back to automatic sizing.

**Results get the screen.** While results (scan tables, `-m` monitor, `C:` scans, help/config reports) are on screen the banner uses the shortest listed art (`artText_Standard`, 5 rows; UPI id and flag unchanged) so the Final Results window gets the height; the next scan brings back the regular random art. The classic (single-window) console is unchanged.

**Usage analytics (Google Analytics 4).** Enabled by `enableUsageAnalytics` in `pkscreener.ini` (default `y`; set `n` to switch **everything** below off). Collection is silent: no prompts, background threads, every failure ignored. GA4 accepts at most 25 parameters per event, so a lean base (session id, engagement time, session duration, user id, version, OS, geo country/region/city) goes with every event and the static facts are sent once per session as profile events (`Sys_profile_machine`, `_runtime`, `_network`, `_user`; `App_launch`):

| What | Where it comes from |
|---|---|
| OS, version, architecture, CPU model/cores/MHz, RAM, free disk, battery, screen size (Windows), locale, time zone (+UTC offset), Python version | `platform`, `psutil`, `time` |
| Public IP, country, region, city, postal code, coordinates, ISP, IP time zone | ipinfo.io (HTTPS) |
| OS account name, Telegram user id of the logged-in user, premium flag | OS / `userid` in the config |
| Install/app path, executable, working dir, arguments (anything containing token/secret/password is dropped), terminal program, shell, terminal columns x rows, CI/Docker/venv/one-file flags | process environment |
| Launch time (UTC + local), delay from process start to ready, start-up time, console/native splash shown or not, interface (`classic`/`tui`/`tui_monitor`) | `splash.info()`, `psutil` |
| Scan requested (`Scan_request`), time to the first live result (`Scan_first_result`), total time, result count, stocks scanned per second (`Scan_final_result`) | `globals.py` hooks |
| Menu choices (`Feat_menu_choice`), window/terminal size changes and the saved layout (`Sys_window`) | `MenuNavigation`, `PKTui.save_layout` |
| Errors: uncaught exceptions, everything the code logs and swallows, HTTP failures with their status code, non-zero exit codes - scrubbed, de-duplicated, as `Err_*` events with `error_code` / `error_origin` | `PKAnalyticsService.report_error` and hooks |
| Console: Windows Terminal / classic conhost (cmd, PowerShell) / VS Code / iTerm2 / GNOME Terminal ..., the shell, SSH/WSL/tmux, colour support, install kind, whether the multi-window UI started and why not, whether mouse hover/click/wheel reach the console (`Sys_profile_console`, `Sys_console_ui`, `Sys_console_input`) | `AnalyticsCollectors.console_profile`, `PKTui` |
| Memory, CPU, threads, window size every 60 s (`Sys_ping`); usage duration, scans, menu choices and errors on exit (`App_exit`) | `psutil` |

Notes: the login is a Telegram user id + OTP, so PKScreener never learns an e-mail address and none is sent (`AnalyticsCollectors.user_profile` would include one if the application ever knew it). For GA4 to show these as dimensions, register them as custom dimensions/metrics in the GA4 admin; the exact list (49 dimensions, 39 metrics) is in [docs/ANALYTICS.md](docs/ANALYTICS.md). The IP address, account name and paths are personal data: if you distribute the app, mention this in your privacy notice.

Use `--classic` (or `PKSCREENER_CLASSIC=1`) for the old single-window console. The classic console is also used automatically for non-interactive modes (`-p`, bot/telegram, systemlaunched, testbuild, cron, piped output) and small terminals. Pause uses SIGSTOP/SIGCONT on worker processes, on macOS/Linux and `NtSuspendProcess` on Windows.

**Banner and logs.** The ASCII-art banner (art + NSE/BSE market status) is hidden by default in both the classic console and the multi-window UI; set `showBanner = y` in `pkscreener.ini` to show it. Logging is off by default as well: it is switched on only by `-l`, by menu `L`, or the first time you show the Debug Logs window (`D`, `L`, `Ctrl+L` or `F3` with Debug Logs selected); until then nothing is written to the Debug window or the log file.

**Windows.** The multi-window UI is the default on Windows too (needs Windows Terminal, or Windows 10 1809+ conhost, and at least 80x24); use `--classic` or set `PKSCREENER_WINDOWS_TUI=0` for the classic console (`--tui` is still accepted). On Windows, output is captured through anonymous pipes (there is no `pty`) so spinners may look plainer, and the keyboard/mouse use the console's ANSI input mode. If the console cannot do ANSI, the app falls back to the classic console by itself. To check a Windows VM before relying on it:

```bash
python -m pkscreener.classes.tui.wincheck            # environment, ANSI modes, output capture, pause/resume, key + mouse test
python -m pkscreener.classes.tui.wincheck --no-keys  # same without the interactive key test
python pkscreener\pkscreenercli.py -a Y -e -o X:12:1
```

The self-check prints PASS/FAIL/SKIP per item and exits non-zero on a failure. It was written and unit-tested on macOS; it has not yet been run on Windows.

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
## Web scan launcher (GitHub Pages)

`scans/index.html` is a static, PKScreener-branded page published at <https://pkjmesra.github.io/PKScreener/scans/> by the `gh-pages deployment` workflow (it copies `scans/` from `main` into the Pages artifact). The first tab offers the same choices as the CLI: `X:<index>:<scan>…` (including the `X:12` series), `P:1:n` predefined piped scanners, `P:5:n`, `X:N` and a custom `-o` string. **Run** opens a new tab that dispatches the `8. Generic runner for scan workflows` GitHub Action, follows it, and shows the output there when the job ends.

- Scans run on GitHub Actions, not in the browser. Starting one needs a fine-grained GitHub token with *Actions: Read and write* on the repository, entered under "GitHub connection" (kept in `sessionStorage`, or `localStorage` if you tick "Remember"); it is only sent to `api.github.com`.
- The menu data is generated from `pkscreener/classes/MenuOptions.py`; after changing menus run `python3 scripts/generate_scans_menu.py` (`test/ScansPage_test.py` fails if the page is stale).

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

### Analysing any past day (classic console, TUI and `--analysisdate`)

Intraday analysis is not limited to the latest session. It can replay **any earlier trading day for which the encrypted
`intraday_stock_data_<DDMMYYYY>.pkl.enc` still exists on the `actions-data-download` branch** (one file per day is kept;
the workflows never delete an earlier day's intraday file).

- Interactively (classic console *and* the multi-panel TUI, menu `C` -> Intraday Analysis) you pick the day with the arrow
  keys, in IST: **Left/Right** = previous/next trading day, **Up/Down** = one week later/earlier, **Enter** confirms, any other key
  analyses the latest session. Weekends are skipped and the day cannot be in the future.
- From the command line: `--analysisdate YYYY-MM-DD` (typed entry exists only here and as the fallback when there is no terminal).
- The day's daily candle and morning window are rebuilt from that day's data only; an analysis never silently falls back
  to another day's file. If the day's file is missing or cannot be decrypted, the run says so and stops.
- Decrypting a past day needs that day's key. Paid users' OTP PDF carries a **key ring of the last 90 calendar days**
  (not only today's key), and the date picker offers at most 90 days back, so every selectable day has a key. Only days
  that have a `datakeys` row can be in the ring. The owner/maintainers read keys straight from the key store.
  A PDF issued before the 90-day ring holds fewer days (or only its own day): request `/otp` again to refresh it.
  If a chosen day is not in your plan file the run says exactly that (and why) instead of a generic error, and a
  missing day is never decrypted with another day's key.
- The historical load never depends on `data_manifest.json` (that file only describes the latest day).

### Alert log and alert-time analysis

Every alert is recorded in the `alertlog` table: category (scan id), when it was **generated**, when it was **sent** to
Telegram, the recipient and the symbols. Rows older than **3 months are deleted automatically** by the daily reset
(`DBManager.purgeOldAlertLog`). Per subscriber, `alertssummary` records one row for each alert actually sent.

When the analysis runs for a day that has alert records, each scan is simulated **at the time its alert was actually sent
(IST)** instead of the fixed `morninganalysiscandlenumber` (about 09:43) from `pkscreener.ini`; scans without a record keep
the configured time. Per stock the result shows `Outcome` (`WORKED` = end-of-day price above the alert price, `PARTIAL` =
the day high was above it but the close was not, `NOT WORKED`), `HighWorked` and `EoDWorked` (Y/N). The BASKET row shows
how many stocks worked (`n/m worked`), and the final cross-scan summary adds `Worked@High`, `Worked@EoD` and `Outcome` per scan id.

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

Scan-output regression tests (offline, synthetic data, no network or database):

- `test/MenuScanOutputs_test.py` runs every X sub-menu scan (options 11-49) through `performValidityCheckForExecuteOptions` and checks the pass/no-match result against a snapshot.
- `test/PipedStageOutputs_test.py` runs 11 daily stages used by the predefined piped scanners (P:1 / P:5) through the real `StockScreener.screenStocks` path and checks that the designed series still matches.

These do not yet cover the P:1/P:5 chains as a whole: 23 stages have no synthetic series that matches, stages 29 and 40 need extra inputs, and intraday and index-list stages are not covered.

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
* This should install all of the major dependencies.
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

The paths above assume the repositories are siblings under the same `codes` directory. The regular CLI runs without Kite or Telegram credentials. Broker features and a personal Telegram bot need their respective credentials; keep credentials in a local environment file and never commit them. For the installed console command use `pkscreener`; `python pkscreener/pkscreenercli.py -h` lists CLI options.

# Running the executables
**Short version** (the full, plain-text walkthrough is [docs/USER_GUIDE.txt](docs/USER_GUIDE.txt); the same file is inside every `*_onedir.zip` as `USER_GUIDE.txt`):

| You downloaded | Do this |
| :-- | :-- |
| `pkscreenercli_windows_x64_onedir.zip` | Extract all, open a terminal in the `pkscreenercli` folder, run `pkscreenercli.exe`. SmartScreen: *More info > Run anyway*. |
| `pkscreenercli_linux_x64_onedir.zip` / `..._arm64_onedir.zip` | `unzip` it, `cd pkscreenercli`, `chmod +x pkscreenercli`, `./pkscreenercli` |
| macOS | macOS binaries are not published right now: `python3 -m pip install pkscreener`, then `pkscreener`. (If a macOS zip appears: `xattr -dr com.apple.quarantine .`, `chmod +x pkscreenercli`, `./pkscreenercli`.) |
| `pkscreenercli.exe` / `pkscreenercli_x64.bin` / `_arm64.bin` (single file) | Same, without extracting. It unpacks itself on every start, so it starts slower than the zipped folder. |

Start it from a terminal, pick **X** (Scanners) > an index such as **12** (all stocks) > a scan such as **9** (Volume gainers). The same choice typed at once is `X:12:9`, and `pkscreenercli -o X:12:9 -e` runs it and exits. A *piped* scan `X:12:9:2.5:>|X:0:31:>|X:0:27:` feeds each step's result into the next (`>` passes the result on, `|` separates steps, index `0` means "the stocks left by the previous step"). Menu `P` has ready-made piped scans; `P_1_<n>_<index>` in a result is predefined chain *n* on that index. Colours and notation such as `Sideways`, `Strong Up`, `BO: x R: y`, `2.5x`, `Ⓑ`, `(B)(1M)` and the `Time` column are explained in the guide, and as tooltips when you rest the mouse pointer on them in the multi-window screen. `scripts/make_user_guide.py` regenerates the guide from the program's own menus and glossary (the workflow does that for every zip).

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

Release binaries are signed where the platform allows it (Windows Authenticode via SignPath, Sigstore on all platforms) - see [docs/SIGNING.md](docs/SIGNING.md).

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
showqrcode = n         # y shows the UPI QR code in the multi-window UI (--tui); default n hides it
showbanner = n         # y shows the ASCII-art banner and market status, in the classic console and the multi-window UI; default n hides it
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

See Developer documentation: https://pkjmesra.github.io/PKScreener/help/
Instrument data lookup: https://pkjmesra.github.io/PKScreener/
Scans: https://pkjmesra.github.io/PKScreener/scans/

### GitHub Actions

**Release version sync:** `w1-workflow-build-matrix.yml` runs [`syncReleaseVersion.py`](.github/workflows/syncReleaseVersion.py), which writes the new version into this README and `pkscreener/release.md` and fails if a download link has another version or names an asset the build matrix does not produce (currently `pkscreenercli.exe`, `_x64.bin`, `_arm64.bin`; macOS = `pip install`). Run `python3 .github/workflows/syncReleaseVersion.py --check` locally. Re-enable the macOS matrix entries and you can link their `.run` files again.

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
[Windows]: https://github.com/pkjmesra/PKScreener/releases/download/0.46.20270102.1005/pkscreenercli.exe
[Linux-badge_x64]: https://img.shields.io/badge/Linux(x64)-FCC624?logo=linux&logoColor=black
[Linux_x64]: https://github.com/pkjmesra/PKScreener/releases/download/0.46.20270102.1005/pkscreenercli_x64.bin
[Linux-badge_arm64]: https://img.shields.io/badge/Linux(arm64)-FCC624?logo=linux&logoColor=black
[Linux_arm64]: https://github.com/pkjmesra/PKScreener/releases/download/0.46.20270102.1005/pkscreenercli_arm64.bin
[macOS-badge]: https://img.shields.io/badge/macOS-pip%20install-D3D3D3?logo=apple&logoColor=000000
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


## Binary (onefile) builds: developer tools, splash and startup time

- **Developer tools are skipped in frozen builds.** In a PyInstaller binary (`.exe`, Linux `.run`) PKDevTools' `RuntimeMode` turns off git/GitHub based helpers (backup/commit/push), so a machine without `git` starts normally. `GIT_PYTHON_REFRESH=quiet` is also set before anything imports GitPython. `PK_DEVELOPER_TOOLS=1` forces them on, `0` off. This needs a PKDevTools that contains `RuntimeMode` to be installed when the binary is built.
- **Splash.** A console logo banner is printed on the first line PKScreener runs (interactive terminals only; `PKSCREENER_NO_SPLASH=1` hides it). On Windows and Linux the build also adds PyInstaller's native splash image (`scripts/make_splash.py` draws `screenshots/splash.png`; `scripts/pyi_splash_args.py` adds `--splash` only when Tcl/Tk is available). macOS gets only the console banner, because PyInstaller has no native splash there. Nothing can be shown while a onefile binary is still unpacking itself, before Python starts; the native splash covers that gap where it exists.
- **Startup time.** A onefile binary unpacks its whole bundle into a temporary folder on every launch and deletes it on exit; PyInstaller has no way to reuse that folder (`--runtime-tmpdir` only moves it), so this cost can be reduced - by a smaller bundle, no UPX (`--noupx`), and fewer imports at start - but not removed. PKDevTools no longer imports PKBrokers (about 0.4 s) until live candle data is first requested. To see where import time goes: `python -X importtime -c "import pkscreener.pkscreenercli" 2> imports.txt`.


## Monitor alerts and console colours (`pkscreener.ini`, section `[config]`)

| Setting | Default | Meaning |
|---|---|---|
| `monitorAutoFocusLatestWidget` | `y` | the widget rendered last has a thick border and is scrolled into view |
| `monitorAlertOnNewArrivals` | `y` | a symbol new to a widget blinks (the row) and beeps |
| `monitorNewArrivalBeeps` | `3` | beeps per batch of new symbols (`0` = silent) |
| `monitorNewArrivalBlinkSeconds` | `5` | how long a new symbol's row blinks (`0` = no blinking) |
| `consoleBackground` | `black` | background of the console: a colour name, `#rrggbb` or `rgb(r,g,b)` |

The multi-window UI paints its whole screen in `consoleBackground`; the classic console asks the terminal for it (OSC 10/11 - terminals that ignore these, e.g. macOS Terminal.app, keep their own background) and puts it back on exit. On any background other than black, text colours are adjusted until they have a contrast ratio of at least 4.5 against the background they are drawn on (also for highlights: text on a coloured background), so the white/yellow/cyan that suit a dark console become dark equivalents on a light one. Blinking rows are shown as alternating reverse video, because many terminals never blink.

In `RUNNER` (CI / unattended) runs there is no blinking and no beeping, and the dashboard skips its width-fitting passes: results matter there, rendering does not.

Any number of scans can be monitored: the dashboard grows by as many rows of widgets as it needs (`maxNumResultRowsInMonitor` no longer limits it), and widgets always sit where the grid puts them. A widget keeps the place it got when its first results arrived (arrival order), so later results never move the widgets already on screen, and the number of widgets per row only grows when the window gets wider or a new widget needs a place - it does not flip back and forth with every refresh.


## Talking to the bot in plain words (Telegram bot)

Users do not have to remember commands. Any message that is not a `/command` is mapped onto what PKScreener offers, as far as that can be done reliably, and the bot answers with what it understood and a **tappable command**:

> *you:* show me high volume breakouts in nifty 50  
> *bot:* 🧠 I understood: **Volume gainers** on **Nifty 50**. Tap /X_1_9 to run it.

* **What is understood:** every scan in the menus (the X scans, their sub-options such as VCP / Bollinger squeeze / candlestick patterns / reversal types / fund ownership / news, and the P predefined scans), an index (`nifty 50`, `next 50`, `nifty 100/200/500`, `smallcap`, `midcap`, `f&o`, `newly listed`; "all stocks" is the default), individual stocks (`analyse RELIANCE and TCS` -> `/X_0 RELIANCE,TCS`, `which scanners have INFY` -> `/F_0 INFY`), the bot's own functions (`subscribe` / `plans` -> `/start`, `otp` / `login` -> `/otp`, `I have paid, utr ...` -> `/check`, `help`) and `what is the free scan today?` (today's free scans). Common misspellings are tolerated.
* **Nothing runs by itself.** The user taps the suggested command, which then goes through the normal command handler - entitlements, free scans of the day and rate limits apply exactly as for a typed command - so a wrong guess costs nothing. When the request is ambiguous ("breakout", "best stocks to buy") the bot lists the closest 2-3 matches instead of guessing.
* **Only real commands are suggested:** each suggestion is checked against the commands the bot has registered. Values a command cannot carry (a custom volume ratio such as `3x`, RSI limits, an index like Bank Nifty that has no command) are said out loud and the default is used.
* **Not an LLM, on purpose:** it is a deterministic matcher over the menu texts plus hand-written synonyms (`classes/NaturalLanguageCommands.py`): instant (about 3 ms), free, offline, the user's text never leaves the process, and the same text always gives the same answer. Text it cannot map gets the normal help. A user in the middle of the owner's multi-step entry is not intercepted. To teach it a new phrase, add it to `_SYNONYMS` there (scan key `9`, or `7:4` for scan 7 sub-option 4); `test/NaturalLanguageCommands_test.py` shows the expected mappings and checks them against the bot's real command registration.

## Free scans of the day (Telegram bot)

While subscriptions are enabled, every free-plan user gets two scans free each calendar day - weekends and market holidays included: one regular scan from the `X:12` or `X:14` series and one predefined piped scan from the `P:1` series (`P_1_<n>_12`). The pick is a seeded random choice from the date (`classes/FreeScanOfTheDay.py`), so it is the same for everyone and on every restart for the whole day, needs no stored state, and never equals the previous day's pick. `ScanEntitlements.canRequestScan` allows the day's free scans (with any parameters; for the piped one, any index) and nothing else about plans changes. Free-plan users are told about them on `/start`, in their subscription info and in the `/otp` reply; paying users are not, and nothing is shown when subscriptions are off (everything is free then). `X:1` is not in the pool: its scans are already free as basic scans.

## Database failover (Turso -> encrypted SQLite backup)

Workflows that talk to the database pass `PK_BACKUP_KEY` (GitHub secret) next to `TDU`/`TAT`. The bot and
the alert-scanner job workflows also set `PK_DB_PROVIDER=auto`: Turso is used while reachable, otherwise the
database restored from the encrypted backup on `actions-data-download` serves reads. The backup itself is
produced daily by PKBrokers (`w5-workflow-db-backup.yml`); see the PKBrokers and PKDevTools READMEs.


## Owner: live plan prices in the bot

The owner sees **Plan Prices** in the bot's housekeeping buttons: each plan (`DAILY`, `PIPED`, `ALL_1D`, `ALL_1W`, `ALL_1M`,
`ALL_6M`, `ALL_1Y`) with its live price and validity. Tap a plan, then send `price`, `price days`, `- days` (days only) or
`RESET`; **Reset all** restores the defaults. `/setplan` still works. The values live in the `planconfig` table and every
place that shows or charges a price reads them: `/otp` and `/start` plan lists, subscribe buttons and confirmations, the
auto-renew text, charging, the validity of new purchases, and matching a payment amount to a plan. Changes apply at once
in the bot process that made them and within about 5 seconds in other processes. A plan's stored model id stays its
original number (31, 40, 130...), so existing subscribers are not affected by a price change.

## Owner: Admin Panel (phase 1, read-only)

Under the owner's housekeeping buttons, **🛡️ Admin Panel** opens three views: **📊 Dashboard** (registered users, paying users by
plan model, total alert balance, scan jobs and alert subscribers, alerts logged today), **📈 Intraday scan report (30d)** (per scan:
runs, average EoD %, WORKED share, ranked best first) and **🧾 Admin audit log** (newest first). Every view is recorded in the
`admin_audit` table. The owner check is the Telegram username (`OWNER_USER`); every housekeeping callback is rejected server-side
for other users.

The intraday report reads the `intraday_scan_summary` table. The intraday analysis run writes one row per scan per day (a re-run of
the same day replaces that day's row). The report is only as good as its sample: it is before brokerage, slippage and taxes, and a
few runs per scan are not evidence of profitability.

Phase 1 has no write actions. Forced OTP rotation, data deletion, forced logouts, user/plan/alert administration and version
forcing are planned for later phases, each with a two-step confirmation and an audit row.

**Phase 2 (users, entitlements, alerts):** **👤 User lookup** takes a numeric Telegram UserID and shows the plan model, OTP
validity, alert balance and standing scan subscriptions. It never shows email, mobile, the TOTP secret or the last OTP.
From there the owner can:

- **Grant a complimentary plan** (₹0): enter `ALL_1M 30` (plans `ALL_1D`, `ALL_1W`, `ALL_1M`, `ALL_6M`, `ALL_1Y`; 1-365 days).
- **Cancel a scan subscription**: enter a scan id such as `X_12_9_2.5`. The charge is reversed only if that user received no alert
  since it was taken (the existing `cancelScanSubscription` rule).

Both are writes and use a **two-step confirmation**: a confirm card with a token that is single-use, expires after 10 minutes, and
only works for the owner who asked. Every write is recorded in `admin_audit`. The existing housekeeping writes (disable and enable
subscription, balance top-up, add alert scans, plan-price edits and reset) are audited too.

Still not in the panel: forced OTP rotation, data deletion, forced logouts, version forcing (phase 3), and pktickbot administration
(item 6; its location in this checkout is not yet confirmed).

### GitHub SQLite is the primary database
* The provider is taken from the repo variable `PK_DB_PROVIDER`, else the secret of the same name, else **`sqlite`**
  (`pkscreener.ini` `dbprovider` is only the local-development default). With `sqlite`, users, subscriptions, alert
  summaries, plan config and data keys live in the encrypted `pkscreener_data.db.enc` on the `actions-data-download`
  branch (key: `PK_BACKUP_KEY`); Turso is not contacted, including the direct data-key lookup in `AssetsManager`.
* `w3-workflow-bot.yml` (PKScreener bot): one run at a time (`concurrency`, `cancel-in-progress: false`). After the bot
  exits, **whatever the exit reason**, a `Publish database to GitHub` step applies every queued write and commits the
  database; the self-trigger for the next run starts only if that step succeeded. The bot is a prebuilt binary, so
  it is given `PK_DB_PROVIDER` and `PK_BACKUP_KEY` in its real environment, and the publish step installs
  PKDevTools from the repository's `main` branch (falling back to PyPI) and refuses to pass without
  `DBManager.publishAtExit`.
* The plan PDF's key ring covers up to 90 days, and intraday analysis can go back at most 90 days (see above).

### OTP PDFs follow the daily data keys

The plan PDF (`<userid>.pdf` on `SubData`, password = OTP) carries the base key, the paid key and (paid plans) the key ring of
the last 90 days. A new day key makes older PDFs stale, so `OTPKeyRefresh.refresh_stale_pdfs` rebuilds every still-valid PDF
**with the same OTP** (OTP windows are never touched; PDFs that cannot be opened with the recorded OTP, or runs without keys,
are skipped). It runs

- right after a key changes: PKBrokers dispatches `18. Sub Data` with `subtype=refreshkeys`
  (`python3 .github/workflows/subworkflows.py --branchname SubData --refreshkeys`), and
- on every hourly Sub Data `update` run, which also covers users whose PDF was simply *kept* (they used to wait up to a week).

Rebuilt PDFs always keep the key ring, otherwise historical intraday analysis would stop working.
`OTPKeyRefresh.py` and `subworkflows.py` must be present on the `SubData` branch like `OTPMetadata.py` is; when the module is
missing the hourly update still runs and only skips the refresh.

### Publishing rules for workflows

- Market data is published only as `*.pkl.enc` / `*.db.zip.enc`. Every workflow that can stage `.pkl`/`.db` files
  (`w9`, `w15`, `w18`, `w-data-publisher`, `w-local-candle-sync`) runs a **PLAINTEXT GUARD** before `git commit` that
  unstages any plaintext `.pkl`, `.db` or `.db.zip`.
- Nothing deletes past intraday files or dated candle snapshots. `test/WorkflowDataPublishing_test.py` enforces both rules.

### Data branches follow `main` automatically

`w21-workflow-sync-data-branches.yml` runs on every push to `main` (and on demand) and merges `main` into `SubData` and `actions-data-download`, one after the other, using `scripts/sync_main_into_data_branch.sh`.

- **Conflicts:** `main` wins for every source file, whatever the kind of conflict (same-line edit, modify/delete, added on both sides).
- **Protected paths:** `results/` and `actions-data-download/` keep the branch's own files. The merge never changes, deletes or renames a file the branch already has there, even if `main` edits or deletes it. Files `main` adds there are kept. The script checks this before and after committing, and fails the run if it would be violated.
- **Safety:** no force-push. If another workflow pushes to the branch mid-sync, the merge is redone on the new tip (up to 4 times).
- **Needs:** the `CI_PAT` secret with `contents` and `workflow` scope. `GITHUB_TOKEN` cannot push changes under `.github/workflows`.
- **Tests:** `test/SyncDataBranches_test.py` runs the script against throwaway local git repos.
