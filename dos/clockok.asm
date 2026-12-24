; CLOCKOK.COM [KB] - is the clock chip there, and did DOS start with it there?
; Exit 0: yes. Exit 1: no; run nothing, write nothing big, tell somebody.
;
;     C:\DRIVERS\CLOCKOK.COM 43556
;     IF ERRORLEVEL 1 GOTO STOP
;
; The Gateway's clock chip goes silent and comes back within seconds (OPEN-FAULTS,
; 2026-12-23). The BIOS works the memory size out from it, so a silent chip makes
; 64 MB of 48, and a big program then uses memory that is not there. Any of these
; is a no:
;   ff=     reads of the seconds register that came back FFh, of 1000h, spread
;           over a second because the silence comes and goes
;   date=   the DOS year is before 2026: the chip was silent at this start, and
;           what HIMEM took over then stays wrong until the next one
;   xms=    more free extended memory (KB) than ram=, the size in the chip; or
;           not exactly KB, when that is given (PGSB has 43556)
; One line on the screen, for a log with >>. Reads only; changes nothing.
;
; nasm -f bin -o CLOCKOK.COM clockok.asm
; -DSILENT makes one that finds the chip silent, to try a batch without it.
org 100h
cpu 386
MINYEAR equ 2026
%macro say 1
  mov si,%%s
  call puts
  jmp short %%e
%%s: db %1,0
%%e:
%endmacro
  cld
  mov si,81h                    ; the number after the name, 0 if none
  xor bx,bx
.arg: lodsb
  cmp al,13
  je .argend
  sub al,'0'
  cmp al,9
  ja .arg
  movzx ax,al
  imul bx,bx,10
  add bx,ax
  jmp .arg
.argend: mov [want],bx
  xor bx,bx                     ; 16 rounds of 100h reads, one per timer tick
  mov bp,16
.round: mov cx,100h
.read: mov al,0
  call cmos
  cmp al,0FFh
  jne .fine
  inc bx
.fine: loop .read
  call tick
  dec bp
  jnz .round
  mov [ff],bx
  mov ah,2Ah
  int 21h
  mov [year],cx
  mov [monday],dx
  mov al,31h                    ; the size the chip holds: 31:30, else 18:17
  call cmos
  mov ah,al
  mov al,30h
  call cmos
  or ax,ax
  jnz .size
  mov al,18h
  call cmos
  mov ah,al
  mov al,17h
  call cmos
.size: mov [ram],ax
  mov ax,4300h
  int 2Fh
  cmp al,80h
  jne .judge
  mov ax,4310h
  int 2Fh
  mov [xms],bx
  mov [xms+2],es
  mov ah,8
  xor bl,bl
  call far [xms]
  mov [free],dx
  mov byte [hasxms],1
.judge: push cs
  pop es
  mov di,line
  cmp word [ff],0
  jne .bad
  cmp word [year],MINYEAR
  jb .bad
  mov ax,[free]
  cmp word [want],0
  je .phys
  cmp ax,[want]
  jne .bad
.phys: cmp word [ram],0
  je .good
  cmp ax,[ram]
  ja .bad
.good: say "CLOCK OK "
  jmp short .rest
.bad: mov byte [code],1
  say "CLOCK WRONG, STOP: "
.rest: say "ff="
  mov ax,[ff]
  call hexw
  say " date="
  mov ax,[year]
  call dec5
  say "-"
  mov al,[monday+1]
  call dec2
  say "-"
  mov al,[monday]
  call dec2
  say " xms="
  cmp byte [hasxms],0
  jne .num
  say "none"
  jmp short .ram
.num: mov ax,[free]
  call dec5
.ram: say " ram="
  mov ax,[ram]
  call dec5
  cmp word [want],0
  je .eol
  say " want="
  mov ax,[want]
  call dec5
.eol: mov ax,0A0Dh
  stosw
  mov dx,line
  mov cx,di
  sub cx,dx
  mov bx,1
  mov ah,40h
  int 21h
  mov al,[code]
  mov ah,4Ch
  int 21h
tick: push es                   ; the next timer tick, or give up in the end
  push cx
  push 40h
  pop es
  mov dx,[es:6Ch]
  mov ecx,200000
.t: in al,61h
  cmp dx,[es:6Ch]
  jne .on
  dec ecx
  jnz .t
.on: pop cx
  pop es
  ret
%ifdef SILENT
cmos: mov al,0FFh
  ret
%else
cmos: pushf
  cli
  out 70h,al
  jmp short $+2
  in al,71h
  push ax
  mov al,0Dh
  out 70h,al
  jmp short $+2
  in al,71h
  pop ax
  popf
  ret
%endif
dec5: mov bx,10                 ; AX in decimal, no leading zeros
  xor cx,cx
.d: xor dx,dx
  div bx
  push dx
  inc cx
  or ax,ax
  jnz .d
.p: pop ax
  add al,'0'
  stosb
  loop .p
  ret
dec2: aam
  add ax,3030h
  xchg al,ah
  stosw
  ret
hexw: xchg al,ah
  call hexb
  xchg al,ah
hexb: push ax
  shr al,4
  call .d
  pop ax
  push ax
  and al,15
  call .d
  pop ax
  ret
.d: add al,'0'
  cmp al,'9'
  jbe .s
  add al,7
.s: stosb
  ret
puts: lodsb
  or al,al
  jz .x
  stosb
  jmp puts
.x: ret
want: dw 0
ff: dw 0
year: dw 0
monday: dw 0
ram: dw 0
free: dw 0
xms: dd 0
hasxms: db 0
code: db 0
line: times 160 db 0
