"""Test de stress de la NMI, pour la vraie console.

Une NMI qui tombe pile entre les deux octets d'une adresse VDP est rare :
une partie normale ne la provoque presque jamais. Ici, à chaque trame, le
retour de trame est déclenché exactement sur une instruction choisie (tour
à tour) dans les routines d'accès au VDP (vdp.s : adresse, registre,
déverrouillage, écriture des données). On vérifie :
  - qu'aucune NMI ne touche au VDP pendant une écriture d'adresse ;
  - qu'aucune NMI n'est perdue (front de la ligne INT, comme sur la console) ;
  - que l'écran reste identique à la copie de l'aire de jeu ;
  - que chaque instruction visée a bien été touchée.

Usage : python tools/nmi_stress.py [trames]
"""
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cvsim  # noqa: E402
import scenarios as scn  # noqa: E402
import z80dis  # noqa: E402


def map_symbols():
    mp = open(scn.MAP).read()
    return {n: int(a, 16) for a, n in re.findall(r'^\s+([0-9A-F]{4})\s+(\w+)\s*$', mp, re.M)}


def stress(frames, lo, hi, seed, script):
    """Joue `frames` trames ; chaque retour de trame tombe sur une instruction
    tirée au hasard dans [lo, hi). Rend (Coleco, couverture, NMI reportées,
    erreurs)."""
    sym = map_symbols()
    cv = cvsim.Coleco(scn.ROM)
    mem, r, op = cv.mem, cv.r, cv.sim.opcodes
    targets = []
    a = lo
    while a < hi:
        targets.append(a)
        a += z80dis.decode(mem, a).size
    hits = dict.fromkeys(targets, 0)
    busy_nmi = 0
    keys = cvsim.parse_keys(script)
    rng = random.Random(seed)
    sh, dirty = sym['_shadow'], sym['_dirty']
    bad = []

    target = rng.choice(targets)
    last_vb = 0
    while cv.frame < frames:
        pc = r[24]
        if cv.in_nmi and ((mem[pc] == 0xED and mem[pc + 1] == 0x45)
                          or (mem[pc] == 0xC9 and r[12] == cv.nmi_sp)):
            op[mem[pc]]()
            cv.in_nmi = False
            cv.nmi_times.append(r[25] - cv.nmi_start)
        else:
            op[mem[pc]]()
        t = r[25]
        # retour de trame : sur l'instruction visée (au moins 20000 cycles
        # après le précédent ; une vraie trame en dure 59736), sinon à
        # l'heure normale
        early = (not cv.in_nmi and r[24] == target and t - last_vb > 20000)
        if early or t >= last_vb + cvsim.FRAME_T + 4000:
            if early:
                hits[target] += 1
            last_vb = t
            cv.next_vb = t + 10 ** 9                 # horloge gérée ici
            cv.frame += 1
            cv.sound_frames.append(cv.sn.snapshot())
            cv.vblank_flag()
            cv.joy = keys(cv.frame)
            target = rng.choice(targets)
            in_game = cv.vdp.vram[0x1800] == 206          # décor du jeu en haut à gauche
            if in_game and not any(mem[dirty:dirty + 24]):
                for y in range(24):
                    v = cv.vdp.vram[0x1800 + y * 32 + 3:0x1800 + y * 32 + 21]
                    if v != mem[sh + y * 18:sh + y * 18 + 18] and len(bad) < 3:
                        bad.append(f'trame {cv.frame} rangée {y} : VRAM != copie')
        if cv.nmi_pending and not cv.in_nmi:
            cv.nmi_pending = False
            if mem[sym['_vdp_busy']]:
                busy_nmi += 1
            cv.nmi()
    return cv, hits, busy_nmi, cv.errors + bad


def report(title, runs):
    hits = {}
    frames = nmis = lost = busy = 0
    errors = []
    for cv, h, b, e in runs:
        for a, v in h.items():
            hits[a] = hits.get(a, 0) + v
        frames += cv.frame
        nmis += len(cv.nmi_times)
        lost += cv.lost_nmi
        busy += b
        errors += e
    print(f'--- {title}')
    print(f'{frames} trames, {nmis} NMI, {lost} NMI perdues')
    print(f"NMI tombées pendant une écriture d'adresse ou de registre : {busy} "
          f"(lecture de l'état reportée)")
    covered = sum(1 for v in hits.values() if v)
    print(f'instructions visées : {covered}/{len(hits)} touchées')
    missed = [f'${a:04X}' for a, v in hits.items() if not v]
    if missed:
        print('   jamais touchées :', ' '.join(missed))
    print('erreurs VDP :', len(errors))
    for e in errors[:10]:
        print('  ', e)


def main():
    frames = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    sym = map_symbols()

    # 1. une longue partie : déplacements, lâchers, échanges (le bouton
    #    relance aussi la partie après un game over) ; on vise les routines
    #    d'adresse, de registre et d'écriture des données
    script = scn.BOOT + ''.join(
        f' {t}:R {t + 20}: {t + 40}:1 {t + 44}: {t + 120}:L {t + 150}: {t + 170}:2 {t + 174}:'
        f' {t + 200}:1 {t + 204}:' for t in range(260, frames, 260))
    report('partie : vdp_addr_hl, vdp_reg, vdp_write',
           [stress(frames, sym['vdp_addr_hl'], sym['_vdp_fill'], 1, script)])

    # 2. vdp_reg n'est appelé qu'aux changements d'écran : 30 démarrages
    #    (titre, logo, menu, jeu, pause), en ne visant que vdp_reg ; les
    #    registres doivent finir à leurs valeurs du jeu
    runs = []
    expected = [0x02, 0xE2, 0x06, 0x9F, 0x03, 0x36, 0x07, 0x00]
    for seed in range(30):
        run = stress(320, sym['_vdp_reg'], sym['_vdp_write'], seed,
                     scn.BOOT + ' 280:K3 284: 300:K3 304:')
        if run[0].vdp.reg != expected:
            run[3].append(f'démarrage {seed} : registres {run[0].vdp.reg}')
        runs.append(run)
    report("changements d'écran : vdp_reg", runs)

    # 3. RESET à chaud : le VDP garde sa NMI active, une adresse à moitié
    #    écrite, la RAM est quelconque ; le retour de trame tombe sur chacune
    #    des 40 premières instructions après le reset (BIOS puis crt0). Le
    #    jeu doit démarrer avec les bons registres et ne plus perdre de NMI.
    print('--- RESET à chaud')
    fails = 0
    for k in range(40):
        rng = random.Random(k)
        cv = cvsim.Coleco(scn.ROM)
        cv.vdp.reg = expected[:]
        cv.vdp.latch = 0x34
        cv.mem[0x7000:0x7400] = bytes(rng.randrange(256) for _ in range(0x400))
        op, mem = cv.sim.opcodes, cv.mem
        for _ in range(k):
            op[mem[cv.r[24]]]()
        cv.vblank_flag()                      # retour de trame ici
        start = cv.r[24]
        cv.run_frames(320, cvsim.parse_keys(scn.BOOT))
        lost = cv.lost_nmi
        ok = cv.vdp.reg == expected and cv.vdp.vram[0x1800] == 206 and lost == 0
        if not ok:
            fails += 1
            print(f'  instruction {k} (${start:04X}) : registres {cv.vdp.reg}, '
                  f'jeu atteint {cv.vdp.vram[0x1800] == 206}, NMI perdues {lost}')
    print(f'40 resets, {fails} échecs')


if __name__ == '__main__':
    main()
