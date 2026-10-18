"""Génère « Puzzli RC1.4b/music.c » : la table des périodes du SN76489 et
les morceaux, écrits ici en notation lisible.

Notation d'une voix : des jetons séparés par des espaces.
  C5:2     note (C D E F G A B, # pour dièse, octave 2-7), durée en doubles
           croches (16e de mesure)
  r:4      silence
  k:2 s:2 h:2   percussions (voix de bruit) : grosse caisse, caisse claire,
           charleston
  |        barre de mesure (ignorée, pour la lisibilité)

Format produit (octets) : [note, durée en trames]... puis $FF = reboucler,
ou $FE = s'arrêter (jingles).
Note 0 = silence. Pour les percussions, note = 1 (k), 2 (s), 3 (h).

Usage : python tools/music.py
"""
import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
OUT = os.path.join(ROOT, 'Puzzli RC1.4b', 'music.c')

SN_CLOCK = 3579545
NAMES = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
LOW = 45            # A2 (110 Hz) : la note la plus grave du SN76489 (période <= 1023)
HIGH = 96           # C7
DRUMS = {'k': 1, 's': 2, 'h': 3}


def midi(tok):
    n = NAMES[tok[0]]
    i = 1
    if tok[i] == '#':
        n += 1
        i += 1
    return 12 * (int(tok[i:]) + 1) + n


def period(m):
    f = 440 * 2 ** ((m - 69) / 12)
    return round(SN_CLOCK / (32 * f))


def voice(text, frames16, loop=True):
    out = []
    for tok in text.split():
        if tok == '|':
            continue
        name, _, ln = tok.partition(':')
        frames = int(ln) * frames16
        if name == 'r':
            note = 0
        elif name in DRUMS:
            note = DRUMS[name]
        else:
            m = midi(name)
            if not LOW <= m <= HIGH:
                raise ValueError(f'{tok} hors de portée du SN76489')
            note = m - LOW + 1
        while frames > 255:
            out += [note, 255]
            frames -= 255
        out += [note, frames]
    return out + [0xFF if loop else 0xFE]


def bars(text):
    """Somme des durées par mesure (contrôle : 16 par mesure)."""
    sums, cur = [], 0
    for tok in text.split():
        if tok == '|':
            sums.append(cur)
            cur = 0
            continue
        cur += int(tok.partition(':')[2])
    if cur:
        sums.append(cur)
    return sums


# --- « Pêche au large » : morceau original pour Puzzli --------------------------
# Do majeur, 16 mesures (A : C Am F G C Am F-G C / B : F G Em Am Dm G C-Am Dm-G)

MELODY = '''
E5:2 G5:2 C6:2 G5:2 E5:2 G5:2 A5:2 G5:2 |
A5:3 G5:1 E5:2 C5:2 E5:4 r:2 D5:2 |
F5:2 A5:2 C6:2 A5:2 G5:2 F5:2 E5:2 F5:2 |
G5:6 D5:2 G5:4 B4:4 |
E5:2 G5:2 C6:2 D6:2 E6:4 D6:2 C6:2 |
A5:2 C6:2 B5:2 A5:2 E5:4 r:4 |
F5:2 A5:2 G5:2 F5:2 D5:2 F5:2 B4:2 D5:2 |
C5:8 r:4 G4:2 B4:2 |
A5:4 C6:2 A5:2 F5:4 A5:4 |
B5:4 D6:2 B5:2 G5:4 B5:4 |
G5:2 E5:2 G5:2 B5:2 E6:4 D6:2 B5:2 |
C6:6 B5:2 A5:4 E5:4 |
D5:2 F5:2 A5:2 D6:2 C6:2 A5:2 F5:2 A5:2 |
B5:2 A5:2 G5:2 F5:2 D5:4 G5:4 |
E5:2 G5:2 C6:4 A5:2 C6:2 E6:4 |
D6:4 C6:2 B5:2 A5:2 B5:2 D6:2 B5:2 |
'''

