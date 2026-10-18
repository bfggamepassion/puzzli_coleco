;---------------------------------------------------------------------------
; vdp.s : accès au TMS9918A, sans le BIOS
;
; Règles :
;   - l'écriture d'une adresse (2 octets sur le port de contrôle) est
;     encadrée par _vdp_busy : la NMI ne lit alors pas l'état du VDP, elle
;     lève _nmi_pending et la lecture est faite ici, juste après ;
;   - deux écritures de données sont espacées d'au moins 30 cycles
;     (8 µs) : on peut écrire pendant l'affichage sans perdre d'octet.
;
; Convention SDCC 3.0 : paramètres sur la pile (un char = 1 octet),
; résultat dans L ou HL, IX préservé.
;---------------------------------------------------------------------------
        .module vdp
        .globl  _vdp_busy
        .globl  _nmi_pending
        .globl  _vdp_status

        .area   _CODE

; HL = adresse VRAM à écrire. Préserve BC, DE, HL.
vdp_addr_hl::
        ld      a, #1
        ld      (_vdp_busy), a
        ld      a, l
        out     (0xBF), a
        ld      a, h
        and     #0x3F
        or      #0x40
        out     (0xBF), a
vdp_unlock:
        xor     a
        ld      (_vdp_busy), a
        ld      a, (_nmi_pending)
        or      a
        ret     z
        xor     a                       ; une NMI est passée pendant l'écriture :
        ld      (_nmi_pending), a       ; on acquitte la trame maintenant
        in      a, (0xBF)
        ld      (_vdp_status), a
        ret

; void vdp_reg(byte reg, byte val)
_vdp_reg::
        ld      hl, #2
        add     hl, sp
        ld      a, #1
        ld      (_vdp_busy), a
        inc     hl
        ld      a, (hl)                 ; val
        out     (0xBF), a
        dec     hl
        ld      a, (hl)                 ; reg
        or      #0x80
        out     (0xBF), a
        jr      vdp_unlock

; HL = source, DE = nombre d'octets (0 = rien). Le port est déjà adressé.
send_hl_de:
        ld      a, e
        or      d
        ret     z
        ld      b, e
        ld      a, e
        or      a
        jr      z, 1$
        inc     d
1$:     ld      c, #0xBE
2$:     outi                            ; 16
        nop                             ;  4
        jp      nz, 2$                  ; 10 = 30 cycles par octet
        dec     d
        jp      nz, 2$
        ret

; void vdp_write(const void *src, unsigned dst, unsigned n)
_vdp_write::
        ld      hl, #2
        add     hl, sp
        ld      e, (hl)
        inc     hl
        ld      d, (hl)                 ; DE = src
        inc     hl
        ld      c, (hl)
        inc     hl
        ld      b, (hl)                 ; BC = dst
        inc     hl
        ld      a, (hl)
        inc     hl
        ld      h, (hl)
        ld      l, a                    ; HL = n
        push    hl
        ld      h, b
        ld      l, c
        call    vdp_addr_hl
        ex      de, hl                  ; HL = src
        pop     de                      ; DE = n
        jr      send_hl_de

; void vdp_fill(byte v, unsigned dst, unsigned n)
_vdp_fill::
        ld      hl, #2
        add     hl, sp
        ld      a, (hl)                 ; v
        inc     hl
        ld      e, (hl)
        inc     hl
        ld      d, (hl)                 ; DE = dst
        inc     hl
        ld      c, (hl)
        inc     hl
        ld      b, (hl)                 ; BC = n
        ex      de, hl
        ld      e, a
        call    vdp_addr_hl
        ld      l, e                    ; L = valeur
        ld      a, c
        or      b
        ret     z
        ld      d, b
        ld      b, c
        ld      a, c
        or      a
        jr      z, 1$
        inc     d
1$:     ld      c, #0xBE
2$:     out     (c), l                  ; 12
        nop                             ;  4
        nop                             ;  4
        djnz    2$                      ; 13 = 33 cycles par octet
        dec     d
        jp      nz, 2$
        ret

; const byte *vdp_rle(const byte *src, unsigned dst)
; RLE : $FF fin ; bit 7 = répéter l'octet suivant (n & $7F) + 1 fois ;
; sinon copier n + 1 octets. Rend l'adresse qui suit le $FF.
_vdp_rle::
        ld      hl, #2
        add     hl, sp
        ld      e, (hl)
        inc     hl
        ld      d, (hl)                 ; DE = src
        inc     hl
        ld      a, (hl)
        inc     hl
        ld      h, (hl)
        ld      l, a                    ; HL = dst
        call    vdp_addr_hl
        ex      de, hl
        ld      c, #0xBE
1$:     ld      a, (hl)
        inc     hl
        cp      #0xFF
        ret     z
        bit     7, a
        jr      z, 3$
        and     #0x7F
        inc     a
        ld      b, a
        ld      a, (hl)
        inc     hl
2$:     out     (c), a                  ; 12
        nop                             ;  4
        nop                             ;  4
        djnz    2$                      ; 13
        jr      1$
3$:     inc     a
        ld      b, a
4$:     outi                            ; 16
        nop                             ;  4
        jp      nz, 4$                  ; 10
        jr      1$

