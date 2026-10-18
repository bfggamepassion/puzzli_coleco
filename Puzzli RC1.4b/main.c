/* Puzzli pour ColecoVision
 *
 * Affichage : l'aire de jeu (colonnes 3 à 20, toute la hauteur) est dessinée
 * dans une copie en RAM de la table des noms (shadow). show() attend la
 * trame suivante et envoie au VDP les rangées modifiées, pendant le retour
 * de trame : l'image ne montre jamais un dessin à moitié fait (c'était le
 * rôle de l'ancien tampon $1C00 et de show_buffer()). Le reste de l'écran
 * (score, poisson en réserve, encadrés) est écrit directement en VRAM.
 *
 * La NMI n'est plus jamais coupée : musique, bruitages et manette tournent à
 * chaque trame (voir crt0.s et vdp.s).
 */
#include "hw.h"

#define VIDE    0
#define F1      1
#define F1_2    21     /* poisson tenu par le pêcheur (F1 + 20) */
#define F8_2    28
#define FB      9      /* bulle */
#define ERASE_3x1 11
#define ERASE_3x2 12
#define ZAP     13
#define ETOILE  102

#define CONTINUE 1

#define MAXX    32
#define MAXY    24

#define SENS1 1
#define SENS2 2

#define DIFF_NORMAL       30
#define DIFF_TRAINING     1         /* niveau de départ */
#define DIFF_END_NORMAL   (67 + 1)  /* dernier niveau + 1 */
#define DIFF_END_TRAINING 19

#define TYPE1   1
#define TYPE2   2
#define TYPE3   3

#define DTRAINING 0
#define DEASY     1
#define DNORMAL   2
#define DHARD     3

#define SPACE 24

#define OK  0
#define NOK 1

#define KEY_PAUSE 3

/* --- données (autres fichiers) ------------------------------------------- */
extern const byte charset[];
extern const byte charset_color[];
extern const byte intro[];          /* logo : couleurs */
extern const byte bitmapPatRLE[];   /* logo : motifs */
extern const byte NAMERLE[];
extern const byte PATTERNRLE[];
extern const byte COLORRLE[];
extern const byte NAMERLEmenu[];
extern const byte PATTERNRLEmenu[];
extern const byte COLORRLEmenu[];

extern const char txt_menu1[];
extern const char txt_menu2[];
extern const char txt_menu3[];
extern const char txt_menu4[];
extern const char txt_menu5[];
extern const char txt_menu6[];
extern const char txt_menu7[];
extern const char txt_menu8[];
extern const char txt_music_on[];
extern const char txt_music_off[];
extern const char txt_congrat[];
extern const char txt_gameover[];
extern const char txt_finalscore[];
extern const char txt_continue[];
extern const char txt_tryscore[];

extern const byte *const training_maps[];
extern const byte *const normal_maps[];

/* --- dessins --------------------------------------------------------------- */
/* objets de 3 x 2 cases : poissons, bulle, effacement, éclair */
static const byte frm[19][6] = {
    {2,2+8,2+16,2+1,2+1+8,2+1+16},              /* F1 */
    {4,4+8,4+16,4+1,4+1+8,4+1+16},
    {122,122+8,122+16,122+1,122+1+8,122+1+16},
    {96,96+8,96+16,96+1,96+1+8,96+1+16},
    {180,180+8,180+16,180+1,180+1+8,180+1+16},
    {0,8,16,1,9,17},
    {6,6+8,6+16,6+1,6+1+8,6+1+16},
    {156,156+8,156+16,156+1,156+1+8,156+1+16},  /* F8 */
    {128,128+8,128+16,128+1,128+1+8,128+1+16},  /* FB */
    {204,204,204,204,204,204},                  /* ERASE_3x2 */
    {152,152+8,152+16,152+1,152+1+8,152+1+16},  /* F1_2 ... */
    {154,154+8,154+16,154+1,154+1+8,154+1+16},
    {176,176+8,176+16,176+1,176+1+8,176+1+16},
    {178,178+8,178+16,178+1,178+1+8,178+1+16},
    {182,182+8,182+16,182+1,182+1+8,182+1+16},
    {126,126+8,126+16,126+1,126+1+8,126+1+16},
    {124,124+8,124+16,124+1,124+1+8,124+1+16},
    {158,158+8,158+16,158+1,158+1+8,158+1+16},  /* ... F8_2 */
    {27,27,27,27,27,27}                         /* ZAP */
};

/* le pêcheur et sa barque : 6 x 5 cases */
static const byte perso[5][30] = {
    {204,204,204,204,204,204,
     204,204,204,204,204,204,
     204,204,204,204,204,204,
     204,204,204,204,204,204,
     204,204,204,204,204,204},
    {204,204,204, 99,107,115,
     204,204,204,100,108,116,
     204,204,204,101,109,117,
     204,204,204,239,247,255,
      98,106,106,106,106,114},
    {204,204, 99,107,115,204,
     204,204,100,108,116,204,
     204,204,101,109,117,204,
     204,204,239,247,255,204,
      98,106,106,106,106,114},
    {204, 99,107,115,204,204,
     204,100,108,116,204,204,
     204,101,109,117,204,204,
     204,239,247,255,204,204,
      98,106,106,106,106,114},
    { 99,107,115,204,204,204,
     100,108,116,204,204,204,
     101,109,117,204,204,204,
     239,247,255,204,204,204,
      98,106,106,106,106,114}
};

