"""
UPI payment QR code for PKScreener@APL, shown in the Banner & Progress window.

The code never changes, so its modules are embedded (version 3, error correction L, 29x29: the smallest code that holds the
full payment URI) instead of being computed: no QR library is needed at run time. ``scripts/make_upi_qr.py`` generates the
rows from ``UPI_URI``; ``test/QrCode_test.py`` decodes the embedded matrix with an independent decoder and checks it carries
exactly ``UPI_URI``.

The URI carries the payee name (``pn``) and currency (``cu``) as well as the UPI id (``pa``): payment apps such as Amazon Pay
and PayTM reject a QR that has only ``pa``. The rendered code is drawn with fixed colours (``FIXED``) that the theme layer
must never "improve": a half block whose two modules are both black or both white looks like unreadable text to a contrast
check, and recolouring it would corrupt the code.
"""
import os

from rich.style import Style
from rich.text import Text

UPI_ID = "PKScreener@APL"
UPI_URI = "upi://pay?pa=PKScreener@APL&pn=PKScreener&cu=INR"
MODULES = 29
QUIET = 2          # white border (in modules); scanners need a light margin around the code
FIXED = {"fixed": True}     # Style.meta marker: theme.Themed leaves these colours exactly as they are

# one 29-bit row per entry, most significant bit = leftmost module, 1 = dark
_ROWS = (
    "1fd5137f",
    "104f0041",
    "175cf35d",
    "175df05d",
    "17537a5d",
    "1046c241",
    "1fd5557f",
    "00052a00",
    "1e56549d",
    "03959755",
    "14fe98c0",
    "131eb7cb",
    "174cf007",
    "128b5e89",
    "1658c347",
    "05ba4592",
    "1360ad90",
    "0435c966",
    "1478a0ec",
    "07b64bde",
    "0b720bf7",
    "00103711",
    "1fcf9756",
    "10418111",
    "174ad9f6",
    "175c6e97",
    "175112c1",
    "105c55ba",
    "1fdba7fa",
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


PNG_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                        "resources", "UPI_PKScreener_APL_QR.png")


def render_png(scale=12, quiet=4):
    """The embedded matrix as PNG bytes (no file): the bot falls back to this when the committed PNG is not shipped."""
    import io
    from PIL import Image
    grid = padded_matrix(quiet)
    side = len(grid) * scale
    img = Image.new("L", (side, side), 255)
    for r, row in enumerate(grid):
        for c, dark in enumerate(row):
            if dark:
                img.paste(0, (c * scale, r * scale, (c + 1) * scale, (r + 1) * scale))
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def save_png(path=PNG_PATH, scale=12, quiet=4):
    """Render the embedded matrix to the permanent PNG the Telegram bot sends (``resources/``).

    Development helper: the bot only reads the committed file. Pillow is imported here, not at module load.
    """
    with open(path, "wb") as f:
        f.write(render_png(scale, quiet))
    return path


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
            line.append("\u2580", style=Style(color="#000000" if top else "#ffffff", bgcolor="#000000" if bottom else "#ffffff", meta=FIXED))
        rows.append(line)
    return rows
