"""ColecoVision simulée (Z80 de SkoolKit + VDP TMS9918A + manette + SN76489),
copiée du kit Coleco Tennis et adaptée à Puzzli : la cartouche démarre sur le
vrai BIOS (Puzzli s'en sert), la NMI peut se terminer par RET (ancien crt0),
le son est enregistré (--wav). Elle VÉRIFIE LES ACCÈS AU VDP comme sur une
vraie console :

- pendant l'affichage (lignes 0-191, écran allumé), deux accès à la mémoire
  vidéo doivent être espacés d'au moins MIN_GAP cycles (8 µs), sinon la
  vraie console perd des octets ;
- la NMI ne doit pas toucher au VDP pendant que la boucle principale est au
  milieu d'une écriture d'adresse (deux octets sur le port de contrôle) ;
- durée de la NMI (doit finir avant la ligne 0 si elle écrit en VRAM).

Usage :
  python tools/cvsim.py [rom] [trames] [--shot N,N,...] [--keys script] [--wav f.wav]
  script : suite de « trame:touches » ; touches parmi U D L R 1 2 (boutons
  gauche, droit) et K0-K9 (pavé), ex. « 60:1 70: 300:R 330: ».
Images : build/sim_NNNN.png
"""
import os
import re
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, HERE)
from sim64 import Simulator  # noqa: E402  (SkoolKit, 64 Ko de RAM)
import tms  # noqa: E402

LINE_T = 228                    # cycles par ligne (NTSC, 3,58 MHz)
LINES = 262
FRAME_T = LINE_T * LINES        # 59 736
VBLANK_LINE = 192
MIN_GAP = 29                    # 8 µs entre deux accès VRAM pendant l'affichage
KEYPAD_RAW = {0: 0x0A, 1: 0x0D, 2: 0x07, 3: 0x0C, 4: 0x02, 5: 0x03, 6: 0x0E,
              7: 0x05, 8: 0x01, 9: 0x0B, 10: 0x09, 11: 0x06}


BIOS = os.environ.get('COLECO_BIOS', r'G:\Mon Drive\Coding\Cabbage\re\coleco_bios.rom')
SN_CLOCK = 3579545


class SN76489:
    """Registres du SN76489 ; une photo par trame sert à fabriquer le WAV."""
    def __init__(self):
        self.period = [0x3FF, 0x3FF, 0x3FF]
        self.att = [15, 15, 15, 15]
        self.noise = 0
        self.latch = 0
        self.writes = 0

    def write(self, v):
        self.writes += 1
        if v & 0x80:
            self.latch = (v >> 5) & 3
            if v & 0x10:
                self.att[self.latch] = v & 15
            elif self.latch == 3:
                self.noise = v & 7
            else:
                self.period[self.latch] = (self.period[self.latch] & 0x3F0) | (v & 15)
        elif self.latch < 3:
            self.period[self.latch] = (self.period[self.latch] & 15) | ((v & 0x3F) << 4)

    def snapshot(self):
        return (tuple(self.period), tuple(self.att), self.noise)


def write_wav(path, frames, rate=44100):
    import struct
    import wave
    vol = [int(4000 * 10 ** (-a * 2 / 20)) if a < 15 else 0 for a in range(16)]
    phase = [0.0, 0.0, 0.0, 0.0]
    out = [1, 1, 1, 1]
    lfsr = 0x4000
    per_frame = rate / 59.92
    data = bytearray()
    acc = 0.0
    for period, att, noise in frames:
        acc += per_frame
        n = int(acc)
        acc -= n
        freqs = [SN_CLOCK / 32 / (p or 1024) / 2 for p in period]
        nr = noise & 3
        nf = SN_CLOCK / 32 / (period[2] or 1024) if nr == 3 else SN_CLOCK / 32 / (16 << nr)
        for _ in range(n):
            s = 0
            for c in range(3):
                phase[c] += freqs[c] / rate
                if phase[c] >= 1:
                    phase[c] -= int(phase[c])
                    out[c] = -out[c]
                if freqs[c] < 20000:
                    s += out[c] * vol[att[c]]
            phase[3] += nf / rate
            while phase[3] >= 1:
                phase[3] -= 1
                bit = (lfsr ^ (lfsr >> 1)) & 1 if noise & 4 else lfsr & 1
                lfsr = (lfsr >> 1) | (bit << 14)
                out[3] = 1 if lfsr & 1 else -1
            s += out[3] * vol[att[3]]
            data += struct.pack('<h', max(-32767, min(32767, s)))
    w = wave.open(path, 'wb')
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(rate)
    w.writeframes(bytes(data))
    w.close()