static const byte etoile[4] = { 102, 110, 103, 111 };

/* --- état du jeu ----------------------------------------------------------- */
typedef struct
{
    byte sens;
    byte x, y;          /* position dans l'écran */
    byte oldx, oldy;    /* ancienne position */
    byte col;           /* colonne dans la grille */
    byte oldcol;
    byte flotaison;     /* ligne de flottaison (le joueur est au-dessus) */
    byte current_fish;  /* poisson dans les mains */
    byte stock_fish;    /* poisson en réserve */
    byte vitflot;       /* lancers avant que la flottaison descende */
    byte compteurlance;
    byte tombe_auto;    /* trames par palier avant le lâcher automatique */
    byte level;
    byte next_level;
    byte combo;
} player_fisher;

player_fisher player;            /* globales : visibles dans la carte pour les tests */
unsigned plyscore;

byte laMer_poisson[6][9];
static byte laMer_work[6][9];

static byte toucheRelachee;
static byte renderLaMer;
static byte renderPlayer;
static byte renderplyscore;
static byte renderMovePlayerLeft;
static byte renderMovePlayerRight;
static byte renderBaisseFlotaison;
static byte renderSwitch;
static byte renderFond;
static byte renderPutFish;

static byte vague;
byte gameOver;

static byte difficulte;
static byte startLevel;
byte endLevel;
static byte config;

static byte timer1;
static byte timer2;
static byte flag1;

static unsigned rnd_seed;
static char numbuf[6];

/* --- copie de l'aire de jeu ------------------------------------------------- */
#define SH_X0 3
#define SH_W  18
byte shadow[MAXY * SH_W];
byte dirty[MAXY];

/* envoie au VDP les rangées modifiées */
static void flush(void)
{
    byte y;
    for (y = 0; y < MAXY; y++)
        if (dirty[y]) {
            dirty[y] = 0;
            vdp_write(&shadow[y * SH_W], NAMES + (y << 5) + SH_X0, SH_W);
        }
}

static void wait_frame(void)
{
    byte f = frame_count;
    while (frame_count == f) ;
}

/* ancien delay(n) : attendre sans rien montrer de nouveau */
static void sleep(byte n)
{
    while (n--) wait_frame();
}

/* ancien show_buffer() : montrer ce qui a été dessiné, au retour de trame */
static void show(void)
{
    wait_frame();
    flush();
}

static void put(byte x, byte y, byte c)
{
    if (y >= MAXY) return;
    if (x >= SH_X0 && x < SH_X0 + SH_W) {
        shadow[y * SH_W + x - SH_X0] = c;
        dirty[y] = 1;
    } else vdp_put(x, y, c);
}

/* rectangle de cases identiques : la partie des colonnes 3-20 va dans la
 * copie, le reste directement en VRAM */
static void fill(byte x, byte y, byte w, byte h, byte c)
{
    byte x1, a, b;
    if (y >= MAXY || !w || !h) return;
    if (y + h > MAXY) h = MAXY - y;
    x1 = x + w;
    if (x < SH_X0) vdp_fillrect(c, x, y, (x1 < SH_X0 ? x1 : SH_X0) - x, h);
    a = x < SH_X0 ? SH_X0 : x;
    b = x1 > SH_X0 + SH_W ? SH_X0 + SH_W : x1;
    if (a < b) sh_fill(c, a, y, b - a, h);
    if (x1 > SH_X0 + SH_W) {
        a = x > SH_X0 + SH_W ? x : SH_X0 + SH_W;
        vdp_fillrect(c, a, y, x1 - a, h);
    }
}

static void rect(const byte *src, byte x, byte y, byte w, byte h)
{
    byte i, j;
    if (y + h > MAXY) return;
    if (x >= SH_X0 && x + w <= SH_X0 + SH_W) sh_rect(src, x, y, w, h);
    else if (x >= SH_X0 + SH_W || x + w <= SH_X0) vdp_rect(src, x, y, w, h);
    else
        for (j = 0; j < h; j++)
            for (i = 0; i < w; i++) put(x + i, y + j, *src++);
}

static void print_at(byte x, byte y, const char *s)
{
    while (*s) put(x++, y, *s++);
}

static void center_string(byte y, const char *s)
{
    byte n = 0;
    while (s[n]) n++;
    print_at((MAXX - n) >> 1, y, s);
}

/* nombre sur 5 chiffres (comme str() de getput) */
static char *str(unsigned v)
{
    static const unsigned pow10[4] = { 10000, 1000, 100, 10 };
    byte i, d;
    for (i = 0; i < 4; i++) {
        d = '0';
        while (v >= pow10[i]) { v -= pow10[i]; d++; }
        numbuf[i] = d;
    }
    numbuf[4] = '0' + (byte)v;
    numbuf[5] = 0;
    return numbuf;
}

