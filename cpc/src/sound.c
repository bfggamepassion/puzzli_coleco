/* sound.c : pilote de l'AY-3-8912, appelé à chaque trame par l'interruption.
 *
 * Portage du pilote SN76489 de la version ColecoVision.
 * Musique : 3 voix lues dans music.c (générées par tools/build.py)
 *   voix 0 = mélodie (canal A), voix 1 = basse (canal B),
 *   voix 2 = percussions (bruit, sur le canal C).
 * Bruitages : canal C (tonalité ou bruit), prioritaires sur les percussions.
 *
 * Le pilote remplit ay_regs ; l'interruption envoie ce qui a changé.
 * Le programme principal dépose une demande (sfx_req, music_cmd).
 */
#include "hw.h"

extern const unsigned note_period[];

byte ay_regs[11];

/* --- bruitages ---------------------------------------------------------------
 * 1er octet : 1 = tonalité, 2 = bruit.
 * Puis des pas de 4 octets [ctl, a, b, durée en trames] :
 *   ctl : $80 = fin, $40 = pas de bruit, $20 = silence, bits 0-3 = atténuation
 *   tonalité : a = période AY (bits 0-7), b = période (bits 8-11)
 *   bruit    : a = période de bruit (0-31)
 * Les périodes d'origine sont celles du SN76489 (3,58 MHz / 32) : x 0,5587.
 */
#define AYP(p)            ((unsigned)(((p) * 5587L + 5000L) / 10000L))
#define T(per, att, len)  (att), (AYP(per) & 0xFF), (AYP(per) / 256), (len)
#define N(per, att, len)  0x40 | (att), (per), 0, (len)
#define R(len)            0x20, 0, 0, (len)
#define END               0x80

static const byte sfx_put[] = { 1,
    T(0x110, 0, 1), T(0x1CB, 0, 1), T(0x1AC, 0, 1), T(0x14E, 1, 1), END };

static const byte sfx_warning[] = { 2,     /* bourdonnement */
    N(31, 0, 3), N(18, 0, 4), R(6), N(31, 0, 3), N(18, 0, 2), END };

static const byte sfx_combo[] = { 1,
    T(0x140, 0, 1), T(0x12E, 0, 1), T(0x11D, 0, 1), T(0x10D, 0, 1),
    T(0x0FE, 0, 1), END };

static const byte sfx_level[] = { 1,
    T(0x17D, 0, 7), R(1), T(0x17D, 0, 7), R(1), T(0x17D, 0, 7), R(1),
    T(0x11D, 0, 7), R(1), R(8),
    T(0x17D, 0, 7), R(1), T(0x11D, 0, 7), R(1), END };

static const byte sfx_switch[] = { 1,
    T(0x153, 0, 3), R(1), T(0x0AA, 0, 3), END };

static const byte sfx_gameover[] = { 1,
    T(0x0FE, 0, 7), R(1), T(0x10D, 0, 7), R(1), T(0x11D, 0, 7), R(1),
    T(0x12E, 0, 7), R(1), T(0x140, 0, 7), R(1), T(0x153, 0, 7), R(1),
    T(0x167, 0, 7), R(1), T(0x17D, 0, 7), R(1), T(0x194, 0, 12), END };

static const byte *const sfx_table[6] = {
    sfx_put, sfx_warning, sfx_combo, sfx_level, sfx_switch, sfx_gameover
};

/* atténuation (pas de 2 dB, 15 = muet) -> volume AY (pas de 3 dB) */
static const byte volume[16] = {
    15, 14, 13, 13, 12, 11, 11, 10, 9, 9, 8, 7, 7, 6, 5, 0
};

/* percussions 1-3 (k, s, h) : période de bruit, atténuation, palier par trame */
static const byte drum_per[3]  = { 31, 18, 6 };
static const byte drum_att[3]  = { 3, 3, 8 };
static const byte drum_step[3] = { 3, 2, 4 };

/* --- état ------------------------------------------------------------------ */
byte music_enabled;
volatile byte music_paused;

static volatile byte sfx_req;
static volatile byte music_cmd;          /* 1 = jouer music_next, 2 = arrêter */
static const byte *const *music_next;

typedef struct {
    const byte *ptr;
    const byte *start;
    byte wait;          /* trames restantes de la note */
    byte note;
    byte att;
    byte tick;
} voice_t;

static byte music_playing;
static voice_t mel, bass, drum;

static const byte *sfx_ptr;
static byte sfx_mask;
static byte sfx_wait;
static byte sfx_ctl, sfx_a, sfx_b;

