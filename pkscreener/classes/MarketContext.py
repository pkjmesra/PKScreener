"""
Market context for the Nifty AI prediction (X:N:).

The AI model only looks at yesterday's Nifty candle. This module adds a separate,
transparent, rule-based layer from global cues that tend to precede the NSE open:
US indices, Brent crude, gold, USD/INR, the US 10-year yield, India VIX and a
market-level headline tone.

IMPORTANT: the tilts below are simple heuristics, not backtested signals and not
investment advice. The AI model's prediction is never altered by them; they are
presented next to it and the two are compared.

Everything is fail-soft: a factor that cannot be fetched is omitted, and
get_market_context() never raises.

Caching: results are cached in a date-stamped JSON file under the user data dir
(results/Data), which the GitHub workflows already restore/save with the stock-data
cache, so a later run on the same day reuses it instead of calling yfinance again.
"""

import glob
import json
import os
import tempfile
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from PKDevTools.classes import Archiver
from PKDevTools.classes.log import default_logger
from PKDevTools.classes.PKDateUtilities import PKDateUtilities

CACHE_FILE_PREFIX = "market_context_"
# After the NSE close the global cues are final for the day, so a long TTL is safe.
# While NSE is trading, they move, so keep the cache short.
CACHE_TTL_AFTER_HOURS_SECONDS = 6 * 3600
CACHE_TTL_TRADING_SECONDS = 15 * 60
FETCH_TIMEOUT_SECONDS = 8
MIN_FACTORS_FOR_OUTLOOK = 3


@dataclass(frozen=True)
class Factor:
    key: str
    label: str
    ticker: str
    # Rule: change >= up_threshold or <= -up_threshold tilts the market by +/- weight.
    threshold_pct: float
    # +1: a rise is good for Indian equities, -1: a rise is bad for them.
    direction: int
    weight: float


FACTORS = (
    Factor("sp500", "S&P 500", "^GSPC", 0.5, +1, 1.0),
    Factor("nasdaq", "Nasdaq", "^IXIC", 0.7, +1, 1.0),
    Factor("brent", "Brent crude", "BZ=F", 2.0, -1, 1.0),  # India imports most of its oil
    Factor("usdinr", "USD/INR", "INR=X", 0.3, -1, 1.0),  # weaker rupee, FPI outflow pressure
    Factor("us10y", "US 10Y yield", "^TNX", 2.0, -1, 0.5),
    Factor("indiavix", "India VIX", "^INDIAVIX", 5.0, -1, 1.0),
    Factor("gold", "Gold", "GC=F", 2.0, -1, 0.5),  # weak signal: risk-off proxy only
)
NEWS_WEIGHT = 0.5
NEWS_THRESHOLD = 0.1  # VADER compound score
GAP_SCORE = 2.5
CONTEXT_SCORE = 1.5


# ----------------------------------------------------------------------------
# Pure rule logic (no I/O) -- unit tested
# ----------------------------------------------------------------------------
def compute_tilts(changes: Dict[str, float], news_score: Optional[float] = None) -> List[dict]:
    """Turn each available factor's % change into a tilt of -weight, 0 or +weight."""
    tilts = []
    for f in FACTORS:
        change = changes.get(f.key)
        if change is None:
            continue
        sign = 0
        if change >= f.threshold_pct:
            sign = f.direction
        elif change <= -f.threshold_pct:
            sign = -f.direction
        tilts.append({"key": f.key, "label": f.label, "change": change, "tilt": sign * f.weight})
    if news_score is not None:
        sign = 1 if news_score >= NEWS_THRESHOLD else (-1 if news_score <= -NEWS_THRESHOLD else 0)
        tilts.append({"key": "news", "label": "News tone", "change": news_score, "tilt": sign * NEWS_WEIGHT})
    return tilts


def summarize(tilts: List[dict]) -> dict:
    """Aggregate tilts into a context label and a gap outlook."""
    if len(tilts) < MIN_FACTORS_FOR_OUTLOOK:
        return {"score": 0.0, "context": "unavailable", "gap": "insufficient data", "count": len(tilts)}
    score = sum(t["tilt"] for t in tilts)
    if score >= CONTEXT_SCORE:
        context = "positive"
    elif score <= -CONTEXT_SCORE:
        context = "negative"
    else:
        context = "mixed/neutral"
    if score >= GAP_SCORE:
        gap = "gap-up possible"
    elif score <= -GAP_SCORE:
        gap = "gap-down possible"
    else:
        gap = "no clear gap signal"
    return {"score": score, "context": context, "gap": gap, "count": len(tilts)}


