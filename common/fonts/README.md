# Video BIOS fonts for common/vcscreentext

One file per drawing of the 8x16 character generator: 4096 bytes, 256 glyphs
of 16 rows, one byte per row, most significant bit leftmost -- the layout a
VGA BIOS keeps in ROM and the one `tools/fontdump/FONTDUMP.COM` writes.

| File | Source |
|---|---|
| `ibm_vga_8x16.bin` | FONTDUMP run under DOSBox-X's emulated VGA BIOS, 2026-12-16. Byte-identical to the IBM VGA ROM font (checked against espkvm's dump of it). |

A card's BIOS need not draw IBM's font. A frame from an earlier card in this
rig (tests/fixtures/find-count-psm3-drops-it.jpg) draws N, A, R, S, T, E, K,
`:`, `\`, `"` and `2` differently, so the reader refuses it under this file.
Dump each card's own font with FONTDUMP and add it here, named for the card
(e.g. `ati_mach64_ct_8x16.bin`), then point `VCCTRL_SCREEN_FONT` at it.
