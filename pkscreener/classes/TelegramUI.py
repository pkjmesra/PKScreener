"""
Shared Telegram HTML presentation for every user-facing PKScreener bot response.

One place decides how a response looks, so /start, /help, /otp, /check, scan
confirmations, errors and scan outcomes share the same visual language:

* a bold titled header with an icon, divider lines, and one emoji per kind of line;
* status cards (success / error / warning / info / working) with a matching icon;
* tappable command lists (commands are deliberately NOT wrapped in <b>/<code>, so
  Telegram keeps them tappable).

Rules every builder follows:
* Only tags Telegram's HTML parse mode supports are emitted (<b>, <i>, <u>, <code>,
  <pre>, <a>, <blockquote>).
* Every dynamic value (names, hierarchies, API errors...) is HTML-escaped. Callers
  pass trusted markup only via the ``trusted_html`` parameters.
* The result never exceeds ``MAX_HTML_LENGTH`` characters and is never cut inside a
  tag: optional list lines are dropped from the end instead of truncating the text.

Pure functions only (no I/O), so they are trivially unit-testable.
"""

import re
from html import escape as _escape
from typing import Iterable, List, Optional, Sequence, Tuple

# Telegram's limit is 4096; leave headroom for a title/footers added by callers
# (editMessageText prepends a version line).
MAX_HTML_LENGTH = 3900
DIVIDER = "━━━━━━━━━━━━━━━━━━"

KIND_ICON = {
    "success": "✅",
    "error": "❌",
    "warning": "⚠️",
    "info": "ℹ️",
    "working": "⏳",
    "stop": "🛑",
    "premium": "💎",
}
DONATE_UPI_URL = "https://tinyurl.com/v7h3t233"
UPI_ID_TEXT = "PKScreener@APL"
DISCLAIMER_URL = "https://pkjmesra.github.io/PKScreener/Disclaimer.txt"
TOS_URL = "https://pkjmesra.github.io/PKScreener/tos.txt"


def esc(value) -> str:
    """HTML-escape any dynamic value (None becomes an empty string)."""
    return "" if value is None else _escape(str(value), quote=False)


def link(label: str, url: str) -> str:
    """A trusted-URL anchor; the label is escaped, the URL attribute is quoted/escaped."""
    return f'<a href="{_escape(url, quote=True)}">{esc(label)}</a>'


def title(icon: str, text: str) -> str:
    return f"<b>{icon} {esc(text)}</b>"


def kv(icon: str, label: str, value, code: bool = False) -> str:
    """One 'icon <b>label</b>  value' line; code=True makes the value tap-to-copy."""
    shown = f"<code>{esc(value)}</code>" if code else esc(value)
    return f"{icon} <b>{esc(label)}</b>  {shown}"


def command_line(command: str, label: str = "", icon: str = "▸") -> str:
    """'▸ /X_0 — label'. The command stays plain text so Telegram keeps it tappable."""
    command = esc(command)
    return f"{icon} {command} — {esc(label)}" if label else f"{icon} {command}"


def _assemble(parts: Sequence[Optional[str]]) -> str:
    return "\n".join(p for p in parts if p is not None)


def _fit(head: List[str], items: List[str], tail: List[str], limit: int) -> str:
    """Join head + items + tail, dropping items from the end until it fits the limit."""
    if len(_assemble(head + items + tail)) <= limit:
        return _assemble(head + items + tail)
    kept = list(items)
    while True:
        omitted = len(items) - len(kept)
        more = [f"<i>…and {omitted} more. Send /help to see them.</i>"] if omitted else []
        text = _assemble(head + kept + more + tail)
        if len(text) <= limit or not kept:
            return text
        kept.pop()


def card(
    heading: str,
    icon: str = "📊",
    lines: Iterable[str] = (),
    items: Iterable[str] = (),
    footer: Optional[str] = None,
    limit: int = MAX_HTML_LENGTH,
) -> str:
    """
    Generic card.

    ``lines`` are trusted, pre-built HTML lines that are always kept; ``items`` are
    optional list lines that are dropped from the end if the card would be too long;
    ``footer`` is a trusted HTML line.
    """
    head = [title(icon, heading), DIVIDER]
    head += list(lines)
    items = list(items)
    tail = ([DIVIDER] if items or footer else []) + ([footer] if footer else [])
    if items:
        head.append("")
    return _fit(head, items, tail, limit)


