"""Partie scriptée dans openMSX (émulateur précis au cycle) :
titre, logo, menu (musique), quelques déplacements, lâchers, échange, pause.
Produit :
  build/omsx_*.png        captures
  build/omsx_audio.wav    le son de la partie (musique et bruitages)
  build/omsx_warn.txt     accès VRAM trop rapides signalés par openMSX (absent = aucun)

openMSX : manette 1 = rangée 0 de la matrice (bits 0-3 haut, droite, bas,
gauche ; bit 6 bouton gauche ; bit 7 bouton droit), pavé = rangées 2-3.

Usage : python tools/omsx_play.py
"""
import os
import subprocess

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
BUILD = os.path.join(ROOT, 'build').replace('\\', '/')
ROM = os.path.join(ROOT, 'build', 'puzzli.rom')
EXE = os.path.join(os.environ['LOCALAPPDATA'], 'openMSX', 'openmsx.exe')

KEYS = {'U': (0, 1), 'R': (0, 2), 'D': (0, 4), 'L': (0, 8), '1': (0, 64), '2': (0, 128),
        'K3': (2, 8)}

# (secondes, touche, durée) puis captures
SCRIPT = [
    (2.0, '1', 0.15),          # titre
    (3.5, '1', 0.15),          # logo
    (6.0, '1', 0.15),          # menu : START GAME
    (7.5, 'R', 0.30),
    (8.5, '1', 0.15),
    (10.5, 'L', 0.60),
    (12.0, '1', 0.15),
    (14.0, '2', 0.15),         # échange
    (15.0, '1', 0.15),
    (17.0, 'K3', 0.15),        # pause
    (18.5, 'K3', 0.15),
    (19.5, 'R', 0.80),
    (21.0, '1', 0.15),
    (23.0, '1', 0.15),
]
SHOTS = [1.5, 3.0, 5.0, 9.5, 13.0, 17.8, 25.0]
END = 26.0


def main():
    for f in os.listdir(os.path.join(ROOT, 'build')):
        if f.startswith('omsx_') and f.endswith(('.png', '.wav', '.txt')):
            os.remove(os.path.join(ROOT, 'build', f))
    tcl = [
        'proc puzzli_warn {args} { set f [open "%s/omsx_warn.txt" a]; '
        'puts $f "acces VRAM trop rapide $args"; close $f }' % BUILD,
        'set VDP.too_fast_vram_access_callback puzzli_warn',
        'after time 0.5 { record start -audioonly "%s/omsx_audio.wav" }' % BUILD,
    ]
    for t, k, d in SCRIPT:
        row, mask = KEYS[k]
        tcl.append(f'after time {t} {{ keymatrixdown {row} {mask} }}')
        tcl.append(f'after time {t + d} {{ keymatrixup {row} {mask} }}')
    for i, t in enumerate(SHOTS):
        tcl.append(f'after time {t} {{ screenshot -raw "{BUILD}/omsx_{i}_{t:04.1f}s.png" }}')
    tcl.append(f'after time {END} {{ record stop; exit }}')
    path = os.path.join(ROOT, 'build', 'omsx_play.tcl')
    open(path, 'w').write('\n'.join(tcl) + '\n')
    subprocess.run([EXE, '-machine', 'ColecoVision', '-carta', ROM, '-script', path], timeout=120)
    warn = os.path.join(ROOT, 'build', 'omsx_warn.txt')
    print('accès VRAM trop rapides :', open(warn).read() if os.path.exists(warn) else 'aucun')


if __name__ == '__main__':
    main()