def compare_with_model(model_direction: Optional[str], context: str) -> str:
    """One line on whether the AI model and the global cues agree."""
    if context in ("unavailable", "mixed/neutral") or not model_direction:
        return ""
    model = str(model_direction).upper()
    if ("BULL" in model and context == "positive") or ("BEAR" in model and context == "negative"):
        return "Model and global cues agree."
    if "BULL" in model or "BEAR" in model:
        return "Model and global cues DISAGREE - treat this prediction with extra caution."
    return ""


def format_context(data: dict, model_direction: Optional[str] = None) -> str:
    """Compact plain-text block (safe for Telegram) for the final message."""
    tilts = data.get("tilts") or []
    summary = summarize(tilts)
    if summary["context"] == "unavailable":
        return "\nGlobal context: unavailable right now (data sources did not respond)."
    arrows = {True: "up", False: "down"}
    parts = []
    for t in tilts:
        if t["key"] == "news":
            parts.append(f"News tone {t['change']:+.2f}")
        else:
            parts.append(f"{t['label']} {t['change']:+.2f}% ({arrows[t['change'] >= 0]})")
    lines = [
        "",
        f"Global context: {summary['context']} | Gap outlook: {summary['gap']}",
        "Factors: " + "; ".join(parts),
    ]
    headlines = data.get("headlines") or []
    if headlines:
        lines.append("Headlines: " + " | ".join(headlines[:2]))
    agree = compare_with_model(model_direction, summary["context"])
    if agree:
        lines.append(agree)
    lines.append("(Context is a rule-based heuristic, not backtested, and not investment advice.)")
    return "\n".join(lines)


# ----------------------------------------------------------------------------
# Data fetching (yfinance / news) -- mocked in tests
# ----------------------------------------------------------------------------
INDIA_VIX_TOKEN = "264969"
TICKS_SOURCES = (
    "https://raw.githubusercontent.com/pkjmesra/PKBrokers/main/pkbrokers/kite/examples/results/Data/ticks.json",
    "https://raw.githubusercontent.com/pkjmesra/PKScreener/actions-data-download/results/Data/ticks.json",
    "https://raw.githubusercontent.com/pkjmesra/PKScreener/actions-data-download/actions-data-download/ticks.json",
)
MAX_TICK_AGE_DAYS = 5  # covers weekends and holidays, rejects a long-dead feed


def vix_change_from_tick(instrument_data) -> Optional[float]:
    """% change of India VIX from one ticks.json entry (close vs prev_day_close), or None."""
    from datetime import datetime

    if not isinstance(instrument_data, dict):
        return None
    ohlcv = instrument_data.get("ohlcv") or {}
    close = ohlcv.get("close")
    prev_close = instrument_data.get("prev_day_close")
    if not close or not prev_close or float(prev_close) <= 0 or float(close) <= 0:
        return None
    stamp = ohlcv.get("timestamp")
    if stamp:
        try:
            ts = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
            age_days = (PKDateUtilities.currentDateTime() - ts.astimezone(PKDateUtilities.currentDateTime().tzinfo)).days
            if age_days > MAX_TICK_AGE_DAYS:
                return None
        except (ValueError, TypeError):
            return None
    return (float(close) / float(prev_close) - 1.0) * 100.0


def fetch_vix_change_from_ticks() -> Optional[float]:
    """India VIX % change from the PKBrokers ticks feed; None if unavailable/stale."""
    import requests

    for url in TICKS_SOURCES:
        try:
            response = requests.get(url, timeout=FETCH_TIMEOUT_SECONDS)
            if response.status_code != 200:
                continue
            change = vix_change_from_tick((response.json() or {}).get(INDIA_VIX_TOKEN))
            if change is not None:
                return change
        except Exception as e:
            default_logger().debug(f"MarketContext: ticks source failed ({url}): {e}")
    return None


def fetch_factor_changes() -> Dict[str, float]:
    """Latest daily % change per factor.

    India VIX comes from PKBrokers ticks when available; every other factor (and VIX,
    as a fallback) comes from ONE batched yfinance request.
    """
    import yfinance as yf

    changes: Dict[str, float] = {}
    try:
        vix = fetch_vix_change_from_ticks()
    except Exception as e:  # pragma: no cover
        default_logger().debug(f"MarketContext: VIX ticks lookup failed: {e}")
        vix = None
    if vix is not None:
        changes["indiavix"] = vix
    factors = [f for f in FACTORS if f.key not in changes]
    tickers = [f.ticker for f in factors]
    df = yf.download(
        tickers, period="10d", interval="1d", progress=False,
        auto_adjust=False, group_by="ticker", threads=False, timeout=FETCH_TIMEOUT_SECONDS,
    )
    if df is None or df.empty:
        return changes
    for f in factors:
        try:
            close = df[f.ticker]["Close"].dropna()
            if len(close) >= 2 and float(close.iloc[-2]) != 0:
                changes[f.key] = (float(close.iloc[-1]) / float(close.iloc[-2]) - 1.0) * 100.0
        except Exception as e:  # missing ticker column etc.
            default_logger().debug(f"MarketContext: no data for {f.ticker}: {e}")
    return changes


