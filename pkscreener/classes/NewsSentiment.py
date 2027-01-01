"""Fetch fresh Indian market headlines and summarize their intraday sentiment and catalysts."""

from concurrent.futures import ThreadPoolExecutor
import base64
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import escape
from pathlib import Path
import re
from threading import Lock
from time import monotonic
from typing import Iterable, Optional
from urllib.parse import urlsplit
from xml.etree import ElementTree

import requests
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer


NEWS_RSS_URL = "https://news.google.com/rss/search"
NEWS_CACHE_TTL_SECONDS = 600
WIRE_CACHE_TTL_SECONDS = 300
MAX_NEWS_SYMBOLS = 5
MAX_HEADLINES_PER_SYMBOL = 3
MAX_NEWS_WORKERS = 6
REQUEST_TIMEOUT = (1.5, 3.0)
WIRE_REQUEST_TIMEOUT = (1.5, 3.5)
MAX_SUMMARY_LENGTH = 3500
DEFAULT_MAX_AGE_HOURS = 48
WEEKEND_MAX_AGE_HOURS = 72
DEDUP_SIMILARITY_THRESHOLD = 0.65

# Live Indian market RSS wires fetched once per cache window (shared across all symbols)
INDIAN_MARKET_WIRE_FEEDS: tuple[tuple[str, str], ...] = (
    ("CNBC-TV18", "https://www.cnbctv18.com/commonfeeds/v1/cne/rss/market.xml"),
    ("CNBC-TV18", "https://www.cnbctv18.com/commonfeeds/v1/cne/rss/business.xml"),
    ("Moneycontrol", "https://www.moneycontrol.com/rss/buzzingstocks.xml"),
    ("Moneycontrol", "https://www.moneycontrol.com/rss/marketreports.xml"),
    ("Moneycontrol", "https://www.moneycontrol.com/rss/business.xml"),
    (
        "Economic Times",
        "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms",
    ),
    ("LiveMint", "https://www.livemint.com/rss/markets"),
    ("LiveMint", "https://www.livemint.com/rss/companies"),
    ("Business Standard", "https://www.business-standard.com/rss/markets-106.rss"),
    ("Business Standard", "https://www.business-standard.com/rss/companies-101.rss"),
)

TIER1_INDIAN_SOURCES = {
    "cnbc-tv18",
    "cnbctv18",
    "moneycontrol",
    "economic times",
    "the economic times",
    "livemint",
    "mint",
    "business standard",
    "ndtv profit",
    "bq prime",
    "financial express",
    "business today",
    "business line",
    "the hindu businessline",
    "nse",
    "bse",
}

INDIAN_MEDIA_SITES_QUERY = (
    "site:cnbctv18.com OR site:moneycontrol.com OR "
    "site:economictimes.indiatimes.com OR site:livemint.com OR "
    "site:business-standard.com"
)

