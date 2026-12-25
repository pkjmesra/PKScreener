"""rich renderables for the windows (command / banner+progress / logs-or-live / final results)."""
import re
import time

from rich.cells import cell_len
from rich.segment import Segment
from rich.console import Console, ConsoleOptions, RenderResult
from rich.text import Text

from pkscreener.classes.tui.menu_model import MenuList, strip_ansi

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

    def __init__(self, buffer, state, pin_fn=None, min_body=None):
        self.min_body = min_body or self.MIN_BODY
        self.buffer = buffer
        self.state = state
        self.pin_fn = pin_fn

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
        max_w = self.buffer.max_cell_width(lines)
        pins = self._choose_pins(lines, height)
        pinset = set(pins)
        body = [l for i, l in enumerate(lines) if i not in pinset] if pins else lines
        body_h = height - len(pins)
        start = self.state.resolve(len(body), body_h, width, max_w)
        for i in pins:                       # headers: scroll sideways with the body, never up/down
            yield _h(Text.from_ansi(lines[i]), self.state.hscroll, width)
        shown = body[start:start + body_h]
        for raw in shown:
            yield _h(Text.from_ansi(raw), self.state.hscroll, width)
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
        title = strip_ansi(menu.title).strip() or "Select an option"
        keyw = max([len(i.key) for i in menu.items] + [1])
        item_w = max([keyw + len(i.label) + 7 for i in menu.items] + [len(title)])
        footer = 3                       # input line + two hint lines
        list_want = min(len(menu.items), 12)
        t_avail = max(0, min(len(transcript), height - list_want - footer - 2, int(height * 0.45)))
        sep = 1 if t_avail else 0
        list_h = max(1, height - t_avail - sep - 1 - footer)
        widest_box = []
        rows = self._transcript_rows(transcript, t_avail, width, widest_box)
        if t_avail:
            rows.append(Text("─" * width, style=DIM, no_wrap=True, overflow="crop"))
        rows.append(_h(Text(title, style="bold yellow"), st.hscroll, width))
        start, end = MenuList.window(len(menu.items), menu.index, list_h)
        for i in range(start, end):
            it = menu.items[i]
            sel = i == menu.index
            line = Text()
            line.append(" ▶ " if sel else "   ", style=SELECT_STYLE if sel else "")
            line.append(it.key.rjust(keyw), style=SELECT_STYLE if sel else "bold magenta")
            line.append("  ", style=SELECT_STYLE if sel else "")
            line.append(it.label, style=SELECT_STYLE if sel else ("bold white" if it.special else "white"))
            if sel:
                line.append(" " * max(0, st.hscroll + width - len(line.plain)), style=SELECT_STYLE)
            rows.append(_h(line, st.hscroll, width))
        if len(menu.items) > end or start > 0:
            rows.append(Text(f"  ▲{start} ▼{len(menu.items) - end} more", style=DIM, no_wrap=True))
        while len(rows) < height - footer:
            rows.append(Text(""))
        prompt = Text(" › ", style=ACCENT)
        prompt.append(menu.buffer, style="bold white")
        prompt.append("█", style="blink bold cyan")
        if not menu.buffer and menu.default:
            prompt.append(f"  (default {menu.default})", style=DIM)
        rows.append(_h(prompt, 0, width))
        rows.append(_h(Text(" ↑↓ move  Enter select  type a key", style=DIM), 0, width))
        rows.append(_h(Text(" ←→ scroll sideways  PgUp/PgDn text", style=DIM), 0, width))
        st.max_width = max(widest_box + [item_w])
        st.hscroll = min(st.hscroll, max(0, st.max_width - width))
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
    """``view`` on the left, a fixed-size block of pre-rendered rows (e.g. the QR code) on the right.

    The image keeps its place while the view scrolls, so it is always visible.
    """

    def __init__(self, view, image_rows, image_width, gap=1):
        self.view, self.image_rows, self.image_width, self.gap = view, image_rows, image_width, gap

    def __rich_console__(self, console: Console, options: ConsoleOptions) -> RenderResult:
        height = options.height or options.max_height or 20
        left_w = max(1, options.max_width - self.image_width - self.gap)
        left = console.render_lines(self.view, options.update(width=left_w, max_width=left_w, height=height),
                                    pad=True, new_lines=False)
        blank = Segment(" " * self.image_width)
        for y in range(height):
            yield from (left[y] if y < len(left) else [Segment(" " * left_w)])
            yield Segment(" " * self.gap)
            if y < len(self.image_rows):
                row_opts = options.update(width=self.image_width, max_width=self.image_width, height=1)
                yield from console.render_lines(self.image_rows[y], row_opts, pad=True, new_lines=False)[0]
            else:
                yield blank
            if y < height - 1:
                yield Segment.line()
