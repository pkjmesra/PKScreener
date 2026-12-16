"""Fetch a bounded sample of recent stock headlines and summarize their tone."""

from concurrent.futures import ThreadPoolExecutor
import base64
from dataclasses import dataclass
from html import escape
from pathlib import Path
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
                    headline_cells.append(
                        f'<li><a href="{safe_url}" target="_blank" '
                        f'rel="noopener noreferrer">{title}</a></li>'
                    )
                else:
                    headline_cells.append(f"<li>{title}</li>")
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
<p class="subtitle">{escape(scan_title)} · Past 7 days · {len(outlooks)} symbols</p></div></header>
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
<footer>Sentiment describes headline wording, not a price forecast or investment advice. Click any column heading to sort.</footer>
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
