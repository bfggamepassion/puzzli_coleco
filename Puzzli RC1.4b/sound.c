/* sound.c : pilote du SN76489, appelé par la NMI à chaque trame.
 *
 * Musique : 3 voix lues dans music.c (générées par tools/music.py)
 *   voix 0 = mélodie (canal 0), voix 1 = basse (canal 1),
 *   voix 2 = percussions (canal de bruit).
 * Bruitages : canal 2 et/ou canal de bruit ; tant qu'un bruitage joue,
 *   il est prioritaire sur la musique dans les canaux qu'il utilise.
 *
 * Le programme principal ne touche jamais aux variables du pilote : il
 * dépose une demande (sfx_req, music_cmd) que la NMI prend en compte.
 */
#include "hw.h"

__sfr __at 0xFF sn_port;

extern const unsigned note_period[];

/* --- bruitages ---------------------------------------------------------------
 * 1er octet : canaux utilisés (1 = tonalité, canal 2 ; 2 = bruit).
 * Puis des pas de 4 octets [ctl, a, b, durée] :
 *   ctl : $80 = fin, $40 = pas de bruit, $20 = silence, bits 0-3 = atténuation
 *   tonalité : a = période (bits 0-7), b = période (bits 8-9)
 *   bruit    : a = registre de bruit (bit 2 = blanc, bits 0-1 = vitesse)
 * Ce sont les sons d'origine (format OS7 du BIOS) retranscrits.
 */
#define T(per, att, len)  (att), ((per) & 0xFF), ((unsigned)(per) / 256), (len)
#define N(ctl, att, len)  0x40 | (att), (ctl), 0, (len)
#define R(len)            0x20, 0, 0, (len)
#define END               0x80

static const byte sfx_put[] = { 1,
    T(0x110, 0, 1), T(0x1CB, 0, 1), T(0x1AC, 0, 1), T(0x14E, 1, 1), END };

static const byte sfx_warning[] = { 2,     /* bourdonnement : 20 trames */
    N(2, 0, 3), N(1, 0, 5), R(7), N(2, 0, 3), N(1, 0, 2), END };

static const byte sfx_combo[] = { 1,
    T(0x140, 0, 1), T(0x12E, 0, 1), T(0x11D, 0, 1), T(0x10D, 0, 1),
    T(0x0FE, 0, 1), END };

static const byte sfx_level[] = { 1,
    T(0x17D, 0, 8), R(1), T(0x17D, 0, 8), R(1), T(0x17D, 0, 8), R(1),
    T(0x11D, 0, 8), R(1), R(10),
    T(0x17D, 0, 8), R(1), T(0x11D, 0, 8), R(1), END };

static const byte sfx_switch[] = { 1,
    T(0x153, 0, 4), R(1), T(0x0AA, 0, 4), END };

static const byte sfx_gameover[] = { 1,
    T(0x0FE, 0, 8), R(1), T(0x10D, 0, 8), R(1), T(0x11D, 0, 8), R(1),
    T(0x12E, 0, 8), R(1), T(0x140, 0, 8), R(1), T(0x153, 0, 8), R(1),
    T(0x167, 0, 8), R(1), T(0x17D, 0, 8), R(1), T(0x194, 0, 15), END };

static const byte *const sfx_table[6] = {
    sfx_put, sfx_warning, sfx_combo, sfx_level, sfx_switch, sfx_gameover
};

/* --- instruments de la musique ----------------------------------------------- */
/* voix tonales (atténuation de départ, trames par palier, atténuation
 * plancher) : voir les appels de TONE_VOICE dans sound_update.
 * percussions 1-3 (k, s, h) : registre de bruit, atténuation, palier par trame */
static const byte drum_ctl[3]  = { 0x06, 0x05, 0x04 };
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

/* ce qui a été écrit dans le SN76489 */
static unsigned out_per0, out_per1, out_per2;
static byte out_att0, out_att1, out_att2, out_att3;
static byte out_noise;

void sound_init(void)
{
    out_att0 = out_att1 = out_att2 = out_att3 = 15;     /* le crt0 a tout coupé */
    out_noise = 0xFF;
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
 * fonctions et les tableaux indexés, et ce code tourne dans la NMI. */

/* écrit une voie tonale si elle a changé (CH constant) */
#define SET_TONE(CH, PER, ATT, OPER, OATT) \
    if ((ATT) != 15 && (PER) != OPER) { \
        OPER = (PER); \
        sn_port = 0x80 | ((CH) << 5) | ((byte)(PER) & 0x0F); \
        sn_port = (byte)((PER) >> 4); \
    } \
    if ((ATT) != OATT) { \
        OATT = (ATT); \
        sn_port = 0x90 | ((CH) << 5) | (ATT); \
    }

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
#define TONE_OUT(V, CH, OPER, OATT) \
    if (on && V.note && V.wait) { per = note_period[V.note - 1]; att = V.att; } \
    else { per = OPER; att = 15; } \
    SET_TONE(CH, per, att, OPER, OATT)

void sound_update(void)
{
    byte att, hit, on, d;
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
    hit = 0;
    on = music_playing && !music_paused;
    if (on) {
        TONE_VOICE(mel, 2, 6, 6)
        TONE_VOICE(bass, 3, 4, 9)
        if (drum.wait == 0) {
            NEXT_EVENT(drum)
            if ((d = drum.note) != 0) { drum.att = drum_att[d - 1]; hit = 1; }
        } else if ((d = drum.note) != 0) {
            att = drum.att + drum_step[d - 1];
            drum.att = att > 15 ? 15 : att;
        }
        drum.wait--;
    }

    /* --- sorties --- */
    on = on && music_enabled;
    TONE_OUT(mel, 0, out_per0, out_att0)
    TONE_OUT(bass, 1, out_per1, out_att1)

    att = 15;
    per = out_per2;
    if (sfx_ptr && (sfx_mask & 1) && (sfx_ctl & 0x60) == 0) {
        per = sfx_a | ((unsigned)sfx_b << 8);
        att = sfx_ctl & 15;
    }
    SET_TONE(2, per, att, out_per2, out_att2)

    att = 15;
    d = out_noise;
    if (sfx_ptr && (sfx_mask & 2)) {
        if ((sfx_ctl & 0x60) == 0x40) { d = sfx_a; att = sfx_ctl & 15; }
        hit = 0;
    } else if (on && drum.note) {
        d = drum_ctl[drum.note - 1];
        att = drum.att;
    }
    if (att != 15 && (d != out_noise || hit)) {
        out_noise = d;
        sn_port = 0xE0 | d;
    }
    if (att != out_att3) {
        out_att3 = att;
        sn_port = 0xF0 | att;
    }
}
