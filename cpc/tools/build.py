"""Compile Puzzli pour Amstrad CPC 6128 : build/puzzli_cpc.dsk

Usage : python cpc/tools/build.py          puis, sous BASIC : RUN"DISC

Utilise le SDCC 3.0 du dépôt, comme tools/build.py (copie dans un chemin
sans espace). Il faut aussi Pillow pour les aperçus des graphismes.
"""
import os
import re
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'cpc', 'src')
OUT = os.path.join(ROOT, 'build', 'cpc')
DSK = os.path.join(ROOT, 'build', 'puzzli_cpc.dsk')
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, HERE)

import convert                              # noqa: E402
import music                                # noqa: E402
import importlib.util                       # noqa: E402

_spec = importlib.util.spec_from_file_location('cv_build', os.path.join(ROOT, 'tools', 'build.py'))
cv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cv)                # sdcc_dir() et run()

ASM = ['crt0', 'video']
C = ['main', 'sound', 'music', 'levels', 'textes']
CODE_LOC, DATA_LOC = 0x2000, 0x7000


def music_source(path):
    """Les morceaux de tools/music.py, pour l'AY (1 MHz) à 50 Hz."""
    lines = ['/* Généré par cpc/tools/build.py à partir de tools/music.py */',
             '#include "hw.h"', '',
             f'const unsigned note_period[{music.HIGH - music.LOW + 1}] = {{']
    per = [round(62500 / (440 * 2 ** ((m - 69) / 12))) for m in range(music.LOW, music.HIGH + 1)]
    for i in range(0, len(per), 12):
        lines.append('    ' + ', '.join(str(p) for p in per[i:i + 12]) + ',')
    lines.append('};')
    for name, (f16, mel, bass, drums, loop) in music.SONGS.items():
        f16 = {7: 6, 5: 4}.get(f16, f16)
        parts = []
        for suffix, text in (('mel', mel), ('bass', bass), ('drum', drums)):
            data = music.voice(text, f16, loop)
            parts.append(f'{name}_{suffix}')
            lines.append(f'\nstatic const byte {name}_{suffix}[{len(data)}] = {{')
            for i in range(0, len(data), 16):
                lines.append('    ' + ', '.join(f'0x{b:02X}' for b in data[i:i + 16]) + ',')
            lines.append('};')
        lines.append(f'\nconst byte *const {name}[3] = {{ {", ".join(parts)} }};')
    open(path, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')


def ihx_load(path):
    mem = {}
    for line in open(path):
        if line.startswith(':') and int(line[7:9], 16) == 0:
            n, a = int(line[1:3], 16), int(line[3:7], 16)
            for i in range(n):
                mem[a + i] = int(line[9 + 2 * i:11 + 2 * i], 16)
    lo, hi = min(mem), max(mem) + 1
    return lo, bytes(mem.get(a, 0) for a in range(lo, hi))


def amsdos(name, ext, data, load, exe):
    h = bytearray(128)
    h[1:12] = (name.ljust(8) + ext.ljust(3)).encode()
    h[18] = 2
    struct.pack_into('<H', h, 21, load)
    h[23] = 0xFF
    struct.pack_into('<HH', h, 24, len(data), exe)
    struct.pack_into('<H', h, 64, len(data))
    struct.pack_into('<H', h, 67, sum(h[:67]) & 0xFFFF)
    return bytes(h) + data


def write_dsk(path, files):
    """Disquette simple face au format DATA (40 pistes de 9 secteurs #C1-#C9)."""
    disk = bytearray(b'\xE5' * (40 * 9 * 512))
    entries, block = [], 2                      # blocs 0 et 1 : répertoire
    for name, ext, data in files:
        for x in range(0, len(data), 16384):
            part = data[x:x + 16384]
            blocks = []
            for i in range(0, len(part), 1024):
                if block >= 180:
                    sys.exit('disquette pleine')
                disk[block * 1024:block * 1024 + 1024] = part[i:i + 1024].ljust(1024, b'\0')
                blocks.append(block)
                block += 1
            entries.append(bytes([0]) + (name.ljust(8) + ext.ljust(3)).encode()
                           + bytes([x // 16384, 0, 0, (len(part) + 127) // 128])
                           + bytes(blocks).ljust(16, b'\0'))
    raw = b''.join(entries)
    disk[:len(raw)] = raw

    img = bytearray(b'MV - CPCEMU Disk-File\r\nDisk-Info\r\n'.ljust(34, b'\0'))
    img += b'puzzli'.ljust(14, b'\0')
    img += bytes([40, 1]) + struct.pack('<H', 0x1300)
    img = img.ljust(256, b'\0')
    for t in range(40):
        head = bytearray(b'Track-Info\r\n'.ljust(16, b'\0'))
        head += bytes([t, 0, 0, 0, 2, 9, 0x4E, 0xE5])
        for s in range(9):
            head += bytes([t, 0, 0xC1 + s, 2, 0, 0, 0, 0])
        img += head.ljust(256, b'\0') + disk[t * 4608:(t + 1) * 4608]
    open(path, 'wb').write(img)
    return 178 - (block - 2)


def main():
    convert.main()
    sdcc = cv.sdcc_dir()
    bin_ = os.path.join(sdcc, 'bin')
    obj = os.path.join(cv.WORK, 'obj_cpc')
    shutil.rmtree(obj, ignore_errors=True)
    os.makedirs(obj)
    for f in os.listdir(SRC):
        shutil.copy(os.path.join(SRC, f), obj)
    shutil.copy(os.path.join(OUT, 'palette.s'), obj)
    music_source(os.path.join(obj, 'music.c'))
    os.environ['PATH'] = bin_ + os.pathsep + os.environ['PATH']
    asz = os.path.join(bin_, 'sdasz80.exe')
    cc = os.path.join(bin_, 'sdcc.exe')

    for m in ASM + ['loader']:
        cv.run([asz, '-plosgff', m + '.rel', m + '.s'], obj)
    for m in C:
        cv.run([cc, '-mz80', '-c', '--std-c99', '--opt-code-speed', '-I.', m + '.c'], obj)
    cv.run([cc, '-mz80', '--code-loc', hex(CODE_LOC), '--data-loc', hex(DATA_LOC),
            '--no-std-crt0', '-o', 'game.ihx'] + [m + '.rel' for m in ASM + C], obj)
    cv.run([cc, '-mz80', '--code-loc', '0x9100', '--data-loc', '0x9700', '--no-std-crt0',
            '-o', 'loader.ihx', 'loader.rel'], obj)

    mp = open(os.path.join(obj, 'game.map')).read()
    shutil.copy(os.path.join(obj, 'game.map'), OUT)

    def area(name):
        m = re.search(rf'^{name}\s+([0-9A-F]{{4}})\s+([0-9A-F]{{4}})', mp, re.M)
        return (int(m.group(1), 16), int(m.group(2), 16)) if m else (0, 0)

    lo, game = ihx_load(os.path.join(obj, 'game.ihx'))
    llo, loader = ihx_load(os.path.join(obj, 'loader.ihx'))
    code_end = lo + len(game)
    _, ram = area('_DATA')
    if lo != 0x0200 or code_end > DATA_LOC or ram > 0x800:
        sys.exit(f'mémoire dépassée : code ${lo:04X}-${code_end:04X}, variables {ram} octets')

    files = [('DISC', 'BIN', amsdos('DISC', 'BIN', loader, llo, llo))]
    for name, data, load in (('LOGO', open(os.path.join(OUT, 'logo.bin'), 'rb').read(), 0x4000),
                             ('DATA', open(os.path.join(OUT, 'data.bin'), 'rb').read(), 0x4000),
                             ('GAME', game, 0x0200)):
        files.append((name, 'BIN', amsdos(name, 'BIN', data, load, load)))
    free = write_dsk(DSK, files)
    print(DSK)
    print(f'  programme : ${CODE_LOC:04X}-${code_end:04X} ({DATA_LOC - code_end} octets libres)')
    print(f'  variables : {ram} octets ; disquette : {free} Ko libres')


if __name__ == '__main__':
    main()