# Common NSE ticker -> company-name aliases for wire headline matching
SYMBOL_ALIASES: dict[str, tuple[str, ...]] = {
    "RELIANCE": ("reliance industries", "ril"),
    "TCS": ("tata consultancy",),
    "HDFCBANK": ("hdfc bank",),
    "ICICIBANK": ("icici bank",),
    "SBIN": ("state bank of india", "state bank", "sbi"),
    "INFY": ("infosys",),
    "BHARTIARTL": ("bharti airtel", "airtel"),
    "ITC": ("itc ltd", "itc limited"),
    "KOTAKBANK": ("kotak mahindra bank", "kotak bank"),
    "LT": ("larsen & toubro", "larsen and toubro", "l&t"),
    "HINDUNILVR": ("hindustan unilever", "hul"),
    "AXISBANK": ("axis bank",),
    "BAJFINANCE": ("bajaj finance",),
    "BAJAJFINSV": ("bajaj finserv",),
    "MARUTI": ("maruti suzuki",),
    "TATAMOTORS": ("tata motors",),
    "TATASTEEL": ("tata steel",),
    "SUNPHARMA": ("sun pharma", "sun pharmaceutical"),
    "M&M": ("mahindra & mahindra", "mahindra and mahindra"),
    "ASIANPAINT": ("asian paints",),
    "HCLTECH": ("hcl tech", "hcl technologies"),
    "TECHM": ("tech mahindra",),
    "WIPRO": ("wipro",),
    "ULTRACEMCO": ("ultratech cement", "ultratech"),
    "TITAN": ("titan company",),
    "ADANIENT": ("adani enterprises",),
    "ADANIPORTS": ("adani ports",),
    "JSWSTEEL": ("jsw steel",),
    "POWERGRID": ("power grid",),
    "COALINDIA": ("coal india",),
    "INDUSINDBK": ("indusind bank",),
    "DRREDDY": ("dr reddy", "dr. reddy"),
    "CIPLA": ("cipla",),
    "DIVISLAB": ("divi's lab", "divis lab"),
    "APOLLOHOSP": ("apollo hospitals", "apollo hospital"),
    "EICHERMOT": ("eicher motors", "royal enfield"),
    "HEROMOTOCO": ("hero motocorp",),
    "BAJAJ-AUTO": ("bajaj auto",),
    "NESTLEIND": ("nestle india",),
    "BRITANNIA": ("britannia",),
    "SBILIFE": ("sbi life",),
    "HDFCLIFE": ("hdfc life",),
    "BPCL": ("bharat petroleum",),
    "IOC": ("indian oil",),
    "HINDALCO": ("hindalco",),
    "GRASIM": ("grasim",),
    "BEL": ("bharat electronics",),
    "HAL": ("hindustan aeronautics",),
    "VEDL": ("vedanta",),
    "PIDILITIND": ("pidilite",),
    "JIOFIN": ("jio financial",),
    "DMART": ("avenue supermarts", "dmart", "d-mart"),
    "ZOMATO": ("zomato", "eternal"),
    "ETERNAL": ("eternal", "zomato"),
    "PAYTM": ("paytm", "one97"),
    "BANKBARODA": ("bank of baroda",),
    "CANBK": ("canara bank",),
    "PNB": ("punjab national bank",),
    "INDIGO": ("interglobe aviation", "indigo"),
}

# Ultra-short or English-word tickers require stock/market context when matched by bare ticker
AMBIGUOUS_SHORT_SYMBOLS = {"IT", "ON", "ALL", "BEL", "HAL", "IOC", "LT", "OIL", "TI", "VI"}

