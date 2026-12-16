# Video BIOS fonts for common/vcscreentext

One file per drawing of the 8x16 character generator: 4096 bytes, 256 glyphs
of 16 rows, one byte per row, most significant bit leftmost -- the layout a
VGA BIOS keeps in ROM and the one `tools/fontdump/FONTDUMP.COM` writes.

| File | Source |
|---|---|
| `ati_mach64_ct_8x16.bin` | The Gateway 2000's ATI Mach64 CT (264CT) BIOS, with UniVBE 6.70 loaded: FONTDUMP run by sdlports at the end of DOSKUTSU FR1, 2026-12-16. sha256 `5eba3842160683f847d73d263c2ee9e511891307218f1db3e7ede04e71e3ff3b`. Differs from IBM's in 755 bytes. |
| `ibm_vga_8x16.bin` | FONTDUMP run under DOSBox-X's emulated VGA BIOS, 2026-12-16. Byte-identical to the IBM VGA ROM font (checked against espkvm's dump of it). |

A card's BIOS need not draw IBM's font. The Mach64's
(tests/fixtures/find-count-psm3-drops-it.jpg) draws N, A, R, S, T, E, K,
`:`, `\`, `"` and `2` differently, so the IBM file refuses that frame and the
Mach64 file reads it exactly. After a video card swap, dump the new card's
font with FONTDUMP and add it here, named for the card. The reader tries
every file here, so nothing needs configuring.
