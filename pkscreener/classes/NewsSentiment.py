"""Fetch a bounded sample of recent stock headlines and summarize their tone."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from html import escape
from statistics import mean
from threading import Lock
from time import monotonic
from typing import Iterable, Optional
from urllib.parse import urlsplit
from xml.etree import ElementTree

import requests
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer


NEWS_RSS_URL = "https://news.google.com/rss/search"
NEWS_CACHE_TTL_SECONDS = 900
MAX_NEWS_SYMBOLS = 5
MAX_HEADLINES_PER_SYMBOL = 2
MAX_NEWS_WORKERS = 5
REQUEST_TIMEOUT = (1.5, 2.5)
MAX_SUMMARY_LENGTH = 3500


@dataclass(frozen=True)
class NewsHeadline:
    title: str
    source: str
    url: str
    compound_score: float


@dataclass(frozen=True)
class StockNewsOutlook:
    symbol: str
    tone: str
    headlines: tuple[NewsHeadline, ...] = ()
    error: Optional[str] = None


_sentiment_analyzer = SentimentIntensityAnalyzer()
_news_cache: dict[str, tuple[float, StockNewsOutlook]] = {}
_news_cache_lock = Lock()


def _classify_score(score: float) -> str:
    if score >= 0.05:
        return "positive ✅"
    if score <= -0.05:
        return "negative 🔴"
    return "neutral 🟠"


def _fetch_symbol_news(symbol: str) -> StockNewsOutlook:
    response = requests.get(
        NEWS_RSS_URL,
        params={
            "q": f'"{symbol}" stock when:7d',
            "hl": "en-IN",
            "gl": "IN",
            "ceid": "IN:en",
        },
        headers={"User-Agent": "PKScreener/1.0 (stock headline outlook)"},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    root = ElementTree.fromstring(response.content)

    headlines = []
    for item in root.findall(".//item"):
        title = " ".join((item.findtext("title") or "").split())
        url = (item.findtext("link") or "").strip()
        if not title or not url:
            continue
        source = " ".join((item.findtext("source") or "Google News").split())
        score = _sentiment_analyzer.polarity_scores(title)["compound"]
        headlines.append(
            NewsHeadline(
                title=title,
                source=source,
                url=url,
                compound_score=score,
            )
        )
        if len(headlines) >= MAX_HEADLINES_PER_SYMBOL:
            break

    tone = (
        _classify_score(mean(headline.compound_score for headline in headlines))
        if headlines
        else "no recent headlines"
    )
    return StockNewsOutlook(symbol=symbol, tone=tone, headlines=tuple(headlines))


def _get_cached_news(symbol: str) -> Optional[StockNewsOutlook]:
    with _news_cache_lock:
        cached = _news_cache.get(symbol)
        if cached is None:
            return None
        cached_at, outlook = cached
        if monotonic() - cached_at >= NEWS_CACHE_TTL_SECONDS:
            del _news_cache[symbol]
            return None
        return outlook


def _cache_news(outlook: StockNewsOutlook) -> None:
    with _news_cache_lock:
        if len(_news_cache) >= 500:
            expired = [
                symbol
                for symbol, (cached_at, _) in _news_cache.items()
                if monotonic() - cached_at >= NEWS_CACHE_TTL_SECONDS
            ]
            for symbol in expired:
                del _news_cache[symbol]
            if len(_news_cache) >= 500:
                oldest = min(_news_cache, key=lambda key: _news_cache[key][0])
                del _news_cache[oldest]
        _news_cache[outlook.symbol] = (monotonic(), outlook)


def fetch_news_outlooks(
    symbols: Iterable[str], max_symbols: int = MAX_NEWS_SYMBOLS
) -> list[StockNewsOutlook]:
    """Fetch recent headlines for at most ``max_symbols`` unique symbols."""
    symbol_limit = min(max(int(max_symbols), 0), MAX_NEWS_SYMBOLS)
    if symbol_limit == 0:
        return []

    ordered_symbols = []
    seen = set()
    for value in symbols:
        symbol = str(value).strip().upper()
        if "." in symbol:
            symbol = symbol.split(".", 1)[0]
        if symbol and symbol not in seen:
            seen.add(symbol)
            ordered_symbols.append(symbol)
        if len(ordered_symbols) >= symbol_limit:
            break

    results: dict[str, StockNewsOutlook] = {}
    pending = []
    for symbol in ordered_symbols:
        cached = _get_cached_news(symbol)
        if cached is None:
            pending.append(symbol)
        else:
            results[symbol] = cached

    if pending:
        with ThreadPoolExecutor(
            max_workers=min(MAX_NEWS_WORKERS, len(pending))
        ) as executor:
            futures = {
                executor.submit(_fetch_symbol_news, symbol): symbol
                for symbol in pending
            }
            for future, symbol in futures.items():
                try:
                    outlook = future.result()
                except (requests.RequestException, ElementTree.ParseError, ValueError) as exc:
                    outlook = StockNewsOutlook(
                        symbol=symbol,
                        tone="unavailable",
                        error=str(exc),
                    )
                results[symbol] = outlook
                if outlook.error is None:
                    _cache_news(outlook)

    return [results[symbol] for symbol in ordered_symbols]


def format_news_outlooks(outlooks: Iterable[StockNewsOutlook]) -> str:
    """Format headline tone and source links as plain text."""
    outlooks = list(outlooks)
    if not outlooks:
        return ""

    lines = [
        "News outlook (Past 7 days. Not a price forecast):"
    ]
    for outlook in outlooks:
        candidate_lines = [f"{outlook.symbol}: {outlook.tone}"]
        if not outlook.error:
            for headline in outlook.headlines:
                candidate_lines.append(
                    f"  - {headline.title} ({headline.source}) {headline.url}"
                )
        if not _append_bounded_lines(lines, candidate_lines):
            break
    return "\n".join(lines)


def format_news_outlooks_html(outlooks: Iterable[StockNewsOutlook]) -> str:
    """Format headlines as Telegram HTML with concise clickable titles."""
    outlooks = list(outlooks)
    if not outlooks:
        return ""

    lines = [
        "News outlook (Past 7 days. Not a price forecast):"
    ]
    newsCounter = 0
    for outlook in outlooks:
        candidate_lines = [f"🚥🚥🚥🚥🚥🚥🚥🚥🚥<br />📍<b>{escape(outlook.symbol)}</b>: <i><u>{escape(outlook.tone)}</u></i>"]
        if not outlook.error:
            for headline in outlook.headlines:
                safe_title = escape(headline.title)
                safe_source = escape(headline.source)
                parsed_url = urlsplit(headline.url)
                if parsed_url.scheme in {"http", "https"} and parsed_url.netloc:
                    safe_url = escape(headline.url, quote=True)
                    candidate_lines.append(
                        f'<b>{newsCounter+1}.</b>👉<a href="{safe_url}"><i>{safe_title}</i></a>'
                    )
                else:
                    candidate_lines.append(f"<b>{newsCounter+1}.</b>👉<i>{safe_title}</i> (<b>{safe_source}</b>)")
                newsCounter += 1
        if not _append_bounded_lines(lines, candidate_lines):
            break
    return "\n".join(lines)


def _append_bounded_lines(lines: list[str], candidate_lines: list[str]) -> bool:
    for line in candidate_lines:
        if len("\n".join(lines + [line])) > MAX_SUMMARY_LENGTH:
            lines.append("Additional headlines omitted due to message size.")
            return False
        lines.append(line)
    return True
