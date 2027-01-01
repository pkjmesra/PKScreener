"""Plain-language descriptions of scan codes such as ``P_1_1_12`` or ``X_12_9_2.5`` (tooltips)."""
import re

from pkscreener.classes.tui.menu_model import strip_ansi

# A scan code as shown in widget headers and result tables: P_1_1_12, X_12_9_2.5, X_0_31, C_12_7_4 ...
CODE = re.compile(r"(?<![\w.:])([PXCFBG][_:]\d+(?:[_:][\w.]+)*)(?![\w])")
_OPERATORS = {">": "then, on those results"}


def _clean(text):
    return re.sub(r"\s+", " ", strip_ansi(str(text))).strip()


def code_at(plain_line, col):
    """The scan code under character column ``col`` of ``plain_line`` (or None)."""
    for m in CODE.finditer(plain_line):
        if m.start() <= col < m.end():
            return m.group(1)
    return None


def _name(table, key):
    """The menu text for ``key`` in ``table`` (a MenuOptions dictionary), or 'option <key>'."""
    return _clean(table.get(str(key), f"option {key}"))


def _pct(value):
    try:
        return f"{float(value) * 100:g}%"
    except (TypeError, ValueError):
        return str(value)


def _settings_text(scan, params):
    """The settings that follow a scan number, in words (what each position means is defined by the handlers in
    ExecuteOptionHandlers: scan 9 takes a volume ratio, scan 7 a chart-pattern number and its own sub-option ...)."""
    from pkscreener.classes import MenuOptions as M
    interval = None
    rest = []
    for value in params:
        value = value.strip()
        if re.match(r"^i\s*\S+$", value):
            interval = value[1:].strip()                      # " i 15m" -> on 15m candles
        else:
            rest.append(value)
    p = rest + [""] * 4
    phrases = []
    try:
        if scan == "0" and rest:
            phrases.append("only these symbols: " + rest[0])
        elif scan == "4":
            phrases.append(f"lowest volume of the last {p[0] if p[0] not in ('', 'D') else 30} days")
        elif scan == "5":
            phrases.append(f"RSI between {p[0]} and {p[1]}" if p[0] not in ("", "D") else "RSI in the default 60-100 range")
        elif scan == "8":
            phrases.append(f"CCI below {p[0]} or above {p[1]}" if p[0] not in ("", "D") else "CCI outside the default -150..250 range")
        elif scan == "9":
            phrases.append(f"volume at least {p[0]}x the average of the previous 7 sessions" if p[0] not in ("", "D")
                           else "volume above the configured multiple of the previous 7 sessions' average")
        elif scan == "6":
            phrases.append(_name(M.level3_X_Reversal_MenuDict, p[0]))
            if p[0] in ("4", "10") and p[1]:
                phrases.append(f"moving-average length {p[1]}")
            elif p[0] == "6" and p[1]:
                phrases.append(f"NR{p[1]} (narrowest range of {p[1]} days)")
            elif p[0] == "7" and p[1]:
                phrases.append(_name(M.level4_X_Lorenzian_MenuDict, p[1]))
        elif scan == "7":
            phrases.append(_name(M.level3_X_ChartPattern_MenuDict, p[0]))
            if p[0] in ("1", "2") and p[1]:
                phrases.append(f"inside bar within the last {p[1]} days")
            elif p[0] == "3":
                if p[1]:
                    phrases.append(f"moving averages within {_pct(p[1])} of each other")
                if p[2]:
                    phrases.append(_name(M.level4_X_ChartPattern_Confluence_MenuDict, p[2]))
            elif p[0] == "6" and p[1]:
                phrases.append(_name(M.level4_X_ChartPattern_BBands_SQZ_MenuDict, p[1]))
            elif p[0] == "9" and p[1]:
                phrases.append(_name(M.level4_X_ChartPattern_MASignalMenuDict, p[1]))
            elif p[0] == "7" and p[1] not in ("", "0", "D"):
                phrases.append("pattern: " + _name(M.CANDLESTICK_DICT, p[1]))
            elif p[0] == "7":
                phrases.append("any candlestick pattern")
        elif scan == "21":
            phrases.append(_name(M.level3_X_PopularStocks_MenuDict, p[0]))
        elif scan == "22":
            phrases.append(_name(M.level3_X_StockPerformance_MenuDict, p[0]))
        elif scan == "33":
            phrases.append(_name(M.level3_X_PotentialProfitable_MenuDict, p[0]))
        elif scan == "51":
            phrases.append(_name(M.level3_X_NewsOutlook_MenuDict, p[0]))
        elif scan in ("30", "32"):
            phrases.append("the Buy side (default)" if p[0] in ("1", "D", "") else f"option {p[0]}")
        elif rest:
            phrases.append(", ".join("the default" if x == "D" else x for x in rest))
    except Exception:
        phrases = [", ".join(rest)] if rest else []
    if interval:
        phrases.append(f"on {interval} candles")
    return phrases


