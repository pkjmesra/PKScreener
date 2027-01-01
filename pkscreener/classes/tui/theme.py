"""Console background and readable colours.

The background is black unless ``consoleBackground`` says otherwise (a colour name, ``#rrggbb`` or
``rgb(r,g,b)``). Whatever it is, text colours are nudged - never more than needed - until they have a
readable contrast against the background they are drawn on (WCAG ratio 4.5), so on a light theme the
white/yellow/cyan of the dark theme turns into dark white-ish/amber/teal, and highlights (text on a
coloured background) stay distinguishable. Used by the multi-window UI (every segment it draws) and, for
the classic console, as an ANSI filter plus the terminal's own background/foreground (OSC 10/11).
"""
import atexit
import os
import re
import sys

from rich.color import Color, ColorSystem
from rich.segment import Segment
from rich.style import Style
from rich.terminal_theme import DEFAULT_TERMINAL_THEME

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
MIN_CONTRAST = 4.5
FORCE_BLACK = True


def parse_background(value):
    """(r, g, b) of the console background. Trade colours (red/green/yellow/orange/white) carry meaning and
    were designed for black, so the background is always forced to black, whatever ``value`` says."""
    if FORCE_BLACK:
        return BLACK
    try:
        text = str(value or "black").strip() or "black"
        if text.lower() in ("white", "black"):       # the real thing, not the terminal palette's grey
            return WHITE if text.lower() == "white" else BLACK
        return tuple(Color.parse(text).get_truecolor(DEFAULT_TERMINAL_THEME))
    except Exception:
        return BLACK


def _channel(v):
    v = v / 255.0
    return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4


def luminance(rgb):
    r, g, b = rgb
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def is_light(rgb):
    return luminance(rgb) > 0.4


def ensure_contrast(fg, bg, minimum=MIN_CONTRAST):
    """``fg`` itself when readable on ``bg``, else the closest colour that is (same hue, lighter/darker)."""
    if contrast(fg, bg) >= minimum:
        return tuple(fg)
    target = BLACK if contrast(BLACK, bg) >= contrast(WHITE, bg) else WHITE
    for step in range(1, 21):
        t = step / 20.0
        cand = tuple(round(f + (g - f) * t) for f, g in zip(fg, target))
        if contrast(cand, bg) >= minimum:
            return cand
    return target


def _rgb(color, default):
    if color is None or color.is_default:
        return default
    return tuple(color.get_truecolor(DEFAULT_TERMINAL_THEME))


class Themed:
    """rich renderable: the wrapped content on the chosen background, every colour readable on it."""

    def __init__(self, inner, background=BLACK):
        self.inner = inner
        self.bg = tuple(background)
        self.bg_color = Color.from_rgb(*self.bg)
        self.base = Style(bgcolor=self.bg_color)
        self.default_fg = WHITE if contrast(WHITE, self.bg) >= contrast(BLACK, self.bg) else BLACK
        self._cache = {}

    def adjust(self, style):
        if style is not None and style.meta and style.meta.get("fixed"):
            return style                            # e.g. the UPI QR code: its colours carry data
        key = style
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        if style is None:
            out = self.base + Style(color=Color.from_rgb(*self.default_fg))
        elif self.bg == BLACK:                      # the colours were made for black: never "improve" them
            out = self.base + style
            if style.color is None or style.color.is_default:
                out = out + Style(color=Color.from_rgb(*self.default_fg))
        else:
            bg = _rgb(style.bgcolor, self.bg)
            fg_color = style.color
            fg = _rgb(fg_color, self.default_fg)
            if style.reverse:                       # shown swapped: judge the pair as drawn
                fg, bg = bg, fg
            if style.dim:
                fg = tuple(round((f + b) / 2) for f, b in zip(fg, bg))   # dim = half way to the background
            fixed = ensure_contrast(fg, bg)
            if style.reverse:
                fixed, bg = bg, fixed
            changed = fixed != fg or fg_color is None or fg_color.is_default
            out = self.base + style
            if changed or style.dim:
                out = out + Style(color=Color.from_rgb(*fixed), dim=False)
        self._cache[key] = out
        return out

    def __rich_console__(self, console, options):
        for seg in console.render(self.inner, options):
            if seg.control:
                yield seg
            else:
                yield Segment(seg.text, self.adjust(seg.style), seg.control)


