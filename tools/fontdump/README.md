# FONTDUMP.COM

Writes the video BIOS's 8x16 font (INT 10h AX=1130h BH=06h) to `FONT16.BIN`
in the current directory: 4096 bytes, the format `common/vcscreentext` reads.
Run it on the target after a video card swap, fetch the file, and add it to
`common/fonts/` (see that folder's README).

Build: `nasm -f bin -o FONTDUMP.COM fontdump.asm` (175 bytes). Checked under
DOSBox-X: its dump is byte-identical to the IBM VGA ROM font.
