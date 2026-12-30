;---------------------------------------------------------------------------
; crt0.s : démarrage de Puzzli sur CPC, interruption et banques
;
; Le chargeur (loader.s) coupe les interruptions et saute en #0200.
; Le firmware n'est plus utilisé ensuite.
;
; L'interruption (300 Hz) ne travaille qu'au retour de trame (50 Hz) :
; compteur de trames, clavier et manette, musique, puis registres de l'AY.
; Elle est seule à toucher au PPI et au PSG.
;
; Tout ce fichier est sous #4000 : les banques peuvent être sélectionnées
; d'ici sans que le code, la pile ou l'interruption disparaissent.
;---------------------------------------------------------------------------
        .module crt0
        .globl  _main
        .globl  _sound_update
        .globl  _ay_regs

        .globl  _frame_count
        .globl  _joypad_1
        .globl  _keypad_1

        .area   _CODE
        .area   _HOME
        .area   _GSINIT
        .area   _GSFINAL
        .area   _DATA
        .area   _BSS
        .area   _HEAP

        .area   _HEADER (ABS)
        .org    0x0200

start:
        di
        ld      sp, #0x0200
        ld      bc, #0x7F8C             ; mode 0, les deux ROM coupées
        out     (c), c
        ld      c, #0xC0                ; configuration mémoire normale
        out     (c), c

        ld      hl, #crtc_table         ; 32 x 24 caractères, écran en #C000
        ld      b, #6
1$:     ld      a, (hl)
        inc     hl
        ld      d, (hl)
        inc     hl
        push    bc
        ld      b, #0xBC
        out     (c), a
        inc     b
        out     (c), d
        pop     bc
        djnz    1$

        ld      hl, #0x7000             ; variables à zéro
        ld      de, #0x7001
        ld      bc, #0x0FFF
        ld      (hl), #0
        ldir
        ld      hl, #0x8000             ; les deux écrans à zéro
        ld      de, #0x8001
        ld      bc, #0x7FFF
        ld      (hl), #0
        ldir

        ld      hl, #palette            ; 16 encres
        ld      bc, #0x7F00
2$:     out     (c), c                  ; choix du stylo
        ld      a, (hl)
        inc     hl
        out     (c), a
        inc     c
        ld      a, c
        cp      #16
        jr      nz, 2$
        ld      a, #0x10                ; bord noir
        out     (c), a
        ld      a, #0x54
        out     (c), a

        ld      a, #0x82                ; PPI : port A en sortie
        ld      b, #0xF7
        out     (c), a
        ld      a, #7                   ; AY : tout coupé
        ld      e, #0x3F
        call    psg_write
        ld      a, #8
        ld      e, #0
        call    psg_write
        ld      a, #9
        call    psg_write
        ld      a, #10
        call    psg_write
        ld      hl, #ay_old             ; force la première écriture
        ld      b, #11
3$:     ld      (hl), #0xAA
        inc     hl
        djnz    3$

        ld      a, #0xC3                ; JP isr en #0038
        ld      (0x0038), a
        ld      hl, #isr
        ld      (0x0039), hl
        im      1
        call    gsinit
        ei
        jp      _main

; registre, valeur
crtc_table:
        .db     1, 32,  2, 42,  6, 24,  7, 30,  12, 0x30,  13, 0

        .include "palette.s"

;--- interruption -----------------------------------------------------------
isr:
        push    af
        push    bc
        ld      b, #0xF5
        in      a, (c)
        rra
        jr      nc, 9$                  ; pas le retour de trame
        push    de
        push    hl
        push    ix
        push    iy
        ld      hl, #_frame_count
        inc     (hl)
        call    read_keys
        call    _sound_update
        call    psg_flush
        pop     iy
        pop     ix
        pop     hl
        pop     de
9$:     pop     bc
        pop     af
        ei
        ret

; A = registre, E = valeur. Détruit AF, BC
psg_write:
        ld      b, #0xF4
        out     (c), a
        ld      bc, #0xF6C0             ; choix du registre
        out     (c), c
        ld      c, #0
        out     (c), c
        ld      b, #0xF4
        out     (c), e
        ld      bc, #0xF680             ; écriture
        out     (c), c
        ld      c, #0
        out     (c), c
        ret

; envoie à l'AY les registres de _ay_regs qui ont changé
psg_flush:
        ld      hl, #_ay_regs
        ld      ix, #ay_old
        ld      d, #0                   ; numéro de registre
1$:     ld      a, (hl)
        cp      0(ix)
        jr      z, 2$
        ld      0(ix), a
        ld      e, a
        ld      a, d
        call    psg_write
2$:     inc     hl
        inc     ix
        inc     d
        ld      a, d
        cp      #11
        jr      nz, 1$
        ret