static byte rand8(void)
{
    rnd_seed ^= rnd_seed << 7;
    rnd_seed ^= rnd_seed >> 9;
    rnd_seed ^= rnd_seed << 8;
    return (byte)rnd_seed;
}

/* --- VDP ---------------------------------------------------------------------- */
static void screen_off(void) { vdp_reg(1, 0xA2); }   /* 16 Ko, NMI, sprites 16x16 */
static void screen_on(void)  { vdp_reg(1, 0xE2); }

/* mode graphique 2 « texte » : 256 motifs et leurs couleurs recopiés dans
 * les 3 tiers (R3 = $9F n'utilise que le premier tiers des couleurs, mais
 * certains émulateurs ignorent ce masque) */
static void load_screen(const byte *pat, const byte *col, const byte *names)
{
    screen_off();
    vdp_reg(3, 0x9F);
    vdp_rle(pat, PATTERNS);
    vdp_rle(pat, PATTERNS + 0x800);
    vdp_rle(pat, PATTERNS + 0x1000);
    vdp_rle(col, COLORS);
    vdp_rle(col, COLORS + 0x800);
    vdp_rle(col, COLORS + 0x1000);
    if (names) vdp_rle(names, NAMES);
    else vdp_fill(SPACE, NAMES, 768);
}

/* image bitmap (logo) : 6 Ko de couleurs et 6 Ko de motifs, en RLE */
static void show_picture(const byte *colors, const byte *patterns)
{
    byte n, i;
    screen_off();
    vdp_reg(3, 0xFF);
    for (i = 0; i < 3; i++) {
        n = 0;
        do vdp_write(&n, NAMES + ((unsigned)i << 8) + n, 1); while (++n);
    }
    vdp_rle(colors, COLORS);
    vdp_rle(patterns, PATTERNS);
    screen_on();
}

/* attendre qu'un bouton soit relâché puis appuyé (ancien pause()) */
static void wait_button(void)
{
    while (joypad_1 & (FIRE1 | FIRE2)) wait_frame();
    while (!(joypad_1 & (FIRE1 | FIRE2))) { wait_frame(); rnd_seed += frame_count; }
}

/* couleur des chiffres 0-9, dans les 3 tiers */
static void paint_numbers(byte color)
{
    vdp_fill(color, COLORS + 48 * 8, 80);
    vdp_fill(color, COLORS + 0x800 + 48 * 8, 80);
    vdp_fill(color, COLORS + 0x1000 + 48 * 8, 80);
}

#define paint_number_bleu_fonce()         paint_numbers(0x41)
#define paint_number_bleu_clair_inverse() paint_numbers(0x15)

static void show_plyscore(void)
{
    char *s = str(player.level - startLevel + 1);
    put(29, 15, s[3]); put(30, 15, s[4]);
    put(24, 15, 232); put(25, 15, 233); put(26, 15, 232); put(27, 15, 229); put(28, 15, 230);
    print_at(25, 13, str(plyscore));
}

static void rec(byte px, byte py, byte h, byte l, byte contour, byte centre)
{
    fill(px, py, l, 1, contour);
    fill(px, py + h, l + 1, 1, contour);
    fill(px, py, 1, h, contour);
    fill(px + l, py, 1, h, contour);
    fill(px + 1, py + 1, l - 1, h - 1, centre);
}

/* --- menu ------------------------------------------------------------------- */
static const byte menu_row[9] = { 7, 10, 11, 12, 13, 15, 16, 17, 19 };

static void draw_menu(byte m)
{
    byte i;
    vdp_rle(NAMERLEmenu, NAMES);
    vdp_print(14, 7, txt_menu1);
    vdp_print(14, 10, txt_menu2);
    vdp_print(14, 11, txt_menu3);
    vdp_print(14, 12, txt_menu4);
    vdp_print(14, 13, txt_menu5);
    vdp_print(14, 15, txt_menu6);
    vdp_print(14, 16, txt_menu7);
    vdp_print(14, 17, txt_menu8);
    vdp_print(14, 19, music_enabled ? txt_music_on : txt_music_off);
    vdp_put(12, menu_row[m], 249);
    i = difficulte == DEASY ? 10 : difficulte == DNORMAL ? 11 : difficulte == DHARD ? 12 : 13;
    vdp_put(13, i, 248);
    vdp_put(13, 14 + config, 248);
}

