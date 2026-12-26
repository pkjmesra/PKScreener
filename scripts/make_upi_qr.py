"""
Generate the embedded UPI QR matrix for ``pkscreener/classes/tui/upiqr.py`` (development tool; not used at run time).

    python scripts/make_upi_qr.py "upi://pay?pa=PKScreener@APL&pn=PKScreener&cu=INR"

Byte mode, error-correction level L, single Reed-Solomon block (versions 1-5), best mask by the standard penalty rules.
Prints MODULES and the hexadecimal rows to paste into upiqr.py. ``test/QrCode_test.py`` decodes the embedded matrix with an
independent decoder to prove it carries the URI.
"""
import sys

# version: (total codewords, EC codewords); level L, one block
CAPACITY = {1: (26, 7), 2: (44, 10), 3: (70, 15), 4: (100, 20), 5: (134, 26)}
ALIGN = {2: 18, 3: 22, 4: 26, 5: 30}


def _gf():
    exp, log, x = [0] * 512, [0] * 256, 1
    for i in range(255):
        exp[i], log[x] = x, i
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    for i in range(255, 512):
        exp[i] = exp[i - 255]
    return exp, log


EXP, LOG = _gf()


def _mul(a, b):
    return 0 if not a or not b else EXP[LOG[a] + LOG[b]]


def _rs(data, n):
    gen = [1]
    for i in range(n):
        nxt = [0] * (len(gen) + 1)
        for j, c in enumerate(gen):
            nxt[j] ^= c
            nxt[j + 1] ^= _mul(c, EXP[i])
        gen = nxt
    rem = list(data) + [0] * n
    for i in range(len(data)):
        c = rem[i]
        if c:
            for j in range(1, len(gen)):
                rem[i + j] ^= _mul(gen[j], c)
    return rem[len(data):]


MASKS = [lambda r, c: (r + c) % 2 == 0, lambda r, c: r % 2 == 0, lambda r, c: c % 3 == 0, lambda r, c: (r + c) % 3 == 0,
         lambda r, c: (r // 2 + c // 3) % 2 == 0, lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
         lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0, lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0]


def _format_bits(mask):
    data = (1 << 3) | mask            # level L = 01
    v = data << 10
    for i in range(14, 9, -1):
        if v & (1 << i):
            v ^= 0x537 << (i - 10)
    return ((data << 10) | v) ^ 0x5412


def _penalty(g):
    n, p = len(g), 0
    for rows in (g, [list(c) for c in zip(*g)]):
        for row in rows:
            run = 1
            for i in range(1, n):
                if row[i] == row[i - 1]:
                    run += 1
                    if run == 5:
                        p += 3
                    elif run > 5:
                        p += 1
                else:
                    run = 1
            s = "".join("1" if x else "0" for x in row)
            p += 40 * (s.count("10111010000") + s.count("00001011101"))
    for r in range(n - 1):
        for c in range(n - 1):
            if g[r][c] == g[r + 1][c] == g[r][c + 1] == g[r + 1][c + 1]:
                p += 3
    dark = sum(map(sum, g))
    return p + 10 * (abs(dark * 20 - n * n * 10) // (n * n))


def encode(text):
    raw = text.encode("utf-8")
    version = next(v for v, (t, e) in CAPACITY.items() if len(raw) <= (t - e) - 2)
    total, ecn = CAPACITY[version]
    bits = "0100" + f"{len(raw):08b}" + "".join(f"{b:08b}" for b in raw)
    bits += "0" * min(4, (total - ecn) * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    data = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    pad = [0xEC, 0x11]
    while len(data) < total - ecn:
        data.append(pad[(len(data) - len(bits) // 8) % 2])
    cw = data + _rs(data, ecn)
    n = 17 + 4 * version
    g = [[False] * n for _ in range(n)]
    fn = [[False] * n for _ in range(n)]

    def put(r, c, v, func=True):
        g[r][c] = v
        fn[r][c] = fn[r][c] or func

    def finder(r0, c0):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = r0 + dr, c0 + dc
                if 0 <= r < n and 0 <= c < n:
                    dark = 0 <= dr <= 6 and 0 <= dc <= 6 and (dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4))
                    put(r, c, dark)

    finder(0, 0), finder(0, n - 7), finder(n - 7, 0)
    for i in range(8, n - 8):
        put(6, i, i % 2 == 0), put(i, 6, i % 2 == 0)
    if version >= 2:
        a = ALIGN[version]
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                put(a + dr, a + dc, max(abs(dr), abs(dc)) != 1)
    put(n - 8, 8, True)               # the always-dark module
    for i in range(9):                # reserve the format areas
        fn[8][i] = fn[i][8] = True
    for i in range(8):
        fn[8][n - 1 - i] = fn[n - 1 - i][8] = True
    stream = [(b >> (7 - i)) & 1 for b in cw for i in range(8)]
    pos, up, c = 0, True, n - 1
    cells = []
    while c > 0:
        if c == 6:
            c -= 1
        for r in (range(n - 1, -1, -1) if up else range(n)):
            for cc in (c, c - 1):
                if not fn[r][cc]:
                    cells.append((r, cc))
        up, c = not up, c - 2
    best = None
    for m in range(8):
        grid = [row[:] for row in g]
        for k, (r, cc) in enumerate(cells):
            bit = stream[k] if k < len(stream) else 0
            grid[r][cc] = bool(bit ^ MASKS[m](r, cc))
        f = _format_bits(m)
        for i in range(15):
            b = bool((f >> i) & 1)
            r1, c1 = ((i, 8) if i < 6 else (7, 8) if i == 6 else (8, 8) if i == 7 else (8, 7) if i == 8 else (8, 14 - i))
            grid[r1][c1] = b
            r2, c2 = (8, n - 1 - i) if i < 8 else (n - 15 + i, 8)
            grid[r2][c2] = b
        grid[n - 8][8] = True
        score = _penalty(grid)
        if best is None or score < best[0]:
            best = (score, m, grid)
    return version, best[1], best[2]


if __name__ == "__main__":
    uri = sys.argv[1] if len(sys.argv) > 1 else "upi://pay?pa=PKScreener@APL&pn=PKScreener&cu=INR"
    version, mask, grid = encode(uri)
    n = len(grid)
    print(f"# {uri} -> version {version}, mask {mask}, {n}x{n}")
    print(f"MODULES = {n}")
    width = (n + 3) // 4
    for row in grid:
        print(f'    "{int("".join("1" if x else "0" for x in row), 2):0{width}x}",')
