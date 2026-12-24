[![MADE-IN-INDIA](https://img.shields.io/badge/MADE%20WITH%20%E2%9D%A4%20IN-INDIA-orange?style=for-the-badge)](https://en.wikipedia.org/wiki/India) [![GitHub release (latest by date)](https://img.shields.io/github/v/release/pkjmesra/PKScreener?style=for-the-badge)](#) [![GitHub all releases](https://img.shields.io/github/downloads/pkjmesra/PKScreener/total?color=Green&label=Downloads&style=for-the-badge)](#) [![MADE_WITH](https://img.shields.io/badge/BUILT%20USING-PYTHON-yellow?style=for-the-badge&logo=python&logoColor=yellow)](https://www.python.org/)

## What's New?
1. [v0.46.20261224.957] release
Fixed the issue with buy/sell signal generation:
* Earlier we accepted flat bars as bearish confirmation. Sell signals fired on doji days.
* A stock breaking down on 3x volume has already flushed sellers — the next bar is often a bounce. A stock grinding down on 0.6x volume has not flushed - the trend typically continues. The current filter did the opposite.
* The Above/Below overrides at the end of the signal block both landed on the same bar (a Below fires the day after an Above). Downstream callers did df[df.Buy] and df[df.Sell] separately and double-counted the same stock.
* addBearishSellSignals implements MACD crossover, bearish engulfing, and RSI-falling-from-overbought — three of the highest-value Sell signals — but none of them fired. Now they do.
* Every scan used the same min_strength regardless of context. In a range-bound market most "Buy" signals are failed breakouts. In a strong trend most "Sell" signals are pullbacks. The gate (_detect_market_regime) now adapts the threshold without needing per-scan code.
* Daily breakouts against the weekly trend were the single largest source of failed signals. This is now the cheapest, most effective filter.
* Breakouts from a stock that was underperforming its own history had low follow-through. This required no external data and is valid on every scan.
* Per-stock normalisation removes the biggest source of cross-sectional bias in the scans now — large caps get systematically different volume signals than small caps using volume percentile.
* RSI divergence is now the highest-value reversal indicator available with the data we already have. It fires rarely but when it does, follow-through is materially above the base rate.
* A Buy signal where the stop is 8 % away and the prior high is 2 % away has negative expected value even if the signal is technically correct. The Risk/Reward (RR) gate removes these structurally bad trades.
* Signal_Strength * 16 + price_bonus turned out more to be a decoration — an arbitrary formula that no user could successfully interpret. Empirical calibration makes confidence actionable (and, over time, honest). Now it's added.
* The outcome-recording option is now added. It belongs in the daily evaluation loop where we check whether yesterday's signals worked. Wiring it up wherever we do post-market analysis is still pending but would be done soon.
* A 2.5x multiple for a large-cap and a 2.5x multiple for a micro-cap select completely different universes. Percentile equalises them (e.g. X:12:9:P95:). That's corrected now, though, there's still some more work left to fix some edge cases.
* A stock in a long-term uptrend has an RSI distribution centred around 60. a stock in a downtrend around 40. RSI < 54 selects healthy-uptrend stocks for "oversold" scans — the wrong universe. So, percentile support is added, but still needs to be integrated with. Will follow up in the future release. e.g. X:0:5:0:P60:i 1m
* For scans #1, #2, #17, #23, #48, #49 — appended a compression criterion before the breakout criterion. Meaning: on the day before the breakout, ATR(14) < 0.8 x ATR(50). A breakout from a compressed base has a much higher follow-through rate than one from an extended range. This is the single most effective breakout filter.
* For scans #2, #17, #23, #48 — appended/added close-in-top-quartile. Meaning: (close - low) / (high - low) >= 0.75 on the breakout bar. Weak closes (below the midpoint) produce the majority of failed breakouts.
* For scans #15, #16, #19, #25, #45, #47 — appended/added SMA-200 slope check. Meaning: (SMA-200[-1] - SMA-200[-20]) / SMA-200[-20] < 0. Sell signals in a market where SMA-200 is rising are pullbacks, not trend reversals.

## Older Releases
* [https://github.com/pkjmesra/PKScreener/releases] : Discarded to save on storage costs!

## Downloads
| Operating System                                                                                         | Executable File                                                                                                                                                                                             |
| -------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ![Windows](https://img.shields.io/badge/Windows-0078D6?style=for-the-badge&logo=windows&logoColor=white) | [![Windows][Windows-badge]][Windows]                                                                                                                                                                        |
| ![Linux](https://img.shields.io/badge/Linux-FCC624?style=for-the-badge&logo=linux&logoColor=black)       | [![Linux(x64)][Linux-badge_x64]][Linux_x64] [![Linux(arm64)][Linux-badge_arm64]][Linux_arm64]                                                                                                               |
| ![Mac OS](https://img.shields.io/badge/mac%20os-D3D3D3?style=for-the-badge&logo=apple&logoColor=000000)  | [![Mac OS(x64)][Mac OS-badge_x64]][Mac OS_x64] [![Mac OS(arm64)][Mac OS-badge_arm64]][Mac OS_arm64] ([Read Installation Guide](https://github.com/pkjmesra/PKScreener/blob/main/INSTALLATION.md#for-macos)) |

## How to use?

[**Click Here**](https://github.com/pkjmesra/PKScreener) to read the documentation. You can also read it at https://pkscreener.readthedocs.io/en/latest/?badge=latest

## Join our Community Discussion

[**Click Here**](https://github.com/pkjmesra/PKScreener/discussions) to join the community discussion and see what other users are doing!

## Facing an Issue? Found a Bug?

[**Click Here**](https://github.com/pkjmesra/PKScreener/issues/new/choose) to open an Issue so we can fix it for you!

## Want to Contribute?

[**Click Here**](https://github.com/pkjmesra/PKScreener/blob/main/CONTRIBUTING.md) before you start working with us on new features!

## Disclaimer:
* DO NOT use the result provided by the software solely to make your trading decisions.
* Always backtest and analyze the stocks manually before you trade.
* The Author(s) and the software will not be held liable for any losses.

## License
* MIT: https://github.com/pkjmesra/PKScreener/blob/main/LICENSE

[Windows-badge]: https://img.shields.io/badge/Windows-0078D6?logo=windows&logoColor=white
[Windows]: https://github.com/pkjmesra/PKScreener/releases/download/0.46.20261224.957/pkscreenercli.exe
[Linux-badge_x64]: https://img.shields.io/badge/Linux(x64)-FCC624?logo=linux&logoColor=black
[Linux_x64]: https://github.com/pkjmesra/PKScreener/releases/download/0.46.20261224.957/pkscreenercli_x64.bin
[Linux-badge_arm64]: https://img.shields.io/badge/Linux(arm64)-FCC624?logo=linux&logoColor=black
[Linux_arm64]: https://github.com/pkjmesra/PKScreener/releases/download/0.46.20261224.957/pkscreenercli_arm64.bin
[macOS-badge]: https://img.shields.io/badge/macOS-pip%20install-D3D3D3?logo=apple&logoColor=000000
[macOS-badge]: https://img.shields.io/badge/macOS-pip%20install-D3D3D3?logo=apple&logoColor=000000
[Mac OS-badge_x64]: https://img.shields.io/badge/mac%20os(x64)-D3D3D3?logo=apple&logoColor=000000
[Mac OS_x64]: https://github.com/pkjmesra/PKScreener/releases/download/0.46.20260615.927/pkscreenercli_x64.run
[Mac OS-badge_arm64]: https://img.shields.io/badge/mac%20os(arm64)-D3D3D3?logo=apple&logoColor=000000
[Mac OS_arm64]: https://github.com/pkjmesra/PKScreener/releases/download/0.46.20260615.927/pkscreenercli_arm64.run