"""Génère l'écran de présentation (« Puzzli RC1.4b/splash0.c ») :
le nom en grosses lettres de couleur, « PRESENTS » et les mentions en bas.

Le jeu de caractères d'origine est conservé pour la police blanche (motifs
0-$2F : lettres, chiffres, ponctuation) ; les grosses lettres (16 x 16, police
grasse de l'écran d'origine) sont dessinées ci-dessous et rangées à partir
du motif $30, une copie par lettre pour avoir sa couleur.

Usage : python tools/gen_splash.py   (aperçu : build/splash_preview.png)
"""
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'Puzzli RC1.4b', 'splash0.c')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tms  # noqa: E402

TITLE = 'MICHEL LOUVET'
TITLE_ROW = 4                   # 2 rangées
LINES = [                       # (rangée, texte) en police blanche, centrés
    (14, 'PRESENTS'),
    (17, 'V2.0 - FREEWARE'),
    (19, 'NO PERMISSION HAS BEEN'),      # marges : les bords peuvent être
    (20, 'GRANTED TO PRODUCE'),          # rognés sur un téléviseur
    (21, 'PHYSICAL CARTRIDGES.'),
]
# couleurs des grosses lettres, dans l'ordre de l'écran d'origine
# (magenta, rouge foncé, rouge, jaune, vert, bleu), sur fond noir
COLORS = [0xD1, 0x61, 0x81, 0xB1, 0x31, 0x41]

# grosses lettres : 16 lignes, largeur 16 (ou 8 pour I)
GLYPHS = {
    'C': ['................', '.....######.....', '....########....', '...##########...', '...##########...', '...#####.####...', '...#####.####...', '...#####........', '...#####........', '...#####.####...', '...#####.####...', '...##########...', '...##########...', '....########....', '.....######.....', '................'],
    'O': ['................', '.....######.....', '....########....', '...##########...', '...##########...', '...####..####...', '...####..####...', '...####..####...', '...####..####...', '...####..####...', '...####..####...', '...##########...', '...##########...', '....########....', '.....######.....', '................'],
    'L': ['................', '...####.........', '...####.........', '...####.........', '...####.........', '...####.........', '...####.........', '...####.........', '...####.........', '...####.........', '...####.........', '...##########...', '...##########...', '...##########...', '...##########...', '................'],
    'E': ['................', '...##########...', '...##########...', '...##########...', '...####.........', '...####.........', '...########.....', '...########.....', '...########.....', '...####.........', '...####.........', '...##########...', '...##########...', '...##########...', '...##########...', '................'],
    'T': ['................', '....########....', '....########....', '....########....', '......####......', '......####......', '......####......', '......####......', '......####......', '......####......', '......####......', '......####......', '......####......', '......####......', '......####......', '................'],
    'V': ['................', '...####...####..', '...####...####..', '...####...####..', '....####.####...', '....####.####...', '....####.####...', '.....#######....', '.....#######....', '.....#######....', '......#####.....', '......#####.....', '......#####.....', '.......###......', '.......###......', '................'],
    'I': ['........', '...####.', '...####.', '...####.', '...####.', '...####.', '...####.', '...####.', '...####.', '...####.', '...####.', '...####.', '...####.', '...####.', '...####.', '........'],
    # dessinées pour Michel Louvet, dans le même style
    'M': ['................', '...###....###...', '...####..####...', '...##########...', '...##########...', '...##########...', '...###.##.###...', '...###.##.###...', '...###....###...', '...###....###...', '...###....###...', '...###....###...', '...###....###...', '...###....###...', '...###....###...', '................'],
    'H': ['................', '...####..####...', '...####..####...', '...####..####...', '...####..####...', '...####..####...', '...####..####...', '...##########...', '...##########...', '...##########...', '...####..####...', '...####..####...', '...####..####...', '...####..####...', '...####..####...', '................'],
    'U': ['................', '...####..####...', '...####..####...', '...####..####...', '...####..####...', '...####..####...', '...####..####...', '...####..####...', '...####..####...', '...####..####...', '...####..####...', '...##########...', '...##########...', '....########....', '.....######.....', '................'],
    ' ': ['.' * 16] * 16,
}