static void render_menu(void)
{
    byte m, tr, fire, j;
    m = 0;
    tr = OK;
    fire = 1;       /* le bouton qui a fermé l'écran précédent doit être relâché */

    load_screen(PATTERNRLEmenu, COLORRLEmenu, 0);
    draw_menu(m);
    screen_on();
    music_play(song_main);

    for (;;) {
        wait_frame();
        rnd_seed++;
        j = joypad_1;
        if ((j & DOWN) && tr == OK) {
            if (m < 8) m++;
            tr = NOK;
            draw_menu(m);
        }
        if ((j & UP) && tr == OK) {
            if (m > 0) m--;
            tr = NOK;
            draw_menu(m);
        }
        if (!(j & DOWN) && !(j & UP)) tr = OK;

        if (!(j & FIRE1)) fire = 0;
        else if (!fire) {
            fire = 1;
            if (m == 0) break;
            if (m == 1) { difficulte = DEASY; startLevel = DIFF_NORMAL; endLevel = DIFF_END_NORMAL; }
            if (m == 2) { difficulte = DNORMAL; startLevel = DIFF_NORMAL; endLevel = DIFF_END_NORMAL; }
            if (m == 3) { difficulte = DHARD; startLevel = DIFF_NORMAL; endLevel = DIFF_END_NORMAL; }
            if (m == 4) { difficulte = DTRAINING; startLevel = DIFF_TRAINING; endLevel = DIFF_END_TRAINING; }
            if (m == 5) config = TYPE1;
            if (m == 6) config = TYPE2;
            if (m == 7) config = TYPE3;
            if (m == 8) music_enabled ^= 1;
            draw_menu(m);
        }
    }
    if (!rnd_seed) rnd_seed = 0xACE1;

    load_screen(charset, charset_color, 0);
    for (j = 0; j < MAXY; j++) {
        fill(SH_X0, j, SH_W, 1, SPACE);
        dirty[j] = 0;
    }
    screen_on();
}

/* --- grille ------------------------------------------------------------------- */
static byte is_last_line_full(void)
{
    byte x;
    for (x = 0; x < 6; x++)
        if (laMer_poisson[x][8] == 0) return NOK;
    return OK;
}

static byte next_fish_random(void)
{
    byte x, y, fish, index, trouve, idx, maxp, bet;
    byte tab[10];

    idx = 0;
    for (index = 0; index < 10; index++) tab[index] = 255;
    maxp = 9;
    if (difficulte == DEASY) maxp = player.flotaison + 2;
    if (difficulte == DNORMAL) maxp = player.flotaison + 4;
    if (maxp > 9) maxp = 9;

    for (x = 0; x < 6; x++)              /* on parcourt la mer */
        for (y = player.flotaison; y < maxp; y++) {
            fish = laMer_poisson[x][y];
            trouve = 0;
            for (index = 0; index < 10; index++)
                if (tab[index] == fish) trouve = 1;     /* déjà dans le panier ? */
            if (trouve == 0 && fish != 0 && fish != FB) tab[idx++] = fish;
        }

    if (idx == 0) return F1;             /* sécurité */
    if (idx == 1) return tab[0];
    do bet = rand8() & 15; while (bet >= idx);
    return tab[bet];
}

static byte check_next_level(void)
{
    byte x;
    for (x = 0; x < 6; x++)
        if (laMer_poisson[x][player.flotaison] != 0) return NOK;
    player.next_level = 1;
    return OK;
}

static void show_object(byte x, byte y, byte obj)
{
    if (obj == VIDE) fill(x, y, 3, 2, 26);
    else if (obj <= FB) rect(frm[obj - 1], x, y, 3, 2);
    else if (obj == ERASE_3x1) fill(x, y, 3, 1, 204);
    else if (obj == ERASE_3x2) rect(frm[9], x, y, 3, 2);
    else if (obj == ZAP) rect(frm[18], x, y, 3, 2);
    else if (obj >= F1_2 && obj <= F8_2) rect(frm[obj - F1_2 + 10], x, y, 3, 2);
    else if (obj == ETOILE) rect(etoile, x, y, 2, 2);
}

static void render_switch(void)
{
    show_object(25, 4, player.stock_fish + 20);
}

static void switch_fish(void)
{
    byte tmp = player.current_fish;
    player.current_fish = player.stock_fish;
    player.stock_fish = tmp;
}

/* Baisse le niveau de flottaison. Retourne NOK sur game over. */
static byte baisse_flotaison(void)
{
    byte x, y;

    if (player.flotaison >= 8) { gameOver = 1; return NOK; }
    for (x = 0; x < 6; x++)
        if (laMer_poisson[x][8] != 0) { gameOver = 1; return NOK; }

    player.flotaison++;
    player.oldy = player.y;
    player.y += 2;

    fill(3, player.oldy, 18, 7, 204);   /* efface toute la zone du joueur */
    sleep(5);

    /* on décale tout le reste vers le bas */
    for (x = 0; x < 6; x++) {
        for (y = 8; y >= player.flotaison; y--)
            laMer_poisson[x][y] = laMer_poisson[x][y - 1];
        laMer_poisson[x][player.flotaison - 1] = 0;
    }
    player.compteurlance = 0;
    return OK;
}

static void reinit_player(void)
{
    player.sens = SENS1;
    player.col = 3;
    player.oldcol = 3;
    player.flotaison = 0;
    player.x = 3 + player.col * 3;
    player.y = 0;
    player.oldx = player.x;
    player.oldy = player.y;
    player.stock_fish = next_fish_random();
    player.current_fish = next_fish_random();
    player.compteurlance = 0;
    player.next_level = 0;
    player.combo = 1;
}

static void init_player(void)
{
    player.vitflot = 7;
    player.level = startLevel;
    reinit_player();
    plyscore = 0;
}

