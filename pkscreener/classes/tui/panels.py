"""rich renderables for the windows (command / banner+progress / logs-or-live / final results)."""
import re
import textwrap
import time

from rich.cells import cell_len
from rich.segment import Segment
from rich.console import Console, ConsoleOptions, RenderResult
from rich.text import Text

from pkscreener.classes.tui.menu_model import MenuList, strip_ansi

# ----------------------------------------------------------------- menu layout
# The menu is laid out the same way in the renderer and in the app's sizing (which needs its row count).
MENU_HINT = (" ↑↓ move  Enter select  type a key", " ←→ scroll sideways  PgUp/PgDn page")


def menu_key_width(menu):
    return max([len(i.key) for i in menu.items] + [1])


def _label_width(width, keyw):
    """Columns left for an option's label after the marker (" ▶ "), the key and its two-space gap."""
    return max(1, width - (keyw + 5))


def menu_title_lines(menu, width):
    title = strip_ansi(getattr(menu, "title", "") or "").strip() or "Select an option"
    return textwrap.wrap(title, max(1, width)) or [""]


def menu_option_blocks(menu, width):
    """Each option as the rows it takes at ``width``: its label wrapped, continuation rows indented under it."""
    keyw = menu_key_width(menu)
    room = _label_width(width, keyw)
    return [textwrap.wrap(i.label, room, break_long_words=True, break_on_hyphens=False) or [""] for i in menu.items]


def menu_hint_lines(width):
    out = []
    for hint in MENU_HINT:
        out += textwrap.wrap(hint, max(1, width)) or [""]
    return out


def menu_rows_needed(menu, width):
    """Rows the current page of the menu needs at ``width`` (title, its options wrapped, the page line, input
    line and hints), no borders."""
    start, end = menu.page_span()
    blocks = menu_option_blocks(menu, width)[start:end]
    return (len(menu_title_lines(menu, width)) + sum(len(b) for b in blocks)
            + (1 if menu.page_count() > 1 else 0) + 1 + len(menu_hint_lines(width)))


def window_blocks(blocks, index, budget):
    """(start, end) of the options to show, so the selected option is visible within ``budget`` rows."""
    if budget <= 0 or not blocks:
        return 0, len(blocks)
    if all(len(b) == 1 for b in blocks):
        return MenuList.window(len(blocks), index, budget)
    start, end = index, index + 1
    used = len(blocks[index])
    if used > budget:
        return index, index + 1
    grown = True
    while grown:
        grown = False
        if end < len(blocks) and used + len(blocks[end]) <= budget:
            used += len(blocks[end])
            end += 1
            grown = True
        if start > 0 and used + len(blocks[start - 1]) <= budget:
            start -= 1
            used += len(blocks[start])
            grown = True
    return start, end


ACCENT = "bold cyan"
SELECT_STYLE = "bold black on cyan"
DIM = "grey62"


def _h(text, hscroll, width):
    """Apply horizontal scroll and hard-crop to the cell width (never wraps, never overflows)."""
    if hscroll:
        text = text[hscroll:]
    text.no_wrap = True
    text.overflow = "crop"
    return text


def _plain_width(raw):
    return cell_len(strip_ansi(raw))


class ScrollView:
    """Visible slice of an AnsiBuffer with vertical + horizontal scrolling.

    ``pin_fn(lines)`` may return candidate lists of line indices that stay at the top of the
    window while everything else scrolls (headers). The first candidate that leaves enough
    room for scrolling is used.
    """

    MIN_BODY = 4

    def __init__(self, buffer, state, pin_fn=None, min_body=None, blink=None, on_layout=None, decorate=None):
        self.decorate = decorate        # lines -> lines: restyles rows (the selected result row is drawn reversed)
        self.blink = blink              # () -> None | True | False : state of blinking rows (SGR 5)
        self.on_layout = on_layout      # (visible raw lines, hscroll): what is on screen (tooltips)
        self.min_body = self.MIN_BODY if min_body is None else min_body
        self.buffer = buffer
        self.state = state
        self.pin_fn = pin_fn

    @staticmethod
    def _blinked(raw, phase):
        """Rows marked blinking (SGR 5): reverse video on/off in step with ``phase``; plain once it is None.
        Done here, not left to the terminal, because many terminals never blink."""
        if "\x1b[5m" not in raw:
            return raw
        return raw.replace("\x1b[5m", "\x1b[7m" if phase else "").replace("\x1b[25m", "\x1b[27m" if phase else "")

    def _choose_pins(self, lines, height):
        if not self.pin_fn:
            return []
        try:
            candidates = self.pin_fn(lines)
        except Exception:
            return []
        for cand in candidates:
            if len(cand) <= max(0, height - self.min_body):
                return cand
        return []

    def __rich_console__(self, console: Console, options: ConsoleOptions) -> RenderResult:
        width = options.max_width
        height = options.height or options.max_height or 20
        lines = self.buffer.snapshot(stable=True)
        if lines and lines[-1] == "":
            lines = lines[:-1]  # the empty cursor line
        if self.decorate:
            lines = self.decorate(lines)
        max_w = self.buffer.max_cell_width(lines)
        pins = self._choose_pins(lines, height)
        pinset = set(pins)
        body = [l for i, l in enumerate(lines) if i not in pinset] if pins else lines
        body_h = height - len(pins)
        start = self.state.resolve(len(body), body_h, width, max_w)
        phase = self.blink() if self.blink else None
        shown = body[start:start + body_h]
        if self.on_layout:
            try:
                self.on_layout([lines[i] for i in pins] + shown, self.state.hscroll)
            except Exception:
                pass
        for i in pins:                       # headers: scroll sideways with the body, never up/down
            yield _h(Text.from_ansi(self._blinked(lines[i], phase)), self.state.hscroll, width)
        for raw in shown:
            yield _h(Text.from_ansi(self._blinked(raw, phase)), self.state.hscroll, width)
        for _ in range(body_h - len(shown)):
            yield Text("")