# ---------------------------------------------------------------------------------------- classic console
_SGR = re.compile(r"\x1b\[([0-9;]*)m")


def _palette(index):
    return tuple(Color.from_ansi(index).get_truecolor(DEFAULT_TERMINAL_THEME))


def ansi_remap(text, bg):
    """``text`` with the foreground colours of its SGR codes made readable on ``bg`` (classic console)."""
    if "\x1b[" not in text:
        return text
    state = {"bg": None}

    def fix(m):
        params = m.group(1).split(";") if m.group(1) else ["0"]
        out, i = [], 0
        while i < len(params):
            p = params[i]
            try:
                n = int(p or 0)
            except ValueError:
                out.append(p)
                i += 1
                continue
            if n == 0:
                state["bg"] = None
            if 40 <= n <= 47 or 100 <= n <= 107:
                state["bg"] = _palette(n - 40 if n < 100 else n - 100 + 8)
            if n in (38, 48) and i + 1 < len(params):
                kind = params[i + 1]
                if kind == "5" and i + 2 < len(params):
                    rgb = _palette(int(params[i + 2] or 0))
                    width = 3
                elif kind == "2" and i + 4 < len(params):
                    rgb = tuple(int(x or 0) for x in params[i + 2:i + 5])
                    width = 5
                else:
                    out.append(p)
                    i += 1
                    continue
                if n == 48:
                    state["bg"] = rgb
                    out.extend(params[i:i + width])
                else:
                    fixed = ensure_contrast(rgb, state["bg"] or bg)
                    out.extend(["38", "2", *[str(c) for c in fixed]])
                i += width
                continue
            if 30 <= n <= 37 or 90 <= n <= 97:
                rgb = _palette(n - 30 if n < 90 else n - 90 + 8)
                fixed = ensure_contrast(rgb, state["bg"] or bg)
                out.extend([str(n)] if fixed == rgb else ["38", "2", *[str(c) for c in fixed]])
            else:
                out.append(p)
            i += 1
        return "\x1b[" + ";".join(out) + "m"

    return _SGR.sub(fix, text)


class AnsiThemeStream:
    """stdout wrapper for the classic console on a background that is not black."""

    def __init__(self, stream, bg):
        self._stream, self._bg = stream, bg

    def write(self, text):
        return self._stream.write(ansi_remap(text, self._bg) if isinstance(text, str) else text)

    def __getattr__(self, name):
        return getattr(self._stream, name)


_applied = {"restore": False}


def apply_terminal(background, stream=None):
    """Classic console: ask the terminal for the chosen background (and a readable default text colour),
    and filter colours that would be unreadable on it. Best effort - some terminals ignore OSC 10/11 -
    and put back on exit. Returns the (r, g, b) in use."""
    bg = parse_background(background)
    stream = stream or sys.stdout
    try:
        if not stream.isatty() or os.environ.get("RUNNER"):
            return bg
        fg = WHITE if contrast(WHITE, bg) >= contrast(BLACK, bg) else BLACK
        stream.write("\x1b]11;rgb:%02x/%02x/%02x\x07\x1b]10;rgb:%02x/%02x/%02x\x07" % (*bg, *fg))
        stream.flush()
        if not _applied["restore"]:
            _applied["restore"] = True
            atexit.register(restore_terminal, stream)
        if bg != BLACK and not isinstance(sys.stdout, AnsiThemeStream):
            sys.stdout = AnsiThemeStream(sys.stdout, bg)
    except Exception:
        pass
    return bg


def restore_terminal(stream=None):
    try:
        stream = stream or sys.__stdout__
        if stream is not None and stream.isatty():
            stream.write("\x1b]111\x07\x1b]110\x07")
            stream.flush()
    except Exception:
        pass