# basse : fondamentale, quinte, octave (accords d'une mesure ou d'une demi-mesure)
CHORDS = {
    'C': ('C3', 'G3', 'C4'), 'Am': ('A2', 'E3', 'A3'), 'F': ('F3', 'C4', 'A3'),
    'G': ('G3', 'D3', 'B3'), 'Em': ('E3', 'B3', 'E4'), 'Dm': ('D3', 'A3', 'D4'),
}
PROGRESSION = ['C', 'Am', 'F', 'G', 'C', 'Am', 'F G', 'C',
               'F', 'G', 'Em', 'Am', 'Dm', 'G', 'C Am', 'Dm G']


def bass_line():
    out = []
    for bar in PROGRESSION:
        ch = bar.split()
        if len(ch) == 1:
            r, v, o = CHORDS[ch[0]]
            out.append(f'{r}:4 {v}:2 {r}:2 {o}:2 {v}:2 {r}:2 {v}:2 |')
        else:
            for c in ch:
                r, v, o = CHORDS[c]
                out.append(f'{r}:4 {v}:2 {o}:2')
            out.append('|')
    return ' '.join(out)


DRUM_BAR = 'k:2 h:2 s:2 h:2 k:2 k:2 s:2 h:2 |'
DRUM_FILL = 'k:2 h:2 s:2 h:2 s:2 s:1 s:1 s:2 s:2 |'
DRUM_LINE = ' '.join([DRUM_BAR] * 7 + [DRUM_FILL] + [DRUM_BAR] * 7 + [DRUM_FILL])

# --- fanfare de fin de niveau (une mesure, ne boucle pas) ------------------------
# arpège montant de do majeur, puis la gamme jusqu'au mi aigu tenu
JINGLE_MEL = 'C5:1 E5:1 G5:1 C6:3 A5:1 B5:1 C6:1 D6:1 E6:6 |'
JINGLE_BASS = 'C3:3 G3:1 C4:2 F3:2 G3:2 G3:2 C3:4 |'
JINGLE_DRUM = 'k:1 k:1 k:1 s:3 h:1 h:1 h:1 h:1 s:2 k:4 |'

SONGS = {
    # nom : (trames par double croche, mélodie, basse, percussions, boucle)
    'song_main': (7, MELODY, bass_line(), DRUM_LINE, True),
    'jingle_level': (5, JINGLE_MEL, JINGLE_BASS, JINGLE_DRUM, False),
}


def main():
    lines = ['/* Généré par tools/music.py : ne pas modifier à la main. */',
             '#include "hw.h"', '',
             f'/* périodes du SN76489 (3,58 MHz / 32 / f), note 1 = A2 */',
             f'const unsigned note_period[{HIGH - LOW + 1}] = {{']
    per = [period(m) for m in range(LOW, HIGH + 1)]
    for i in range(0, len(per), 12):
        lines.append('    ' + ', '.join(str(p) for p in per[i:i + 12]) + ',')
    lines.append('};')
    total = 0
    for name, (f16, mel, bass, drums, loop) in SONGS.items():
        for label, text in (('mélodie', mel), ('basse', bass), ('percussions', drums)):
            bad = [i + 1 for i, s in enumerate(bars(text)) if s != 16]
            if bad:
                raise ValueError(f'{name} {label} : mesures {bad} != 16')
        parts = []
        for suffix, text in (('mel', mel), ('bass', bass), ('drum', drums)):
            data = voice(text, f16, loop)
            total += len(data)
            parts.append(f'{name}_{suffix}')
            lines.append('')
            lines.append(f'static const byte {name}_{suffix}[{len(data)}] = {{')
            for i in range(0, len(data), 16):
                lines.append('    ' + ', '.join(f'0x{b:02X}' for b in data[i:i + 16]) + ',')
            lines.append('};')
        lines.append('')
        lines.append(f'const byte *const {name}[3] = {{ {", ".join(parts)} }};')
    with open(OUT, 'w', encoding='utf-8', newline='\r\n') as f:
        f.write('\n'.join(lines) + '\n')
    print(f'{OUT} : {len(per) * 2 + total} octets de données')


if __name__ == '__main__':
    main()