def status_card(kind: str, heading: str, detail: str = "", footer: Optional[str] = None) -> str:
    """Compact success/error/warning/info card. ``detail`` is escaped plain text."""
    icon = KIND_ICON.get(kind, "ℹ️")
    lines = [esc(detail)] if detail else []
    return card(heading, icon=icon, lines=lines, footer=footer)


def status_line(kind: str, text: str) -> str:
    """One-line status message, e.g. '✅ Workflow triggered'. Text is escaped."""
    return f"{KIND_ICON.get(kind, 'ℹ️')} {esc(text)}"


def donation_footer(sponsor_url: str) -> str:
    return (
        f"💖 Show your love! Donate: UPI {link('PKScreener@APL', DONATE_UPI_URL)}"
        f" · {link('sponsor', sponsor_url)}"
    )


# ----------------------------------------------------------------------------
# Screen builders
# ----------------------------------------------------------------------------
def welcome_card(
    first_name,
    commands: Sequence[Tuple[str, str]],
    version: str = "",
    subscription_enabled: bool = False,
    piped_only: bool = False,
    free_scan_html: str = "",
) -> str:
    """/start main menu. ``commands`` is a list of (command, label). ``free_scan_html``: the free scans of
    the day (trusted markup from FreeScanOfTheDay.message_html), shown to free-plan users."""
    ver = f" v{version}" if version else ""
    head_lines = []
    if piped_only:
        head_lines.append("🔗 Piped scanners: tap /P. Or pick any scanner below.")
    else:
        head_lines.append(f"👋 Welcome <b>{esc(first_name)}</b>!")
        head_lines.append("🧭 Tap a scanner below, or type a command.")
    head_lines.append("")
    if free_scan_html:
        head_lines.append(free_scan_html)
        head_lines.append("")
    head_lines.append(command_line("/otp", "login OTP for the desktop console", "🔐"))
    if subscription_enabled:
        head_lines.append(command_line("/pay", "pay via UPI and enable your subscription", "💳"))
    items = [command_line(cmd, label) for cmd, label in commands]
    footer = _assemble([
        "📜 By using this, you agreed to the "
        f"{link('Disclaimer', DISCLAIMER_URL)} and {link('Terms of Service', TOS_URL)}. "
        "🔄 /start restarts the session.",
    ])
    return card(f"PKScreener{ver}", icon="📈", lines=head_lines, items=items, footer=footer)


def command_menu_card(
    heading: str,
    commands: Sequence[Tuple[str, str]],
    intro: str = "",
    footer: str = "🔄 /start to restart the session.",
) -> str:
    """'Choose an option' style menus and /help."""
    lines = [esc(intro)] if intro else []
    return card(heading, icon="🧭", lines=lines, items=[command_line(c, l) for c, l in commands], footer=footer)


def help_card(commands: Sequence[Tuple[str, str]], subscription_enabled: bool = True) -> str:
    lines = [
        "🚀 Begin with /start (recommended) and hit send, or choose an option:",
        "",
        command_line("/otp", "login OTP for the desktop console", "🔐"),
    ]
    if subscription_enabled:
        lines.append(command_line("/pay", "pay via UPI and enable your subscription", "💳"))
    return card("PKScreener help", icon="🆘", lines=lines, items=[command_line(c, l) for c, l in commands],
                footer="🔄 We recommend you start with /start")


def otp_card(user_id, otp_value, plan_details_html: str = "", free_scan_html: str = "") -> str:
    """/otp success. ``plan_details_html`` is trusted markup from AlertSubs.otpPlanDetails."""
    lines = [
        kv("🆔", "UserID", user_id, code=True),
        kv("🔑", "OTP", otp_value, code=True),
        "<i>Use these to log in to the PKScreener desktop console. Tap a value to copy it.</i>",
    ]
    if plan_details_html and plan_details_html.strip():
        lines.append("")
        lines.append(plan_details_html.strip("\n"))
    if free_scan_html:
        lines.append("")
        lines.append(free_scan_html)
    return card("Your PKScreener login", icon="🔐", lines=lines)