def _scan_step(step):
    """One ``X:<index>:<scan>[:params]`` step -> 'Nifty (All Stocks) · Probable Breakouts: <settings in words>'."""
    from pkscreener.classes.MenuOptions import INDICES_MAP, level2_X_MenuDict
    parts = [p for p in step.strip().split(":") if p != ""]
    if len(parts) < 2 or parts[0] not in "XCFBG":
        return _clean(step)
    kind = {"X": "Scan", "C": "Intraday scan", "F": "Find stocks", "B": "Backtest", "G": "Growth"}.get(parts[0], "Scan")
    index = ("the stocks carried over from the previous step" if parts[1] == "0"
             else INDICES_MAP.get(parts[1], f"index {parts[1]}"))
    out = f"{kind}: {index}"
    if len(parts) > 2:
        scan = _clean(level2_X_MenuDict.get(parts[2], f"scan {parts[2]}"))
        out += f" · {scan}"
        settings = _settings_text(parts[2], parts[3:])
        if settings:
            out += " — " + "; ".join(settings)
    return out


def prewarm():
    """Import the (large) menu tables now, so the first hover does not stall - slow in a frozen Windows exe."""
    try:
        from pkscreener.classes.MenuOptions import INDICES_MAP, level2_X_MenuDict  # noqa: F401
    except Exception:
        pass


_CACHE = {}


def describe(code):
    """Tooltip text for a scan code (memoised: hover events arrive on every pointer move)."""
    if code not in _CACHE:
        if len(_CACHE) > 512:
            _CACHE.clear()
        _CACHE[code] = _describe(code)
    return _CACHE[code]


def _describe(code):
    from pkscreener.classes.MenuOptions import INDICES_MAP, PREDEFINED_SCAN_MENU_TEXTS, PREDEFINED_SCAN_MENU_VALUES
    code = str(code or "").strip().replace(":", "_")
    m = re.fullmatch(r"P_1_(\d+)(?:_(\d+))?", code)
    if m:
        position, index = int(m.group(1)), m.group(2) or "12"
        if not 1 <= position <= len(PREDEFINED_SCAN_MENU_TEXTS):
            return None
        title = _clean(PREDEFINED_SCAN_MENU_TEXTS[position - 1])
        idx_label = INDICES_MAP.get(index, "index " + index) if m.group(2) else "default index"
        text = f"Predefined scan #{position} on {idx_label}\n{title}"
        quoted = re.search(r"'([^']+)'", PREDEFINED_SCAN_MENU_VALUES[position - 1]) \
            if position <= len(PREDEFINED_SCAN_MENU_VALUES) else None
        if quoted:
            steps = [s for s in quoted.group(1).replace("X:12:", f"X:{index}:", 1).split("|") if s not in ("", ">")]
            text += "\nSteps: " + "  →  ".join(_scan_step(s.rstrip(">")) for s in steps)
        return text
    if re.match(r"^[XCFBG]_\d+", code):
        return _scan_step(code.replace("_", ":"))
    return None
