"""
Telegram HTML "card" for the Nifty AI prediction (X:N:).

Builds a compact message using only the tags Telegram's HTML parse mode supports
(<b>, <i>, <code>, <blockquote>), with emoji colour-coding by tone: green for a
positive tilt, red for negative, yellow for neutral. Telegram has no CSS colours, so
emoji are the colour. Every dynamic string is HTML-escaped, because headlines come
from an external RSS feed.

Pure functions only (no I/O), so they are easy to unit test.
"""

import re
from html import escape
from urllib.parse import quote
from typing import List, Optional

from pkscreener.classes import MarketContext as mc

TELEGRAM_MAX_LENGTH = 4096
DIVIDER = "━━━━━━━━━━━━━━━━━━"
GAUGE_SLOTS = 9
GAUGE_RANGE = 4.0  # score in [-4, +4] spans the gauge

ICONS = {
    "sp500": "🇺🇸",
    "nasdaq": "💻",
    "brent": "🛢️",
    "usdinr": "💱",
    "us10y": "🏦",
    "indiavix": "😨",
    "gold": "🥇",
    "news": "📰",
}
TONE_EMOJI = {1: "🟢", 0: "🟡", -1: "🔴"}
CONTEXT_STYLE = {
    "positive": ("🟢", "Positive"),
    "negative": ("🔴", "Negative"),
    "mixed/neutral": ("🟡", "Mixed / Neutral"),
}
GAP_STYLE = {
    "gap-up possible": "⬆️ Gap-up possible",
    "gap-down possible": "⬇️ Gap-down possible",
    "no clear gap signal": "➖ No clear gap signal",
}


def _tone(tilt: float) -> int:
    return 1 if tilt > 0 else (-1 if tilt < 0 else 0)


def gauge(score: float) -> str:
    """Nine-slot bearish-to-bullish meter with a marker at the score's position."""
    clipped = max(-GAUGE_RANGE, min(GAUGE_RANGE, score))
    pos = round((clipped + GAUGE_RANGE) / (2 * GAUGE_RANGE) * (GAUGE_SLOTS - 1))
    slots = ["▫️"] * GAUGE_SLOTS
    slots[pos] = "🔘"
    return "🔴 " + "".join(slots) + " 🟢"


def confidence_bar(percent: Optional[float]) -> str:
    """Ten-block bar for the model's own confidence (0-100)."""
    if percent is None:
        return ""
    filled = max(0, min(10, round(percent / 10)))
    return "█" * filled + "░" * (10 - filled)


def _parse_confidence(strength_text: Optional[str]) -> Optional[float]:
    match = re.search(r"(\d+(?:\.\d+)?)\s*%", strength_text or "")
    return float(match.group(1)) if match else None


def _model_direction(prediction_text: Optional[str]) -> Optional[str]:
    upper = (prediction_text or "").upper()
    if "BULLISH" in upper:
        return "BULLISH"
    if "BEARISH" in upper:
        return "BEARISH"
    return None


def _factor_line(tilt: dict) -> str:
    icon = ICONS.get(tilt["key"], "•")
    emoji = TONE_EMOJI[_tone(tilt["tilt"])]
    label = escape(str(tilt["label"]))
    if tilt["key"] == "news":
        return f"{icon} {label}  {emoji}  <code>{tilt['change']:+.2f}</code>"
    arrow = "▲" if tilt["change"] >= 0 else "▼"
    return f"{icon} {label}  {emoji}  {arrow} <code>{tilt['change']:+.2f}%</code>"


def build_prediction_html(
    prediction_text: Optional[str],
    strength_text: Optional[str],
    context_data: Optional[dict],
    market_status: str = "",
    warning_text: str = "",
) -> str:
    """Return the complete Telegram HTML message for an X:N result."""
    direction = _model_direction(prediction_text)
    lines: List[str] = ["<b>📊 NIFTY AI PREDICTION</b>"]
    if market_status:
        lines.append(f"<i>{escape(market_status.strip())}</i>")
    lines.append(DIVIDER)

    # --- AI model ---
    if direction == "BULLISH":
        lines.append("🟢📈 <b>BULLISH</b> — AI model, next session")
    elif direction == "BEARISH":
        lines.append("🔴📉 <b>BEARISH</b> — AI model, next session")
    else:
        lines.append("🤖 <b>AI model</b>")
    if prediction_text:
        lines.append(escape(prediction_text.strip()))
    confidence = _parse_confidence(strength_text)
    if confidence is not None:
        lines.append(f"🎯 Model signal strength <code>{confidence_bar(confidence)}</code> <b>{confidence:g}%</b>")
        lines.append("<i>Distance of the model output from 50/50 — not a probability.</i>")
    elif strength_text:
        lines.append(f"🎯 {escape(strength_text.strip())}")

    # --- Global context ---
    tilts = (context_data or {}).get("tilts") or []
    summary = mc.summarize(tilts)
    lines.append(DIVIDER)
    if summary["context"] == "unavailable":
        lines.append("<b>🌍 Global context</b>")
        lines.append("⚪ Unavailable right now (data sources did not respond).")
    else:
        emoji, label = CONTEXT_STYLE[summary["context"]]
        lines.append(f"<b>🌍 Global context</b>  {emoji} <b>{label}</b>")
        lines.append(f"🚦 Gap outlook: <b>{GAP_STYLE[summary['gap']]}</b>")
        lines.append(gauge(summary["score"]))
        lines.append("")
        lines.extend(_factor_line(t) for t in tilts)

        headlines = (context_data or {}).get("headlines") or []
        if headlines:
            body = "\n".join(f"• {escape(h)}" for h in headlines[:3])
            lines.append(f"<blockquote expandable>📰 Headlines\n{body}</blockquote>")

        agreement = mc.compare_with_model(direction, summary["context"])
        if agreement:
            icon = "🤝" if "agree" in agreement and "DISAGREE" not in agreement else "⚠️"
            lines.append(f"{icon} <b>{escape(agreement)}</b>")

    if warning_text and warning_text.strip():
        lines.append(DIVIDER)
        lines.append(f"⏰ {escape(warning_text.strip())}")

    lines.append(DIVIDER)
    lines.append("<i>Context is a rule-based heuristic, not backtested, and not investment advice.</i>")
    message = "\n".join(lines)
    # PKDevTools' send_message truncates the URL-ENCODED text at 4096 characters, and each
    # emoji encodes to ~12 characters, so budget on the encoded length to never cut a tag.
    if _encoded_len(message) > TELEGRAM_MAX_LENGTH:
        # Drop the optional headlines block first, then the warning, rather than send
        # a truncated (invalid HTML) message.
        message = re.sub(r"<blockquote expandable>.*?</blockquote>\n?", "", message, flags=re.S)
    if _encoded_len(message) > TELEGRAM_MAX_LENGTH and warning_text:
        message = message.replace(f"{DIVIDER}\n⏰ {escape(warning_text.strip())}\n", "", 1)
    return message


def _encoded_len(text: str) -> int:
    return len(quote(text))
