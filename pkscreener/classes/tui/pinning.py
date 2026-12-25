"""Which lines of a window stay pinned at the top while the rest scrolls (pure functions)."""
import re

from pkscreener.classes.tui.ansi_buffer import AnsiBuffer
from pkscreener.classes.tui.menu_model import strip_ansi

_TABLE_TOP = re.compile(r"^\s*P[-=]{3,}K")      # first border row of a scan result table


def normalised_lines(text):
    """The lines ``text`` would occupy in a window buffer (same sanitising as the real thing)."""
    buf = AnsiBuffer(max_lines=500)
    buf.write(text + "\n")
    return [l for l in buf.snapshot()]


def banner_end(lines, banner_text):
    """Index just after the banner block (art + NSE/BSE status + python/app version) or 0."""
    if not banner_text:
        return 0
    want = [strip_ansi(l).rstrip() for l in normalised_lines(banner_text) if strip_ansi(l).strip()]
    if not want:
        return 0
    last = want[-1]
    for i, raw in enumerate(lines):
        if strip_ansi(raw).rstrip() == last:
            return i + 1
    return 0


def table_header(lines, start=0):
    """Indices of the first result table's header rows (top border, titles, separator)."""
    for i in range(start, len(lines)):
        if _TABLE_TOP.match(strip_ansi(lines[i])):
            rows = [i]
            if i + 1 < len(lines):
                rows.append(i + 1)
            if i + 2 < len(lines) and strip_ansi(lines[i + 2]).lstrip().startswith("P"):
                rows.append(i + 2)
            return rows
    return []


def main_pins(lines, banner_text):
    """Banner & Progress: the banner block stays; progress lines scroll after it."""
    return [list(range(banner_end(lines, banner_text)))]


def final_pins(lines):
    """Final Results: the "You chose" summary and the first result table's header rows.

    A window too small for both falls back to just the table header so the columns stay labelled.
    """
    hdr = table_header(lines)
    if not hdr:
        return [list(range(min(1, len(lines))))]
    return [list(range(0, hdr[0])) + hdr, hdr]


def jit_pins(lines):
    return [[0]] if lines else [[]]
