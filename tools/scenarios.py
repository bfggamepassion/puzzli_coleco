"""Tests de bout en bout de Puzzli dans cvsim : chaque scénario joue la ROM
avec une manette scriptée, modifie au besoin la RAM pour atteindre vite un
cas rare (fin de niveau, fin de partie, game over), prend des captures
(build/scn_<scénario>_<trame>.png) et vérifie :
  - aucune erreur d'accès au VDP ;
  - une NMI à chaque trame ;
  - la pile ne descend pas dans les variables.

Usage : python tools/scenarios.py [nom ...]
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cvsim  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
ROM = os.path.join(ROOT, 'build', 'puzzli.rom')
MAP = os.path.join(ROOT, 'build', 'puzzli.map')

# player_fisher (main.c)
P_COL, P_FLOT, P_CUR, P_STOCK, P_THROWS, P_LEVEL = 5, 7, 8, 9, 11, 13

# démarrage : titre, logo, menu (START GAME)
BOOT = '60:1 64: 120:1 124: 200:1 204:'
GAME = 260          # la partie est commencée


def symbols():
    mp = open(MAP).read()
    return {n: int(a, 16) for a, n in re.findall(r'^\s+([0-9A-F]{4})\s+_(\w+)\s*$', mp, re.M)}


def run(name, frames, script, pokes=None, shots=(), check=None):
    """check = (de, à) : trames de jeu où la VRAM doit refléter la copie de
    l'aire de jeu dès qu'aucune rangée n'attend d'envoi."""
    sym = symbols()
    cv = cvsim.Coleco(ROM)
    keys = cvsim.parse_keys(script)
    min_sp = [0xFFFF]
    pokes = pokes or {}
    lo, hi = check or (GAME, frames)
    bad = []

    def on_frame(c):
        if c.frame in pokes:
            pokes[c.frame](c, sym)
        if c.frame in shots:
            c.screenshot(os.path.join(ROOT, 'build', f'scn_{name}_{c.frame:04d}.png'))
        if lo <= c.frame < hi and not any(c.mem[sym['dirty']:sym['dirty'] + 24]):
            for y in range(24):
                v = c.vdp.vram[0x1800 + y * 32 + 3:0x1800 + y * 32 + 21]
                s = c.mem[sym['shadow'] + y * 18:sym['shadow'] + y * 18 + 18]
                if v != s and len(bad) < 3:
                    bad.append(f'trame {c.frame} rangée {y} : VRAM != copie')

    cv.run_frames(frames, keys, (), on_frame, sp_watch=min_sp)
    cv.errors += bad
    ram_end = 0x7000 + int(re.search(r'^_DATA\s+[0-9A-F]{4}\s+([0-9A-F]{4})', open(MAP).read(), re.M).group(1), 16)
    missing = cv.frame - len(cv.nmi_times)
    ok = not cv.errors and missing <= 1
    print(f'{name:10s} {"OK " if ok else "ÉCHEC"} {cv.frame} trames, NMI manquées {missing}, '
          f'NMI max {max(cv.nmi_times)} T, pile basse ${min_sp[0]:04X} '
          f'(variables jusqu\'à ${ram_end:04X})')
    for e in cv.errors[:5]:
        print('   ', e)
    return cv, sym


def poke_grid(c, sym, grid):
    base = sym['laMer_poisson']
    for x in range(6):
        for y in range(9):
            c.mem[base + x * 9 + y] = grid[x][y]


def clear_trick(c, sym):
    """Mer vide sauf deux F1 : le prochain lâcher (F1, colonne 3) vide tout."""
    g = [[0] * 9 for _ in range(6)]
    g[3][0] = 1
    g[4][0] = 1
    poke_grid(c, sym, g)
    p = sym['player']
    c.mem[p + P_CUR] = 1
    c.mem[p + P_COL] = 3


def full_trick(c, sym):
    """Mer pleine sans alignement, colonne 3 libre en bas : le lâcher remplit
    la dernière ligne -> game over."""
    g = [[((x * 3 + y) % 8) + 1 for y in range(9)] for x in range(6)]
    g[3][8] = 0
    poke_grid(c, sym, g)
    p = sym['player']
    bad = {g[2][0], g[4][0], g[3][0], g[2][1], g[4][1]}
    c.mem[p + P_CUR] = next(f for f in range(1, 9) if f not in bad)
    c.mem[p + P_COL] = 3


SCENARIOS = {}


def scenario(f):
    SCENARIOS[f.__name__] = f
    return f


@scenario
def move():
    """Déplacements jusqu'aux deux bords (demi-tour), échange, lâchers."""
    s = BOOT + ' 300:R 420: 440:L 640: 660:2 664: 700:1 704: 800:1 804: 900:1 904:'
    run('move', 1000, s, shots=(299, 425, 645, 670, 760, 999))


@scenario
def flood():
    """7e lâcher : la flottaison descend (compteur de lancers mis à 6)."""
    def six(c, sym):
        c.mem[sym['player'] + P_THROWS] = 6
    s = BOOT + ' 300:1 304: 400:1 404:'
    run('flood', 500, s, pokes={290: six}, shots=(299, 345, 399, 499))


@scenario
def auto():
    """Sans rien toucher : alerte puis lâcher automatique (4 x 120 trames)."""
    run('auto', 850, BOOT, shots=(520, 640, 760, 849))


@scenario
def pause():
    s = BOOT + ' 300:K3 306: 400:K3 406:'
    run('pause', 450, s, shots=(350, 449))


@scenario
def level():
    """Fin de niveau : animation, CONGRATULATION, niveau suivant."""
    s = BOOT + ' 300:1 304:'
    run('level', 600, s, pokes={290: clear_trick}, shots=(340, 400, 599))


@scenario
def end():
    """Dernier niveau terminé : écran de fin, retour au menu."""
    def last(c, sym):
        clear_trick(c, sym)
        c.mem[sym['endLevel']] = c.mem[sym['player'] + P_LEVEL] + 1
    s = BOOT + ' 300:1 304: 500:1 504:'
    run('end', 600, s, pokes={290: last}, shots=(400, 599), check=(GAME, 495))


@scenario
def gameover():
    """Game over, CONTINUE (oui), puis game over et NO : retour au menu."""
    s = BOOT + ' 300:1 304: 420:1 424: 600:1 604: 720:R 724: 740:1 744:'
    run('gameover', 850, s, pokes={290: full_trick, 590: full_trick},
        shots=(380, 470, 700, 735, 849), check=(GAME, 740))


@scenario
def menu():
    """Menu : descendre jusqu'à MUSIC, couper la musique, remonter, jouer."""
    s = '60:1 64: 120:1 124: ' + ''.join(f'{150 + i * 6}:D {153 + i * 6}: ' for i in range(8)) \
        + '210:1 214: ' + ''.join(f'{230 + i * 6}:U {233 + i * 6}: ' for i in range(8)) + '300:1 304:'
    cv, _ = run('menu', 400, s, shots=(220, 399), check=(330, 400))
    tail = cv.sound_frames[320:400]
    print('            musique coupée :', all(a[0] == 15 and a[1] == 15 for _, a, _ in tail))


def main():
    names = sys.argv[1:] or list(SCENARIOS)
    for n in names:
        SCENARIOS[n]()


if __name__ == '__main__':
    main()