def otp_unavailable_card(user_id) -> str:
    return status_card(
        "warning", "Could not generate your OTP",
        "Please try again in a little while or reach out to @ItsOnlyPK.",
        footer=kv("🆔", "UserID", user_id, code=True),
    )


def request_submitted_card(option_choices, sponsor_url: str) -> str:
    return card(
        "Request received", icon="✅",
        lines=[
            kv("🎯", "Scan", option_choices),
            "⏳ You will receive the notification/results in about 1–2 minutes.",
        ],
        footer=donation_footer(sponsor_url),
    )


def not_implemented_card(command) -> str:
    return status_card("info", "Not available yet", f"{command} is not implemented yet. Here is what you can use:")


def error_card() -> str:
    return status_card("error", "Something went wrong",
                       "We hit an unexpected error. Please try again with /start.")


def goodbye_card(more_info_url: str, community_url: str = "https://t.me/PKScreener") -> str:
    return card(
        "See you next time!", icon="👋",
        lines=[f"📚 {link('Documentation', more_info_url)}", f"💬 Join the community: {link('t.me/PKScreener', community_url)}"],
        footer="🔄 /start to begin a new session.",
    )


def premium_required_card(subscription_enabled: bool) -> str:
    lines = ["Thank you for choosing Intraday Monitor!"]
    if subscription_enabled:
        lines += [
            "💎 This scan is for premium subscribers, and your account is not subscribed yet.",
            command_line("/OTP", "see all premium options", "🔐"),
            "",
            "🆓 Free options you can try:",
            command_line("/X_0 StockCode1,StockCode2", "scan your own stock codes"),
            command_line("/X_N", "Nifty AI prediction"),
            command_line("/X_1", "Nifty 50 scan"),
        ]
    return card("Premium scan" if subscription_enabled else "Intraday Monitor",
                icon="💎" if subscription_enabled else "📡", lines=lines,
                footer="🔄 /start to restart the session.")


def utr_found_card(transaction: dict, note: str = "") -> str:
    lines = [kv("🔹", str(k), v) for k, v in (transaction or {}).items()]
    lines.append("")
    lines.append(note or "Your subscription is being enabled shortly. Please check /otp in a couple of minutes.")
    return card("Payment found", icon="✅", lines=lines, footer="🙏 Thank you for trusting PKScreener!")


def payment_card() -> str:
    """/pay: the permanent UPI QR code is sent as a photo with this caption."""
    return card("Pay with UPI", icon="💳",
                lines=[kv("🆔", "UPI ID", UPI_ID_TEXT, code=True),
                       "Scan the code above with any UPI app, then tap <b>I've paid</b>."])


def payment_proof_card() -> str:
    """Asked after 'I've paid' (or /check with no number): a screenshot or the UTR typed out."""
    return card("Confirm your payment", icon="🧾",
                lines=["Send a screenshot of the payment, or type the 12-digit UTR."],
                footer="⏳ Waiting for up to 15 minutes")


def payment_received_card() -> str:
    """The UTR is confirmed; the writer credits it on its next run (a few minutes) and confirms in a message."""
    return card("Payment received", icon="✅",
                lines=["Your subscription is being activated. You will get a confirmation here in a few minutes."])


def payment_already_credited_card() -> str:
    return card("Already credited", icon="ℹ️",
                lines=["This payment is already credited to your account. Nothing was charged twice."])


def payment_reused_card() -> str:
    """Shown when the UTR belongs to another account. Nothing is credited; the owner is alerted."""
    return card("Payment already used", icon="⚠️",
                lines=["This payment has already been used on another PKScreener account, so it was <b>not</b> credited.",
                       "Each payment works only once. If this is a mistake, contact @ItsOnlyPK."])


def payment_setup_card() -> str:
    return status_card("warning", "Payments are being set up",
                       "Please try again in a few minutes.")


def utr_not_found_card() -> str:
    return card("No payment found yet", icon="🔎",
                lines=["No payment matches that UTR yet. Wait a minute and try again."])


def utr_usage_card() -> str:
    return payment_proof_card()


def no_results_card(scan_hierarchy) -> str:
    return status_card("info", "No scan results", f"Nothing matched for {scan_hierarchy}.")