class VDP:
    def __init__(self):
        self.vram = bytearray(0x4000)
        self.reg = [0] * 8
        self.addr = 0
        self.latch = None
        self.status = 0
        self.readbuf = 0


class Coleco:
    def __init__(self, rom_path=None, bios_path=BIOS):
        self.mem = bytearray(65536)
        rom = open(rom_path or os.path.join(ROOT, 'build', 'puzzli.rom'), 'rb').read()
        self.mem[0x8000:0x8000 + len(rom)] = rom
        self.sim = Simulator(self.mem, {'SP': 0x73FF})
        self.sim.set_tracer(self)
        self.r = self.sim.registers
        if bios_path and os.path.exists(bios_path):
            self.mem[0:0x2000] = open(bios_path, 'rb').read()
            self.r[24] = 0                              # démarrage par le BIOS
        else:
            self.mem[0x0066:0x0069] = bytes([0xC3, 0x21, 0x80])     # NMI -> $8021
            self.r[24] = self.mem[0x800A] | (self.mem[0x800B] << 8)
        self.sn = SN76489()
        self.sound_frames = []
        self.nmi_frames = 0
        self.lost_nmi = 0                   # trames sans NMI : état du VDP pas lu
        self.vdp = VDP()
        self.next_vb = VBLANK_LINE * LINE_T
        self.nmi_pending = False
        self.in_nmi = False
        self.nmi_start = 0
        self.nmi_sp = 0
        self.nmi_latch_busy = False
        self.nmi_times = []
        self.last_access = -10 ** 9
        self.errors = []
        self.ctrl_mode = 'joy'
        self.joy = set()
        self.frame = 0
        self.vdp_accesses = 0

    # --- ports -----------------------------------------------------------------
    def t(self):
        return self.r[25]

    def active(self, t):
        return (self.vdp.reg[1] & 0x40) and (t % FRAME_T) // LINE_T < VBLANK_LINE

    def access(self, what):
        t = self.t()
        self.vdp_accesses += 1
        if self.active(t) and t - self.last_access < MIN_GAP:
            self.error(f'accès VRAM trop rapide ({t - self.last_access} T, {what}) '
                       f'ligne {(t % FRAME_T) // LINE_T}')
        self.last_access = t

    def error(self, msg):
        pc = self.r[24]
        if len(self.errors) < 30:
            self.errors.append(f'trame {self.frame} PC ${pc:04X}{" (NMI)" if self.in_nmi else ""} : {msg}')

    def read_port(self, registers, port):
        p = port & 0xFF
        v = self.vdp
        if 0xA0 <= p < 0xC0:
            if self.in_nmi and self.nmi_latch_busy:
                self.error('la NMI lit le VDP pendant une écriture d\'adresse du programme')
            if p & 1:                                   # état
                s = v.status
                v.status &= 0x1F
                v.latch = None
                return s
            self.access('lecture')
            val = v.readbuf
            v.readbuf = v.vram[v.addr]
            v.addr = (v.addr + 1) & 0x3FFF
            v.latch = None
            return val
        if p >= 0xE0:                                   # manettes
            if p & 2:
                return 0xFF                             # manette 2
            k = self.joy
            if self.ctrl_mode == 'joy':
                b = 0xFF
                for bit, key in ((0, 'U'), (1, 'R'), (2, 'D'), (3, 'L'), (6, '1')):
                    if key in k:
                        b &= ~(1 << bit)
                return b & 0xFF
            b = 0xFF
            if '2' in k:
                b &= ~0x40
            for key in k:
                if key.startswith('K'):
                    b = (b & 0xF0) | KEYPAD_RAW[int(key[1:])]
            return b
        return 0xFF

    def write_port(self, registers, port, value, offset=0):
        p = port & 0xFF
        v = self.vdp
        if p >= 0xE0:
            self.sn.write(value)
        elif 0x80 <= p < 0xA0:
            self.ctrl_mode = 'keypad'
        elif 0xC0 <= p < 0xE0:
            self.ctrl_mode = 'joy'
        elif 0xA0 <= p < 0xC0:
            if self.in_nmi and self.nmi_latch_busy:
                self.error('la NMI écrit au VDP pendant une écriture d\'adresse du programme')
            if p & 1:                                   # contrôle
                if v.latch is None:
                    v.latch = value
                    return
                lo, v.latch = v.latch, None
                if value & 0x80:
                    old = v.reg[1]
                    v.reg[value & 7] = lo
                    if (value & 7) == 1 and (lo & 0x20) and not (old & 0x20) and (v.status & 0x80):
                        self.nmi_pending = True         # NMI validée avec l'indicateur levé
                else:
                    v.addr = ((value & 0x3F) << 8) | lo
                    if not (value & 0x40):
                        self.access('adresse (lecture)')
                        v.readbuf = v.vram[v.addr]
                        v.addr = (v.addr + 1) & 0x3FFF
                return
            self.access('écriture')
            v.vram[v.addr] = value
            v.readbuf = value
            v.addr = (v.addr + 1) & 0x3FFF
            v.latch = None

    # --- exécution --------------------------------------------------------------
    def nmi(self):
        r = self.r
        self.nmi_latch_busy = self.vdp.latch is not None
        self.in_nmi = True
        self.nmi_start = r[25]
        pc = r[24]
        sp = (r[12] - 2) & 0xFFFF
        r[12] = sp
        self.mem[sp] = pc & 0xFF
        self.mem[sp + 1] = pc >> 8
        self.nmi_sp = sp
        r[24] = 0x66
        r[25] += 11
        self.nmi_frames += 1

    def vblank_flag(self):
        """Début du retour de trame : le VDP lève F. La NMI de la ColecoVision
        est déclenchée par un FRONT de la ligne INT (= F et IE) : si F n'a pas
        été effacé (état non lu) depuis la trame précédente, la ligne est déjà
        basse et il n'y a pas de nouvelle NMI, comme sur la vraie console."""
        was = self.vdp.status & 0x80
        self.vdp.status |= 0x80
        if self.vdp.reg[1] & 0x20:
            if was:
                self.lost_nmi += 1
            else:
                self.nmi_pending = True

    def run_frames(self, n, keys=None, shots=(), on_frame=None, sp_watch=None):
        """sp_watch : liste [v] qui reçoit le SP le plus bas atteint."""
        opcodes = self.sim.opcodes
        mem = self.mem
        r = self.r
        end_frame = self.frame + n
        while self.frame < end_frame:
            pc = r[24]
            if sp_watch is not None and 0x7000 <= r[12] < sp_watch[0]:
                sp_watch[0] = r[12]
            if self.in_nmi and ((mem[pc] == 0xED and mem[pc + 1] == 0x45)      # RETN
                                or (mem[pc] == 0xC9 and r[12] == self.nmi_sp)):  # RET
                opcodes[mem[pc]]()
                self.in_nmi = False
                self.nmi_times.append(r[25] - self.nmi_start)
            else:
                opcodes[mem[pc]]()
            if r[25] >= self.next_vb:
                self.next_vb += FRAME_T
                self.frame += 1
                self.sound_frames.append(self.sn.snapshot())
                self.vblank_flag()
                if keys is not None:
                    self.joy = keys(self.frame)
                if self.frame in shots:
                    self.screenshot(os.path.join(ROOT, 'build', f'sim_{self.frame:04d}.png'))
                if on_frame:
                    on_frame(self)
            if self.nmi_pending and not self.in_nmi:
                self.nmi_pending = False
                self.nmi()

    # --- image -----------------------------------------------------------------
    def render(self):
        v = self.vdp
        vr = v.vram
        name = (v.reg[2] & 0x0F) * 0x400
        pat = (v.reg[4] & 0x04) * 0x800
        col = (v.reg[3] & 0x80) * 0x40
        sat = (v.reg[5] & 0x7F) * 0x80
        spat = (v.reg[6] & 0x07) * 0x800
        img = Image.new('RGB', (256, 192), tms.PALETTE[v.reg[7] & 15])
        px = img.load()
        if not (v.reg[1] & 0x40):
            return img
        back = v.reg[7] & 15
        # mode graphique 2 : R3 bits 0-6 et R4 bits 0-1 masquent les adresses
        # (R3 = $9F : une seule table de couleurs pour les 3 tiers)
        cmask = ((v.reg[3] & 0x7F) << 6) | 0x3F
        pmask = ((v.reg[4] & 0x03) << 11) | 0x7FF
        for r in range(24):
            for c in range(32):
                t = vr[name + r * 32 + c] + (r // 8) * 256
                for y in range(8):
                    p = vr[pat + ((t * 8 + y) & pmask)]
                    cc = vr[col + ((t * 8 + y) & cmask)]
                    fg, bg = cc >> 4, cc & 15
                    for x in range(8):
                        k = fg if p & (0x80 >> x) else bg
                        px[c * 8 + x, r * 8 + y] = tms.PALETTE[k or back]
        size = 16 if v.reg[1] & 2 else 8
        per_line = [0] * 192
        drawn = [[False] * 256 for _ in range(192)]
        for s in range(32):
            y, x, p, c = vr[sat + s * 4:sat + s * 4 + 4]
            if y == 0xD0:
                break
            y = y + 1 if y < 0xE1 else y - 255
            if c & 0x80:
                x -= 32
            if size == 16:
                p &= 0xFC
            for dy in range(size):
                yy = y + dy
                if not 0 <= yy < 192:
                    continue
                per_line[yy] += 1
                if per_line[yy] > 4:
                    continue
                for dx in range(size):
                    xx = x + dx
                    if not 0 <= xx < 256 or drawn[yy][xx]:
                        continue
                    b = vr[spat + p * 8 + (dx // 8) * 16 + dy]
                    if b & (0x80 >> (dx % 8)) and (c & 15):
                        px[xx, yy] = tms.PALETTE[c & 15]
                        drawn[yy][xx] = True
        return img

    def screenshot(self, path, scale=2):
        self.render().resize((256 * scale, 192 * scale), Image.NEAREST).save(path)


def parse_keys(script):
    ev = []
    for tok in script.split():
        f, _, k = tok.partition(':')
        keys = set()
        i = 0
        while i < len(k):
            if k[i] == 'K':
                keys.add(k[i:i + 2])
                i += 2
            else:
                keys.add(k[i])
                i += 1
        ev.append((int(f), keys))
    ev.sort(key=lambda e: e[0])

    def keys_at(frame):
        cur = set()
        for f, k in ev:
            if f <= frame:
                cur = k
        return cur
    return keys_at


def main():
    args = sys.argv[1:]
    n = 300
    shots = set()
    keys = None
    rom = None
    wav = None
    i = 0
    while i < len(args):
        if args[i] == '--wav':
            wav = args[i + 1]
            i += 2
        elif not args[i].startswith('-') and not args[i].isdigit():
            rom = args[i]
            i += 1
        elif args[i] == '--shot':
            shots = {int(x) for x in args[i + 1].split(',')}
            i += 2
        elif args[i] == '--keys':
            keys = parse_keys(args[i + 1])
            i += 2
        else:
            n = int(args[i])
            i += 1
    cv = Coleco(rom)
    cv.run_frames(n, keys, shots)
    if wav:
        write_wav(wav, cv.sound_frames)
    t = cv.nmi_times
    print(f'{cv.frame} trames, {len(t)} NMI (max {max(t) if t else 0} T, '
          f'budget du retour de trame {(LINES - VBLANK_LINE) * LINE_T} T), '
          f'{cv.vdp_accesses} accès VDP, {cv.sn.writes} écritures son')
    print('ERREURS VDP :' if cv.errors else 'accès VDP : aucune erreur')
    for e in cv.errors:
        print(' ', e)
    return cv


if __name__ == '__main__':
    main()
