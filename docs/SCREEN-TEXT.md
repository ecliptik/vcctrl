# Reading DOS screen text by its font

`common/vcscreentext.py` reads a captured DOS text screen by matching each
character cell against the video BIOS's own 8x16 font, not by OCR. Tesseract
reads this console's 0 as 8 and V as U (`bin/vcctrl_common._ocr_norm` folds
those together to cope); a font match reads them exactly. The idea comes from
espkvm's `kvm_screentext`; this is a separate implementation, because an
analog VGA capture is not a pixel-exact HDMI picture.

## How it reads

- Finds the 80-column grid: mode 12h (80x30 at 640x480, this rig's console)
  or mode 03h (80x25, 9-dot cells at 720x400). The phase comes from the rows
  and columns VGA glyphs leave empty; the MS2109 stick landed the grid 14
  lines low.
- Correlates each inked cell, in greyscale, with every glyph at the nine
  one-pixel shifts around its position, as drawn and inverted (highlighted
  bars).
- Reads a cell only at correlation 0.96 or better, with a 0.02 lead over the
  next different glyph; otherwise the cell is UNSURE (U+FFFD). A screen whose
  inked cells read under 90% is refused (`ok: false`) with the reason.

## Measured, 2026-12-16

On the one real capture in the repo (`tests/fixtures/find-count-psm3-drops-it.jpg`,
MS2109 stick, the Gateway's ATI Mach64 CT), every glyph that card draws the
same way as IBM's VGA font correlated at 0.97 or better, and every glyph it
draws differently at 0.93 or worse. Before the threshold sat in that gap,
five of those eleven came back as the wrong character. Under the IBM font
the frame is now refused, the reason says to dump the card's font, and every
character it did read is right.

With the card's own font (`common/fonts/ati_mach64_ct_8x16.bin`, dumped with
FONTDUMP during the DOSKUTSU FR1 round, 2026-12-16), the same frame reads
all 92 inked cells exactly. Synthetic mode 12h, 03h and inverse-video screens
read exactly.

**Not yet measured:** any frame from the LINDY + MS2130 chain (see
`lab/CAPTURE-SWAP.md`), or a second real Mach64 frame.

## Using it

- `bin/vcctrl_common.read_screen(shot)`: the font read when every inked cell
  matched, else tesseract as before.
- `tools/screentext/screentext FRAME.jpg [--font F]`: read one frame and show
  why it refused.
- `VCCTRL_SCREEN_FONT`: one font file to match against. Unset (the normal
  case), every font in `common/fonts/` is tried, and the first that reads
  every inked cell wins. A font that isn't the card's own leaves the glyphs
  it draws differently unread, so it can't win by mistake.
- `vcctrl_screen_text`: the same read as an MCP tool, refusals and UNSURE cells
  included.
- `tools/fontdump/FONTDUMP.COM`: run on the target to dump the installed
  card's font.

The reader needs numpy and PIL where it runs: on the control host, or in the
MCP server's own venv on the daemon host (`vcctrl_screen_text`,
`MCP-SERVER.md`). `vcctrld` itself never loads it.
