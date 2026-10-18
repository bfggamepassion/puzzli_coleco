;---------------------------------------------------------------------------
; crt0.s : démarrage de la cartouche et NMI de Puzzli
;
; La NMI tourne à CHAQUE trame, sans jamais être coupée :
;   - elle lit l'état du VDP (ce qui réarme l'interruption suivante),
;     sauf si le programme est en train d'écrire une adresse au VDP
;     (_vdp_busy) : elle laisse alors _nmi_pending à 1 et c'est
;     vdp_addr_w (vdp.s) qui lit l'état juste après ;
;   - elle lit la manette 1, fait avancer la musique et les bruitages,
;     et incrémente _frame_count.
; Elle n'écrit jamais en VRAM : le programme principal le fait lui-même.
;---------------------------------------------------------------------------
        .module crt0
        .globl  _main
        .globl  _sound_update

        .globl  _frame_count
        .globl  _joypad_1
        .globl  _keypad_1
        .globl  _vdp_busy
        .globl  _nmi_pending
        .globl  _vdp_status

; ordre des zones pour l'éditeur de liens
        .area   _CODE
        .area   _HOME
        .area   _GSINIT
        .area   _GSFINAL
        .area   _DATA
        .area   _BSS
        .area   _HEAP

;--- en-tête de cartouche ($8000) ------------------------------------------
        .area   _HEADER (ABS)
        .org    0x8000
        .db     0x55, 0xAA              ; démarrage direct, sans l'écran du BIOS
        .dw     0                       ; table des sprites (BIOS, inutilisée)
        .dw     0                       ; ordre des sprites
        .dw     0                       ; tampon de travail
        .dw     0                       ; manettes
        .dw     start                   ; $800A : adresse de démarrage
        ret                             ; $800C : RST 08
        nop
        nop
        ret                             ; RST 10
        nop
        nop
        ret                             ; RST 18
        nop
        nop
        ret                             ; RST 20
        nop
        nop
        ret                             ; RST 28
        nop
        nop
        ret                             ; RST 30
        nop
        nop
        ei                              ; $801E : RST 38 / IRQ (inutilisé)
        reti
        jp      nmi                     ; $8021 : NMI

;--- démarrage --------------------------------------------------------------
        .area   _CODE
start:
        di
        im      1
        ; Après un RESET à chaud, le VDP peut avoir gardé sa NMI active et
        ; une adresse à moitié écrite. _vdp_busy d'abord : une NMI qui
        ; tomberait ici ne lira pas l'état du VDP (pile : le BIOS a fait
        ; ld sp,$73B9 avant de sauter ici).
        ld      a, #1
        ld      (_vdp_busy), a
        in      a, (0xBF)               ; remet le port de contrôle à zéro
        ld      a, #0x82                ; R1 = $82 : pas de NMI tant que la
        out     (0xBF), a               ; RAM n'est pas prête
        ld      a, #0x81
        out     (0xBF), a
        ld      sp, #0x7400             ; toute la RAM est à nous (pas de BIOS)
        ld      hl, #0x7000             ; RAM à zéro
        ld      de, #0x7001
        ld      bc, #0x03FF
        ld      (hl), #0
        ldir
        ld      a, #0x9F                ; SN76489 : 4 voies muettes
        out     (0xFF), a
        ld      a, #0xBF
        out     (0xFF), a
        ld      a, #0xDF
        out     (0xFF), a
        ld      a, #0xFF
        out     (0xFF), a
        call    gsinit
        jp      _main

;--- NMI --------------------------------------------------------------------
nmi:
        push    af
        ld      a, (_vdp_busy)
        or      a
        jr      z, nmi_vdp
        ld      a, #1                   ; adresse VDP en cours : ne pas toucher
        ld      (_nmi_pending), a       ; au port de contrôle
        jr      nmi_work
nmi_vdp:
        in      a, (0xBF)               ; acquitte la trame
        ld      (_vdp_status), a
nmi_work:
        push    bc
        push    de
        push    hl
        push    ix
        push    iy
        ld      hl, #_frame_count
        inc     (hl)
        call    read_pad
        call    _sound_update
        pop     iy
        pop     ix
        pop     hl
        pop     de
        pop     bc
        pop     af
        retn

; Manette 1 -> _joypad_1 (bits UP 1, RIGHT 2, DOWN 4, LEFT 8, FIRE2 $40,
; FIRE1 $80) et _keypad_1 (0-9, 10 = *, 11 = #, $FF = rien)
read_pad:
        out     (0xC0), a               ; mode manche
        ex      (sp), hl
        ex      (sp), hl
        in      a, (0xFC)
        cpl
        ld      b, a
        and     #0x0F                   ; directions
        ld      c, a
        ld      a, b
        and     #0x40                   ; bouton gauche -> bit 7
        rlca
        or      c
        ld      c, a
        out     (0x80), a               ; mode pavé
        ex      (sp), hl
        ex      (sp), hl
        in      a, (0xFC)
        ld      b, a
        cpl
        and     #0x40                   ; bouton droit -> bit 6
        or      c
        ld      (_joypad_1), a
        ld      a, b
        and     #0x0F
        ld      e, a
        ld      d, #0
        ld      hl, #keypad_table
        add     hl, de
        ld      a, (hl)
        ld      (_keypad_1), a
        ret

keypad_table:
        .db     0xFF, 8, 4, 5, 0xFF, 7, 11, 2, 0xFF, 10, 0, 9, 3, 1, 6, 0xFF

;--- initialisations C (SDCC 3.0) ---------------------------------------------
        .area   _GSINIT
gsinit::
        .area   _GSFINAL
        ret

;--- variables partagées avec la NMI -------------------------------------------
        .area   _DATA
_frame_count::  .ds 1
_joypad_1::     .ds 1
_keypad_1::     .ds 1
_vdp_busy::     .ds 1
_nmi_pending::  .ds 1
_vdp_status::   .ds 1
