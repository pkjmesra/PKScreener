"""
Free text -> PKScreener bot command.

The bot only understands fixed commands (``/X_12_9``, ``/P_1_9_12``, ``/X_0 RELIANCE`` ...). ``interpret`` maps whatever
a user typed ("show me high volume breakouts in nifty 50", "analyse reliance and tcs", "how do I subscribe?") onto the
commands the bot really offers, as well as that can be done without a language model:

* deterministic and offline: no network, no cost, nothing the user wrote leaves the process, and the same text always
  gives the same answer (so it is unit-testable);
* it never runs anything itself. It returns an ``Interpretation`` (what it understood + tappable ``/commands``), and the
  user taps the command, which goes through the bot's normal command handler (entitlements, rate limits and all);
* it only suggests commands that the bot has registered (``is_valid``), and says so when part of a request (a custom
  volume ratio, an RSI range, an index the bot has no command for) cannot be expressed as a command.

How a scan is found: every scan the menus offer (the X scans, their sub-options such as chart patterns, and the P predefined
scans) is a catalog entry made of the words in its menu text plus hand-written synonyms. A query is scored by how many of its
meaningful words an entry covers (rare words count more, a close misspelling counts a bit less) and how little of the entry
is left over, so "volume" prefers "Volume gainers" over a long piped scan that merely contains the word.
"""
import difflib
import math
import re
from dataclasses import dataclass, field

# commands that exist but are not scan commands
HELP, START, OTP, CHECK = "/help", "/start", "/otp", "/check"

_STOP = set("""a an the and or of to in on for with from by at as is are was be do does did can could would should will shall
i me my we you your please pls show give get find list display run scan scans scanner screen screener stock stocks share
shares want need like see tell what which that this these those any some all me us it its into out up there here now today
having have has had than then so just also more most very much many look looking search fetch send
between over under above below less greater least around about within past last average avg normal usual times time
""".split())
_ANALYSE = r"\b(analy[sz]e|analysis|check|look at|look up|lookup|tell me about|how is|how's|technicals? (?:of|for)|review|study|details? (?:of|for|on)|report on)\b"
_REVERSE = r"\b(which scan(?:ner)?s?|what scan(?:ner)?s?|reverse|appears? in|found in|present in|listed in|shows? up in|part of)\b"
_NOT_A_TICKER = set("""X P F B C G T E Y U L H D M Z I A AN THE AND OR OF TO IN ON FOR WITH FROM BY AT AS IS ARE NSE BSE RSI MACD VCP ATR CCI IPO
NR NR4 SMA EMA MA FII FIIS FNO ETF PE PB EPS OTP UTR PKS MF ADX OBV SQZ TTM OK YES NO PLEASE SHOW ME MY STOCK STOCKS SCAN
NIFTY SENSEX INDIA ALL BUY SELL""".split())

# index phrases -> INDICES_MAP key (longest phrase first)
_INDEX_PHRASES = [
    (r"nifty\s*next\s*50|next\s*50", "2"), (r"nifty\s*100", "3"), (r"nifty\s*200", "4"), (r"nifty\s*500", "5"),
    (r"small\s*cap\s*50", "6"), (r"small\s*cap\s*100", "7"), (r"small\s*cap(?:\s*250)?", "8"),
    (r"mid\s*cap\s*50", "9"), (r"mid\s*cap\s*100", "10"), (r"mid\s*cap(?:\s*150)?", "11"),
    (r"nifty\s*50\b|nifty50|top\s*50|large\s*caps?|blue\s*chips?", "1"),
    (r"f\s*&\s*o\b|f and o\b|\bfno\b|futures?(?:\s*and\s*options)?|derivatives?|options? stocks?", "14"),
    (r"newly\s*listed|recent(?:ly)?\s*(?:ipo|listed|listings?)|ipo\s*stocks?|\bipos?\b|new\s*listings?", "13"),
    (r"all\s*stocks|whole\s*market|entire\s*market|full\s*market|every\s*stock|everything|nifty\s*all|all\s*nifty", "12"),
]
_NO_COMMAND_INDEX = re.compile(r"bank\s*nifty|nifty\s*bank|sensex|nifty\s*it\b|nifty\s*pharma|nifty\s*auto|nifty\s*fmcg|finnifty")

