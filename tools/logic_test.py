"""Test différentiel de la logique de Puzzli : un modèle Python reproduit
put_fish / check_laMer / reduce_laMer du code d'origine (avec la seule
correction voulue : les bulles comptent une fois). Pour des grilles tirées
au hasard, on injecte la grille dans la ROM (cvsim), on lâche le poisson,
puis on compare la grille et le score à ceux du modèle.

Usage : python tools/logic_test.py [nombre de cas] [graine]
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cvsim  # noqa: E402
import scenarios as scn  # noqa: E402

FB = 9


def get(g, x, y):
    if x < 0 or x > 5 or y < 0 or y > 8:
        return 127
    return g[x][y]


def getw(w, x, y):
    if x < 0 or x > 5 or y < 0 or y > 8 or w[x][y] == 0:
        return 127
    return w[x][y]


def check(g, f):
    w = [[0] * 9 for _ in range(6)]
    cont = 0
    for x in range(6):
        c = get(g, x, f)
        if c == 0:
            continue
        if c == get(g, x + 1, f) and c == get(g, x - 1, f):
            w[x][f] = 2
            cont = 1
        if c == get(g, x, f + 1) and c == get(g, x, f + 2):
            w[x][f] = 2
            cont = 1
        if c == get(g, x, f + 1) and c == get(g, x + 1, f + 1):
            w[x][f] = 2
        if c == get(g, x, f + 1) and c == get(g, x - 1, f + 1):
            w[x][f] = 2
        if c == get(g, x + 1, f) and c == get(g, x, f + 1):
            w[x][f] = 2
        if c == get(g, x, f + 1) and c == get(g, x - 1, f):
            w[x][f] = 2
        if c == FB:
            w[x][f] = 5
    for x in range(6):
        if w[x][f] > 1:
            w[x][f] = g[x][f]
            cont = 1
        else:
            w[x][f] = 0
    if not cont:
        return None
    changed = True
    while changed:
        changed = False
        for x in range(6):
            for y in range(f, 9):
                if w[x][y] == 0:
                    c = get(g, x, y)
                    if (c == getw(w, x + 1, y) or c == getw(w, x - 1, y)
                            or c == getw(w, x, y + 1) or c == getw(w, x, y - 1)):
                        w[x][y] = g[x][y]
                        changed = True
    return w


def reduce(g, w, f, combo, score):
    cnt = [0] * 10
    for x in range(6):
        for y in range(9):
            if w[x][y] < 10:
                cnt[w[x][y]] += 1
    ok = False
    p = 0
    for a in range(1, 10):
        if cnt[a] >= 3 or (a == FB and cnt[FB] > 0):
            ok = True
            for x in range(6):
                for y in range(9):
                    if w[x][y] == a:
                        g[x][y] = 0
                        p += 1
    for _ in range(combo):
        if score < 32000:
            score += p
    changed = True
    while changed:
        changed = False
        for x in range(6):
            for y in range(f, 8):
                if g[x][y] == 0 and g[x][y + 1] != 0:
                    g[x][y] = g[x][y + 1]
                    g[x][y + 1] = 0
                    changed = True
    return ok, score


def model(g, col, f, fish):
    g = [c[:] for c in g]
    for y in range(8, f, -1):
        g[col][y] = g[col][y - 1]
    g[col][f] = fish
    score = 0
    combo = 1
    w = check(g, f)
    if w:
        while True:
            ok, score = reduce(g, w, f, combo, score)
            if not ok:
                break
            combo += 1
            w = check(g, f)
            if not w:
                break
    return g, score


def model_combo(g, col, f, fish):
    """Nombre de passes du combo (pour les statistiques du test)."""
    g = [c[:] for c in g]
    for y in range(8, f, -1):
        g[col][y] = g[col][y - 1]
    g[col][f] = fish
    combo = 1
    w = check(g, f)
    while w:
        ok, _ = reduce(g, w, f, combo, 0)
        if not ok:
            break
        combo += 1
        w = check(g, f)
    return combo - 1


def random_grid(rng, f):
    g = [[0] * 9 for _ in range(6)]
    kinds = rng.randint(2, 5)
    for x in range(6):
        h = rng.randint(0, 8 - f - 1)       # la colonne garde de la place en bas
        for y in range(f, f + h):
            g[x][y] = rng.choice(range(1, kinds + 1)) if rng.random() > 0.1 else FB
    if all(g[x][8] for x in range(6)):
        g[0][8] = 0
    return g


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
    sym = scn.symbols()
    cv = cvsim.Coleco(scn.ROM)
    cv.run_frames(scn.GAME, cvsim.parse_keys(scn.BOOT))
    p = sym['player']
    base = sym['laMer_poisson']
    fails = skipped = scored = combos = 0
    for case in range(n):
        f = rng.choice([0, 0, 0, 1, 2])
        g = random_grid(rng, f)
        col = rng.randint(0, 5)
        fish = rng.randint(1, 5)
        if g[col][8]:
            g[col][8] = 0
        exp, exp_score = model(g, col, f, fish)
        scored += exp_score > 0
        combos += exp_score > 0 and model_combo(g, col, f, fish) > 1
        level = cv.mem[p + scn.P_LEVEL]
        for x in range(6):
            for y in range(9):
                cv.mem[base + x * 9 + y] = g[x][y]
        cv.mem[p + scn.P_FLOT] = f
        cv.mem[p + 2] = 2 * f                    # y
        cv.mem[p + scn.P_COL] = col
        cv.mem[p + 1] = 3 + 3 * col              # x
        cv.mem[p + 3] = 3 + 3 * col              # oldx
        cv.mem[p + 0] = 1                        # SENS1
        cv.mem[p + scn.P_CUR] = fish
        cv.mem[p + scn.P_THROWS] = 0
        cv.mem[sym['plyscore']] = cv.mem[sym['plyscore'] + 1] = 0
        start = cv.frame
        cv.run_frames(4, lambda fr: {'1'})
        cv.run_frames(400, lambda fr: set())
        got = [[cv.mem[base + x * 9 + y] for y in range(9)] for x in range(6)]
        score = cv.mem[sym['plyscore']] | (cv.mem[sym['plyscore'] + 1] << 8)
        if all(exp[x][f] == 0 for x in range(6)):
            # niveau terminé : le jeu a chargé le niveau suivant (bonus en plus)
            ok = cv.mem[p + scn.P_LEVEL] == level + 1 and score >= exp_score
            skipped += 1
        else:
            ok = got == exp and score == exp_score
        if not ok:
            fails += 1
            print(f'cas {case} (trame {start}) : col {col} flottaison {f} poisson {fish}')
            print('  grille  ', g)
            print('  attendu ', exp, exp_score)
            print('  obtenu  ', got, score)
        if cv.mem[sym['gameOver']]:
            print('game over inattendu, arrêt')
            break
    print(f'{n} cas dont {scored} avec des poissons qui sortent et {combos} combos : '
          f'{fails} écarts ({skipped} fins de niveau), '
          f'erreurs VDP : {len(cv.errors)}')


if __name__ == '__main__':
    main()
