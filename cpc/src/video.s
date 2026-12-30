;---------------------------------------------------------------------------
; video.s : la table des noms et le double tampon
;
; Le jeu écrit des numéros de tuile dans _map (32 x 24). Chaque case changée
; est marquée à redessiner dans les DEUX tampons (bits 0 et 1 de dirty).
; show() ne dessine que les cases marquées du tampon caché, puis le montre au
; retour de trame : l'image affichée n'est jamais en cours de dessin.
;
; Tuile : 16 octets (2 x 8) en TILES + code * 16.
; Case (x, y) : écran + y * 64 + x * 2, lignes suivantes à +#800.
;---------------------------------------------------------------------------
        .module video
        .globl  _frame_count

; --- écriture d'une case : D = y (< 24), E = x (< 32), C = tuile
; détruit AF, HL
set_cell:
        ld      l, d
        ld      h, #0
        add     hl, hl
        add     hl, hl
        add     hl, hl
        add     hl, hl
        add     hl, hl                  ; y * 32
        ld      a, l
        or      e
        ld      l, a
        push    hl
        ld      a, h
        add     a, #0x78                ; la table est en #7800
        ld      h, a
        ld      a, (hl)
        cp      c
        jr      z, 1$
        ld      (hl), c
        inc     h
        inc     h
        inc     h                       ; dirty = map + #300
        ld      (hl), #3
        ld      l, d
        ld      h, #0
        ld      h, #0x7E                ; rowdirty = #7E00
        ld      (hl), #3
1$:     pop     hl
        ret

; void put(byte x, byte y, byte c)
_put::
        ld      hl, #2
        add     hl, sp
        ld      e, (hl)                 ; x
        inc     hl
        ld      d, (hl)                 ; y
        inc     hl
        ld      c, (hl)
        ld      a, e
        cp      #32
        ret     nc
        ld      a, d
        cp      #24
        ret     nc
        jp      set_cell

; void fill(byte x, byte y, byte w, byte h, byte c)
_fill::
        push    ix
        ld      ix, #4
        add     ix, sp
        ld      d, 1(ix)                ; y
        ld      a, 3(ix)                ; h
        or      a
        jr      z, 9$
        ld      c, 4(ix)
1$:     ld      a, d
        cp      #24
        jr      nc, 9$
        ld      e, 0(ix)                ; x
        ld      b, 2(ix)                ; w
        ld      a, b
        or      a
        jr      z, 9$
2$:     ld      a, e
        cp      #32
        jr      nc, 3$
        call    set_cell
        inc     e
        djnz    2$
3$:     inc     d
        dec     3(ix)
        jr      nz, 1$
9$:     pop     ix
        ret

; void rect(const byte *src, byte x, byte y, byte w, byte h)
_rect::
        push    ix
        ld      ix, #4
        add     ix, sp
        ld      a, 3(ix)                ; y
        add     a, 5(ix)                ; h
        cp      #25
        jr      nc, 9$
        ld      l, 0(ix)
        ld      h, 1(ix)                ; HL = source
        ld      d, 3(ix)
1$:     ld      e, 2(ix)                ; x
        ld      b, 4(ix)                ; w
2$:     ld      c, (hl)
        inc     hl
        ld      a, e
        cp      #32
        jr      nc, 3$
        push    hl
        call    set_cell
        pop     hl
3$:     inc     e
        djnz    2$
        inc     d
        dec     5(ix)
        jr      nz, 1$
9$:     pop     ix
        ret

; void map_load(const byte *src)   (768 cases)
_map_load::
        ld      hl, #2
        add     hl, sp
        ld      a, (hl)
        inc     hl
        ld      h, (hl)
        ld      l, a
        ld      d, #0
1$:     ld      e, #0
2$:     ld      c, (hl)
        inc     hl
        push    hl
        call    set_cell
        pop     hl
        inc     e
        ld      a, e
        cp      #32
        jr      nz, 2$
        inc     d
        ld      a, d
        cp      #24
        jr      nz, 1$
        ret

; void map_dirty_all(void)
_map_dirty_all::
        ld      hl, #0x7B00
        ld      de, #0x7B01
        ld      bc, #767
        ld      (hl), #3
        ldir