def font_code(ch):
    """Police blanche de l'écran d'origine."""
    if 'A' <= ch <= 'Z':
        return ord(ch) - ord('A') + 1
    if '0' <= ch <= '9':
        return 0x1B + ord(ch) - ord('0')
    return {' ': 0x00, ',': 0x2C, '-': 0x2D, '.': 0x2E, ':': 0x2F}[ch]


def arr(text, name):
    i = text.index(name + '[]')
    j = text.index('};', i)
    return [int(x, 16) for x in re.findall(r'0x([0-9A-Fa-f]{2})', text[i:j])]


def unrle(d):
    out, i = [], 0
    while d[i] != 0xFF:
        n = d[i]
        i += 1
        if n & 0x80:
            out += [d[i]] * ((n & 0x7F) + 1)
            i += 1
        else:
            out += d[i:i + n + 1]
            i += n + 1
    return out


def rle(data):
    """Format de vdp_rle : $FF fin, $80 | (n - 1) + octet (n <= 127),
    n - 1 + n octets (n <= 128)."""
    out, i, lit = [], 0, []

    def flush():
        while lit:
            chunk = lit[:128]
            del lit[:128]
            out.extend([len(chunk) - 1] + chunk)
    while i < len(data):
        n = 1
        while i + n < len(data) and data[i + n] == data[i] and n < 127:
            n += 1
        if n >= 3:
            flush()
            out.extend([0x80 | (n - 1), data[i]])
            i += n
        else:
            lit.append(data[i])
            i += 1
    flush()
    return out + [0xFF]


def c_array(name, data):
    lines = [f'const byte {name}[] = {{']
    for i in range(0, len(data), 16):
        lines.append('  ' + ', '.join(f'0x{b:02X}' for b in data[i:i + 16]) + ',')
    lines[-1] = lines[-1].rstrip(',') + '};'
    return '\n'.join(lines)


def main():
    text = open(SRC).read()
    pat = unrle(arr(text, 'PATTERNRLE'))
    col = unrle(arr(text, 'COLORRLE'))
    # on garde la police (0-$2F), on vide le reste
    for t in range(0x30, 256):
        pat[t * 8:t * 8 + 8] = [0] * 8
        col[t * 8:t * 8 + 8] = [0x41] * 8
    names = [0] * 768

    # grosses lettres
    width = sum(len(GLYPHS[c][0]) for c in TITLE) // 8
    x = (32 - width) // 2
    nxt = 0x30
    k = 0
    for ch in TITLE:
        g = GLYPHS[ch]
        color = COLORS[k % len(COLORS)]
        if ch != ' ':
            k += 1
        for cx in range(len(g[0]) // 8):
            for half in (0, 1):
                rows = [int(g[half * 8 + y][cx * 8:cx * 8 + 8].replace('.', '0').replace('#', '1'), 2)
                        for y in range(8)]
                if not any(rows):
                    continue
                pat[nxt * 8:nxt * 8 + 8] = rows
                col[nxt * 8:nxt * 8 + 8] = [color] * 8
                names[(TITLE_ROW + half) * 32 + x + cx] = nxt
                nxt += 1
        x += len(g[0]) // 8
    assert nxt <= 256

    for row, s in LINES:
        x0 = (32 - len(s)) // 2
        for i, ch in enumerate(s):
            names[row * 32 + x0 + i] = font_code(ch)

    out = ['#include <coleco.h>', '',
           '/* Généré par tools/gen_splash.py : ne pas modifier à la main. */', '',
           c_array('NAMERLE', rle(names)), '',
           c_array('PATTERNRLE', rle(pat)), '',
           c_array('COLORRLE', rle(col)), '']
    with open(SRC, 'w', encoding='utf-8', newline='\r\n') as f:
        f.write('\n'.join(out))

    # aperçu
    from PIL import Image
    img = Image.new('RGB', (256, 192))
    px = img.load()
    for r in range(24):
        for c in range(32):
            t = names[r * 32 + c]
            for y in range(8):
                p, cc = pat[t * 8 + y], col[t * 8 + y]
                for xx in range(8):
                    v = (cc >> 4) if p & (0x80 >> xx) else (cc & 15)
                    px[c * 8 + xx, r * 8 + y] = tms.PALETTE[v or 1]
    img.resize((512, 384), Image.NEAREST).save(os.path.join(ROOT, 'build', 'splash_preview.png'))
    print(f'{SRC} : grosses lettres sur {nxt - 0x30} motifs')


if __name__ == '__main__':
    main()