static void render_player(byte fish)
{
    byte i, xwarn, c;
    if (player.sens == SENS1) {
        if (player.x < 15) {
            rect(perso[0], player.oldx, player.y, 6, 5);
            rect(perso[1], player.x, player.y, 6, 5);
        } else {
            rect(perso[0], 12, player.y, 6, 5);
            rect(perso[player.x - 14], 15, player.y, 6, 5);
        }
        if (fish == OK) show_object(player.x, player.y + 2, player.current_fish + 20);
    } else {
        if (player.x > 2) {
            rect(perso[0], player.oldx < 16 ? player.oldx : 15, player.y, 6, 5);
            rect(perso[4], player.x, player.y, 6, 5);
        } else {
            rect(perso[0], 12, player.y, 6, 5);
            rect(perso[player.x + 1], 3, player.y, 6, 5);
        }
        if (fish == OK) show_object(player.x + 3, player.y + 2, player.current_fish + 20);
    }

    if (player.x == 18) { player.sens = SENS2; player.x = 15; player.col = 5; }
    if (player.x == 0) { player.sens = SENS1; player.x = 3; player.col = 0; }

    xwarn = player.x;
    if (player.x < 3) xwarn = 3;
    if (player.x > 15) xwarn = 15;

    /* alerte de lâcher automatique, sur la barque */
    if (timer2 >= 2 && timer2 <= 4) {
        c = 198 + timer2;
        for (i = 0; i < 4; i++) put(xwarn + i + 1, player.y + 4, c);
    }
}

static void move_player_right(void)
{
    if (player.col < 5) {
        player.oldx = player.x;
        player.oldcol = player.col;
        player.col++;
        player.x++;
        render_player(OK);
        sleep(4);
        show();
        player.x++;
        render_player(OK);
        sleep(4);
        show();
        player.x++;
    } else renderPlayer = NOK;
}

static void move_player_left(void)
{
    if (player.col > 0) {
        player.oldx = player.x;
        player.oldcol = player.col;
        player.col--;
        player.x--;
        render_player(OK);
        sleep(4);
        show();
        player.x--;
        render_player(OK);
        sleep(4);
        show();
        player.x--;
    } else renderPlayer = NOK;
}

static void render_vague(byte move)
{
    byte x, a, b;
    a = vague ? 215 : 207;
    b = vague ? 207 : 215;
    for (x = 3; x < 21; x += 2) {
        put(x, player.y + 5, a);
        put(x + 1, player.y + 5, b);
    }
    if (move == OK) vague ^= 1;
}

static void render_laMer(byte move)
{
    byte x, y, offsetx, offsety;
    render_vague(move);
    offsetx = 3;
    for (x = 0; x < 6; x++) {
        offsety = 6 + player.flotaison * 2;
        for (y = player.flotaison; y < 9; y++) {
            show_object(offsetx, offsety, laMer_poisson[x][y]);
            offsety += 2;
        }
        offsetx += 3;
    }
    show();
}

static void render_laMerWork(void)
{
    byte x, y, offsetx, offsety;
    offsetx = 3;
    for (x = 0; x < 6; x++) {
        offsety = 6 + player.flotaison * 2;
        for (y = player.flotaison; y < 9; y++) {
            show_object(offsetx, offsety, laMer_work[x][y] ? ZAP : laMer_poisson[x][y]);
            offsety += 2;
        }
        offsetx += 3;
    }
    show();
}

static void clear_work(void)
{
    byte *w = &laMer_work[0][0];
    byte i;
    for (i = 0; i < 6 * 9; i++) *w++ = 0;
}

static void init_laMer(byte level)
{
    const byte *src;
    byte *d, i;
    player.tombe_auto = 120;
    src = level < DIFF_NORMAL ? training_maps[level - 1] : normal_maps[level - DIFF_NORMAL];
    d = &laMer_poisson[0][0];
    for (i = 0; i < 6 * 9; i++) *d++ = *src++;
    clear_work();
}

static byte retourne_laMer_work(signed char px, signed char py)
{
    if (px < 0 || px > 5 || py < 0 || py > 8) return 127;
    if (laMer_work[px][py] == 0) return 127;
    return laMer_work[px][py];
}

static byte retourne_laMer(signed char px, signed char py)
{
    if (px < 0 || px > 5 || py < 0 || py > 8) return 127;
    return laMer_poisson[px][py];
}