# hand-written synonyms: scan key ("9", "7:4" = scan 7 sub-option 4) -> phrases a user may use
_SYNONYMS = {
    "1": ["breakout", "breakouts", "probable breakout", "likely breakout", "about to break out", "near breakout", "potential breakout"],
    "2": ["breakout", "breakouts", "todays breakout", "breakout today", "breakouts today", "broke out today", "breaking out today", "fresh breakout"],
    "3": ["consolidating", "consolidation", "sideways", "range bound", "tight range", "base building"],
    "4": ["lowest volume", "volume dry up", "dried up volume", "low volume", "early breakout"],
    "5": ["rsi", "relative strength index", "oversold", "overbought"],
    "6": ["reversal", "reversing", "trend change", "turnaround", "bottoming", "reversal signals"],
    "7": ["chart pattern", "chart patterns", "pattern", "patterns", "making patterns"],
    "8": ["cci", "commodity channel"],
    "9": ["volume gainer", "volume gainers", "volume surge", "volume spike", "high volume", "heavy volume", "unusual volume",
          "volume breakout", "volume jump", "big volume", "volume buildup", "volume shockers"],
    "10": ["up 2 percent", "closing up", "up for 3 days", "three days up", "consecutive up days"],
    "11": ["ichimoku", "cloud", "short term bullish"],
    "12": ["intraday breakout", "minute breakout", "n minute", "price and volume breakout"],
    "13": ["rsi and macd", "macd and rsi", "bullish rsi macd", "macd rsi"],
    "14": ["nr4", "narrow range", "narrow range day"],
    "15": ["52 week low", "52 wk low", "yearly low", "year low", "52w low", "fifty two week low"],
    "16": ["10 day low", "ten day low", "10 days low"],
    "17": ["52 week high", "52 wk high", "yearly high", "year high", "all time high", "52w high", "fifty two week high", "new highs", "new high"],
    "18": ["aroon"],
    "19": ["macd histogram", "macd below zero", "macd sell"],
    "20": ["bullish for tomorrow", "bullish next day", "buy for tomorrow", "next day bullish", "tomorrow"],
    "21": ["mutual fund", "mutual funds", "fii", "fiis", "institutional", "institutions", "popular stocks", "dividend yield",
           "fair value", "ownership"],
    "22": ["performance", "returns"],
    "23": ["breakout", "breakouts", "breaking out now", "breakout now", "breaking out right now", "breaking out"],
    "24": ["supertrend", "super trend", "higher highs", "higher lows", "uptrend"],
    "25": ["lower highs", "lower lows", "downtrend", "watch for reversal"],
    "26": ["split", "bonus", "dividend", "corporate action", "corporate actions", "ex date"],
    "27": ["atr cross", "atr crossover"],
    "28": ["higher open", "higher opens", "gap up", "gap ups", "bullish open"],
    "29": ["bid ask", "bid and ask", "order book", "buy sell quantity", "buildup"],
    "30": ["atr trailing", "trailing stop", "trailing stops", "swing trade", "swing trading", "paper trading"],
    "31": ["high momentum", "momentum", "strong momentum", "momentum stocks", "rsi mfi cci"],
    "32": ["intraday breakdown", "breakdown setup", "breakout breakdown", "intraday setup"],
    "33": ["potential profitable", "profitable setups", "profitable"],
    "34": ["vwap", "anchored vwap"],
    "35": ["perfect short", "perfect short sell", "short sell futures", "short selling futures"],
    "36": ["probable short", "probable short sell"],
    "37": ["short sell candidates", "short candidates", "short sell", "shorts", "go short"],
    "38": ["intraday short", "intraday short sell", "psar short"],
    "39": ["ipo first day", "listing day", "first day bullish", "ipo lifetime", "ipo breakout"],
    "40": ["price action", "sma cross", "ema cross", "moving average cross", "price cross", "price crossing"],
    "41": ["pivot", "pivot point", "pivot points", "support resistance", "support and resistance"],
    "42": ["super gainers", "super gainer", "top gainers", "top gainer", "biggest gainers", "best performers", "gainers", "gainer", "rocketing"],
    "43": ["super losers", "super loser", "top losers", "top loser", "biggest losers", "worst performers", "losers", "loser", "falling fast"],
    "44": ["strong buy", "strong buy signals", "best buys", "multi indicator buy"],
    "45": ["strong sell", "strong sell signals", "multi indicator sell"],
    "46": ["buy signals", "all buy signals", "buy signal", "buy ideas", "buy candidates", "stocks to buy", "what to buy"],
    "47": ["sell signals", "all sell signals", "sell signal", "sell candidates", "stocks to sell", "what to sell"],
    "48": ["10 day high", "ten day high", "10 days high"],
    "49": ["approaching breakout", "near 52 week high", "close to 52 week high", "approaching 52 week", "approaching high"],
    "51": ["news", "news outlook", "sentiment", "headlines"],
    # sub-options
    "7:1": ["bullish inside bar", "inside bar", "bull flag", "flag pattern", "flag"],
    "7:2": ["bearish inside bar", "bear flag", "bearish flag"],
    "7:3": ["confluence", "50 and 200", "golden cross", "death cross", "ma confluence"],
    "7:4": ["vcp", "volatility contraction", "volatility contracting", "minervini vcp"],
    "7:5": ["trendline", "trend line", "trendline support", "buying at support"],
    "7:6": ["squeeze", "ttm squeeze", "ttm", "bollinger", "bollinger squeeze", "bollinger bands", "bbands"],
    "7:7": ["candlestick", "candle stick", "candle patterns", "hammer", "doji", "engulfing", "morning star", "evening star",
            "cup and handle", "shooting star", "hanging man", "three white soldiers"],
    "7:8": ["minervini", "mark minervini", "vcp minervini"],
    "7:9": ["moving average signal", "moving average signals", "ma signal", "ma signals", "ma support", "ma resistance",
            "moving average support", "bullcross", "bearcross"],
    "6:1": ["buy reversal", "bullish reversal", "reversal buy"],
    "6:2": ["sell reversal", "bearish reversal", "reversal sell"],
    "6:3": ["momentum gainers", "rising bullish momentum"],
    "6:4": ["reversal at moving average", "ma reversal", "moving average reversal"],
    "6:5": ["volume spread", "vsa", "vsa reversal"],
    "6:6": ["narrow range reversal", "nr reversal", "nrx"],
    "6:7": ["lorentzian", "machine learning", "ml signal", "ai signal"],
    "6:8": ["psar", "parabolic sar", "psar and rsi"],
    "6:9": ["rising rsi"],
    "6:10": ["rsi ma", "rsi ma reversal"],
    "6:11": ["rsi divergence", "divergence"],
    "21:1": ["bought by mutual funds", "sold by mutual funds", "shares bought sold"],
    "21:2": ["number of mutual funds", "shareholding"],
    "21:3": ["ownership increased", "net ownership increased", "funds buying", "fii buying"],
    "21:4": ["dividend yield", "dividend stocks", "high dividend"],
    "21:5": ["only mf increased"], "21:6": ["only mf decreased"],
    "21:7": ["ownership decreased", "funds selling", "fii selling"],
    "21:8": ["fair value buy", "undervalued", "cheap stocks", "value buy"],
    "21:9": ["fair value sell", "overvalued", "expensive stocks"],
    "33:1": ["frequent highs", "frequent highs bullish ma"],
    "33:2": ["previous day open close", "pdo", "pdc", "bullish today"],
    "33:3": ["fno trades", "f&o trades"],
    "51:1": ["positive news", "good news", "positive outlook", "bullish news"],
    "51:2": ["negative news", "bad news", "negative outlook", "bearish news"],
}
# words that point at a direction: a boost for entries that carry them
_BUY = {"buy", "bullish", "long", "up", "gain", "gainers", "rise", "rising", "positive", "support"}
_SELL = {"sell", "bearish", "short", "down", "fall", "falling", "loss", "losers", "negative", "resist", "resistance"}

