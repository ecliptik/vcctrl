; FONTDUMP.COM -- write the video BIOS's 8x16 character generator to FONT16.BIN
;
; INT 10h AX=1130h BH=06h returns ES:BP -> the ROM 8x16 font (256 glyphs x 16
; rows, one byte per row, MSB leftmost). That table is what the BIOS draws
; text with in mode 03h AND in mode 12h (teletype output there renders the
; same glyphs into the planar framebuffer), so it is the reference
; vcscreentext matches captured cells against. Dumped per video card, because
; a card's BIOS may not carry IBM's exact drawing.
;
; Build: nasm -f bin -o FONTDUMP.COM fontdump.asm
; Exit code 0 on success, 1 if the file could not be created or written.

        org 100h

start:
        push    ds
        mov     ax, 1130h
        mov     bh, 06h
        int     10h             ; ES:BP -> font, CX = bytes per char
        mov     [fseg], es
        mov     [foff], bp
        pop     ds

        mov     ah, 3Ch         ; create file
        xor     cx, cx
        mov     dx, fname
        int     21h
        jc      fail
        mov     bx, ax          ; handle

        push    ds
        mov     dx, [foff]
        mov     ax, [fseg]
        mov     ds, ax
        mov     cx, 4096
        mov     ah, 40h         ; write CX bytes from DS:DX
        int     21h
        pop     ds
        jc      fail_close
        cmp     ax, 4096
        jne     fail_close

        mov     ah, 3Eh         ; close
        int     21h
        mov     dx, okmsg
        mov     ah, 09h
        int     21h
        mov     ax, 4C00h
        int     21h

fail_close:
        mov     ah, 3Eh
        int     21h
fail:
        mov     dx, errmsg
        mov     ah, 09h
        int     21h
        mov     ax, 4C01h
        int     21h

fseg    dw 0
foff    dw 0
fname   db "FONT16.BIN", 0
okmsg   db "FONT16.BIN written (4096 bytes)", 13, 10, "$"
errmsg  db "FONTDUMP: could not write FONT16.BIN", 13, 10, "$"
