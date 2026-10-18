"""Compile Puzzli : build/puzzli.rom (cartouche de 32 Ko).

SDCC 3.0 (dossier SDCC du dépôt) ne supporte pas les espaces dans les
chemins : le compilateur et les sources sont copiés dans un dossier de
travail sans espace (%LOCALAPPDATA%\\puzzli-build), puis la ROM est recopiée
dans build/.

Usage : python tools/build.py [--run]     (--run : lance openMSX)
"""
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'Puzzli RC1.4b')
OUT = os.path.join(ROOT, 'build', 'puzzli.rom')
WORK = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'puzzli-build')

# ordre du lien : crt0 en premier (il range les zones mémoire)
ASM = ['crt0', 'vdp']
C = ['main', 'sound', 'music', 'levels', 'textes', 'charset', 'menu', 'splash0', 'puzzli_logo']

ROM_SIZE = 0x8000
RAM_END = 0x7400


def run(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip()
    if r.returncode != 0:
        print(' '.join(cmd))
        print(out)
        sys.exit(1)
    for line in out.splitlines():
        if 'warning' in line.lower() and 'empty source' not in line:
            print('  ' + line)


def sdcc_dir():
    """SDCC dans un chemin sans espace (copie unique)."""
    src = os.path.join(ROOT, 'SDCC')
    if ' ' not in src:
        return src
    if ' ' in WORK:
        sys.exit(f'Le dossier de travail {WORK} contient un espace : définir LOCALAPPDATA.')
    dst = os.path.join(WORK, 'sdcc')
    if not os.path.exists(os.path.join(dst, 'bin', 'sdcc.exe')):
        print(f'copie de SDCC dans {dst}')
        shutil.copytree(os.path.join(src, 'bin'), os.path.join(dst, 'bin'), dirs_exist_ok=True)
        shutil.copytree(os.path.join(src, 'include'), os.path.join(dst, 'include'), dirs_exist_ok=True)
        shutil.copytree(os.path.join(src, 'lib', 'z80'), os.path.join(dst, 'lib', 'z80'), dirs_exist_ok=True)
    return dst


def ihx_to_bin(path):
    rom = bytearray(b'\xFF' * ROM_SIZE)
    top = 0
    for line in open(path):
        line = line.strip()
        if not line.startswith(':'):
            continue
        n, addr, typ = int(line[1:3], 16), int(line[3:7], 16), int(line[7:9], 16)
        if typ != 0:
            continue
        data = bytes.fromhex(line[9:9 + 2 * n])
        if addr < 0x8000:
            sys.exit(f'données hors de la cartouche à ${addr:04X}')
        if addr + n > 0x10000:
            sys.exit('la cartouche dépasse 32 Ko')
        rom[addr - 0x8000:addr - 0x8000 + n] = data
        top = max(top, addr + n)
    return rom, top - 0x8000


def main():
    sdcc = sdcc_dir()
    bin_ = os.path.join(sdcc, 'bin')
    obj = os.path.join(WORK, 'obj')
    shutil.rmtree(obj, ignore_errors=True)
    os.makedirs(obj)
    for f in os.listdir(SRC):
        if f.endswith(('.c', '.s', '.h')):
            shutil.copy(os.path.join(SRC, f), obj)
    shutil.copy(os.path.join(ROOT, 'coleco.h'), obj)          # type byte des fichiers de données
    env_path = bin_ + os.pathsep + os.environ['PATH']
    os.environ['PATH'] = env_path

    for m in ASM:
        run([os.path.join(bin_, 'sdasz80.exe'), '-plosgff', m + '.rel', m + '.s'], obj)
    for m in C:
        run([os.path.join(bin_, 'sdcc.exe'), '-mz80', '-c', '--std-c99', '--opt-code-speed',
             '-I.', m + '.c'], obj)
    run([os.path.join(bin_, 'sdcc.exe'), '-mz80', '--code-loc', '0x8048', '--data-loc', '0x7000',
         '--no-std-crt0', '-o', 'puzzli.ihx'] + [m + '.rel' for m in ASM + C], obj)

    rom, used = ihx_to_bin(os.path.join(obj, 'puzzli.ihx'))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, 'wb').write(rom)
    shutil.copy(os.path.join(obj, 'puzzli.map'), os.path.join(ROOT, 'build', 'puzzli.map'))

    mp = open(os.path.join(obj, 'puzzli.map')).read()
    m = re.search(r'^_DATA\s+([0-9A-F]{4})\s+([0-9A-F]{4})', mp, re.M)
    ram = int(m.group(2), 16) if m else 0
    libs = re.findall(r'^z80\.lib\s+\[\s*(\S+)', mp, re.M)
    print(f'{OUT}')
    print(f'  ROM : {used} octets sur {ROM_SIZE} ({ROM_SIZE - used} libres)')
    print(f'  RAM : {ram} octets de variables, {RAM_END - 0x7000 - ram} pour la pile')
    if libs:
        print(f'  ATTENTION : modules de z80.lib liés ({", ".join(libs)}) : '
              f'vérifier leur convention d\'appel (bibliothèque plus récente que sdcc 3.0)')

    if '--run' in sys.argv:
        exe = os.path.join(os.environ['LOCALAPPDATA'], 'openMSX', 'openmsx.exe')
        subprocess.Popen([exe, '-machine', 'ColecoVision', '-carta', OUT])


if __name__ == '__main__':
    main()
