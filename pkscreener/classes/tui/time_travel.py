"""
Time-travel (sliding time-window) logic shared by globals.py and PKScreenerMain.

``step_time`` is pure (no I/O).  ``slide_time_window`` drives an *ui* adapter,
so the very same loop serves the classic console and the multi-panel TUI.
"""
from datetime import timedelta

_FREQ_MINUTES = {"h": 60, "d": 24 * 60, "wk": 24 * 60 * 5, "mo": 24 * 60 * 5 * 20}


def candle_multiplier(candle_frequency):
    return _FREQ_MINUTES.get(candle_frequency, 1)


def step_time(current, direction, now, candle_frequency, candle_duration, fast_multiplier=1, max_days_back=364):
    """Return the new time-window after one arrow press (clamped to [now-364d, now])."""
    multiplier = fast_multiplier * candle_multiplier(candle_frequency)
    if direction in ("LEFT", "DOWN"):
        minutes = candle_duration * multiplier if direction == "DOWN" else 1 * fast_multiplier
        new = current - timedelta(minutes=minutes)
        floor = now - timedelta(days=max_days_back)
        return floor if new <= floor else new
    if direction in ("RIGHT", "UP"):
        minutes = candle_duration * multiplier if direction == "UP" else 1 * fast_multiplier
        new = current + timedelta(minutes=minutes)
        return now if new > now else new
    return current


class ClassicTimeTravelUI:
    """Original console behaviour (prints, redraws in place, reads via click)."""

    def __init__(self, message):
        self.message = message

    def begin(self):
        from PKDevTools.classes.OutputControls import OutputControls
        OutputControls().printOutput(self.message)

    def update(self, current, direction):
        from PKDevTools.classes.ColorText import colorText
        from PKDevTools.classes.OutputControls import OutputControls
        going_back = direction in ("LEFT", "DOWN")
        big_jump = direction in ("UP", "DOWN")
        date_part, time_part = current.strftime("%Y-%m-%d %H:%M:%S").split(" ")
        day = date_part.split("-")[-1]
        year_month = "-".join(date_part.split("-")[:2])
        running_date = f"{colorText.WHITE}{year_month}{colorText.END}-{colorText.GREEN}{day}{colorText.END}"
        hh, mm, ss = time_part.split(":")
        shown = (f"{running_date} {time_part}" if big_jump else
                 f"{running_date} {colorText.WHITE}{hh}:{colorText.END}{colorText.GREEN}{mm}{colorText.END}"
                 f"{colorText.WHITE}:{ss}{colorText.END}")
        label = "Go back to: " if going_back else "Go forward to: "
        OutputControls().moveCursorUpLines(lines=5)
        OutputControls().printOutput(self.message)
        OutputControls().printOutput(
            f"  [+] {colorText.WARN}{label}{colorText.END}{colorText.GREEN}{shown}{colorText.END}"
            f"{colorText.WARN} ? Press <Enter> to confirm.{colorText.END}")

    def read(self):
        from pkscreener.classes.keys import getKeyBoardArrowInput
        return getKeyBoardArrowInput(message=None)

    def end(self):
        pass


def slide_time_window(ui, now_fn, candle_frequency_fn, candle_duration_fn):
    """
    Run the arrow-key loop.

    Returns ``(direction, current_time)`` where direction is the terminating
    key (``RETURN`` to confirm, ``CANCEL``/None otherwise).
    """
    current = now_fn()
    request_time = now_fn()
    ui.begin()
    direction = ui.read()
    burst = 0
    try:
        while direction is not None and direction not in ("RETURN", "CANCEL"):
            now = now_fn()
            if (now - request_time).total_seconds() <= 0.4:
                burst += 1
            else:
                burst = 0
            fast = 1
            if burst >= 10:
                burst = 0
                fast = 60  # let the clock move faster if the user really wants to go faster
            current = step_time(current, direction, now, candle_frequency_fn(), candle_duration_fn(), fast)
            ui.update(current, direction)
            request_time = now_fn()
            direction = ui.read()
    finally:
        ui.end()
    return direction, current


class TuiTimeTravelUI:
    """Time-travel widget drawn inside the Menu panel of the multi-panel UI."""

    def __init__(self, ui, duration_label):
        self.ui = ui
        self.duration_label = duration_label

    def _help(self):
        return [
            ("bold yellow", "Slide through time"),
            ("", ""),
            ("white", " ←  →   ∓ 1 minute"),
            ("white", f" ↑  ↓   ± {self.duration_label}"),
            ("white", " Enter  confirm & launch"),
            ("white", " any other key  cancel"),
            ("", ""),
        ]

    def begin(self):
        self.ui.set_key_panel(self._help() + [("grey62", " Press an arrow key to start…")])

    def update(self, current, direction):
        going_back = direction in ("LEFT", "DOWN")
        label = "◀ Go back to" if going_back else "Go forward to ▶"
        self.ui.set_key_panel(self._help() + [
            ("bold green" if not going_back else "bold yellow", f" {label}"),
            ("bold white", f"  {current.strftime('%Y-%m-%d')}"),
            ("bold cyan", f"  {current.strftime('%H:%M:%S')}"),
            ("", ""),
            ("bold green", " Press Enter to confirm"),
        ])

    def read(self):
        from pkscreener.classes.tui.keys import to_direction
        return to_direction(self.ui.read_key())

    def end(self):
        self.ui.set_key_panel([])


def make_ui(classic_message, duration_label=""):
    """Return the TUI adapter when the multi-panel UI is active, else the classic one."""
    from pkscreener.classes import tui
    if tui.is_active():
        return TuiTimeTravelUI(tui.get_ui(), duration_label)
    return ClassicTimeTravelUI(classic_message)
