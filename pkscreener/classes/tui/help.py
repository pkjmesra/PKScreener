"""The navigation cheat-sheet shown by F5 / ``?`` (pure data + a rich renderable)."""
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

HELP_SECTIONS = [
    ("Windows", [
        ("F1  F2  F3  F4", "focus Command | PKScreener Progress | Debug Logs or Live Results | Final Results"),
        ("Tab / Shift+Tab", "focus the next / previous window"),
        ("Mouse click", "focus the window under the pointer"),
        ("Esc", "back to the Command window"),
        ("Ctrl+L", "while a scan runs: show the Debug Logs / Live Results window (hidden at launch), then switch it between the two"),
        ("D", "while a scan runs: show / hide the Debug/Live window (hidden again at the next launch)"),
        ("Enter", "in the focused Debug/Live window: switch between Live Results and Debug Logs"),
        ("Mouse wheel", "scroll up/down in any window; Shift+wheel (or a horizontal wheel) scrolls sideways"),
        ("Hover / click", "on a scan code, Sideways, (B)(1M), Ⓑ, BO: ... in any window: what it means"),
    ]),
    ("Command window - menus and prompts", [
        ("↑ / ↓", "move the highlight"),
        ("Enter", "choose the highlighted item (or the default of a text prompt)"),
        ("type a key", "jump to an item, e.g. 12 or X; Backspace edits, Esc clears"),
        ("← / →", "pick Yes / No on two-choice questions"),
        ("P  /  S", "while a scan runs: Pause/Resume, Stop (same as Ctrl+C)"),
        ("Time travel", "← → ±1 minute, ↑ ↓ ± one candle, Enter launches the scan"),
    ]),
    ("Scrolling the focused window (vertical and horizontal)", [
        ("↑ ↓ ← →", "one line / 8 columns"),
        ("PgUp PgDn  Home End", "page / top / bottom (on a Mac: Fn+↑ Fn+↓ Fn+← Fn+→)"),
        ("j k  h l  g G", "down up  left right  top bottom (no special keys needed)"),
        ("Ctrl+U  Ctrl+D  b  Space", "page up / page down"),
        ("Mouse wheel", "scroll the window under the pointer; Shift+wheel scrolls sideways"),
    ]),
    ("Resizing", [
        ("Drag a border", "with the mouse: the borders between windows move"),
        ("Shift/Alt/Ctrl + arrows", "grow or shrink the focused window"),
        ("<  >  +  -", "narrower / wider / taller / shorter (focused result windows)"),
    ]),
    ("Other", [
        ("F5  or  ?", "show / hide this help (? works outside text prompts)"),
        ("N", "while a scan runs: next tip of the walkthrough (tips also advance by themselves)"),
        ("F5 + T  (in this help)", "turn the first-run tips on / off; Help menu (H) offers the walkthrough again"),
        ("Ctrl+C", "stop the running scan / exit"),
        ("Shift+drag", "select text with the terminal's own selection (mouse mode is on)"),
    ]),
]


def help_lines():
    """Plain text lines of the sheet (used by tests and the classic fallback)."""
    out = []
    for title, rows in HELP_SECTIONS:
        out.append(title)
        out.extend(f"  {k:<26} {v}" for k, v in rows)
    return out


def render_help():
    table = Table.grid(padding=(0, 2))
    table.add_column(style="bold cyan", no_wrap=True)
    table.add_column(overflow="fold")
    for title, rows in HELP_SECTIONS:
        table.add_row(Text(title, style="bold yellow"), "")
        for key, desc in rows:
            table.add_row("  " + key, desc)
        table.add_row("", "")
    return Panel(table, title="[b]Navigation help[/b]", subtitle="F5 / ? / Esc / Enter: close",
                 border_style="bright_cyan", padding=(0, 2))