;--- clavier et manette 1 ----------------------------------------------------
; -> _joypad_1 (UP 1, RIGHT 2, DOWN 4, LEFT 8, FIRE2 $40, FIRE1 $80)
;    _keypad_1 (3 = pause : P ou ESC ; $FF sinon)
; Feu principal, Espace ou Entrée = FIRE1 ; second bouton, X ou COPY = FIRE2
read_keys:
        ld      bc, #0xF40E             ; registre 14 du PSG : le clavier
        out     (c), c
        ld      bc, #0xF6C0
        out     (c), c
        ld      c, #0
        out     (c), c
        ld      bc, #0xF792             ; port A en entrée
        out     (c), c
        ld      hl, #keymap
        ld      e, #0x40                ; lecture, ligne 0
1$:     ld      b, #0xF6
        out     (c), e
        ld      b, #0xF4
        in      a, (c)
        cpl                             ; 1 = enfoncée
        ld      (hl), a
        inc     hl
        inc     e
        ld      a, e
        cp      #0x4A
        jr      nz, 1$
        ld      bc, #0xF782
        out     (c), c
        ld      bc, #0xF600
        out     (c), c

        ld      c, #0                   ; C = joypad
        ld      a, (keymap + 0)         ; flèches : haut, droite, bas
        bit     0, a
        jr      z, 2$
        set     0, c
2$:     bit     1, a
        jr      z, 3$
        set     1, c
3$:     bit     2, a
        jr      z, 4$
        set     2, c
4$:     bit     6, a                    ; Entrée (pavé)
        jr      z, 5$
        set     7, c
5$:     ld      a, (keymap + 1)         ; gauche, COPY
        bit     0, a
        jr      z, 6$
        set     3, c
6$:     bit     1, a
        jr      z, 7$
        set     6, c
7$:     ld      a, (keymap + 2)         ; Return
        bit     2, a
        jr      z, 8$
        set     7, c
8$:     ld      a, (keymap + 5)         ; Espace
        bit     7, a
        jr      z, 10$
        set     7, c
10$:    ld      a, (keymap + 7)         ; X
        bit     7, a
        jr      z, 11$
        set     6, c
11$:    ld      a, (keymap + 9)         ; manette : haut bas gauche droite feu2 feu1
        bit     0, a
        jr      z, 12$
        set     0, c
12$:    bit     1, a
        jr      z, 13$
        set     2, c
13$:    bit     2, a
        jr      z, 14$
        set     3, c
14$:    bit     3, a
        jr      z, 15$
        set     1, c
15$:    bit     4, a
        jr      z, 16$
        set     7, c
16$:    bit     5, a
        jr      z, 17$
        set     6, c
17$:    ld      a, c
        ld      (_joypad_1), a

        ld      c, #0xFF
        ld      a, (keymap + 3)         ; P
        bit     3, a
        jr      nz, 18$
        ld      a, (keymap + 8)         ; ESC
        bit     2, a
        jr      z, 19$
18$:    ld      c, #3
19$:    ld      a, c
        ld      (_keypad_1), a
        ret

;--- banques ------------------------------------------------------------------
; void bank_copy(byte bank, unsigned src, unsigned dst, unsigned len)
; src dans la fenêtre #4000-#7FFF, dst hors de la fenêtre. Par paquets de
; 256 octets : l'interruption passe entre deux.
_bank_copy::
        push    ix
        ld      ix, #4
        add     ix, sp
        ld      l, 1(ix)
        ld      h, 2(ix)                ; src
        ld      e, 3(ix)
        ld      d, 4(ix)                ; dst
1$:     ld      c, 5(ix)
        ld      b, 6(ix)                ; reste
        ld      a, b
        or      c
        jr      z, 3$
        ld      a, b
        or      a
        jr      z, 2$
        ld      bc, #256
2$:     ld      a, 5(ix)
        sub     c
        ld      5(ix), a
        ld      a, 6(ix)
        sbc     a, b
        ld      6(ix), a
        di
        ld      a, 0(ix)
        push    bc
        ld      b, #0x7F
        out     (c), a
        pop     bc
        ldir
        ld      bc, #0x7FC0
        out     (c), c
        ei
        jr      1$
3$:     pop     ix
        ret

keymap:
        .ds     10
ay_old:
        .ds     11

;--- initialisations C (SDCC 3.0) ---------------------------------------------
        .area   _GSINIT
gsinit::
        .area   _GSFINAL
        ret

;--- variables partagées avec l'interruption ----------------------------------
        .area   _DATA
_frame_count::  .ds 1
_joypad_1::     .ds 1
_keypad_1::     .ds 1