/* Repère ce qui sort de l'eau. Retourne OK s'il y a quelque chose. */
static byte check_laMer(void)
{
    signed char x, y, f;
    byte c, sortie, cont;

    cont = 0;
    f = player.flotaison;
    clear_work();

    /* sur la ligne de flottaison : 3 alignés, en L, ou une bulle */
    for (x = 0; x < 6; x++) {
        c = retourne_laMer(x, f);
        if (c == 0) continue;
        if (c == retourne_laMer(x + 1, f) && c == retourne_laMer(x - 1, f))
            { laMer_work[x][f] = 2; cont = 1; }
        if (c == retourne_laMer(x, f + 1) && c == retourne_laMer(x, f + 2))
            { laMer_work[x][f] = 2; cont = 1; }
        if (c == retourne_laMer(x, f + 1) && c == retourne_laMer(x + 1, f + 1))
            laMer_work[x][f] = 2;
        if (c == retourne_laMer(x, f + 1) && c == retourne_laMer(x - 1, f + 1))
            laMer_work[x][f] = 2;
        if (c == retourne_laMer(x + 1, f) && c == retourne_laMer(x, f + 1))
            laMer_work[x][f] = 2;
        if (c == retourne_laMer(x, f + 1) && c == retourne_laMer(x - 1, f))
            laMer_work[x][f] = 2;
        if (c == FB) laMer_work[x][f] = 5;
    }

    for (x = 0; x < 6; x++) {
        if (laMer_work[x][f] > 1) { laMer_work[x][f] = laMer_poisson[x][f]; cont = 1; }
        else laMer_work[x][f] = 0;
    }

    if (cont == 0) {
        clear_work();
        return NOK;
    }

    /* tout ce qui touche ce qui sort, de la même espèce, sort aussi */
    sortie = 0;
    while (sortie == 0) {
        sortie = 1;
        for (x = 0; x < 6; x++)
            for (y = f; y < 9; y++)
                if (laMer_work[x][y] == 0) {
                    c = retourne_laMer(x, y);
                    if (c == retourne_laMer_work(x + 1, y) || c == retourne_laMer_work(x - 1, y)
                        || c == retourne_laMer_work(x, y + 1) || c == retourne_laMer_work(x, y - 1)) {
                        laMer_work[x][y] = laMer_poisson[x][y];
                        sortie = 0;
                    }
                }
    }

    /* affichage du combo */
    if (player.combo > 1) {
        x = player.sens == SENS1 ? player.x : player.x + 4;
        put(x, player.y + 3, 231);
        put(x + 1, player.y + 3, '0' + player.combo);
    }
    show();
    sfx_play(SFX_COMBO);
    sleep(6);

    for (x = 0; x < 2; x++) {          /* on fait clignoter ce qui sort */
        render_laMerWork();             /* ~4 trames par phase, comme avant */
        sleep(1);
        render_laMer(OK);
        sleep(1);
    }
    return OK;
}

static byte reduce_laMer(void)
{
    byte a, x, y, i, w, sortie, reduit;
    byte a_degager[10];
    unsigned pass;

    pass = 0;
    reduit = NOK;
    for (a = 0; a < 10; a++) a_degager[a] = 0;

    for (x = 0; x < 6; x++)
        for (y = 0; y < 9; y++)
            if (laMer_work[x][y] < 10) a_degager[laMer_work[x][y]]++;

    /* poissons par 3 au moins, bulles toujours (comptées une seule fois) */
    for (a = 1; a < 10; a++)
        if (a_degager[a] >= 3 || (a == FB && a_degager[FB] > 0)) {
            reduit = OK;
            for (x = 0; x < 6; x++)
                for (y = 0; y < 9; y++)
                    if (laMer_work[x][y] == a) {
                        laMer_poisson[x][y] = 0;
                        pass++;
                    }
        }

    for (i = 0; i < player.combo; i++)
        if (plyscore < 32000) plyscore += pass;
    show_plyscore();

    /* les poissons remontent */
    sortie = 0;
    while (sortie == 0) {
        sortie = 1;
        for (x = 0; x < 6; x++)
            for (y = player.flotaison; y < 8; y++)
                if (laMer_poisson[x][y] == 0 && (w = laMer_poisson[x][y + 1]) != 0) {
                    laMer_poisson[x][y] = w;
                    laMer_poisson[x][y + 1] = 0;
                    sortie = 0;
                }
    }
    clear_work();
    return reduit;
}

static byte can_i_put_fish(void)
{
    return laMer_poisson[player.col][8] != 0 ? NOK : OK;
}

/* Met un poisson à l'eau sous le joueur */
static byte put_fish(void)
{
    byte x, y, i;

    if (laMer_poisson[player.col][8] != 0) {
        if (is_last_line_full() == OK) gameOver = 1;
        return NOK;
    }
    x = player.col;
    for (y = 8; y > player.flotaison; y--)
        laMer_poisson[x][y] = laMer_poisson[x][y - 1];
    laMer_poisson[x][player.flotaison] = player.current_fish;

    for (i = 1; i < 4; i++) {
        render_player(NOK);
        show_object(player.sens == SENS1 ? player.x : player.x + 3, player.y + 2 + i,
                    player.current_fish + 20);
        if (i < 3) sleep(3);
        show();
    }
    render_laMer(NOK);
    show();
    player.compteurlance++;
    return OK;
}

