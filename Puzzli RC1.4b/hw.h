/* hw.h : matériel de la ColecoVision (crt0.s, vdp.s, sound.c) */
#ifndef HW_H
#define HW_H

typedef unsigned char byte;

/* --- tables du VDP (mode graphique 2) --- */
#define PATTERNS   0x0000
#define NAMES      0x1800
#define SPRITES    0x1B00
#define COLORS     0x2000
#define SPRITE_PAT 0x3800

/* --- manette (crt0.s, lue par la NMI à chaque trame) --- */
#define UP     1
#define RIGHT  2
#define DOWN   4
#define LEFT   8
#define FIRE2  64
#define FIRE1  128
#define KEY_NONE 0xFF

extern volatile byte frame_count;   /* +1 à chaque NMI */
extern volatile byte joypad_1;
extern volatile byte keypad_1;

/* --- vdp.s --- */
void vdp_reg(byte reg, byte val);
void vdp_write(const void *src, unsigned dst, unsigned n);
void vdp_fill(byte v, unsigned dst, unsigned n);
const byte *vdp_rle(const byte *src, unsigned dst);
void vdp_put(byte x, byte y, byte c);
void vdp_print(byte x, byte y, const char *s);
void vdp_rect(const byte *src, byte x, byte y, byte w, byte h);
void vdp_fillrect(byte c, byte x, byte y, byte w, byte h);

/* copie de l'aire de jeu (colonnes 3-20), envoyée par main.c:flush() */
void sh_rect(const byte *src, byte x, byte y, byte w, byte h);
void sh_fill(byte c, byte x, byte y, byte w, byte h);

/* --- sound.c --- */
#define SFX_PUT      1   /* poisson lâché */
#define SFX_WARNING  2   /* la ligne de flottaison descend */
#define SFX_COMBO    3   /* poissons qui sortent de l'eau */
#define SFX_LEVEL    4   /* niveau terminé */
#define SFX_SWITCH   5   /* échange des poissons */
#define SFX_GAMEOVER 6

extern byte music_enabled;           /* option du menu */
extern volatile byte music_paused;   /* pause du jeu : la musique attend */
extern const byte *const song_main[3];
extern const byte *const jingle_level[3];   /* fanfare de fin de niveau */

void sound_init(void);
void sfx_play(byte id);
void music_play(const byte *const *song);
void music_stop(void);
void sound_update(void);             /* appelé par la NMI */

#endif
