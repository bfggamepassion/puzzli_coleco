"""Sonde de cadence : joue une ROM dans cvsim et liste, trame par trame, les
changements de la table des noms affichée (nombre de cases, rectangle).
Sert à comparer les durées des animations entre deux versions.

Usage : python tools/probe.py rom trames "script de touches" [de [à]]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cvsim  # noqa: E402


def main():
    rom, n, script = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    lo = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    hi = int(sys.argv[5]) if len(sys.argv) > 5 else n
    cv = cvsim.Coleco(rom)
    keys = cvsim.parse_keys(script)
    prev = [None]

    def on_frame(c):
        base = (c.vdp.reg[2] & 0x0F) * 0x400
        cur = bytes(c.vdp.vram[base:base + 768])
        if prev[0] is not None and cur != prev[0] and lo <= c.frame <= hi:
            d = [i for i in range(768) if cur[i] != prev[0][i]]
            xs = [i % 32 for i in d]
            ys = [i // 32 for i in d]
            print(f'{c.frame:5d}  {len(d):3d} cases  x {min(xs)}-{max(xs)}  y {min(ys)}-{max(ys)}'
                  f'  touches {"".join(sorted(c.joy)) or "-"}')
        prev[0] = cur
    cv.run_frames(n, keys, (), on_frame)


if __name__ == '__main__':
    main()