class CommandView:
    """
    The command window: instruction/precursor text of the current prompt (transcript) above the
    arrow-navigable menu / input field; time-travel widget; scan controls; exit screen.
    """

    SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

    def __init__(self, ui):
        self.ui = ui

    def __rich_console__(self, console: Console, options: ConsoleOptions) -> RenderResult:
        ui = self.ui
        width = options.max_width
        height = options.height or options.max_height or 20
        with ui.lock:
            transcript = ui.cmd.snapshot(stable=True)
            if transcript and transcript[-1] == "":
                transcript = transcript[:-1]
            mode = ui.mode
            if mode == "menu" and ui.menu is not None:
                rows, widest = self._menu_rows(ui.menu, transcript, width, height)
            elif mode == "text":
                rows, widest = self._text_rows(ui.text, transcript, width, height)
            elif mode == "keypress":
                rows, widest = self._plain_rows([Text(l, style=s) for s, l in ui.key_panel]), 0
            elif mode == "hold":
                rows, widest = self._with_transcript(self._hold_rows(width), transcript, width, height)
            else:
                rows, widest = self._with_transcript(self._busy_rows(ui, width), transcript, width, height)
            st = ui.scroll["cmd"]
            if mode == "keypress":
                st.resolve(0, height, width, 0)
        for r in rows[:height]:
            yield r
        for _ in range(height - len(rows)):
            yield Text("")

    def _with_transcript(self, controls, transcript, width, height):
        """Static command text (what the last choices printed) above the scan/exit controls."""
        st = self.ui.scroll["cmd"]
        avail = height - len(controls) - 1
        if avail < 2 or not transcript:
            st.resolve(0, height, width, 0)
            return controls, 0
        widest_box = []
        rows = self._transcript_rows(transcript, avail, width, widest_box)
        while len(rows) < avail:
            rows.append(Text(""))
        rows.append(Text("─" * width, style=DIM, no_wrap=True, overflow="crop"))
        st.max_width = max(widest_box + [0])
        return rows + controls, st.max_width

    # ----------------------------------------------------------------- pieces
    @staticmethod
    def _plain_rows(rows):
        for r in rows:
            r.no_wrap, r.overflow = True, "ellipsis"
        return rows

    def _transcript_rows(self, transcript, avail, width, widest_box):
        """Tail (or scrolled slice) of the instruction text, horizontally scrollable."""
        st = self.ui.scroll["cmd"]
        widest = max([_plain_width(l) for l in transcript[-400:]] + [0])
        widest_box.append(widest)
        if avail <= 0 or not transcript:
            return []
        total = len(transcript)
        height = min(avail, total)
        # vertical position of the transcript is user-scrollable (PgUp/PgDn when the command window is focused)
        max_top = max(0, total - height)
        st.top = max_top if st.following else min(max(0, st.top), max_top)
        hs = min(st.hscroll, max(0, max(widest, st.max_width) - width))
        st.hscroll = hs
        st.total, st.height, st.width = total, height, width
        return [_h(Text.from_ansi(l), hs, width) for l in transcript[st.top:st.top + height]]

    # ------------------------------------------------------------------- menu
    def _menu_rows(self, menu: MenuList, transcript, width, height):
        st = self.ui.scroll["cmd"]
        title_lines = menu_title_lines(menu, width)
        keyw = menu_key_width(menu)
        blocks = menu_option_blocks(menu, width)
        page_start, page_end = menu.page_span()
        page_blocks = blocks[page_start:page_end]
        paged = menu.page_count() > 1
        total = sum(len(b) for b in page_blocks)
        hints = menu_hint_lines(width)
        footer = 1 + len(hints)          # the input line + its hint lines
        page_row = 1 if paged else 0     # "page 2/5" line under the options
        list_want = min(total, 12)
        t_avail = max(0, min(len(transcript), height - list_want - footer - page_row - len(title_lines) - 1,
                             int(height * 0.45)))
        sep = 1 if t_avail else 0
        list_h = max(1, height - t_avail - sep - len(title_lines) - footer - page_row)
        widest_box = []
        rows = self._transcript_rows(transcript, t_avail, width, widest_box)
        if t_avail:
            rows.append(Text("─" * width, style=DIM, no_wrap=True, overflow="crop"))
        for line in title_lines:
            rows.append(Text(line, style="bold yellow", no_wrap=True, overflow="crop"))
        # one page at a time: only its options are drawn (a page that is taller than the window scrolls within it)
        local = menu.index - page_start
        start, end = window_blocks(page_blocks, local, list_h)
        hits = []                        # (row, option index) of every drawn option row: mouse clicks use it
        for i in range(start, end):
            it = menu.items[page_start + i]
            sel = page_start + i == menu.index
            for n, part in enumerate(page_blocks[i]):
                line = Text()
                line.append((" ▶ " if n == 0 else "   ") if sel else "   ", style=SELECT_STYLE if sel else "")
                if n == 0:
                    line.append(it.key.rjust(keyw), style=SELECT_STYLE if sel else "bold magenta")
                else:
                    line.append(" " * keyw)
                line.append("  ", style=SELECT_STYLE if sel else "")
                line.append(part, style=SELECT_STYLE if sel else ("bold white" if it.special else "white"))
                if sel:
                    line.append(" " * max(0, width - len(line.plain)), style=SELECT_STYLE)
                hits.append((len(rows), page_start + i))
                rows.append(_h(line, 0, width))
        if paged:
            hits_page_row = len(rows)
            label = (f"  ◀ page {menu.page + 1}/{menu.page_count()} ▶"
                     f"  PgUp/PgDn or wheel: other pages")
            rows.append(Text(label[:width], style=DIM, no_wrap=True, overflow="crop"))
        else:
            hits_page_row = -1
        while len(rows) < height - footer:
            rows.append(Text(""))
        prompt = Text(" › ", style=ACCENT)
        prompt.append(menu.buffer, style="bold white")
        prompt.append("█", style="blink bold cyan")
        if not menu.buffer and menu.default:
            prompt.append(f"  (default {menu.default})", style=DIM)
        rows.append(_h(prompt, 0, width))
        for hint in hints:
            rows.append(_h(Text(hint, style=DIM), 0, width))
        self.ui.menu_hits = {"options": hits, "page_row": hits_page_row}
        st.max_width = max(widest_box + [0])
        st.hscroll = min(st.hscroll, st.max_width)   # the options wrap: only the instruction text scrolls sideways
        return rows[:height], st.max_width

    # ------------------------------------------------------------------- text
    def _text_rows(self, text, transcript, width, height):
        st = self.ui.scroll["cmd"]
        prompt = strip_ansi(text.prompt).strip() or "Input"
        widest_box = []
        if text.confirm:
            footer = 3
            rows = self._transcript_rows(transcript, height - footer, width, widest_box)
            while len(rows) < height - footer:
                rows.append(Text(""))
            rows.append(_h(Text(" ▶ Continue".ljust(width), style=SELECT_STYLE), 0, width))
            rows.append(_h(Text(" Any key continues · ↑↓←→ PgUp/PgDn scroll the text", style=DIM), 0, width))
            rows.append(_h(Text(" ", style=DIM), 0, width))
            st.max_width = max(widest_box + [0])
            return rows[:height], st.max_width
        footer = 4
        rows = self._transcript_rows(transcript, max(0, min(len(transcript), height - footer - 2)), width, widest_box)
        if rows:
            rows.append(Text("─" * width, style=DIM, no_wrap=True, overflow="crop"))
        rows.append(_h(Text(prompt, style="bold yellow"), st.hscroll, width))
        line = Text(" › ", style=ACCENT)
        line.append(text.buffer, style="bold white")
        line.append("█", style="blink bold cyan")
        if not text.buffer and text.default:
            line.append(f"  (default {text.default})", style=DIM)
        rows.append(_h(line, 0, width))
        rows.append(Text(""))
        rows.append(_h(Text(" Enter confirm  Backspace edit  Empty = default", style=DIM), 0, width))
        st.max_width = max(widest_box + [len(prompt)])
        return rows[:height], st.max_width

    # ------------------------------------------------------------------- others
    def _hold_rows(self, width):
        rows = [Text(" ✔  Run complete", style="bold green"),
                Text(" Windows stay on screen: scroll them,", style=DIM),
                Text(" Tab / F1-F4 changes window", style=DIM), Text("")]
        rows += [Text(" ▶ Exit".ljust(width), style=SELECT_STYLE), Text(""),
                 Text(" Enter / Q / Esc to exit", style=DIM)]
        return self._plain_rows(rows)

    def _busy_rows(self, ui, width):
        spin = self.SPINNER[int(time.time() * 10) % len(self.SPINNER)]
        rows = [Text(" ⏸  PAUSED", style="bold yellow") if ui.paused
                else Text(f" {spin}  Working…", style="bold green"),
                Text(" Progress → Banner window", style=DIM),
                Text(" Results  → Live / Final windows", style=DIM), Text("")]
        for i, (key, label) in enumerate(ui.busy_actions()):
            sel = i == ui.busy_index and ui.focus == "cmd"
            line = Text(" ▶ " if sel else "   ", style=SELECT_STYLE if sel else "")
            line.append(f"[{key}]", style=SELECT_STYLE if sel else "bold magenta")
            line.append(f" {label}", style=SELECT_STYLE if sel else "white")
            if sel:
                line.append(" " * max(0, width - len(line.plain)), style=SELECT_STYLE)
            rows.append(line)
        rows += [Text(""), Text(" ↑↓ + Enter, or press the [key]", style=DIM)]
        return self._plain_rows(rows)


