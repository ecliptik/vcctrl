; CELLDONE.COM -- "the batch is over" signal for the vcctrl harness.
;
; The last line of a batch that vcctrl-cell launched with --batch. Switches the
; Num Lock LED on; the runner turned Num Lock off before the launch and only
; watches the light, so nothing is typed while the batch measures.
;
; Why Num Lock: the daemon reads Scroll Lock changes as a reset or a finished
; boot, and Caps Lock changes the case of typed text. Num Lock means nothing to
; anyone.
;
; INTERRUPTS OFF FOR THE WHOLE EXCHANGE, and that is the point. With them on,
; as in RDYPULSE, asking for Num + Scroll (3) left Caps + Scroll (5), the low
; bits of 0xED: the first ACK raises IRQ1, the BIOS sees the lock flags differ
; from its LED copy at 0040:0097 and sends its own 0xED, and the keyboard takes
; that as the mask. Measured 2026-12-21: with interrupts on it was wrong in 5 of
; 9 runs, with them off right in 24 of 24, and a pause between the bytes made
; no difference. The BIOS's part in it is inferred from the value.
;
; Build:  nasm -f bin -o CELLDONE.COM celldone.asm

                bits    16
                org     0x100

                mov     ax, 0x0040
                mov     es, ax
                cli
                or      byte [es:0x17], 0x20    ; bit 5 = Num Lock active
                mov     dh, [es:0x17]
                mov     cl, 4
                shr     dh, cl
                and     dh, 0x07                ; scroll=b0, num=b1, caps=b2
                mov     dl, 0xED
                call    kbd_send
                mov     dl, dh
                call    kbd_send
                and     byte [es:0x97], 0xF8    ; the BIOS's copy of the LEDs
                or      [es:0x97], dh
                sti
                mov     ax, 0x4C00
                int     0x21

; ---- kbd_send: send DL to port 0x60, then drain the ACK. Bounded waits. -----
kbd_send:       xor     cx, cx
.ibf:           in      al, 0x64
                test    al, 0x02
                jz      .send
                loop    .ibf
.send:          mov     al, dl
                out     0x60, al
                xor     cx, cx
.obf:           in      al, 0x64
                test    al, 0x01
                jnz     .read
                loop    .obf
.read:          in      al, 0x60
                ret