def fetch_news_tone(max_headlines: int = 6):
    """Market-level headline tone: (mean VADER compound score or None, [titles])."""
    import requests
    from xml.etree import ElementTree
    from statistics import mean
    from pkscreener.classes import NewsSentiment as ns

    response = requests.get(
        ns.NEWS_RSS_URL,
        params={"q": "Nifty OR Sensex OR RBI OR crude when:1d", "hl": "en-IN", "gl": "IN", "ceid": "IN:en"},
        headers={"User-Agent": "PKScreener/1.0 (market context)"},
        timeout=ns.REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    root = ElementTree.fromstring(response.content)
    titles = []
    for item in root.findall(".//item"):
        title = " ".join((item.findtext("title") or "").split())
        if title:
            titles.append(title)
        if len(titles) >= max_headlines:
            break
    if not titles:
        return None, []
    scores = [ns._sentiment_analyzer.polarity_scores(t)["compound"] for t in titles]
    return mean(scores), titles


# ----------------------------------------------------------------------------
# Caching
# ----------------------------------------------------------------------------
def _today() -> str:
    return PKDateUtilities.currentDateTime().strftime("%Y%m%d")


def _cache_path(day: Optional[str] = None) -> str:
    return os.path.join(Archiver.get_user_data_dir(), f"{CACHE_FILE_PREFIX}{day or _today()}.json")


def _ttl_seconds() -> int:
    try:
        trading = PKDateUtilities.isTradingTime()
    except Exception:  # pragma: no cover
        trading = False
    return CACHE_TTL_TRADING_SECONDS if trading else CACHE_TTL_AFTER_HOURS_SECONDS


def _now_ts() -> float:
    return PKDateUtilities.currentDateTime().timestamp()


def load_cached_context() -> Optional[dict]:
    """Return today's cached context if present and still within its TTL."""
    try:
        with open(_cache_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if _now_ts() - float(data.get("fetched_at", 0)) < _ttl_seconds() and data.get("tilts"):
            return data
    except (OSError, ValueError, TypeError):
        pass
    return None


def save_context_cache(data: dict) -> None:
    """Atomically write today's cache and drop earlier days' files."""
    try:
        path = _cache_path()
        folder = os.path.dirname(path)
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, path)
        for old in glob.glob(os.path.join(folder, f"{CACHE_FILE_PREFIX}*.json")):
            if os.path.abspath(old) != os.path.abspath(path):
                try:
                    os.remove(old)
                except OSError:
                    pass
    except Exception as e:  # pragma: no cover - cache is best effort
        default_logger().debug(f"MarketContext: could not write cache: {e}")


# ----------------------------------------------------------------------------
# Public entry point
# ----------------------------------------------------------------------------
def get_market_context(
    changes_fetcher: Callable[[], Dict[str, float]] = fetch_factor_changes,
    news_fetcher: Callable[[], tuple] = fetch_news_tone,
    use_cache: bool = True,
) -> dict:
    """Fetch (or load from today's cache) the factor changes, news tone and tilts. Never raises."""
    if use_cache:
        cached = load_cached_context()
        if cached is not None:
            return cached
    changes: Dict[str, float] = {}
    news_score, headlines = None, []
    try:
        changes = changes_fetcher() or {}
    except Exception as e:
        default_logger().debug(f"MarketContext: factor fetch failed: {e}")
    try:
        news_score, headlines = news_fetcher()
    except Exception as e:
        default_logger().debug(f"MarketContext: news fetch failed: {e}")
    data = {
        "fetched_at": _now_ts(),
        "changes": changes,
        "news_score": news_score,
        "headlines": list(headlines or []),
        "tilts": compute_tilts(changes, news_score),
    }
    # Only cache a useful result so a transient outage doesn't stick for hours.
    if use_cache and len(data["tilts"]) >= MIN_FACTORS_FOR_OUTLOOK:
        save_context_cache(data)
    return data