class WithSideImage:
    """``view`` on the left, then an optional text block, then a fixed-size image (e.g. the QR code).

    The text block (``info_rows``, e.g. UPI id / user / plan / alerts balance) sits right beside the
    image; both keep their place while the view scrolls, so they are always visible.
    """

    def __init__(self, view, image_rows, image_width, gap=1, info_rows=None, info_width=0):
        self.view, self.image_rows, self.image_width, self.gap = view, image_rows, image_width, gap
        self.info_rows, self.info_width = list(info_rows or []), (info_width if info_rows else 0)

    def _cell(self, console, row, width, options):
        row_opts = options.update(width=width, max_width=width, height=1)
        return console.render_lines(row, row_opts, pad=True, new_lines=False)[0]

    def __rich_console__(self, console: Console, options: ConsoleOptions) -> RenderResult:
        height = options.height or options.max_height or 20
        info_cols = self.info_width + self.gap if self.info_width else 0
        left_w = max(1, options.max_width - self.image_width - self.gap - info_cols)
        left = console.render_lines(self.view, options.update(width=left_w, max_width=left_w, height=height),
                                    pad=True, new_lines=False)
        blank = Segment(" " * self.image_width)
        blank_info = Segment(" " * self.info_width)
        for y in range(height):
            yield from (left[y] if y < len(left) else [Segment(" " * left_w)])
            yield Segment(" " * self.gap)
            if self.info_width:
                if y < len(self.info_rows):
                    yield from self._cell(console, self.info_rows[y], self.info_width, options)
                else:
                    yield blank_info
                yield Segment(" " * self.gap)
            if y < len(self.image_rows):
                yield from self._cell(console, self.image_rows[y], self.image_width, options)
            else:
                yield blank
            if y < height - 1:
                yield Segment.line()


