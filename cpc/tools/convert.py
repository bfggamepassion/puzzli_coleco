"""Convertit les graphismes ColecoVision de Puzzli pour le CPC (mode 0).

Une case de 8 x 8 pixels devient 4 x 8 pixels en mode 0 (2 octets x 8 lignes) :
l'écran de 32 x 24 cases occupe 64 octets x 192 lignes et garde les
proportions d'origine. La police est redessinée en 3 x 7 pour rester lisible.

Produit dans build/cpc/ :
  logo.bin  : écran du logo, au format mémoire écran (banque 4)
  data.bin  : tuiles et tables des noms (banque 5), voir les décalages plus bas
  palette.s : les 16 encres (octets du Gate Array)
  *.png     : aperçus
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'Puzzli RC1.4b')
OUT = os.path.join(ROOT, 'build', 'cpc')
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import tms                                  # noqa: E402
from gen_splash import arr, unrle           # noqa: E402

# encre firmware 0-26 -> octet du Gate Array
HW = [0x54, 0x44, 0x55, 0x5C, 0x58, 0x5D, 0x4C, 0x45, 0x4D, 0x56, 0x46, 0x57, 0x5E, 0x40,
      0x5F, 0x4E, 0x47, 0x4F, 0x52, 0x42, 0x53, 0x5A, 0x59, 0x5B, 0x4A, 0x43, 0x4B]
LEVEL = (0, 128, 255)
INK_RGB = [(LEVEL[(n // 3) % 3], LEVEL[n // 9], LEVEL[n % 3]) for n in range(27)]

# les 16 stylos : encre firmware de chacun (stylo 0 = noir)
PENS = [0, 26, 13, 14, 2, 23, 18, 22, 9, 6, 16, 3, 24, 25, 17, 15]
P = {ink: i for i, ink in enumerate(PENS)}

# couleur TMS9918A -> stylo
TMS2PEN = [P[n] for n in (0, 0, 18, 22, 2, 14, 6, 23, 6, 16, 24, 25, 9, 17, 13, 26)]
TMS_OF_PEN = {}

# offsets dans data.bin (mêmes valeurs dans hw.h)
D_GAME, D_MENU, D_SPLASH = 0x0000, 0x1000, 0x2000
D_MENU_NAMES, D_SPLASH_NAMES = 0x3000, 0x3300
D_DIGITS_A, D_DIGITS_B = 0x3600, 0x36A0

BLANK = 24          # case noire (SPACE dans main.c)

FONT = {            # 3 x 7
    'A': '.#. #.# #.# ### #.# #.# #.#', 'B': '##. #.# #.# ##. #.# #.# ##.',
    'C': '.## #.. #.. #.. #.. #.. .##', 'D': '##. #.# #.# #.# #.# #.# ##.',
    'E': '### #.. #.. ##. #.. #.. ###', 'F': '### #.. #.. ##. #.. #.. #..',
    'G': '.## #.. #.. #.# #.# #.# .##', 'H': '#.# #.# #.# ### #.# #.# #.#',
    'I': '### .#. .#. .#. .#. .#. ###', 'J': '..# ..# ..# ..# ..# #.# .#.',
    'K': '#.# #.# ##. #.. ##. #.# #.#', 'L': '#.. #.. #.. #.. #.. #.. ###',
    'M': '#.# ### ### #.# #.# #.# #.#', 'N': '##. #.# #.# #.# #.# #.# #.#',
    'O': '.#. #.# #.# #.# #.# #.# .#.', 'P': '##. #.# #.# ##. #.. #.. #..',
    'Q': '.#. #.# #.# #.# #.# ##. .##', 'R': '##. #.# #.# ##. ##. #.# #.#',
    'S': '.## #.. #.. .#. ..# ..# ##.', 'T': '### .#. .#. .#. .#. .#. .#.',
    'U': '#.# #.# #.# #.# #.# #.# ###', 'V': '#.# #.# #.# #.# #.# #.# .#.',
    'W': '#.# #.# #.# #.# ### ### #.#', 'X': '#.# #.# #.# .#. #.# #.# #.#',
    'Y': '#.# #.# #.# .#. .#. .#. .#.', 'Z': '### ..# ..# .#. #.. #.. ###',
    '0': '.#. #.# #.# #.# #.# #.# .#.', '1': '.#. ##. .#. .#. .#. .#. ###',
    '2': '##. ..# ..# .#. #.. #.. ###', '3': '##. ..# ..# ##. ..# ..# ##.',
    '4': '#.# #.# #.# ### ..# ..# ..#', '5': '### #.. #.. ##. ..# ..# ##.',
    '6': '.## #.. #.. ##. #.# #.# .#.', '7': '### ..# ..# .#. .#. .#. .#.',
    '8': '.#. #.# #.# .#. #.# #.# .#.', '9': '.#. #.# #.# .## ..# ..# ##.',
    ':': '... .#. .#. ... .#. .#. ...', '.': '... ... ... ... ... ... .#.',
    ',': '... ... ... ... ... .#. #..', '-': '... ... ... ### ... ... ...',
    '*': '... #.# .#. ### .#. #.# ...', '!': '.#. .#. .#. .#. .#. ... .#.',
    ' ': '... ... ... ... ... ... ...',
}


def glyph(ch, fg, bg):
    """Case 4 x 8 (liste de 32 stylos)."""
    rows = FONT[ch].split()
    out = []
    for r in rows:
        out += [fg if c == '#' else bg for c in r] + [bg]
    return out + [bg] * 4


def mix(a, b):
    """Deux pixels TMS voisins -> un stylo."""
    if a == b:
        return TMS2PEN[a]
    if TMS2PEN[a] == TMS2PEN[b]:
        return TMS2PEN[a]
    ra, rb = tms.PALETTE[a or 1], tms.PALETTE[b or 1]
    m = [(x + y) / 2 for x, y in zip(ra, rb)]
    # on ne choisit qu'entre les deux couleurs et les stylos proches de la moyenne
    cands = {TMS2PEN[a], TMS2PEN[b]}

    def dist(pen):
        return sum((x - y) ** 2 for x, y in zip(INK_RGB[PENS[pen]], m))
    best = min(cands, key=dist)
    # un trait noir d'un pixel doit rester visible
    if a in (0, 1) or b in (0, 1):
        return 0
    return best


def rle_arr(fname, name):
    text = open(os.path.join(SRC, fname), errors='ignore').read()
    return unrle(arr(text, name))


def tile_pixels(pat, col, t):
    """Motif TMS t (8 x 8) -> 8 lignes de 8 couleurs TMS."""
    out = []
    for y in range(8):
        p, c = pat[t * 8 + y], col[t * 8 + y]
        out.append([(c >> 4) if p & (0x80 >> x) else c & 15 for x in range(8)])
    return out


def shrink(rows):
    """8 x 8 TMS -> 32 stylos (4 x 8)."""
    # trame en damier : on garde la trame, à l'échelle du pixel du mode 0
    if all(r[x] == r[x + 2] for r in rows for x in range(6)) and \
            all(rows[y][0] != rows[y][1] and rows[y][0] == rows[y + 1][1] for y in range(7)):
        return [TMS2PEN[rows[0][(x + y) & 1]] for y in range(8) for x in range(4)]
    return [mix(r[2 * x], r[2 * x + 1]) for r in rows for x in range(4)]


def byte_m0(a, b):
    return (((a & 1) << 7) | ((a & 2) << 2) | ((a & 4) << 3) | ((a & 8) >> 2)
            | ((b & 1) << 6) | ((b & 2) << 1) | ((b & 4) << 2) | ((b & 8) >> 3))


def encode_tile(px):
    out = bytearray()
    for y in range(8):
        r = px[y * 4:y * 4 + 4]
        out += bytes([byte_m0(r[0], r[1]), byte_m0(r[2], r[3])])
    return bytes(out)


def preview(path, pixels, w, h):
    from PIL import Image
    img = Image.new('RGB', (w, h))
    img.putdata([INK_RGB[PENS[p]] for p in pixels])
    img.resize((w * 4, h * 2), Image.NEAREST).save(path)


# --- jeu de tuiles de l'aire de jeu ------------------------------------------
def text_colors(col, t):
    c = col[t * 8 + 3]
    return TMS2PEN[c >> 4], TMS2PEN[c & 15]


def game_tiles():
    pat = rle_arr('charset.c', 'charset')
    col = rle_arr('charset.c', 'charset_color')
    pat += [0] * (2048 - len(pat))
    col += [0] * (2048 - len(col))
    tiles = [shrink(tile_pixels(pat, col, t)) for t in range(256)]

    for ch in '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ:.,-*!':
        t = ord(ch)
        fg, bg = text_colors(col, t)
        if fg == bg:
            fg, bg = TMS2PEN[4], 0
        if bg == 0 and fg == P[2]:          # bleu vif sur noir : trop sombre
            fg = P[14]
        tiles[t] = glyph(ch, fg, bg)
    tiles[32] = glyph(' ', 0, 0)

    # « SWITCH. » (217-223) et « SCORE : XLV » (224-233)
    words = {217: 'SWITCH.', 224: 'SCORE', 230: ':XLV'}
    for base, word in words.items():
        for i, ch in enumerate(word):
            fg, bg = text_colors(col, base + i)
            tiles[base + i] = glyph(ch, fg, bg)

    # chiffres : A = noir sur bleu clair (jeu), B = bleu sur noir (encadrés)
    digits_a = [glyph(str(d), 0, P[14]) for d in range(10)]
    digits_b = [glyph(str(d), P[14], 0) for d in range(10)]
    tiles[48:58] = digits_a
    return tiles, digits_a, digits_b


# --- menu : image découpée en cases, sans doublons ---------------------------
def menu_tiles():
    pat = rle_arr('menu.c', 'PATTERNRLEmenu')
    col = rle_arr('menu.c', 'COLORRLEmenu')
    names = rle_arr('menu.c', 'NAMERLEmenu')[:768]
    pat += [0] * (2048 - len(pat))
    col += [0] * (2048 - len(col))

    tiles = [None] * 256
    for ch in '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ:.,-*!':
        tiles[ord(ch)] = glyph(ch, P[26], 0)
    tiles[32] = glyph(' ', 0, 0)
    tiles[BLANK] = [0] * 32
    # 249 : curseur, 248 : option choisie
    y_, r_ = P[24], P[6]
    tiles[249] = [c for row in ('y...', 'yy..', 'yyy.', 'yyyy', 'yyy.', 'yy..', 'y...', '....')
                  for c in [y_ if k == 'y' else 0 for k in row]]
    tiles[248] = [c for row in ('....', '.rr.', 'rrrr', 'rrrr', 'rrrr', '.rr.', '....', '....')
                  for c in [r_ if k == 'r' else 0 for k in row]]

    free = [i for i in range(256) if tiles[i] is None]
    seen = {tuple([0] * 32): BLANK}
    out = []
    for t in names:
        px = tuple(shrink(tile_pixels(pat, col, t)))
        if px not in seen:
            if not free:
                raise SystemExit('menu : plus de 256 cases différentes')
            seen[px] = free.pop(0)
            tiles[seen[px]] = list(px)
        out.append(seen[px])
    tiles = [t or [0] * 32 for t in tiles]
    print(f'menu : {len(seen)} cases différentes, {len(free)} libres')
    return tiles, out


# --- écran de présentation ---------------------------------------------------
def splash_screen():
    pat = rle_arr('splash0.c', 'PATTERNRLE')
    col = rle_arr('splash0.c', 'COLORRLE')
    names = rle_arr('splash0.c', 'NAMERLE')[:768]
    pat += [0] * (2048 - len(pat))
    col += [0] * (2048 - len(col))
    cells = [[0] * 32 for _ in range(768)]
    for i, t in enumerate(names):
        if i // 32 < 12:                        # les grosses lettres
            cells[i] = shrink(tile_pixels(pat, col, t))
    lines = [(13, 'PRESENTS'), (16, 'PUZZLI - AMSTRAD CPC 6128'),
             (19, 'NO PERMISSION HAS BEEN'), (20, 'GRANTED TO PRODUCE'),
             (21, 'PHYSICAL COPIES.')]
    for row, s in lines:
        x0 = (32 - len(s)) // 2
        for i, ch in enumerate(s):
            cells[row * 32 + x0 + i] = glyph(ch, P[26], 0)

    tiles = [None] * 256
    seen = {tuple([0] * 32): BLANK}
    tiles[BLANK] = [0] * 32
    free = [i for i in range(256) if i != BLANK]
    out = []
    for px in cells:
        k = tuple(px)
        if k not in seen:
            seen[k] = free.pop(0)
            tiles[seen[k]] = list(k)
        out.append(seen[k])
    return [t or [0] * 32 for t in tiles], out


# --- logo --------------------------------------------------------------------
def logo_screen():
    pat = rle_arr('puzzli_logo.c', 'bitmapPatRLE')
    col = rle_arr('puzzli_logo.c', 'intro')
    pix = [0] * (128 * 192)
    for i in range(768):
        t = (i // 256) * 256 + i % 256
        px = shrink(tile_pixels(pat, col, t))
        for y in range(8):
            for x in range(4):
                pix[((i // 32) * 8 + y) * 128 + (i % 32) * 4 + x] = px[y * 4 + x]

    def clear(y0, y1, x0=0, x1=128):
        for y in range(y0, y1):
            pix[y * 128 + x0:y * 128 + x1] = [0] * (x1 - x0)

    def text(x, y, s, pen):
        for i, ch in enumerate(s):
            px = glyph(ch, pen, 0)
            for yy in range(8):
                pix[(y + yy) * 128 + x + i * 4:(y + yy) * 128 + x + i * 4 + 4] = px[yy * 4:yy * 4 + 4]

    def center(y, parts):
        x = (128 - 4 * sum(len(s) for s, _ in parts)) // 2
        for s, pen in parts:
            text(x, y, s, pen)
            x += 4 * len(s)

    # les textes d'origine, trop fins pour le mode 0, sont réécrits
    clear(88, 104)
    clear(122, 192)
    center(93, [('ORIGINAL BY : ', P[26]), ('BANPRESTO', P[16])])
    center(130, [('ADAPTATION : ', P[14]), ('MICHEL LOUVET', P[26])])
    center(146, [('GFX : ', P[14]), ('JEAN-PHILIPPE MEOLA', P[26])])
    center(170, [('AMSTRAD CPC 6128', P[24])])
    return pix


def screen_bytes(pix):
    """128 x 192 stylos -> mémoire écran : 8 blocs de 2 Ko (64 octets x 24)."""
    mem = bytearray(0x4000)
    for y in range(192):
        o = (y & 7) * 0x800 + (y >> 3) * 64
        for x in range(64):
            mem[o + x] = byte_m0(pix[y * 128 + 2 * x], pix[y * 128 + 2 * x + 1])
    return bytes(mem)


def tiles_preview(path, tiles, names):
    pix = [0] * (128 * 192)
    for i, n in enumerate(names):
        for y in range(8):
            o = ((i // 32) * 8 + y) * 128 + (i % 32) * 4
            pix[o:o + 4] = tiles[n][y * 4:y * 4 + 4]
    preview(path, pix, 128, 192)


def main():
    os.makedirs(OUT, exist_ok=True)
    data = bytearray(0x3740)
    game, da, db = game_tiles()
    menu, menu_names = menu_tiles()
    splash, splash_names = splash_screen()
    for off, tiles in ((D_GAME, game), (D_MENU, menu), (D_SPLASH, splash),
                       (D_DIGITS_A, da), (D_DIGITS_B, db)):
        b = b''.join(encode_tile(t) for t in tiles)
        data[off:off + len(b)] = b
    data[D_MENU_NAMES:D_MENU_NAMES + 768] = bytes(menu_names)
    data[D_SPLASH_NAMES:D_SPLASH_NAMES + 768] = bytes(splash_names)
    open(os.path.join(OUT, 'data.bin'), 'wb').write(data)

    logo = logo_screen()
    open(os.path.join(OUT, 'logo.bin'), 'wb').write(screen_bytes(logo))

    preview(os.path.join(OUT, 'logo.png'), logo, 128, 192)
    tiles_preview(os.path.join(OUT, 'menu.png'), menu, menu_names)
    tiles_preview(os.path.join(OUT, 'splash.png'), splash, splash_names)
    tiles_preview(os.path.join(OUT, 'tiles.png'), game,
                  [(y // 2) * 16 + x // 2 if not (x | y) & 1 else BLANK
                   for y in range(24) for x in range(32)] if False else
                  [c for y in range(24) for c in
                   [(y * 32 + x) if y * 32 + x < 256 else BLANK for x in range(32)]])

    with open(os.path.join(OUT, 'palette.s'), 'w') as f:
        f.write('; généré par convert.py : les 16 encres\n')
        f.write('palette:\n        .db     ' + ', '.join(f'0x{HW[n]:02X}' for n in PENS) + '\n')


if __name__ == '__main__':
    main()
