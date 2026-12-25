"""
UPI payment QR code for PKScreener@APL, shown in the Banner & Progress window.

The code never changes, so its modules are embedded (version 3, error correction L, 29x29)
instead of being computed: no QR library is needed at run time. It encodes
``UPI_URI``; ``test/tui_test.py`` checks the structure of the matrix.
"""
from rich.text import Text

UPI_ID = "PKScreener@APL"
UPI_URI = "upi://pay?pa=PKScreener@APL&pn=PKScreener&cu=INR"
MODULES = 29
QUIET = 2          # white border (in modules) a scanner needs around the code

# one 29-bit row per entry, most significant bit = leftmost module, 1 = dark
_ROWS = (
    "1fdec87f",
    "10438e41",
    "174ad75d",
    "1747815d",
    "17475e5d",
    "104b4c41",
    "1fd5557f",
    "0019a400",
    "1b497041",
    "1135e692",
    "1c5bbc52",
    "012139f3",
    "18fe2b6a",
    "151cd0b1",
    "0d41e7d5",
    "1f1a3455",
    "0f498902",
    "140e475e",
    "197a7b81",
    "1aadc5e6",
    "1f472ff5",
    "00184716",
    "1fc6b354",
    "104e0f19",
    "175403fb",
    "175be0af",
    "17403653",
    "1058247d",
    "1fd68368",
)


def matrix():
    """The code as a list of rows of booleans (True = dark module), without the quiet zone."""
    return [[bool((int(h, 16) >> (MODULES - 1 - c)) & 1) for c in range(MODULES)] for h in _ROWS]


def padded_matrix(quiet=QUIET):
    """The matrix surrounded by ``quiet`` light modules on every side."""
    side = MODULES + 2 * quiet
    out = [[False] * side for _ in range(quiet)]
    out += [[False] * quiet + row + [False] * quiet for row in matrix()]
    out += [[False] * side for _ in range(quiet)]
    return out


def size(quiet=QUIET):
    """(columns, rows) the rendered code needs in a terminal (two modules per character row)."""
    side = MODULES + 2 * quiet
    return side, (side + 1) // 2


def render_rows(quiet=QUIET):
    """The code as ``Text`` rows using half blocks: black modules on a white ground, whatever the
    terminal theme is, because scanners expect dark-on-light."""
    grid = padded_matrix(quiet)
    if len(grid) % 2:
        grid.append([False] * len(grid[0]))
    rows = []
    for y in range(0, len(grid), 2):
        line = Text(no_wrap=True, overflow="crop")
        for top, bottom in zip(grid[y], grid[y + 1]):
            line.append("\u2580", style=f"{'#000000' if top else '#ffffff'} on {'#000000' if bottom else '#ffffff'}")
        rows.append(line)
    return rows