def bot_unavailable_card(text: str) -> str:
    return status_card("warning", "PKScreener bot is unavailable", text)



_TAG_RE = re.compile(r"<(/?)([a-zA-Z-]+)([^>]*)>")
_RESTART_RE = re.compile(r"\s*Click /start if you want to restart the session\.?\s*$", re.I)


def safe_truncate_html(text: str, limit: int = 4000) -> str:
    """
    Truncate HTML to ``limit`` characters without leaving a cut tag or unclosed tags
    (either makes Telegram reject the whole message). Cuts at a line boundary.
    """
    if text is None or len(text) <= limit:
        return text
    cut = text[:limit]
    newline = cut.rfind("\n")
    if newline > limit // 2:
        cut = cut[:newline]
    cut = re.sub(r"<[^>]*$", "", cut)  # a tag cut in the middle
    stack = []
    for match in _TAG_RE.finditer(cut):
        closing, name = match.group(1), match.group(2).lower()
        if closing:
            if name in stack:
                while stack and stack.pop() != name:
                    pass
        elif not match.group(0).endswith("/>"):
            stack.append(name)
    return cut + "".join(f"</{name}>" for name in reversed(stack))


def menu_text_card(cmd_text: str, heading: str = "Choose an option") -> str:
    """
    Turn the legacy 'Choose an option' command text (lines such as
    '/X_1 for Scanners > Nifty 50', plus a few free-text instruction lines) into a card.
    Everything is escaped; command lines keep their command as plain tappable text.
    """
    lines, items = [], []
    for raw in str(cmd_text or "").splitlines():
        line = _RESTART_RE.sub("", raw).strip()
        if not line or re.fullmatch(r"Click /start.*", line, re.I):
            continue
        (items if line.startswith("/") else lines).append(
            command_line(line) if line.startswith("/") else f"💡 {esc(line)}"
        )
    return card(heading, icon="🧭", lines=lines, items=items, footer="🔄 /start to restart the session.")


def premium_blocked_card(scan_request, is_backtest: bool = False) -> str:
    kind = "Backtest" if is_backtest else "Scan"
    return card(
        "Premium " + kind.lower(), icon="💎",
        lines=[
            kv("🎯", kind, scan_request),
            f"💎 This {kind.lower()} is for premium subscribers, and your account is not subscribed yet.",
            command_line("/OTP", "see all premium options", "🔐"),
            "",
            "🆓 Free options you can try:",
            command_line("/X_0 StockCode1,StockCode2", "scan your own stock codes"),
            command_line("/X_N", "Nifty AI prediction"),
            command_line("/X_1", "Nifty 50 scan"),
        ],
        footer="🔄 /start to restart the session.",
    )


def backtest_links_card(option_choices, links: Sequence[Tuple[str, str]]) -> str:
    """``links`` is a list of (label, url)."""
    return card(
        "Backtest reports", icon="🧪",
        lines=[kv("🎯", "Backtest", option_choices), "Here are the results:"],
        items=[f"📄 {link(label, url)}" for label, url in links],
        footer="🔄 /start to restart the session.",
    )


def subscribe_prompt_card(scan_id) -> str:
    return card(
        "Get automated alerts?", icon="🔔",
        lines=[
            kv("🎯", "Scan", scan_id),
            "⚠️ Before subscribing, check your alerts balance and current subscriptions with /OTP.",
            "⏰ Alerts run during market hours (NSE, IST).",
            "",
            "💳 Pick a package below:",
            "▸ this one scan for a day",
            "▸ auto-renew daily from your alerts balance, for as long as it lasts",
            "▸ an All_Scans package: every alert you subscibe to for a day, week, month, 6 months or a year",
            "",
            "<i>The charge is deducted from your alerts balance when you pick a plan.</i>",
        ],
    )


# ----------------------------------------------------------------------------
# Scan result captions (photo / document / media-group captions are limited to 1024 chars)
# ----------------------------------------------------------------------------
CAPTION_LIMIT = 1024
BOT_URL = "https://t.me/nse_pkscreener_bot"
_ENTITY_OK = re.compile(r"&(?!(?:amp|lt|gt|quot|#\d+|#x[0-9a-fA-F]+);)")


