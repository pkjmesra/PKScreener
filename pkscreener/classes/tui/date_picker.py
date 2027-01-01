"""
Arrow-key picker for the intraday-analysis day (IST), shared by classic console and TUI.

Left / Right = previous / next trading day, Up / Down = one week later / earlier,
Enter = confirm, any other key = cancel (latest session is analysed).
``step_date`` is pure (no I/O) so it is unit-tested without a terminal.
"""
from datetime import timedelta

MAX_DAYS_BACK = 90  # matches the 90-day paid key ring carried in the plan PDF


def _weekday_on_or_before(d):
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def _weekday_on_or_after(d):
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def latest_session(now):
    """Newest weekday on or before ``now`` (IST date)."""
    return _weekday_on_or_before(now.date())


def step_date(current, direction, latest, max_days_back=MAX_DAYS_BACK):
    """Return the new day after one arrow press, skipping weekends and clamped to [latest-90d, latest]."""
    floor = _weekday_on_or_after(latest - timedelta(days=max_days_back))
    if direction == "LEFT":
        new = _weekday_on_or_before(current - timedelta(days=1))
    elif direction == "RIGHT":
        new = _weekday_on_or_after(current + timedelta(days=1))
    elif direction == "DOWN":
        new = _weekday_on_or_before(current - timedelta(days=7))
    elif direction == "UP":
        new = _weekday_on_or_after(current + timedelta(days=7))
    else:
        return current
    return floor if new < floor else (latest if new > latest else new)


def pick_date(read, render, now, begin=None, end=None):
    """Arrow loop. Returns "YYYY-MM-DD" when confirmed, None when cancelled."""
    latest = latest_session(now)
    current = latest
    if begin:
        begin()
    render(current, latest)
    try:
        direction = read()
        while direction in ("LEFT", "RIGHT", "UP", "DOWN"):
            current = step_date(current, direction, latest)
            render(current, latest)
            direction = read()
    finally:
        if end:
            end()
    return current.strftime("%Y-%m-%d") if direction == "RETURN" else None


def _classic_render(current, latest):
    from PKDevTools.classes.ColorText import colorText
    from PKDevTools.classes.OutputControls import OutputControls
    note = " (latest session)" if current == latest else ""
    OutputControls().printOutput(
        f"\r  [+] {colorText.WARN}Analysis day (IST): {colorText.END}{colorText.GREEN}"
        f"{current.strftime('%a %Y-%m-%d')}{note}{colorText.END}{colorText.WARN}"
        f"  ←/→ day  ↑/↓ week  <Enter> confirm, any other key = latest{colorText.END}   ")


def prompt_analysis_date(now=None):
    """Interactive arrow-key selection of the analysis day. Returns "YYYY-MM-DD" or None (latest session)."""
    from PKDevTools.classes.PKDateUtilities import PKDateUtilities
    from pkscreener.classes import tui
    now = now or PKDateUtilities.currentDateTime()
    if tui.is_active():
        from pkscreener.classes.tui.keys import to_direction
        ui = tui.get_ui()
        help_lines = [("bold yellow", "Intraday analysis day (IST)"), ("", ""),
                      ("white", " ←  →   previous / next trading day"),
                      ("white", " ↑  ↓   one week later / earlier"),
                      ("white", " Enter  confirm"), ("white", " any other key  latest session"), ("", "")]

        def render(current, latest):
            ui.set_key_panel(help_lines + [("bold white", f"  {current.strftime('%a %Y-%m-%d')}"),
                                           ("grey62", "  latest session" if current == latest else "")])
        return pick_date(lambda: to_direction(ui.read_key()), render, now,
                         end=lambda: ui.set_key_panel([]))
    from pkscreener.classes.keys import getKeyBoardArrowInput
    return pick_date(lambda: getKeyBoardArrowInput(message=None), _classic_render, now)