; E = x, D = y -> HL = $1800 + y * 32 + x
name_addr:
        ld      l, d
        ld      h, #0
        add     hl, hl
        add     hl, hl
        add     hl, hl
        add     hl, hl
        add     hl, hl
        ld      a, l
        add     a, e
        ld      l, a
        ld      a, h
        add     a, #0x18
        ld      h, a
        ret

; void vdp_put(byte x, byte y, byte c)
_vdp_put::
        ld      hl, #2
        add     hl, sp
        ld      e, (hl)
        inc     hl
        ld      d, (hl)
        inc     hl
        ld      c, (hl)
        call    name_addr
        call    vdp_addr_hl
        ld      a, c
        out     (0xBE), a
        ret

; void vdp_print(byte x, byte y, const char *s)
_vdp_print::
        ld      hl, #2
        add     hl, sp
        ld      e, (hl)
        inc     hl
        ld      d, (hl)
        inc     hl
        ld      c, (hl)
        inc     hl
        ld      b, (hl)                 ; BC = s
        call    name_addr
        call    vdp_addr_hl
1$:     ld      a, (bc)                 ;  7
        or      a                       ;  4
        ret     z                       ;  5
        out     (0xBE), a               ; 11
        inc     bc                      ;  6
        jr      1$                      ; 12 = 45

; void vdp_rect(const byte *src, byte x, byte y, byte w, byte h)
; Rectangle de w x h cases de la table des noms, ligne par ligne.
_vdp_rect::
        push    ix
        ld      ix, #4
        add     ix, sp
        ld      l, 0(ix)
        ld      h, 1(ix)                ; HL = src
1$:     ld      a, 5(ix)                ; h
        or      a
        jr      z, 2$
        push    hl
        ld      e, 2(ix)
        ld      d, 3(ix)
        call    name_addr
        call    vdp_addr_hl
        pop     hl
        ld      b, 4(ix)                ; w
        ld      c, #0xBE
3$:     outi
        nop
        jp      nz, 3$
        inc     3(ix)                   ; y + 1
        dec     5(ix)
        jr      1$
2$:     pop     ix
        ret

;--- copie de l'aire de jeu en RAM (main.c : shadow, dirty) -----------------
; Colonnes 3 à 20, 18 cases par rangée. Ces routines sont en assembleur :
; SDCC 3.0 compilait mal la boucle équivalente (dirty[y] sur un registre
; périmé).
        .globl  _shadow
        .globl  _dirty

; HL = y, E = x -> HL = shadow + y * 18 + x - 3
sh_addr:
        ld      d, #0
        push    de
        ld      d, h
        ld      e, l
        add     hl, hl                  ; 2y
        add     hl, hl                  ; 4y
        add     hl, hl                  ; 8y
        add     hl, de                  ; 9y
        add     hl, hl                  ; 18y
        pop     de
        add     hl, de
        ld      de, #_shadow - 3
        add     hl, de
        ret

; IX pointe sur y : dirty[y] = 1. Préserve BC, DE, HL.
sh_mark:
        push    hl
        push    de
        ld      e, 0(ix)
        ld      d, #0
        ld      hl, #_dirty
        add     hl, de
        ld      (hl), #1
        pop     de
        pop     hl
        ret

; void sh_rect(const byte *src, byte x, byte y, byte w, byte h)   (h > 0)
_sh_rect::
        push    ix
        ld      ix, #4
        add     ix, sp
        ld      l, 3(ix)                ; y
        ld      h, #0
        ld      e, 2(ix)                ; x
        call    sh_addr
        ex      de, hl                  ; DE = destination
        ld      l, 0(ix)
        ld      h, 1(ix)                ; HL = source
        inc     ix
        inc     ix
        inc     ix                      ; IX -> y, w, h
1$:     call    sh_mark
        push    de
        ld      c, 1(ix)                ; w
        ld      b, #0
        ldir
        pop     de
        ex      de, hl
        ld      bc, #18
        add     hl, bc
        ex      de, hl
        inc     0(ix)                   ; y + 1
        dec     2(ix)
        jr      nz, 1$
        pop     ix
        ret

; void sh_fill(byte c, byte x, byte y, byte w, byte h)   (w, h > 0)
_sh_fill::
        push    ix
        ld      ix, #4
        add     ix, sp
        ld      l, 2(ix)                ; y
        ld      h, #0
        ld      e, 1(ix)                ; x
        call    sh_addr
        ld      c, 0(ix)                ; valeur
        inc     ix
        inc     ix                      ; IX -> y, w, h
1$:     call    sh_mark
        push    hl
        ld      b, 1(ix)                ; w
2$:     ld      (hl), c
        inc     hl
        djnz    2$
        pop     hl
        ld      de, #18
        add     hl, de
        inc     0(ix)
        dec     2(ix)
        jr      nz, 1$
        pop     ix
        ret

; void vdp_fillrect(byte c, byte x, byte y, byte w, byte h)
_vdp_fillrect::
        push    ix
        ld      ix, #4
        add     ix, sp
1$:     ld      a, 4(ix)                ; h
        or      a
        jr      z, 2$
        ld      e, 1(ix)
        ld      d, 2(ix)
        call    name_addr
        call    vdp_addr_hl
        ld      b, 3(ix)                ; w
        ld      c, #0xBE
        ld      a, 0(ix)
3$:     out     (c), a                  ; 12
        nop                             ;  4
        nop                             ;  4
        djnz    3$                      ; 13
        inc     2(ix)
        dec     4(ix)
        jr      1$
2$:     pop     ix
        ret