def legacy_amp(text: str) -> str:
    """
    The old pipeline replaced every '&' with 'n' because a raw '&' broke Telegram's HTML.
    Valid entities we now emit (&amp; &lt; &gt; ...) must survive, so only a bare '&'
    is replaced.
    """
    return _ENTITY_OK.sub("n", str(text))


def strip_tags(html_text: str) -> str:
    """Plain text of a (possibly tagged, possibly pre-escaped) string."""
    import html as _html
    return _html.unescape(re.sub(r"<[^>]+>", "", str(html_text or ""))).strip()


def scan_stats_line(found: int, elapsed_seconds, queue_wait_seconds=None, capped_at: Optional[int] = None) -> str:
    """'🔎 6 stocks · ⏱ 2s · 🕒 14s queue' (adds '+' and 'top N' when the list was capped)."""
    plus = "+" if capped_at else ""
    parts = [f"🔎 <b>{int(found)}{plus}</b> {'stock' if int(found) == 1 else 'stocks'}", f"⏱ {int(elapsed_seconds)}s"]
    if queue_wait_seconds is not None and int(queue_wait_seconds) > 0:
        parts.append(f"🕒 {int(queue_wait_seconds)}s queue")
    if capped_at:
        parts.append(f"top {int(capped_at)} shown")
    return " · ".join(parts)


def compliance_footer() -> str:
    """Bot link, Disclaimer and TOS hyperlinks, plus the agreement and exit notice."""
    return (
        f"🤖 {link('@nse_pkscreener_bot', BOT_URL)} for more scans · "
        f"By using this, you agreed to 📜 {link('Disclaimer', DISCLAIMER_URL)} | "
        f"{link('TOS', TOS_URL)}."
    )


def scan_caption(
    title_html: str,
    stats_html: str = "",
    table_text: str = "",
    limit: int = CAPTION_LIMIT,
    heading_icon: str = "📊",
) -> str:
    """
    The caption of the main scan-result image.

    Layout: title (once), one compact stats line, the sample table in <pre>, optional
    'attachments / share' hint, and the compliance footer. To fit ``limit`` the optional
    hint is dropped first, then sample rows from the bottom. The title, the bot link,
    the Disclaimer and TOS links are always kept.
    """
    head = f"<b>{heading_icon} {esc(strip_tags(title_html))}</b>" if title_html else ""
    footer = compliance_footer()
    hint = "📎 Open the attachments for more · 📣 Share on social media"
    table_lines = [ln for ln in str(table_text or "").splitlines() if ln.strip()]

    def build(rows: int, with_hint: bool) -> str:
        shown = table_lines[:rows]
        pre = f"<pre>{esc(chr(10).join(shown))}</pre>" if shown else ""
        return "\n".join(p for p in (head, stats_html, pre, hint if with_hint else "", footer) if p)

    for with_hint in (True, False):
        if len(build(len(table_lines), with_hint)) <= limit:
            return build(len(table_lines), with_hint)
    # Keep the table header lines (first 2) and as many rows as fit.
    for rows in range(len(table_lines) - 1, 1, -1):
        candidate = build(rows, False)
        if len(candidate) <= limit:
            return candidate
    return build(0, False)


def kite_basket_caption(transaction_type: str = "") -> str:
    """Attachment caption for the Kite basket order file (the scan title is NOT repeated)."""
    side = f" ({esc(transaction_type)})" if transaction_type else ""
    return f"🛒 Review the Kite (Zerodha) basket order{side}"


NEWS_ATTACHMENT_CAPTION = "📰 News outlook for these stocks"
RESULTS_FILE_CAPTION = "📎 Full results spreadsheet"


def backtest_caption(title_html: str) -> str:
    return card_caption(
        "Backtest data", "🧪",
        [f"For the stocks in <b>{esc(strip_tags(title_html))}</b>.",
         f"📚 More past backtests: {link('Backtest reports', 'https://pkjmesra.github.io/PKScreener/BacktestReports.html')}"],
    )


def card_caption(heading: str, icon: str, lines: Sequence[str]) -> str:
    """A caption-sized card: title line plus lines (no divider, to save characters)."""
    return "\n".join([title(icon, heading)] + list(lines))