static void show_fond(void)
{
    byte x;
    paint_number_bleu_clair_inverse();

    fill(0, 0, MAXX, 7, 204);
    fill(0, 7, MAXX, 2, 209);
    fill(0, 9, MAXX, 2, 237);
    fill(0, 11, MAXX, 6, 206);
    fill(0, 17, MAXX, 3, 204);
    fill(0, 20, MAXX, 2, 238);
    fill(0, 22, MAXX, 2, 246);

    fill(2, 0, 1, 24, 29);
    fill(21, 0, 1, 24, 29);
    fill(3, 23, 18, 1, 121);
    fill(24, 3, 5, 1, 29);
    fill(24, 6, 5, 1, 29);
    fill(24, 3, 1, 4, 29);
    fill(28, 3, 1, 4, 29);

    fill(0, 0, 2, 4, 206);
    fill(22, 0, 10, 4, 206);

    put(0, 4, 205); put(1, 4, 205);
    put(22, 4, 205); put(23, 4, 205);
    put(29, 4, 205); put(30, 4, 205); put(31, 4, 205);

    put(0, 6, 208); put(1, 6, 216);
    put(22, 6, 208); put(23, 6, 216);
    put(29, 6, 208); put(30, 6, 216); put(31, 6, 208);

    put(24, 3, 212); put(28, 3, 213); put(24, 6, 211); put(28, 6, 210);
    put(2, 23, 211); put(21, 23, 210);

    for (x = 0; x < 7; x++) put(23 + x, 2, 217 + x);     /* SWITCH. */
    for (x = 0; x < 7; x++) put(23 + x, 11, 224 + x);    /* SCORE : */
}

static void go_nextLevel(void)
{
    byte x, i, bonus, zapx, zapy;

    player.level++;
    if (player.level == endLevel) return;

    /* animation et bonus selon la flottaison */
    bonus = 8 - player.flotaison;
    zapy = 21;
    for (i = 0; i <= bonus; i++) {
        zapx = 3;
        for (x = 0; x < 6; x++) {
            show_object(zapx, zapy, ZAP);
            zapx += 3;
        }
        zapy -= 2;
        if (plyscore < 32000) plyscore += bonus;
        show_plyscore();
        show();
        sleep(1);
    }

    rec(2, 8, 4, 19, 29, 28);
    print_at(5, 9, "CONGRATULATION");
    print_at(5, 10, "    NOW GO    ");
    print_at(5, 11, "TO NEXT LEVEL ");
    show();
    music_play(jingle_level);
    sleep(100);
    music_play(song_main);

    init_laMer(player.level);
    reinit_player();
    renderLaMer = OK;
    renderPlayer = OK;
    renderSwitch = OK;
    renderFond = OK;
}

static void action_put_fish(void)
{
    byte i, result;

    toucheRelachee = NOK;
    result = put_fish();
    if (check_laMer() == OK)            /* quelque chose sort de l'eau */
        while (reduce_laMer() == OK) {
            player.combo++;
            if (check_laMer() == NOK) break;
        }
    player.combo = 1;

    render_laMer(NOK);

    if (check_next_level() == OK) go_nextLevel();
    else if (result == OK) {
        player.current_fish = player.stock_fish;
        for (i = 0; i < 2; i++) {
            player.stock_fish = next_fish_random();
            /* on triche un peu pour éviter d'avoir toujours le même poisson */
            if (player.stock_fish != player.current_fish) break;
        }
    }
    render_player(OK);

    if (is_last_line_full() == OK) gameOver = 1;
}

static void pause_game(void)
{
    renderLaMer = OK;
    renderPlayer = OK;
    renderplyscore = OK;
    renderSwitch = OK;
    renderFond = OK;

    music_paused = 1;
    paint_number_bleu_fonce();
    rec(0, 3, 15, 31, 29, 28);
    center_string(10, "PAUSE");
    show();
    while (keypad_1 == KEY_PAUSE) wait_frame();
    while (keypad_1 != KEY_PAUSE) wait_frame();
    while (keypad_1 == KEY_PAUSE) wait_frame();
    music_paused = 0;
}

static byte render_gameover_menu(void)
{
    byte sortie, x, y, m, tr, fire, j;

    m = 0;
    tr = OK;
    music_stop();
    sfx_play(SFX_GAMEOVER);
    paint_number_bleu_fonce();
    for (x = 3; x < 21; x++) {
        for (y = 23; y > 4; y--) put(x, y, 203);
        show();
    }
    rec(0, 9, 8, 31, 29, 28);
    center_string(10, txt_gameover);
    center_string(11, txt_finalscore);
    print_at(12, 13, str(plyscore));
    center_string(15, txt_continue);
    show();

    sortie = 0;
    fire = 1;       /* le dernier lâcher ne doit pas valider le menu */
    while (sortie == 0) {
        j = joypad_1;
        if (j & LEFT) m = 0;
        if (j & RIGHT) m = 1;
        if (m == 0 && tr == OK) { put(16, 15, 235); put(24, 15, 32); tr = NOK; }
        if (m == 1 && tr == OK) { put(16, 15, 32); put(24, 15, 235); tr = NOK; }
        if (!(j & LEFT) && !(j & RIGHT)) tr = OK;
        show();
        if (!(j & FIRE1)) fire = 0;
        else if (!fire) sortie = m == 0 ? CONTINUE : 99;
    }

    fill(0, 0, MAXX, MAXY, SPACE);
    show();
    if (sortie == CONTINUE) music_play(song_main);
    return sortie;
}

static void endGame(void)
{
    byte x, y;
    music_play(jingle_level);
    paint_number_bleu_fonce();
    for (x = 0; x < 16; x++)
        for (y = 0; y < 12; y++)
            show_object(x * 2, y * 2, ETOILE);
    rec(0, 9, 8, 31, 29, 28);
    center_string(10, txt_congrat);
    center_string(11, txt_finalscore);
    print_at(12, 13, str(plyscore));
    center_string(15, txt_tryscore);
    show();
    wait_button();
}