void sound_init(void)
{
    ay_regs[7] = 0x3F;
    music_enabled = 1;
}

void sfx_play(byte id) { sfx_req = id; }

void music_play(const byte *const *song)
{
    music_cmd = 0;
    music_next = song;
    music_cmd = 1;
}

void music_stop(void) { music_cmd = 2; }

/* Les étapes ci-dessous sont des macros : SDCC 3.0 compile mal les appels de
 * fonctions et les tableaux indexés, et ce code tourne sous interruption. */

/* lit l'événement suivant d'une voix ($FF : reboucler, $FE : fin, silence) */
#define NEXT_EVENT(V) \
    p = V.ptr; \
    if (*p == 0xFF) p = V.start; \
    if (*p == 0xFE) { V.note = 0; V.wait = 255; } \
    else { V.note = p[0]; V.wait = p[1]; V.ptr = p + 2; } \
    V.tick = 0;

/* voix tonale : enveloppe qui décroît d'un cran toutes les RATE trames */
#define TONE_VOICE(V, ATT0, RATE, FLOOR) \
    if (V.wait == 0) { NEXT_EVENT(V) V.att = (ATT0); } \
    else if (++V.tick == (RATE)) { V.tick = 0; if (V.att < (FLOOR)) V.att++; } \
    V.wait--;

/* sortie d'une voix tonale ; dernière trame d'une note : silence */
#define TONE_OUT(V, CH) \
    if (on && V.note && V.wait) { \
        per = note_period[V.note - 1]; \
        ay_regs[(CH) * 2] = (byte)per; \
        ay_regs[(CH) * 2 + 1] = (byte)(per >> 8); \
        ay_regs[8 + (CH)] = volume[V.att]; \
        mixer &= ~(1 << (CH)); \
    } else ay_regs[8 + (CH)] = 0;

void sound_update(void)
{
    byte att, on, d, mixer;
    const byte *p;
    unsigned per;

    /* --- demandes du programme --- */
    if (music_cmd == 1) {
        mel.ptr = mel.start = music_next[0];
        bass.ptr = bass.start = music_next[1];
        drum.ptr = drum.start = music_next[2];
        mel.wait = bass.wait = drum.wait = 0;
        music_playing = 1;
        music_cmd = 0;
    } else if (music_cmd == 2) {
        music_playing = 0;
        music_cmd = 0;
    }
    if (sfx_req) {
        p = sfx_table[sfx_req - 1];
        sfx_mask = *p;
        sfx_ptr = p + 1;
        sfx_wait = 0;
        sfx_req = 0;
    }

    /* --- bruitage --- */
    if (sfx_ptr) {
        if (sfx_wait == 0) {
            p = sfx_ptr;
            if (*p == END) {
                sfx_ptr = 0;
            } else {
                sfx_ctl = p[0];
                sfx_a = p[1];
                sfx_b = p[2];
                sfx_wait = p[3];
                sfx_ptr = p + 4;
            }
        }
        if (sfx_ptr) sfx_wait--;
    }

    /* --- musique --- */
    on = music_playing && !music_paused;
    if (on) {
        TONE_VOICE(mel, 2, 5, 6)
        TONE_VOICE(bass, 3, 3, 9)
        if (drum.wait == 0) {
            NEXT_EVENT(drum)
            if ((d = drum.note) != 0) drum.att = drum_att[d - 1];
        } else if ((d = drum.note) != 0) {
            att = drum.att + drum_step[d - 1];
            drum.att = att > 15 ? 15 : att;
        }
        drum.wait--;
    }

    /* --- sorties --- */
    on = on && music_enabled;
    mixer = 0x3F;
    TONE_OUT(mel, 0)
    TONE_OUT(bass, 1)

    ay_regs[10] = 0;
    if (sfx_ptr) {
        if ((sfx_ctl & 0x60) == 0) {
            if (sfx_mask & 1) {
                ay_regs[4] = sfx_a;
                ay_regs[5] = sfx_b;
                ay_regs[10] = volume[sfx_ctl & 15];
                mixer &= ~0x04;
            }
        } else if ((sfx_ctl & 0x60) == 0x40) {
            ay_regs[6] = sfx_a;
            ay_regs[10] = volume[sfx_ctl & 15];
            mixer &= ~0x20;
        }
    } else if (on && drum.note) {
        ay_regs[6] = drum_per[drum.note - 1];
        ay_regs[10] = volume[drum.att];
        mixer &= ~0x20;
    }
    ay_regs[7] = mixer;
}