def corporate_actions_caption(table_text: str, limit: int = CAPTION_LIMIT) -> str:
    return scan_caption("Stocks with dividends / bonus / splits", "", table_text, limit=limit, heading_icon="🏷️")


def barometer_caption() -> str:
    return "\n".join([
        title("🌍", "Global Market Barometer"),
        "India market performance (top) and valuation (bottom).",
        compliance_footer(),
    ])


# ----------------------------------------------------------------------------
# Long preformatted dumps (/y config, /h help): split into several valid messages
# ----------------------------------------------------------------------------
# send_message truncates the URL-ENCODED text at 4096 characters, and spaces/newlines
# encode to 3 characters each, so budget on the encoded length.
ENCODED_LIMIT = 3800


def _encoded_len(text: str) -> int:
    from urllib.parse import quote
    return len(quote(text))


def pre_dump_cards(heading: str, icon: str, text: str, encoded_limit: int = ENCODED_LIMIT) -> List[str]:
    """Split ``text`` into one or more cards, each a titled <pre> block within the limit."""
    lines = str(text or "").splitlines() or [""]
    chunks: List[List[str]] = []
    current: List[str] = []

    def render(part: List[str], label: str) -> str:
        return "\n".join([title(icon, label), f"<pre>{esc(chr(10).join(part))}</pre>"])

    for line in lines:
        # a single over-long line is hard-wrapped so it can always be placed
        pieces = [line[i:i + 600] for i in range(0, len(line), 600)] or [""]
        for piece in pieces:
            if current and _encoded_len(render(current + [piece], heading + " (99/99)")) > encoded_limit:
                chunks.append(current)
                current = []
            current.append(piece)
    if current:
        chunks.append(current)
    total = len(chunks)
    return [render(c, heading if total == 1 else f"{heading} ({i + 1}/{total})") for i, c in enumerate(chunks)]


# ----------------------------------------------------------------------------
# Alert-subscription messages
# ----------------------------------------------------------------------------
def reversal_card(reason: str, scan_name: str, amount, balance, subscriptions_line: str, day=None) -> str:
    if reason == "cancelled":
        why = f"You stopped <b>{esc(scan_name)}</b> before any alert was sent to you for it."
    else:
        why = (f"No alert was raised for any of your subscribed scans on {esc(day or 'the day')}, "
               f"so the charge for <b>{esc(scan_name)}</b> has been reversed.")
    return card(
        "Charge reversed", icon="↩️",
        lines=[why, kv("💸", "Returned", f"₹ {amount:g}"), kv("💰", "Alerts balance", f"₹ {balance:g}"),
               subscriptions_line],
        footer="<i>Charges are reversed only once, and only when no alert was sent.</i>",
    )


def plan_lapsed_card(scan_name: str) -> str:
    return card("Auto-renew stopped", icon="⏸️",
                lines=[f"Your auto-renewing alert for <b>{esc(scan_name)}</b> stopped because your alerts balance is too low to pay for today.",
                       "💡 Top up (/OTP shows your balance) and subscribe again to resume."])


def plan_renewed_card(scan_name: str, price) -> str:
    return card("Plan renewed", icon="🔁",
                lines=[f"Your alert plan for <b>{esc(scan_name)}</b> has renewed.",
                       kv("💸", "Deducted", f"₹ {price:g}")])


def plan_expired_card(scan_name: str) -> str:
    return card("Plan ended", icon="⏹️",
                lines=[f"Your alert plan for <b>{esc(scan_name)}</b> has ended.",
                       "🔔 Subscribe again to keep receiving alerts."])


def already_subscribed_card(scan_id: str) -> str:
    return card("Already subscribed", icon="✅",
                lines=[kv("🎯", "Scan", scan_id),
                       "Nothing more to buy: new matching stocks reach you here as they appear during market hours.",
                       "The list above is the current result."])


def market_open_card(scan_names: Sequence[str]) -> str:
    return card("The market is open", icon="🔔",
                lines=["Today you will receive alerts for:"] + [f"▸ <b>{esc(n)}</b>" for n in scan_names],
                footer="New stocks matching these scans are sent here as they appear during market hours.")