rows_dirty:
        ld      hl, #0x7E00
        ld      b, #24
1$:     ld      (hl), #3
        inc     hl
        djnz    1$
        ret

; void map_dirty(byte first, byte count) : cases dont la tuile est dans
; [first, first + count[
_map_dirty::
        ld      hl, #2
        add     hl, sp
        ld      d, (hl)                 ; first
        inc     hl
        ld      e, (hl)                 ; count
        ld      hl, #0x7800
        ld      bc, #768
1$:     ld      a, (hl)
        sub     d
        cp      e
        jr      nc, 2$
        push    hl
        ld      a, h
        add     a, #3
        ld      h, a
        ld      (hl), #3
        pop     hl
2$:     inc     hl
        dec     bc
        ld      a, b
        or      c
        jr      nz, 1$
        jr      rows_dirty

; unsigned back_screen(void)
_back_screen::
        ld      a, (back_page)
        ld      h, a
        ld      l, #0
        ret

; void flip(void)
_flip::
        ld      hl, #_frame_count
        ld      a, (hl)
1$:     cp      (hl)
        jr      z, 1$
        ld      a, (back_page)
        rrca
        rrca                            ; #80 -> #20, #C0 -> #30
        ld      d, a
        ld      bc, #0xBC0C
        out     (c), c
        inc     b
        out     (c), d
        ld      a, (back_page)
        xor     #0x40
        ld      (back_page), a
        ld      a, (back_bit)
        xor     #3
        ld      (back_bit), a
        ret

; void show(void)
_show::
        push    ix
        push    iy
        ld      a, (back_page)
        or      a
        jr      nz, 0$
        ld      a, #0x80                ; premier appel : #C000 est affiché
        ld      (back_page), a
        ld      a, #1
        ld      (back_bit), a
0$:     ld      a, (back_bit)
        ld      c, a                    ; C = bit du tampon caché
        cpl
        ld      b, a                    ; B = masque pour l'effacer
        ld      iy, #0x7E00             ; rowdirty
        ld      a, (back_page)
        ld      h, a
        ld      l, #0
        ld      (row_screen), hl
        ld      de, #0x7B00             ; DE = dirty
        ld      a, #24
        ld      (rows_left), a
1$:     ld      a, 0(iy)
        and     c
        jp      z, 4$                   ; rangée propre
        ld      a, 0(iy)
        and     b
        ld      0(iy), a
        push    de
        ld      ix, (row_screen)
        ld      a, #32
2$:     ld      (cols_left), a
        ld      a, (de)
        and     c
        jr      z, 3$
        ld      a, (de)
        and     b
        ld      (de), a
        push    bc
        push    de
        ld      a, d
        sub     #3                      ; map = dirty - #300
        ld      d, a
        ld      a, (de)                 ; tuile
        ld      l, a
        ld      h, #0
        add     hl, hl
        add     hl, hl
        add     hl, hl
        add     hl, hl
        ld      a, h
        or      #0x10                   ; TILES = #1000
        ld      h, a
        push    ix
        pop     de                      ; DE = écran
        ld      b, #8
5$:     ld      a, (hl)
        ld      (de), a
        inc     hl
        inc     e                       ; E pair : pas de retenue
        ld      a, (hl)
        ld      (de), a
        inc     hl
        dec     e
        ld      a, d
        add     a, #8
        ld      d, a
        djnz    5$
        pop     de
        pop     bc
3$:     inc     de
        inc     ix
        inc     ix
        ld      a, (cols_left)
        dec     a
        jr      nz, 2$
        pop     de
4$:     ld      hl, #32
        add     hl, de
        ex      de, hl
        ld      hl, (row_screen)
        push    bc
        ld      bc, #64
        add     hl, bc
        pop     bc
        ld      (row_screen), hl
        inc     iy
        ld      hl, #rows_left
        dec     (hl)
        jp      nz, 1$
        pop     iy
        pop     ix
        jp      _flip

;--- variables ; la table des noms est à des adresses fixes ---------------------
; #7800 map (768), #7B00 dirty (768), #7E00 rowdirty (24)
        .area   _DATA
back_page:      .ds 1
back_bit:       .ds 1
row_screen:     .ds 2
rows_left:      .ds 1
cols_left:      .ds 1
