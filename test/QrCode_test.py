"""The UPI QR code must decode to the full payment URI and must never be recoloured by the theme layer. No network, no terminal."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from rich.console import Console, Group

import qr_decoder
from pkscreener.classes.tui import theme, upiqr


def _modules(renderable):
    """The dark/light modules the terminal would show for ``renderable`` (top half = foreground, bottom half = background)."""
    con = Console(width=80, force_terminal=True, color_system="truecolor")
    out = []
    for line in con.render_lines(renderable, con.options, pad=False):
        top, bottom = [], []
        for seg in line:
            if seg.control:
                continue
            for _ in seg.text:
                fg = seg.style.color.get_truecolor() if seg.style and seg.style.color else (255, 255, 255)
                bg = seg.style.bgcolor.get_truecolor() if seg.style and seg.style.bgcolor else (0, 0, 0)
                top.append(sum(fg) < 384)
                bottom.append(sum(bg) < 384)
        out.append(top)
        out.append(bottom)
    return out


def test_embedded_matrix_decodes_to_the_full_payment_uri():
    version, _mask, text = qr_decoder.decode(upiqr.matrix())
    assert text == upiqr.UPI_URI
    assert version == 3 and upiqr.MODULES == 29


def test_uri_has_what_payment_apps_require():
    assert upiqr.UPI_URI.startswith("upi://pay?")
    for part in ("pa=PKScreener@APL", "pn=PKScreener", "cu=INR"):
        assert part in upiqr.UPI_URI
    assert upiqr.UPI_ID == "PKScreener@APL"


def test_generator_output_is_the_embedded_matrix_and_round_trips():
    import make_upi_qr
    version, _mask, grid = make_upi_qr.encode(upiqr.UPI_URI)
    assert qr_decoder.decode(grid)[2] == upiqr.UPI_URI
    assert len(grid) == upiqr.MODULES


def test_theme_never_recolours_the_qr_code_on_any_background():
    """A half block with two black (or two white) modules looks like invisible text to the contrast check;
    recolouring it used to corrupt ~28% of the modules."""
    rows = upiqr.render_rows()
    expected = _modules(Group(*rows))
    for background in ((0, 0, 0), (255, 255, 255), (0, 0, 128), (40, 40, 40)):
        assert _modules(theme.Themed(Group(*rows), background)) == expected, background


def test_rendered_modules_match_the_matrix_with_a_light_quiet_zone():
    grid = upiqr.padded_matrix()
    shown = _modules(Group(*upiqr.render_rows()))
    cols, rows = upiqr.size()
    assert (len(shown[0]), len(shown) // 2) == (cols, rows)
    for y, row in enumerate(grid):
        assert shown[y][:len(row)] == row
    q = upiqr.QUIET
    assert q >= 2 and not any(any(r) for r in shown[:q])           # white margin above the code


def test_committed_png_decodes_to_the_full_payment_uri():
    """The permanent image the bot sends must be the embedded code, not a stale or re-drawn one."""
    from PIL import Image
    img = Image.open(upiqr.PNG_PATH).convert("L")
    scale = img.size[0] // (upiqr.MODULES + 8)
    assert img.size[0] == img.size[1] == (upiqr.MODULES + 8) * scale
    grid = []
    for r in range(upiqr.MODULES):
        row = []
        for c in range(upiqr.MODULES):
            x = (c + 4) * scale + scale // 2
            y = (r + 4) * scale + scale // 2
            row.append(img.getpixel((x, y)) < 128)
        grid.append(row)
    assert grid == upiqr.matrix()
    assert qr_decoder.decode(grid)[2] == upiqr.UPI_URI
