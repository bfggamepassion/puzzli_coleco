/* hw.h : matériel de l'Amstrad CPC 6128 (crt0.s, video.s, sound.c)
 *
 * Carte mémoire :
 *   #0040-#01FF  pile
 *   #0200-#0BFF  démarrage, interruption, copies depuis les banques
 *   #0C00        table des noms en cours de chargement (768 octets)
 *   #1000-#1FFF  les 256 tuiles de l'écran affiché (16 octets chacune)
 *   #2000-#6FFF  programme et niveaux
 *   #7000-#7FFF  variables
 *   #8000, #C000 les deux écrans (double tampon)
 *   banque 4     écran du logo ; banque 5 : tuiles et tables des noms
 */
#ifndef HW_H
#define HW_H

typedef unsigned char byte;

/* --- contenu de la banque 5 (mêmes valeurs que tools/convert.py) --- */
#define D_GAME          0x0000
#define D_MENU          0x1000
#define D_SPLASH        0x2000
#define D_MENU_NAMES    0x3000
#define D_SPLASH_NAMES  0x3300
#define D_DIGITS_A      0x3600      /* chiffres noirs sur bleu clair */
#define D_DIGITS_B      0x36A0      /* chiffres bleus sur noir */

#define BANK4   0xC4
#define BANK5   0xC5
#define BANKED  0x4000              /* fenêtre des banques */
#define TILES   0x1000
#define NAMEBUF 0x0C00

/* --- commandes (crt0.s, lues à chaque trame) --- */
#define UP     1
#define RIGHT  2
#define DOWN   4
#define LEFT   8
#define FIRE2  64
#define FIRE1  128
#define KEY_NONE 0xFF

extern volatile byte frame_count;   /* +1 à chaque retour de trame (50 Hz) */
extern volatile byte joypad_1;
extern volatile byte keypad_1;

/* --- crt0.s --- */
void bank_copy(byte bank, unsigned src, unsigned dst, unsigned len);

/* --- video.s : la table des noms (32 x 24) et l'affichage --- */
void put(byte x, byte y, byte c);
void fill(byte x, byte y, byte w, byte h, byte c);
void rect(const byte *src, byte x, byte y, byte w, byte h);
void map_load(const byte *src);             /* 768 cases */
void map_dirty(byte first, byte count);     /* redessiner ces tuiles */
void map_dirty_all(void);
void show(void);                /* dessine le tampon caché et le montre */
unsigned back_screen(void);     /* adresse du tampon caché */
void flip(void);                /* au retour de trame, montre le tampon caché */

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
extern byte ay_regs[11];             /* registres 0-10 de l'AY, envoyés par l'interruption */

void sound_init(void);
void sfx_play(byte id);
void music_play(const byte *const *song);
void music_stop(void);
void sound_update(void);

#endif
