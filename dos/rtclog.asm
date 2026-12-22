; RTCLOG.COM - append one line about the clock chip to C:\XFER\OUT\RTC.LOG.
; Run first thing in AUTOEXEC.BAT. It reads the CMOS and writes only that file.
;   chip=   the chip's own date and time, as stored (BCD)
;   B= D=   registers 0Bh and 0Dh; D bit 7 is the battery-valid bit (80 good,
;           00 battery bad, FF the chip is not answering)
;   ff=     how many of 1000h reads of the seconds register came back FFh
;   dos=    the date and time DOS made of it at this start
; nasm -f bin -o RTCLOG.COM rtclog.asm
org 100h
cpu 386
%macro say 1
  mov si,%%s
  call puts
  jmp short %%e
%%s: db %1,0
%%e:
%endmacro
%macro reg 1
  mov al,%1
  call cmos
  call hexb
%endmacro
  cld
  mov di,line
  say "chip="
  reg 32h
  reg 09h
  say "-"
  reg 08h
  say "-"
  reg 07h
  say " "
  reg 04h
  say ":"
  reg 02h
  say ":"
  reg 00h
  say " B="
  reg 0Bh
  say " D="
  reg 0Dh
  say " E="
  reg 0Eh
  say " 18:17="
  reg 18h
  reg 17h
  say " 31:30="
  reg 31h
  reg 30h
  say " 37:36="
  reg 37h
  reg 36h
  say " ff="
  xor bx,bx
  mov cx,1000h
.f: mov al,0
  call cmos
  cmp al,0FFh
  jne .g
  inc bx
.g: loop .f
  mov ax,bx
  call hexw
  say " dos="
  mov ah,2Ah
  int 21h
  push dx
  mov ax,cx
  call dec4
  say "-"
  pop dx
  push dx
  mov al,dh
  call dec2
  say "-"
  pop dx
  mov al,dl
  call dec2
  say " "
  mov ah,2Ch
  int 21h
  push cx
  mov al,ch
  call dec2
  say ":"
  pop cx
  mov al,cl
  call dec2
  mov ax,0A0Dh
  stosw
  ; open or create, seek to the end, append, close
  mov dx,name
  mov ax,3D01h
  int 21h
  jnc .o
  mov ah,3Ch
  xor cx,cx
  int 21h
  jc .bad
.o: mov bx,ax
  mov ax,4202h
  xor cx,cx
  xor dx,dx
  int 21h
  mov dx,line
  mov cx,di
  sub cx,dx
  mov ah,40h
  int 21h
  mov ah,3Eh
  int 21h
.bad: mov ax,4C00h
  int 21h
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
dec4: xor dx,dx
  mov bx,100
  div bx
  push dx
  call dec2
  pop ax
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
name: db 'C:\XFER\OUT\RTC.LOG',0
line: times 200 db 0