void main(void)
{
    byte j;

    /* VDP : mode graphique 2, écran éteint ; sprites désactivés */
    vdp_reg(0, 0x02);
    vdp_reg(1, 0x82);
    vdp_reg(2, 0x06);
    vdp_reg(3, 0x9F);
    vdp_reg(4, 0x03);
    vdp_reg(5, 0x36);
    vdp_reg(6, 0x07);
    vdp_reg(7, 0x00);
    vdp_fill(0xD0, SPRITES, 1);
    sound_init();
    screen_off();                       /* active la NMI : elle ne s'arrête plus */

    vague = 0;
    flag1 = 0;
    toucheRelachee = OK;
    config = TYPE1;
    difficulte = DNORMAL;
    startLevel = DIFF_NORMAL;
    endLevel = DIFF_END_NORMAL;

    load_screen(PATTERNRLE, COLORRLE, NAMERLE);   /* CollectorVision présente */
    screen_on();
    wait_button();
    show_picture(intro, bitmapPatRLE);           /* logo */
    wait_button();

loop1:
    render_menu();
    gameOver = 0;
    init_laMer(startLevel);
    init_player();

loop2:
    renderLaMer = OK;
    renderPlayer = OK;
    renderplyscore = OK;
    renderMovePlayerLeft = NOK;
    renderMovePlayerRight = NOK;
    renderBaisseFlotaison = NOK;
    renderSwitch = OK;
    renderFond = OK;
    renderPutFish = NOK;
    timer1 = 0;
    timer2 = 0;

    for (;;) {
        if (renderPlayer == OK || renderLaMer == OK || renderplyscore == OK
            || renderMovePlayerLeft == OK || renderMovePlayerRight == OK) {
            if (renderPutFish == OK) { action_put_fish(); renderPutFish = NOK; }
            if (renderFond == OK) { show_fond(); renderFond = NOK; }
            if (renderSwitch == OK) { render_switch(); renderSwitch = NOK; }
            if (renderBaisseFlotaison == OK) { baisse_flotaison(); renderBaisseFlotaison = NOK; }
            if (renderMovePlayerLeft == OK) { move_player_left(); renderMovePlayerLeft = NOK; }
            if (renderMovePlayerRight == OK) { move_player_right(); renderMovePlayerRight = NOK; }
            if (renderLaMer == OK) { render_laMer(NOK); renderLaMer = NOK; }
            if (renderPlayer == OK) { render_player(OK); renderPlayer = NOK; }
            if (renderplyscore == OK) { show_plyscore(); renderplyscore = NOK; }
        }
        show();

        timer1++;
        j = joypad_1;

        if (j & LEFT) { renderMovePlayerLeft = OK; renderPlayer = OK; }
        if (j & RIGHT) { renderMovePlayerRight = OK; renderPlayer = OK; }

        /* bouton de lâcher et bouton d'échange selon la configuration */
        if (((config == TYPE1 && (j & FIRE1)) || (config == TYPE2 && (j & FIRE2))
             || (config == TYPE3 && (j & DOWN))) && toucheRelachee == OK) {
            if (can_i_put_fish() == OK) {
                sfx_play(SFX_PUT);
                sleep(5);
                renderPutFish = OK; renderPlayer = OK; renderLaMer = OK; renderplyscore = OK;
                renderSwitch = OK;
                timer2 = 0; timer1 = 0;
            }
        }
        if (((config == TYPE1 && (j & FIRE2)) || (config != TYPE1 && (j & FIRE1)))
            && toucheRelachee == OK) {
            switch_fish();
            sfx_play(SFX_SWITCH);
            sleep(2);
            renderSwitch = OK; renderPlayer = OK; toucheRelachee = NOK;
        }

        if (keypad_1 == KEY_PAUSE) pause_game();

        if (timer1 == player.tombe_auto) { timer2++; timer1 = 0; }
        if (timer2 >= 5) timer2 = 4;

        /* l'alerte change : on redessine la barque */
        if (timer2 > 1 && timer2 != flag1) { renderPlayer = OK; flag1 = timer2; }

        if (timer2 >= 4 && can_i_put_fish() == OK) {
            renderPutFish = OK; renderPlayer = OK; renderLaMer = OK; renderplyscore = OK;
            renderSwitch = OK;
            timer2 = 0;
        }

        if (player.compteurlance >= player.vitflot) {
            renderBaisseFlotaison = OK; renderLaMer = OK; renderPlayer = OK;
            toucheRelachee = NOK;
            sfx_play(SFX_WARNING);
            sleep(20);
        }

        if (!(j & (DOWN | LEFT | RIGHT | FIRE1 | UP | FIRE2))) toucheRelachee = OK;

        if (gameOver == 1) break;
        if (player.level == endLevel) break;
    }

    if (player.level == endLevel) endGame();
    if (gameOver == 1 && render_gameover_menu() == CONTINUE) {
        gameOver = 0;
        init_laMer(player.level);
        plyscore = 0;
        reinit_player();
        goto loop2;
    }
    goto loop1;
}