# commands the bot cannot offer, whatever the menus say
_UNSUPPORTED_SCANS = {"0", "22", "50", "M", "Z"}
# sub-menu support in the bot (pkscreenerbot.SCANNER_MENUS_WITH_SUBMENU_SUPPORT / CHILDLEVEL): bare scan commands open the sub-menu
_SUBMENU_LEAVES = ("6", "7", "21", "33", "51")


@dataclass
class Suggestion:
    command: str                      # "/X_12_9", "/P_1_9_12", "/X_0 RELIANCE,TCS", "/help" ...
    title: str                        # what it does, for people
    score: float = 0.0


@dataclass
class Interpretation:
    kind: str = "none"                # scan | stocks | reverse | info | none
    suggestions: list = field(default_factory=list)
    confident: bool = False
    index_name: str = ""
    notes: list = field(default_factory=list)
    summary: str = ""

    @property
    def understood(self):
        return bool(self.suggestions)


# ------------------------------------------------------------------------------------------------ catalog
_CATALOG = None


def _stem(word):
    for suffix in ("ing", "es", "s", "ed"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def _words(text):
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", str(text).lower()) if w not in _STOP and len(w) > 1]


def _clean(text):
    return re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", " ", str(text))).strip(" |")


def _catalog():
    """[{kind, key, title, words, phrases}] for every scan the menus offer; built once."""
    global _CATALOG
    if _CATALOG is not None:
        return _CATALOG
    from pkscreener.classes import MenuOptions as M
    entries = []
    sub = {"6": M.level3_X_Reversal_MenuDict, "7": M.level3_X_ChartPattern_MenuDict, "21": M.level3_X_PopularStocks_MenuDict,
           "33": M.level3_X_PotentialProfitable_MenuDict, "51": M.level3_X_NewsOutlook_MenuDict}
    for key, text in M.level2_X_MenuDict.items():
        if key in _UNSUPPORTED_SCANS or not str(key).isdigit():
            continue
        title = _clean(text)
        entries.append({"kind": "X", "key": key, "title": title, "words": set(_words(title)),
                        "phrases": list(_SYNONYMS.get(key, []))})
        for subkey, subtext in sub.get(key, {}).items():
            if subkey == "0":
                continue
            subtitle = f"{title} › {_clean(subtext)}"
            entries.append({"kind": "X", "key": f"{key}:{subkey}", "title": subtitle, "words": set(_words(subtext)),
                            "phrases": list(_SYNONYMS.get(f"{key}:{subkey}", [])), "parent_words": set(_words(title))})
    for position, text in enumerate(M.PREDEFINED_SCAN_MENU_TEXTS, start=1):
        title = " + ".join(p.strip() for p in str(text).split("|") if p.strip())
        entries.append({"kind": "P", "key": str(position), "title": title, "words": set(_words(title)), "phrases": []})
    for entry in entries:                            # words of the synonym phrases belong to the entry too
        for phrase in entry["phrases"]:
            entry["words"].update(_words(phrase))
    df = {}
    for entry in entries:
        for w in entry["words"]:
            df[w] = df.get(w, 0) + 1
    n = len(entries)
    _CATALOG = {"entries": entries, "idf": {w: math.log((n + 1) / (c + 0.5)) + 1.0 for w, c in df.items()}}
    return _CATALOG


def _command(entry, index):
    if entry["kind"] == "P":
        return f"/P_1_{entry['key']}_{index}"
    return f"/X_{index}_{entry['key'].replace(':', '_')}"


# ------------------------------------------------------------------------------------------------ pieces of a request
def _find_index(text):
    """(INDICES_MAP key or None, text with the index words removed, note)."""
    note = ""
    if _NO_COMMAND_INDEX.search(text):
        note = "The bot has no command for that index, so I used all Nifty stocks."
        text = _NO_COMMAND_INDEX.sub(" ", text)
    for pattern, key in _INDEX_PHRASES:
        m = re.search(pattern, text)
        if m:
            return key, (text[: m.start()] + " " + text[m.end():]), note
    return None, text, note


def _numbers_note(text, entry_key):
    """Custom values a command cannot carry (Telegram commands have no room for 2.5x or RSI limits)."""
    notes = []
    if re.search(r"\d+(?:\.\d+)?\s*(?:x|times|\u00d7)\b", text) or ("volume" in text and re.search(r"\b\d+(?:\.\d+)?\b", text)):
        notes.append("A custom volume ratio can't be part of a bot command; the default ratio is used.")
    if "rsi" in text and re.search(r"\b\d{2,3}\b", text):
        notes.append("Custom RSI limits can't be part of a bot command; the default range is used.")
    return notes


def _tickers(original):
    """Upper-case stock codes written in the text (RELIANCE, TCS, M&M)."""
    found = []
    for token in re.findall(r"[A-Za-z][A-Za-z0-9&\-]{1,14}", original):
        up = token.upper()
        if token.isupper() and up not in _NOT_A_TICKER and up not in found:
            found.append(up)
    return found


def _score(entry, idf, q_words, phrase_hits, direction):
    """Coverage of the query by the entry, and how little of the entry the query leaves unused."""
    words = entry["words"]
    cov_total = sum(idf.get(w, 1.0) for w in q_words) or 1.0
    matched, fuzzy_used = 0.0, set()
    ent_total = sum(idf.get(w, 1.0) for w in words) or 1.0
    ent_matched = 0.0
    for w in q_words:
        weight = idf.get(w, 1.0)
        if w in words or w in entry.get("parent_words", ()):
            matched += weight
            if w in words:
                ent_matched += weight
            continue
        if len(w) >= 5:
            close = difflib.get_close_matches(w, list(words), n=1, cutoff=0.84)
            if close and close[0] not in fuzzy_used:
                fuzzy_used.add(close[0])
                matched += 0.8 * weight
                ent_matched += 0.8 * idf.get(close[0], 1.0)
    coverage = min(1.0, matched / cov_total)
    precision = min(1.0, ent_matched / ent_total)
    score = 0.65 * coverage + 0.35 * precision
    phrase_bonus = 0.0
    for phrase in entry["phrases"]:
        if phrase in phrase_hits:
            phrase_bonus = max(phrase_bonus, 0.25 + 0.05 * len(phrase.split()))
    score += phrase_bonus
    title_words = entry["words"]
    if direction == "buy" and (title_words & _BUY):
        score += 0.06
    elif direction == "sell" and (title_words & _SELL):
        score += 0.06
    elif direction == "buy" and (title_words & _SELL):
        score -= 0.08
    elif direction == "sell" and (title_words & _BUY):
        score -= 0.08
    return score


def _phrase_hits(text):
    """Synonym phrases found in ``text`` (whole words only)."""
    hits = set()
    for phrases in _SYNONYMS.values():
        for phrase in phrases:
            if re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", text):
                hits.add(phrase)
    return hits


def _valid(command, is_valid):
    if is_valid is None:
        return True
    try:
        return bool(is_valid(command.split()[0].lstrip("/").lower()))
    except Exception:
        return False


# ------------------------------------------------------------------------------------------------ public API
def interpret(text, is_valid=None, free_scans=None):
    """Map ``text`` to bot commands. ``is_valid(name)`` tells whether the bot has registered a command name (lower case,
    without the slash); ``free_scans`` is the optional [(command, title)] of today's free scans."""
    original = str(text or "").strip()
    if not original or original.startswith("/"):
        return Interpretation()
    low = re.sub(r"\s+", " ", original.lower().replace("&amp;", "&")).strip()
    result = Interpretation()

    # ---- the bot's own functions
    if re.search(r"\bfree\b.*\b(scan|scans|scanner|today|tool)\b|\b(scan|scans)\b.*\bfree\b|scan of the day|daily scan", low):
        if free_scans:
            result.kind, result.confident = "info", True
            result.suggestions = [Suggestion(c, t, 1.0) for c, t in free_scans]
            result.summary = "today's free scans"
            return result
    if re.search(r"\botp\b|one.?time (?:pass|code)|login code|verification code|log ?in|sign ?in|password", low):
        return _info(result, OTP, "Get a one-time password", "your login code")
    if re.search(r"\butr\b|payment (?:done|made|completed|check|verify|status)|(?:i|we) (?:have )?paid|transaction (?:id|number)|verify payment", low):
        return _info(result, CHECK, "Check your payment (UTR)", "payment verification")
    if re.search(r"\b(subscri\w*|plans?|pricing|price|premium|upgrade|renew\w*|balance|alerts? balance|credits?|trial|cost|how much)\b", low) \
            and not re.search(r"\bscan\b.*\bsubscri", low):
        return _info(result, START, "Open the menu - Subscription info is there", "subscription and plans")
    if re.fullmatch(r"(?:hi+|hello+|hey+|hola|namaste|good (?:morning|evening|afternoon)|start|begin|menu|home)[ !.]*", low):
        return _info(result, START, "Open the main menu", "the main menu")
    if re.fullmatch(r"(?:help|commands?|what can you do|how (?:do|does) (?:this|it) work|how to use(?: this| it)?|options|\?)[ ?!.]*", low):
        return _info(result, HELP, "Everything the bot can do", "the help")

    # ---- an individual stock, or a reverse look-up
    tickers = _tickers(original)
    if tickers and re.search(_REVERSE, low):
        command = "/F_0 " + ",".join(tickers)
        if _valid(command, is_valid):
            result.kind, result.confident = "reverse", True
            result.suggestions = [Suggestion(command, f"Which scanners found {', '.join(tickers)}", 1.0)]
            result.summary = f"which scanners had {', '.join(tickers)}"
            return result
    if re.search(_ANALYSE, low):
        names = tickers
        if not names:                                       # "analyse reliance": whatever is left is a stock code
            rest = [w for w in re.findall(r"[a-z][a-z0-9&\-]{1,14}", re.sub(_ANALYSE, " ", low)) if w not in _STOP]
            vocab = set()
            for entry in _catalog()["entries"]:
                vocab |= entry["words"]
            rest = [w for w in rest if _stem(w) not in vocab and w not in {"technical", "technicals", "chart", "price", "details", "detail", "report"}]
            names = [w.upper() for w in rest][:5]
        if names:
            command = "/X_0 " + ",".join(names)
            if _valid(command, is_valid):
                result.kind, result.confident = "stocks", True
                result.suggestions = [Suggestion(command, f"Technical analysis of {', '.join(names)}", 1.0)]
                result.summary = f"analysis of {', '.join(names)}"
                return result

    # ---- a scan
    index_key, rest, index_note = _find_index(low)
    from pkscreener.classes.MenuOptions import INDICES_MAP
    index = index_key or "12"
    result.index_name = INDICES_MAP.get(index, "Nifty (All Stocks)")
    if index_note:
        result.notes.append(index_note)
    phrase_hits = _phrase_hits(rest)
    if "volume" in low and re.search(r"\d+(?:\.\d+)?\s*(?:x|times|\u00d7)\b|\b(?:times|multiple|ratio)\b", low):
        phrase_hits.add("volume gainer")                    # "volume 3x average": a volume-ratio scan
    q_words = [w for w in _words(rest) if not w.isdigit() and not re.fullmatch(r"\d+(?:\.\d+)?x", w)]
    for phrase in phrase_hits:                               # the words of a recognised phrase are meaningful whatever they are
        q_words.extend(w for w in _words(phrase) if w not in q_words)
    direction = "buy" if set(q_words) & _BUY else ("sell" if set(q_words) & _SELL else None)
    cat = _catalog()
    q_words = [w for w in dict.fromkeys(q_words) if w in cat["idf"] or len(w) >= 5]
    if not q_words:
        return result
    ranked = []
    for entry in cat["entries"]:
        command = _command(entry, index)
        if not _valid(command, is_valid):
            continue
        ranked.append((_score(entry, cat["idf"], q_words, phrase_hits, direction), entry, command))
    ranked.sort(key=lambda r: -r[0])
    if not ranked or ranked[0][0] < 0.30:
        return result
    top = ranked[0][0]
    keep = [r for r in ranked[:4] if r[0] >= max(0.30, top - 0.30)][:3]
    result.kind = "scan"
    result.suggestions = [Suggestion(c, e["title"], round(s, 3)) for s, e, c in keep]
    margin = top - (ranked[1][0] if len(ranked) > 1 else 0)
    result.confident = top >= 0.62 and margin >= 0.10
    if result.confident:
        result.suggestions = result.suggestions[:1]
        result.summary = result.suggestions[0].title
    result.notes.extend(_numbers_note(low, keep[0][1]["key"]))
    return result


def _info(result, command, title, summary):
    result.kind, result.confident, result.summary = "info", True, summary
    result.suggestions = [Suggestion(command, title, 1.0)]
    return result


def reply_html(result, esc=lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")):
    """Telegram HTML for an interpretation (or '' when nothing was understood)."""
    if not result.understood:
        return ""
    lines = []
    if result.confident:
        s = result.suggestions[0]
        where = f" on <b>{esc(result.index_name)}</b>" if result.kind == "scan" else ""
        lines.append(f"\U0001F9E0 I understood: <b>{esc(s.title)}</b>{where}.")
        lines.append(f"Tap {esc(s.command)} to run it.")
    else:
        lines.append("\U0001F914 I'm not completely sure what you meant. The closest matches"
                     + (f" on <b>{esc(result.index_name)}</b>" if result.kind == "scan" else "") + ":")
        for i, s in enumerate(result.suggestions, start=1):
            lines.append(f"{i}. {esc(s.title)} \u2192 {esc(s.command)}")
    for note in result.notes:
        lines.append(f"<i>{esc(note)}</i>")
    if result.kind == "scan":
        lines.append("<i>Want another index? Say e.g. \"nifty 50\", \"f&o\", \"midcap\" or \"newly listed\".</i>")
    return "\n".join(lines)
