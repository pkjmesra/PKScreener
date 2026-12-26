"""Formatting of the live (just-in-time) per-stock result lines."""
import re

_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
LEAD = ("Stock", "LTP", "%Chng", "volume")


def _plain(v):
    return " ".join(_ANSI.sub("", str(v)).split())


def jit_header():
    return "\x1b[1;36m  #  " + f"{'Stock':<14}{'LTP':>10}{'%Chng':>9}{'volume':>12}" + "  │ details\x1b[0m"


def format_jit_row(row, n):
    """One line for a freshly found stock: the headline columns, then every other column."""
    row = dict(row or {})

    def cell(key):
        return row.pop(key, "")

    stock, ltp, chng, vol = (cell(k) for k in LEAD)
    details = "  ".join(f"{k}={_plain(v)}" for k, v in row.items() if _plain(v) not in ("", "-", "nan"))
    colored = lambda v, w, right=True: (str(v) + " " * max(0, w - len(_plain(v)))) if not right \
        else (" " * max(0, w - len(_plain(v))) + str(v))
    return (f"{n:>3}  {colored(stock, 14, False)}{colored(ltp, 10)}{colored(chng, 9)}{colored(vol, 12)}"
            f"  │ {details}")
