# What a Gateway round can record

> This document is one project's record of its own physical system -- specific hardware, specific findings, not a general reference. See `docs/HARNESS-STANDARD.md` for the target-agnostic contract this system implements.

Measured 2026-12-21 with the Gateway on for about five minutes, unless a row
says otherwise. The VGA capture stick is dead (see `CAPTURE-SWAP.md`), so this
is the list until the LINDY 38284 arrives.

| Source | State | Rate | Use it for | Blind spots |
|---|---|---|---|---|
| Room camera | works | 29.5 fps at the Pi; 27.8 fps received over `/cam.mjpg?fps=30`; 8 fps without `fps=` | what is on screen, in colour, 1920x1080, at 60 and 70 Hz | below |
| VGA capture | **down** | -- | nothing | `vcctrl shot`, `burst`, `record` and the frame ring all depend on it |
| Sound capture | **down** | -- | nothing | it is on the same stick; the Pi has no other audio input, and the camera has no microphone |
| The program's own log | not re-tested | the program's own | fps and frame times: the only trustworthy source | fetch it with `vcctrl_get_file`; check it holds one run only |
| Input log | not re-tested | per command | when each key was sent | says sent, not received |
| Keyboard LEDs | works (`verify_input` passed) | daemon polls at 1 s | proof that the machine is taking keys at a prompt | never probe during a game: the key reaches the game |
| Power (Wemo) | works | on request; the plug's own reading lags | on or off, 0 mW after a round | not a timing source |

## Is the camera enough for a round?

Enough to **watch** a round: did it boot, did the program start, which screen
is it on, did it crash back to DOS. Not enough to **measure** one.

- Text: a person can read the console, except about the top fifth of the
  screen, which is too dark. Put output lower down (print blank lines first).
- OCR: not for numbers. It read 100 as `108`, 220 as `226` and DMA as `DHA`.
- Speed: about 34 ms between frames, 70-87 ms at worst. A stall of a few tenths
  of a second should show. Frame rate, single dropped frames and tearing do
  not: the game refreshes at 70 Hz and the camera sees 30 [inferred; no game
  was run].
- Colour: hues come through (blue as blue). Brightness does not: the picture
  is dark and uneven, so never compare pixels with a VGA capture.
- Nothing is kept. There is no ring, `pin` or `record` for the camera: save
  the stream yourself while the round runs, e.g.
  `timeout 120 curl -sk "$WEB/cam.mjpg?fps=30" -o round.mjpg`
  (about 4 MB/s on a mostly plain screen, more on a busy one).

## Running cells on the camera

`vcctrl-cell ... --witness camera` (MCP: `witness="camera"`) reads the screen
through the room camera. Without it, a cell with no VGA capture refuses, as
before. No digit the camera read decides anything: DOS compares each value
itself (`FIND`'s exit code) and answers in words, and the run proves both
answers on known cases first. The output and the `.HW` record name the camera
as the witness, and the mid-cell picture is saved as `cell-<TAG>-camera.jpg`.

Checked on the Gateway 2026-12-21: a correct value passed, `108` asked for as
`100` was caught, and set and unset variables were told apart. **A whole cell
passed on 2026-12-21** (VCT2: launch, replay, clean exit and both
`--expect-log` strings; 185 s after launch, under 10 minutes in all). The cell
before it sat at the title menu: the card's `DOSKUTSU.EXE` is from 2026-08-26
13:55, before the variables were renamed to `DOS_PORT_*` at 18:24 that day, so
it ignored the replay and log tag. VCT2 used `DK18P.EXE`. It costs about 45 s per
variable, plus about 90 s of calibration. `vcctrl-sweep` and
`vcctrl-collect` have no camera witness.

## Running a batch of several programs

`vcctrl-cell ... --batch SECS` (MCP: `batch_s`). Without it a cell allows 400 s
after its mid-cell picture, taps Num Lock while it waits, and takes an answer
from DOS as the end. DOS also answers between two programs, so a batch would be
called done after the first, and the next commands typed into the second.

With `--batch` nothing is typed from launch until the batch's last line,
`C:\DRIVERS\CELLDONE.COM` (`dos/celldone.asm`, on the card since 2026-12-21),
switches Num Lock on. A timeout or a restart is reported as such, and nothing
is typed then either. Allow for the real machine being slower than DOSBox-X.

Checked on the Gateway 2026-12-21 (VCT3): two short DK18P runs in one batch,
seen as done after 52 s, and the second run's log attested. A longer batch has
not been run this way yet.

## Seen once: a power-on that did not start

2026-12-21 13:23 PST, about 13 minutes after a power-off: the Gateway drew
26.7 W but showed no picture, no keyboard lights and no network for over
three minutes. One 20 s power cycle and it started normally. Cause unknown.
After a power-on, check `verify_input` before starting a round.
