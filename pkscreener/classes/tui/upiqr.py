"""
UPI payment QR code for PKScreener@APL, shown in the Banner & Progress window.

The code never changes, so its modules are embedded (version 2, error correction L, 25x25: the smallest code that holds the ID, so it can be
kept no taller than the banner)
instead of being computed: no QR library is needed at run time. It encodes
``UPI_URI``; ``test/tui_test.py`` checks the structure of the matrix.
"""
from rich.text import Text

UPI_ID = "PKScreener@APL"
UPI_URI = "upi://pay?pa=PKScreener@APL"   # no pn=/cu=: they would need version 3 (29x29, 17 rows)
MODULES = 25
QUIET = 1          # white border (in modules); phones scan this against the white ground

# one 25-bit row per entry, most significant bit = leftmost module, 1 = dark
_ROWS = (
    "1fde87f",
    "1052941",
    "1748d5d",
    "1742c5d",
    "1753c5d",
    "105c541",
    "1fd557f",
    "0018600",
    "1cdb2f3",
    "1a101c5",
    "1edfa15",
    "07956d0",
    "1a7d143",
    "072d9e7",
    "1feb3d9",
    "01a4002",
    "1cfe3f9",
    "001131f",
    "1fc2b51",
    "1058713",
    "174f3fa",
    "174969e",
    "1753493",
    "1054308",
    "1fdfb71",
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