class Overlay:
    """``base`` with a small bordered text box drawn over it at (x, y) - a tooltip."""

    STYLE = "bold black on bright_yellow"

    def __init__(self, base, lines, x, y, style=None):
        self.base, self.lines, self.x, self.y = base, lines, x, y
        self.style = style or self.STYLE
        self.box = None

    def __rich_console__(self, console, options):
        from rich.style import Style
        width = options.max_width
        height = options.height or console.size.height
        rows = console.render_lines(self.base, options.update(height=height), pad=True, new_lines=False)
        inner = max(cell_len(l) for l in self.lines)
        box = ["┌" + "─" * (inner + 2) + "┐"]
        box += ["│ " + l + " " * (inner - cell_len(l)) + " │" for l in self.lines]
        box += ["└" + "─" * (inner + 2) + "┘"]
        bw = inner + 4
        x = max(0, min(self.x, width - bw))
        y = self.y if self.y + len(box) <= len(rows) else max(0, self.y - len(box) - 1)
        self.box = (x, y, bw, len(box))     # where it was drawn: a click on it belongs to the tip
        style = Style.parse(self.style)
        for i, text in enumerate(box):
            r = y + i
            if 0 <= r < len(rows):
                before, _, after = Segment.divide(rows[r], [x, x + bw, width])
                rows[r] = before + [Segment(text, style)] + after
        for i, row in enumerate(rows):
            yield from row
            if i < len(rows) - 1:
                yield Segment.line()


def wrap_tooltip(text, width=64):
    """Tooltip text -> lines no wider than ``width`` (explicit newlines kept)."""
    import textwrap
    out = []
    for para in str(text).splitlines():
        out += textwrap.wrap(para, width=width) or [""]
    return out
