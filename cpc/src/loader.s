;---------------------------------------------------------------------------
; loader.s : DISC.BIN, chargé en #9000 par RUN"DISC
;
; Charge avec AMSDOS le logo dans la banque 4, les tuiles dans la banque 5,
; puis le jeu en #0200, et le lance.
;---------------------------------------------------------------------------
        .module loader
        .area   _HEADER (ABS)
        .org    0x9000

        ld      hl, (0xBE7D)            ; lecteur courant
        ld      a, (hl)
        push    af
        ld      c, #7                   ; KL INIT BACK : AMSDOS (ROM 7)
        ld      de, #0x0040
        ld      hl, #0xABFF
        call    0xBCCE
        pop     af
        ld      hl, (0xBE7D)
        ld      (hl), a

        xor     a                       ; écran noir pendant le chargement
        call    0xBC0E                  ; SCR SET MODE 0
        xor     a
1$:     push    af
        ld      bc, #0
        call    0xBC32                  ; SCR SET INK
        pop     af
        inc     a
        cp      #16
        jr      nz, 1$
        ld      bc, #0
        call    0xBC38                  ; SCR SET BORDER

        ld      a, #0xC4
        ld      hl, #name_logo
        ld      de, #0x4000
        call    load
        ld      a, #0xC5
        ld      hl, #name_data
        ld      de, #0x4000
        call    load
        ld      a, #0xC0
        ld      hl, #name_game
        ld      de, #0x0200
        call    load

        di
        ld      sp, #0x0200
        jp      0x0200

; A = banque, HL = nom (12 caractères), DE = destination
load:
        ld      bc, #0x7F00
        out     (c), a
        push    de
        ld      b, #12
        ld      de, #0x9800             ; tampon de 2 Ko
        call    0xBC77                  ; CAS IN OPEN
        pop     hl
        jr      nc, erreur
        call    0xBC83                  ; CAS IN DIRECT
        jr      nc, erreur
        call    0xBC7A                  ; CAS IN CLOSE
        ld      bc, #0x7FC0
        out     (c), c
        ret

erreur:
        ld      bc, #0x7FC0
        out     (c), c
        ld      bc, #0x1A1A             ; bord blanc : fichier illisible
        call    0xBC38
2$:     jr      2$

name_logo:
        .ascii  "LOGO    .BIN"
name_data:
        .ascii  "DATA    .BIN"
name_game:
        .ascii  "GAME    .BIN"

        .area   _DATA