# Domain-specific Indian market catalyst patterns: (label, weight_delta, compiled_regex)
_CATALYST_PATTERNS: tuple[tuple[str, float, re.Pattern[str]], ...] = (
    # Bullish catalysts
    (
        "Order Win",
        0.42,
        re.compile(
            r"\b(bags?\s+order|wins?\s+(rs\.?|₹|\$)?\s*[\d,.]*\s*(crore|cr|mn|bn)?\s*(order|contract|deal|project)"
            r"|order\s+win|secures?\s+(order|contract)|awarded\s+(contract|order)|letter\s+of\s+award|\bloa\b\s+worth)",
            re.IGNORECASE,
        ),
    ),
    (
        "Earnings Beat",
        0.40,
        re.compile(
            r"\b(beats?\s+estimates?|profit\s+(jumps?|surges?|soars?|doubles?|rises?\s+\d+%)"
            r"|net\s+profit\s+(up|rises?|jumps?|surges?)|record\s+(profit|revenue|ebitda)"
            r"|strong\s+q[1-4]|guidance\s+raised|raises?\s+guidance|margin\s+expansion)",
            re.IGNORECASE,
        ),
    ),
    (
        "USFDA Approval",
        0.45,
        re.compile(
            r"\b((us)?fda\s+(nod|approves?|approval|clears?|clearance)|anda\s+approval"
            r"|eir\s+(received|issued)|zero\s+observations?|nai\s+status)",
            re.IGNORECASE,
        ),
    ),
    (
        "Buyback/Bonus",
        0.32,
        re.compile(
            r"\b(share\s+buyback|buyback\s+at|bonus\s+(issue|shares?)|stock\s+split"
            r"|special\s+dividend|interim\s+dividend)",
            re.IGNORECASE,
        ),
    ),
    (
        "Brokerage Upgrade",
        0.32,
        re.compile(
            r"\b(upgrades?\s+to\s+buy|upgraded\s+to\s+buy|initiates?\s+(coverage\s+with\s+)?buy"
            r"|target\s+price\s+(raised|hiked|up)|raises?\s+target\s+price|\boutperform\b|\boverweight\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "Upper Circuit",
        0.38,
        re.compile(
            r"\b(upper\s+circuit|locked\s+in\s+\d+%?\s*upper|hits?\s+(52-week|all-time|record)\s+high)",
            re.IGNORECASE,
        ),
    ),
    (
        "Regulatory Relief",
        0.35,
        re.compile(
            r"\b(rbi\s+(lifts?|removes?|approves?)|sebi\s+(clears?|approves?)|merger\s+approved|demerger\s+approved)",
            re.IGNORECASE,
        ),
    ),
    # Bearish catalysts
    (
        "USFDA 483/Action",
        -0.48,
        re.compile(
            r"\b(form\s+483|(us)?fda\s+(warning|issues?\s+\d+\s+observations?|import\s+alert|oai)"
            r"|warning\s+letter|official\s+action\s+indicated)",
            re.IGNORECASE,
        ),
    ),
    (
        "Regulatory Action",
        -0.50,
        re.compile(
            r"\b(sebi\s+(bars?|bans?|fines?|penalises?|penalizes?|slaps?\s+penalty|notice)"
            r"|rbi\s+(bars?|bans?|restricts?|imposes?|curbs?|fines?)"
            r"|(ed|it|income\s+tax|cbi)\s+(raids?|searches?|attaches?)|fraud|defaulted?\s+on|insolvency|\bnclt\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "Earnings Miss",
        -0.42,
        re.compile(
            r"\b(misses?\s+estimates?|profit\s+(falls?|drops?|plunges?|slumps?|tumbles?|declines?)"
            r"|net\s+loss|loss\s+widens?|weak\s+q[1-4]|guidance\s+cut|cuts?\s+guidance|margin\s+contraction)",
            re.IGNORECASE,
        ),
    ),
    (
        "Block Sale/Discount",
        -0.36,
        re.compile(
            r"\b(promoter\s+(sells?|offloads?|dumps?|trims?\s+stake)|block\s+deal.*discount"
            r"|sells?\s+[\d.]+%?\s*stake\s+at\s+.*discount|pledged\s+shares?)",
            re.IGNORECASE,
        ),
    ),
    (
        "Brokerage Downgrade",
        -0.35,
        re.compile(
            r"\b(downgrades?\s+to\s+(sell|underperform|reduce)|downgraded\s+to\s+(sell|underperform|reduce)"
            r"|target\s+price\s+(cut|slashed|lowered)|cuts?\s+target\s+price|\bunderperform\b|\bunderweight\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "Lower Circuit",
        -0.42,
        re.compile(
            r"\b(lower\s+circuit|hits?\s+52-week\s+low|crashes?\s+\d+%|plunges?\s+\d+%|tumbles?\s+\d+%)",
            re.IGNORECASE,
        ),
    ),
    (
        "Leadership/Ops Risk",
        -0.32,
        re.compile(
            r"\b((ceo|cfo|md)\s+(resigns?|quits?|steps?\s+down)|plant\s+shutdown|fire\s+at\s+.*plant)",
            re.IGNORECASE,
        ),
    ),
)

_FINANCIAL_LEXICON_UPDATES: dict[str, float] = {
    "outperform": 2.2,
    "overweight": 1.8,
    "bullish": 2.0,
    "breakout": 1.6,
    "buyback": 1.8,
    "dividend": 1.4,
    "upgrade": 2.0,
    "upgraded": 2.0,
    "surges": 2.2,
    "soars": 2.3,
    "rallies": 2.0,
    "jumps": 1.9,
    "underperform": -2.2,
    "underweight": -1.8,
    "bearish": -2.0,
    "downgrade": -2.2,
    "downgraded": -2.2,
    "plunges": -2.4,
    "slumps": -2.2,
    "tumbles": -2.1,
    "crashes": -2.5,
    "penalty": -2.0,
    "raids": -2.3,
    "fraud": -3.0,
    "default": -2.5,
}

_NON_WORD_RE = re.compile(r"[^a-z0-9]+")
_STOCK_CONTEXT_RE = re.compile(
    r"\b(stock|share|shares|nse|bse|ltd|limited|q[1-4]|profit|revenue|order|target|brokerage|circuit|dividend)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class NewsHeadline:
    title: str
    source: str
    url: str
    compound_score: float
    published_at: Optional[datetime] = None
    age_label: str = ""
    catalysts: tuple[str, ...] = ()


@dataclass(frozen=True)
class StockNewsOutlook:
    symbol: str
    tone: str
    headlines: tuple[NewsHeadline, ...] = ()
    error: Optional[str] = None


@dataclass(frozen=True)
class _WireItem:
    title: str
    description: str
    source: str
    url: str
    published_at: Optional[datetime]
    search_blob: str


_sentiment_analyzer = SentimentIntensityAnalyzer()
_sentiment_analyzer.lexicon.update(_FINANCIAL_LEXICON_UPDATES)

_news_cache: dict[str, tuple[float, StockNewsOutlook]] = {}
_news_cache_lock = Lock()

_wire_cache: tuple[float, tuple[_WireItem, ...]] = (0.0, ())
_wire_cache_lock = Lock()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _max_age_hours(now_utc: Optional[datetime] = None) -> int:
    now = now_utc or _utc_now()
    # Monday / weekend runs include Friday post-market & weekend catalysts
    return WEEKEND_MAX_AGE_HOURS if now.weekday() in (0, 5, 6) else DEFAULT_MAX_AGE_HOURS


def _parse_pub_date(raw_date: Optional[str]) -> Optional[datetime]:
    if not raw_date:
        return None
    text = raw_date.strip()
    if not text:
        return None
    try:
        parsed = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _format_age_label(
    published_at: Optional[datetime], now_utc: Optional[datetime] = None
) -> str:
    if published_at is None:
        return ""
    now = now_utc or _utc_now()
    delta_seconds = max(int((now - published_at).total_seconds()), 0)
    if delta_seconds < 3600:
        return f"{max(delta_seconds // 60, 1)}m ago"
    if delta_seconds < 86400:
        return f"{delta_seconds // 3600}h ago"
    return f"{delta_seconds // 86400}d ago"


def _recency_weight(
    published_at: Optional[datetime], now_utc: Optional[datetime] = None
) -> float:
    if published_at is None:
        return 0.65
    now = now_utc or _utc_now()
    age_hours = max((now - published_at).total_seconds() / 3600.0, 0.0)
    if age_hours <= 6.0:
        return 1.0
    if age_hours <= 24.0:
        return 0.75
    if age_hours <= 48.0:
        return 0.45
    return 0.25


def _source_authority_weight(source: str) -> float:
    return 1.2 if source.strip().lower() in TIER1_INDIAN_SOURCES else 1.0


def _score_headline(title: str) -> tuple[float, tuple[str, ...]]:
    base = _sentiment_analyzer.polarity_scores(title)["compound"]
    catalyst_labels: list[str] = []
    catalyst_delta = 0.0
    for label, delta, pattern in _CATALYST_PATTERNS:
        if pattern.search(title):
            catalyst_labels.append(label)
            catalyst_delta += delta
    combined = max(-1.0, min(1.0, base + catalyst_delta))
    return round(combined, 4), tuple(catalyst_labels[:2])


def _classify_score(score: float) -> str:
    if score >= 0.05:
        return "positive ✅"
    if score <= -0.05:
        return "negative 🔴"
    return "neutral 🟠"


def _clean_title_and_source(raw_title: str, raw_source: str) -> tuple[str, str]:
    title = " ".join((raw_title or "").split())
    source = " ".join((raw_source or "").split())
    if source and title.endswith(f" - {source}"):
        title = title[: -(len(source) + 3)].strip()
    return title, source or "Market News"


def _title_tokens(title: str) -> set[str]:
    return {
        tok
        for tok in _NON_WORD_RE.sub(" ", title.lower()).split()
        if len(tok) > 2
    }


def _is_duplicate_headline(candidate: str, existing_titles: list[set[str]]) -> bool:
    cand_tokens = _title_tokens(candidate)
    if not cand_tokens:
        return False
    for prev_tokens in existing_titles:
        union = cand_tokens | prev_tokens
        if union and (len(cand_tokens & prev_tokens) / len(union)) >= DEDUP_SIMILARITY_THRESHOLD:
            return True
    return False


def _symbol_match_patterns(symbol: str) -> tuple[re.Pattern[str], ...]:
    sym = symbol.upper()
    patterns = [re.compile(rf"(?<![A-Z0-9]){re.escape(sym)}(?![A-Z0-9])", re.IGNORECASE)]
    for alias in SYMBOL_ALIASES.get(sym, ()):
        patterns.append(
            re.compile(rf"(?<![A-Z0-9]){re.escape(alias)}(?![A-Z0-9])", re.IGNORECASE)
        )
    return tuple(patterns)


def _wire_item_matches_symbol(item: _WireItem, symbol: str, patterns: tuple[re.Pattern[str], ...]) -> bool:
    # Check company aliases first (always high precision)
    for alias_pattern in patterns[1:]:
        if alias_pattern.search(item.search_blob):
            return True
    # Bare ticker match
    if patterns[0].search(item.search_blob):
        if symbol.upper() in AMBIGUOUS_SHORT_SYMBOLS:
            return bool(_STOCK_CONTEXT_RE.search(item.search_blob))
        return True
    return False


def _fetch_single_wire_feed(source_name: str, url: str) -> list[_WireItem]:
    response = requests.get(
        url,
        headers={"User-Agent": "PKScreener/1.0 (Indian market news wire)"},
        timeout=WIRE_REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    root = ElementTree.fromstring(response.content)
    now = _utc_now()
    max_age = _max_age_hours(now)
    items: list[_WireItem] = []
    for node in root.findall(".//item"):
        raw_title = node.findtext("title") or ""
        link = (node.findtext("link") or "").strip()
        if not raw_title or not link:
            continue
        pub_dt = _parse_pub_date(node.findtext("pubDate"))
        if pub_dt is not None:
            age_hours = (now - pub_dt).total_seconds() / 3600.0
            if age_hours > max_age:
                continue
        raw_desc = " ".join(re.sub(r"<[^>]+>", " ", node.findtext("description") or "").split())
        title, resolved_source = _clean_title_and_source(
            raw_title, node.findtext("source") or source_name
        )
        items.append(
            _WireItem(
                title=title,
                description=raw_desc[:300],
                source=resolved_source,
                url=link,
                published_at=pub_dt,
                search_blob=f"{title} {raw_desc[:300]}",
            )
        )
    return items


def _get_market_wire_items() -> tuple[_WireItem, ...]:
    global _wire_cache
    with _wire_cache_lock:
        cached_at, cached_items = _wire_cache
        if cached_items and (monotonic() - cached_at) < WIRE_CACHE_TTL_SECONDS:
            return cached_items

    collected: list[_WireItem] = []
    with ThreadPoolExecutor(max_workers=min(MAX_NEWS_WORKERS, len(INDIAN_MARKET_WIRE_FEEDS))) as executor:
        futures = [
            executor.submit(_fetch_single_wire_feed, src, url)
            for src, url in INDIAN_MARKET_WIRE_FEEDS
        ]
        for future in futures:
            try:
                collected.extend(future.result())
            except (requests.RequestException, ElementTree.ParseError, ValueError):
                continue

    result = tuple(collected)
    with _wire_cache_lock:
        _wire_cache = (monotonic(), result)
    return result


def _build_ranked_headlines(
    raw_candidates: list[tuple[str, str, str, Optional[datetime]]],
    now_utc: Optional[datetime] = None,
) -> list[NewsHeadline]:
    now = now_utc or _utc_now()
    max_age = _max_age_hours(now)
    scored: list[tuple[float, NewsHeadline]] = []
    seen_urls: set[str] = set()
    seen_title_tokens: list[set[str]] = []

    for raw_title, raw_source, url, pub_dt in raw_candidates:
        if not raw_title or not url or url in seen_urls:
            continue
        if pub_dt is not None and ((now - pub_dt).total_seconds() / 3600.0) > max_age:
            continue
        title, source = _clean_title_and_source(raw_title, raw_source)
        if not title or _is_duplicate_headline(title, seen_title_tokens):
            continue
        score, catalysts = _score_headline(title)
        recency = _recency_weight(pub_dt, now)
        authority = _source_authority_weight(source)
        rank_key = (recency * authority) + (0.35 * abs(score)) + (0.25 if catalysts else 0.0)
        headline = NewsHeadline(
            title=title,
            source=source,
            url=url,
            compound_score=score,
            published_at=pub_dt,
            age_label=_format_age_label(pub_dt, now),
            catalysts=catalysts,
        )
        scored.append((rank_key, headline))
        seen_urls.add(url)
        seen_title_tokens.append(_title_tokens(title))

    scored.sort(
        key=lambda pair: (
            pair[0],
            pair[1].published_at.timestamp() if pair[1].published_at else 0.0,
        ),
        reverse=True,
    )
    return [item for _, item in scored[:MAX_HEADLINES_PER_SYMBOL]]


def _weighted_outlook_score(
    headlines: Iterable[NewsHeadline], now_utc: Optional[datetime] = None
) -> float:
    now = now_utc or _utc_now()
    total_weight = 0.0
    weighted_sum = 0.0
    for headline in headlines:
        weight = _recency_weight(headline.published_at, now) * _source_authority_weight(
            headline.source
        )
        weighted_sum += headline.compound_score * weight
        total_weight += weight
    return (weighted_sum / total_weight) if total_weight > 0 else 0.0


def _fetch_google_news_rss(symbol: str, query: str) -> list[tuple[str, str, str, Optional[datetime]]]:
    response = requests.get(
        NEWS_RSS_URL,
        params={
            "q": query,
            "hl": "en-IN",
            "gl": "IN",
            "ceid": "IN:en",
        },
        headers={"User-Agent": "PKScreener/1.0 (stock headline outlook)"},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    root = ElementTree.fromstring(response.content)
    items: list[tuple[str, str, str, Optional[datetime]]] = []
    for item in root.findall(".//item"):
        title = " ".join((item.findtext("title") or "").split())
        url = (item.findtext("link") or "").strip()
        if not title or not url:
            continue
        source = " ".join((item.findtext("source") or "Google News").split())
        pub_dt = _parse_pub_date(item.findtext("pubDate"))
        items.append((title, source, url, pub_dt))
    return items


def _fetch_symbol_news(
    symbol: str, wire_items: tuple[_WireItem, ...] = ()
) -> StockNewsOutlook:
    now = _utc_now()
    patterns = _symbol_match_patterns(symbol)
    raw_candidates: list[tuple[str, str, str, Optional[datetime]]] = [
        (item.title, item.source, item.url, item.published_at)
        for item in wire_items
        if _wire_item_matches_symbol(item, symbol, patterns)
    ]

    # Supplement with fresh 24h Indian financial media RSS if live wire has fewer than target hits
    if len(raw_candidates) < MAX_HEADLINES_PER_SYMBOL:
        aliases = SYMBOL_ALIASES.get(symbol.upper(), ())
        term = f'("{symbol}" OR "{aliases[0]}")' if aliases else f'"{symbol}"'
        primary_query = f"{term} ({INDIAN_MEDIA_SITES_QUERY}) when:1d"
        google_items = _fetch_google_news_rss(symbol, primary_query)
        if not google_items and not raw_candidates:
            # Broader 48h Indian stock fallback only when 24h financial-media query is empty
            fallback_query = f'{term} (stock OR share OR NSE) when:2d'
            google_items = _fetch_google_news_rss(symbol, fallback_query)
        raw_candidates.extend(google_items)

    headlines = _build_ranked_headlines(raw_candidates, now_utc=now)
    tone = (
        _classify_score(_weighted_outlook_score(headlines, now_utc=now))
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
    """Fetch fresh same-day/48h headlines for at most ``max_symbols`` unique symbols."""
    symbol_limit = max(int(max_symbols), 0)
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
        wire_items = _get_market_wire_items()
        with ThreadPoolExecutor(
            max_workers=min(MAX_NEWS_WORKERS, len(pending))
        ) as executor:
            futures = {
                executor.submit(_fetch_symbol_news, symbol, wire_items): symbol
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
    """Format headline tone, freshness, catalysts, and source links as plain text."""
    outlooks = list(outlooks)
    if not outlooks:
        return ""

    lines = [
        "News outlook (Latest 24-48h market news. Not a price forecast):"
    ]
    for outlook in outlooks:
        candidate_lines = [f"{outlook.symbol}: {outlook.tone}"]
        if not outlook.error:
            for headline in outlook.headlines:
                meta = [headline.source]
                if headline.age_label:
                    meta.append(headline.age_label)
                if headline.catalysts:
                    meta.append(", ".join(headline.catalysts))
                candidate_lines.append(
                    f"  - {headline.title} ({' · '.join(meta)}) {headline.url}"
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
        "News outlook (Latest 24-48h market news. Not a price forecast):"
    ]
    for candidate_line in _format_news_outlook_html_lines(outlooks):
        if not _append_bounded_lines(lines, [candidate_line]):
            break
    return "\n".join(lines)


def _format_news_outlook_html_lines(
    outlooks: Iterable[StockNewsOutlook],
) -> Iterable[str]:
    news_counter = 0
    for outlook in outlooks:
        yield (
            f"🚥🚥🚥🚥🚥🚥🚥🚥🚥<br />"
            f"📍<b>{escape(outlook.symbol)}</b>: "
            f"<i><u>{escape(outlook.tone)}</u></i>"
        )
        if outlook.error:
            continue
        for headline in outlook.headlines:
            safe_title = escape(headline.title)
            safe_source = escape(headline.source)
            parsed_url = urlsplit(headline.url)
            if parsed_url.scheme in {"http", "https"} and parsed_url.netloc:
                safe_url = escape(headline.url, quote=True)
                headline_markup = (
                    f'<a href="{safe_url}">{safe_title}</a> ({safe_source})'
                )
            else:
                headline_markup = f"{safe_title} ({safe_source})"
            suffix_parts = []
            if headline.age_label:
                suffix_parts.append(f"<i>{escape(headline.age_label)}</i>")
            if headline.catalysts:
                suffix_parts.append(
                    f"<code>{escape(', '.join(headline.catalysts))}</code>"
                )
            if suffix_parts:
                headline_markup = f"{headline_markup} · {' · '.join(suffix_parts)}"
            yield f"<b>{news_counter + 1}.</b>👉{headline_markup}"
            news_counter += 1


def write_news_outlook_html_report(
    outlooks: Iterable[StockNewsOutlook],
    file_path: str,
    scan_title: str,
) -> str:
    """Write a branded, sortable HTML report for all stock news outlooks."""
    outlooks = list(outlooks)
    logo_path = Path(__file__).resolve().parents[2] / "screenshots" / "logo.png"
    logo_markup = (
        f'<img class="logo" src="data:image/png;base64,'
        f'{base64.b64encode(logo_path.read_bytes()).decode("ascii")}" '
        f'alt="PKScreener logo">'
        if logo_path.is_file()
        else '<div class="wordmark">PKScreener</div>'
    )
    rows = []
    for outlook in outlooks:
        tone = outlook.tone.lower()
        if tone.startswith("positive"):
            marker, tone_class = "🟢", "positive"
        elif tone.startswith("negative"):
            marker, tone_class = "🔴", "negative"
        elif tone.startswith("neutral"):
            marker, tone_class = "🟠", "neutral"
        else:
            marker, tone_class = "⚪", "unavailable"
        if outlook.headlines and not outlook.error:
            headline_cells = []
            sources = []
            for headline in outlook.headlines:
                title = escape(headline.title)
                parsed_url = urlsplit(headline.url)
                if parsed_url.scheme in {"http", "https"} and parsed_url.netloc:
                    safe_url = escape(headline.url, quote=True)
                    item_html = (
                        f'<a href="{safe_url}" target="_blank" '
                        f'rel="noopener noreferrer">{title}</a>'
                    )
                else:
                    item_html = title
                tags = []
                if headline.age_label:
                    tags.append(
                        f'<span class="age">{escape(headline.age_label)}</span>'
                    )
                for cat in headline.catalysts:
                    tags.append(
                        f'<span class="catalyst">{escape(cat)}</span>'
                    )
                if tags:
                    item_html = f"{item_html} {' '.join(tags)}"
                headline_cells.append(f"<li>{item_html}</li>")
                sources.append(headline.source)
            headlines_markup = f"<ul>{''.join(headline_cells)}</ul>"
            source_text = ", ".join(dict.fromkeys(sources))
        else:
            headlines_markup = "<span class=\"muted\">No recent headlines</span>"
            source_text = "—"
        rows.append(
            "<tr>"
            f'<td data-sort-value="{escape(outlook.symbol.upper(), quote=True)}">'
            f"<strong>{escape(outlook.symbol)}</strong></td>"
            f'<td data-sort-value="{escape(tone_class, quote=True)}">'
            f'<span class="badge {tone_class}">{marker} '
            f"{escape(outlook.tone)}</span></td>"
            f'<td data-sort-value="{escape(" ".join(h.title for h in outlook.headlines), quote=True)}">'
            f"{headlines_markup}</td>"
            f'<td data-sort-value="{escape(source_text, quote=True)}">'
            f"{escape(source_text)}</td>"
            "</tr>"
        )
    html_report = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PKScreener News Outlook - {escape(scan_title)}</title>
<style>
:root {{ color-scheme: light; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; color: #17211b; background: #f3f7f4; }}
body {{ margin: 0; padding: 24px; }}
main {{ max-width: 1200px; margin: auto; }}
header {{ display: flex; align-items: center; gap: 20px; padding: 20px 24px; background: #101914; color: white; border-radius: 14px 14px 0 0; }}
.logo {{ width: 104px; height: 104px; object-fit: contain; border-radius: 50%; }}
.wordmark {{ color: #52f45f; font-size: 24px; font-weight: 800; }}
h1 {{ margin: 0 0 6px; font-size: 24px; }}
.subtitle {{ margin: 0; color: #c4d2c7; }}
.table-wrap {{ overflow-x: auto; background: white; border-radius: 0 0 14px 14px; box-shadow: 0 8px 26px #14271a18; }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{ padding: 13px 15px; border-bottom: 1px solid #e6ece7; text-align: left; vertical-align: top; }}
th {{ position: sticky; top: 0; background: #e8f8e9; color: #173c20; }}
th button {{ border: 0; padding: 0; background: transparent; color: inherit; font: inherit; font-weight: 700; cursor: pointer; }}
th button::after {{ content: " ↕"; color: #54745a; }}
tbody tr:hover {{ background: #f5fbf5; }}
ul {{ margin: 0; padding-left: 19px; }}
li + li {{ margin-top: 7px; }}
a {{ color: #1769aa; }}
.badge {{ display: inline-block; padding: 5px 9px; border-radius: 999px; font-weight: 650; white-space: nowrap; }}
.age {{ display: inline-block; margin-left: 6px; padding: 1px 6px; border-radius: 999px; font-size: 11px; color: #46544a; background: #eef3ef; }}
.catalyst {{ display: inline-block; margin-left: 4px; padding: 1px 7px; border-radius: 999px; font-size: 11px; font-weight: 600; color: #1b4332; background: #d8f3dc; }}
.positive {{ color: #12652b; background: #dff6e4; }}
.negative {{ color: #962e2e; background: #ffe3e1; }}
.neutral {{ color: #79500a; background: #fff1ca; }}
.unavailable {{ color: #505b54; background: #edf0ed; }}
.muted, footer {{ color: #647168; }}
footer {{ padding: 14px 4px; font-size: 13px; }}
@media (max-width: 640px) {{ body {{ padding: 10px; }} header {{ padding: 15px; }} .logo {{ width: 64px; height: 64px; }} h1 {{ font-size: 19px; }} th, td {{ padding: 10px; }} }}
</style>
</head>
<body>
<main>
<header>{logo_markup}<div><h1>News Outlook</h1>
<p class="subtitle">{escape(scan_title)} · Latest 24–48h market news · {len(outlooks)} symbols</p></div></header>
<div class="table-wrap">
<table id="newsTable">
<thead><tr>
<th><button type="button" onclick="sortNews(0)">Symbol</button></th>
<th><button type="button" onclick="sortNews(1)">Outlook</button></th>
<th><button type="button" onclick="sortNews(2)">Headlines</button></th>
<th><button type="button" onclick="sortNews(3)">Source</button></th>
</tr></thead>
<tbody>{''.join(rows)}</tbody>
</table>
</div>
<footer>Sentiment reflects headline wording and market catalysts, not a price forecast or investment advice. Click any column heading to sort.</footer>
</main>
<script>
const sortDirections = {{}};
function sortNews(column) {{
  const table = document.getElementById("newsTable");
  const body = table.tBodies[0];
  const rows = Array.from(body.rows);
  const ascending = sortDirections[column] !== true;
  sortDirections[column] = ascending;
  rows.sort((a, b) => {{
    const left = a.cells[column].dataset.sortValue || a.cells[column].textContent.trim();
    const right = b.cells[column].dataset.sortValue || b.cells[column].textContent.trim();
    return left.localeCompare(right, undefined, {{numeric: true, sensitivity: "base"}}) * (ascending ? 1 : -1);
  }});
  rows.forEach(row => body.appendChild(row));
}}
</script>
</body>
</html>"""
    report_path = Path(file_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(html_report, encoding="utf-8")
    return str(report_path)


def _append_bounded_lines(lines: list[str], candidate_lines: list[str]) -> bool:
    for line in candidate_lines:
        if len("\n".join(lines + [line])) > MAX_SUMMARY_LENGTH:
            lines.append("Additional headlines omitted due to message size.")
            return False
        lines.append(line)
    return True