def renew_choice_card(plan_name: str, price) -> str:
    return card("Renew automatically?", icon="🔁",
                lines=[kv("📦", "Package", plan_name), kv("💸", "Price", f"₹ {price}"),
                       f"If yes, when its validity ends the same ₹ {price} is deducted from your alerts balance at the next "
                       "market open, for as long as your balance lasts.",
                       "You can turn it off any time from the Subscriptions button."])


def scan_alert_card(
    option_name: str,
    chosen_menu: str,
    timestamp: str = "",
    table_text: str = "",
    stock_count: Optional[int] = None,
    limit: int = MAX_HTML_LENGTH,
) -> str:
    """
    UI card for live intraday scan-alert Telegram notifications (and Intraday Monitor output).
    Trims trailing table rows if needed so the message always fits ``limit`` with valid HTML.
    """
    heading = f"Scan Alert · {option_name}" if option_name else "Scan Alert"
    lines = []
    if chosen_menu:
        lines.append(kv("🎯", "Scan", chosen_menu))
    meta_parts = []
    if timestamp:
        meta_parts.append(f"🕒 <b>Time</b>  {esc(timestamp)} IST")
    if stock_count is not None:
        n = int(stock_count)
        meta_parts.append(f"🔎 <b>{n}</b> {'new stock' if n == 1 else 'new stocks'}")
    if meta_parts:
        lines.append(" · ".join(meta_parts))

    footer = (
        # f"🤖 {link('@nse_pkscreener_bot', BOT_URL)} · "
        f"📜 {link('Disclaimer', DISCLAIMER_URL)} · {link('TOS', TOS_URL)}"
    )
    table_lines = [ln for ln in str(table_text or "").splitlines() if ln.strip()]

    def build(rows: int) -> str:
        body = list(lines)
        if rows > 0:
            body.append(f"<pre>{esc(chr(10).join(table_lines[:rows]))}</pre>")
        return card(heading, icon="🔔", lines=body, footer=footer, limit=limit)

    if not table_lines or len(build(len(table_lines))) <= limit:
        return build(len(table_lines))
    for rows in range(len(table_lines) - 1, 1, -1):
        candidate = build(rows)
        if len(candidate) <= limit:
            return candidate
    return build(0)

def telegram_table_widths(df, max_total_width: int = 34, showindex: bool = True, min_stock_width: int = 8):
    """
    Compute ``maxcolwidths`` for a compact Telegram ``<pre>`` table.

    All numeric columns (LTP, Ch%, Vol, Hgh, EoD) stay uncapped (``None``) so 2–3 digit %
    changes and 4–5 char volumes never wrap; only the Stock column is capped if needed so
    the total table width fits within ``max_total_width`` on standard smartphones.
    """
    if df is None or len(df) == 0 or len(df.columns) == 0:
        return None
    cols = list(df.columns)
    if showindex:
        total_cols = 1 + len(cols)
        stock_vals = [str(df.index.name or "")] + [str(v) for v in df.index]
        other_cols = cols
    else:
        total_cols = len(cols)
        stock_vals = [str(cols[0])] + [str(v) for v in df[cols[0]]]
        other_cols = cols[1:]
    borders = total_cols + 1
    other_width = sum(
        max([len(str(c))] + [len(str(v)) for v in df[c]])
        for c in other_cols
    )
    budget = max(min_stock_width, max_total_width - other_width - borders)
    stock_width = max((len(s) for s in stock_vals), default=0)
    if stock_width <= budget:
        return None
    return [budget] + [None] * (total_cols - 1)


def plan_details_html(subscription_name: str, balance, scanner_jobs: str = "", plan_list_html: str = "") -> str:
    """The plan part of /otp. ``plan_list_html`` is trusted markup (a <pre> list plus payment steps)."""
    lines = [kv("💎", "Subscription", subscription_name), kv("💰", "Alerts balance", f"₹ {balance}")]
    if scanner_jobs and scanner_jobs.strip():
        lines.append(f"🔔 {esc(scanner_jobs.strip())}")
    if plan_list_html and plan_list_html.strip():
        lines.append("")
        lines.append(plan_list_html.strip("\n"))
    return "\n".join(lines)
