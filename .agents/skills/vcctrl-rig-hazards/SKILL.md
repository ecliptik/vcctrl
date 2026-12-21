---
name: vcctrl-rig-hazards
description: Facts about the vcctrl rig (USB4VC PS/2 bridge, VGA capture stick, DOS 6.22 target) that read as a bug, a success, or a no-op and are actually the opposite. Use before judging target state from a capture/status read, writing or editing DOS batch files this rig runs, or trusting a single frame/keystroke/config file as ground truth.
---

# vcctrl rig hazards

Each of these was found by measurement, cost real debugging time, and is not
guessed at from the code — see `docs/lab/FINDINGS.md` for the underlying
evidence if you need it.

**A black frame is not a black screen.** The capture stick emits flat-black
frames while it is locked to signal or re-syncing, indistinguishable from a
genuinely blank target display in a single still. Never conclude "the screen
is black" from one frame — check `vcctrl video_state` / a short burst for a
run of frames, not a single shot.

**The capture volume survives the source dying.** fps stays flat even after
the signal source is gone — the capture stick keeps producing frames at the
same rate. Do not use fps or frame count alone as a liveness signal for the
target; count *distinct* frames (a diff against a prior frame you actually
looked at), not frame volume.

**A config file is not the running configuration.** Attest the graphics/sound
mode the target is actually running from `vcctrl status` / the mode list the
daemon reports, never from a config file's contents alone — a file can be
correct and stale, or correct and not yet applied.

**MS-DOS 6.22 has no escape character.** `^` is a `cmd.exe`-ism; COMMAND.COM
treats it as a literal character and still lets `<`, `>`, `|` redirect right
through it. A batch line like `ECHO test -^> arrow` does **not** produce a
literal `->` — it writes `test -^` to a file named `arrow`. Any DOS batch
file for this rig that reaches for `^` to protect a redirect character is
silently broken; quote or restructure instead.

**COMMAND.COM parses redirection inside `REM` comments.** `REM (env > CFG by
design)` is not a no-op comment — it creates an empty file named `CFG`. A
`REM` line containing `<`, `>`, or `|` still redirects, even though it
produces no visible output, which makes the resulting file's existence and
size (usually 0 bytes) the only clue it happened.

**Typed input can silently not land, four different ways.** Caps Lock state
on the target inverts the case of everything vcctrl types, with no error
anywhere in the chain. Separately, OCR read off the captured screen cannot
reliably read digits. Neither failure mode announces itself — after typing
something you depend on, verify by a method that isn't the same channel that
might be wrong (e.g. a distinguishing keypress + visual check, not another
OCR read).

Third, measured 2026-08-26: firing several `vcctrl_type`/`vcctrl_key` tool
calls back-to-back without checking that each one landed before sending the
next can drop or merge characters mid-command, even though every call
returns `ok: true`. `MD C:\DOSSAGE\GRAPHICS` landed on the target as
`MD C:\DOSSAGE\GU`, and a `MD C:\DOSSAGE\MUSIC` sent right after it vanished
entirely — three commands' worth of keystrokes had partially collided. A
`vcctrl_shot`/`vcctrl_burst` taken right after confirmed it (see
`vcctrl-mcp-workflows` for why `burst` over `shot` here). The fix is
procedural, not a tool fix: type one command, confirm it landed (screenshot
or `vcctrl_verify_input`), then type the next — don't batch a sequence of
typed DOS commands on the assumption that a returned `ok` means the
keystrokes actually arrived in order.

**A cell inherits its boot profile in ways the harness can't see from
outside.** Two cells can look identical from vcctrl's own vantage (same NET
setting, same apparent sound profile) and still differ, because the actual
witness is the `BLASTER` environment variable set at boot, not anything the
harness observes externally. Don't infer sound-profile identity from harness-visible
state alone.

**vcctrl can know which board is installed, and cannot know which machine is
on the socket.** The rig has one smart plug and swaps boards by hand
(`docs/BOARD-IDENTITY.md`). A power action being "board-scoped" means the
board is displayed alongside the control so a mismatch is *visible* to a
human — it is not, and cannot be, a refusal keyed to which physical machine
is actually plugged in. Don't treat board-scoping as machine-safety.

**A working Ctrl-Alt-Del can take far longer to register than it looks
like it should.** Measured 2026-08-26: three separate sends each produced a
clean, correctly-timed Scroll Lock clear→set cycle (~11-12s apart, matching
`docs/lab/FINDINGS.md` sec. 7) — but the gap between *sending* the chord and
the clear *starting* was as long as 85 seconds on a chord that worked fine.
A short timeout reads a working chord as swallowed and resends into a reset
already under way, which is a race the caller creates for itself, not a
recovery from anything the target did. If you're timing a reboot by hand
(not through `vcctrl_send_file`/`_get_file`, which already carry this fix),
give one send a long wait before concluding it failed.

**A genuine PS/2 hang looks exactly like a lock problem until you check the
lock.** Measured 2026-08-26: `vcctrl_verify_input` failed persistently
("no LED change — the PS/2 link is not carrying keystrokes") while the
Arbiter lock was confirmed free and power/video/board all read healthy —
not the file-transfer lock bug (that one is silent and doesn't touch
`verify_input` directly), a real hang. **The operator's standing recovery
procedure, to follow exactly, not to embellish:** run `vcctrl_verify_input`
once. If it fails, do a single `vcctrl_power` `cycle` (not a soft
Ctrl-Alt-Del — the target isn't listening to it), then run
`vcctrl_verify_input` again. If it now succeeds, proceed normally. **If it
still fails, stop.** Do not retry, do not power-cycle a second time, do not
try a different chord or a longer wait — power the target off (`vcctrl_power
off`) and tell the operator. This is a deliberate one-shot policy, not a
retry loop: the harness does not attempt to recover a genuine hang without
a human, and pretending a second cycle might work where the first didn't is
exactly the kind of automated escalation this rule exists to prevent.

**A hand-written `expect_log`/`set_vars` string is a guess until it's been
read off a real log.** Measured 2026-08-26: an `expect_log` string built
from a spec document's prose (not copied from an actual engine log)
produced a confident, wrong refusal — `returncode=1`, "the cell ran, but
NOT in the configuration this arm means" — on a cell that had in fact run
correctly; the string simply never appeared anywhere in the real output.
Before trusting a new `expect_log`/`set_vars` string for a tag or cell type
you haven't run before, pull one real log for that tag and grep it for the
literal string first. This cost a full extra cell run (reboot, ~130s
gameplay, attestation) to discover the hard way.

**UniVBE is per-video-card, and a stale copy looks exactly like a hardware
defect.** Told by a peer session's own hard-won history 2026-08-26: this rig
swaps video cards by hand, and UniVBE must be re-run (`uvconfig`) after every
swap. A `UVCONFIG.DAT` left over from the previous card can silently produce
a wrong VESA mode or wrong pitch on the current one — a real-hardware-only,
otherwise-inexplicable visual corruption that reads exactly like a card or
driver defect and is neither. Before spending real-hardware time diagnosing
a video/VESA-mode symptom as a hardware problem, confirm the boot log's own
VESA trace (an `oem_string=`-style line if the target logs one) actually
names the currently-installed card's UniVBE, not a prior card's.

**A stable, hardware-only, DOSBox-X-clean video corruption is not evidence
of a hardware defect by itself.** A sibling port on this same rig chased
what looked exactly like a Mach64 hardware/LFB defect — a stable band of
corruption, present only on real hardware, absent under DOSBox-X's software
VESA emulation — for five rounds before finding it was the port's own
engine bug (a cached framebuffer pitch that didn't get re-derived across a
mode-set). The failure shape (stable band, real-hardware-only, emulator-clean)
is exactly what a software stride/pitch bug looks like, not a distinguishing
signature of real hardware being broken — rule out the port's own
mode-set/stride bookkeeping before concluding the rig's video path is at
fault.

**`vcctrl_get_file`'s reboot-into-NET is a blind, unraceable keystroke —
don't "help" a slow one along.** Measured 2026-08-27: the CONFIG.SYS
multi-config menu it types its profile digit into is text mode 03h at 70Hz
and genuinely cannot be captured, so the daemon (and you) cannot confirm
the digit landed. `vcctrl_file_status` showing no progress for over a
minute during the `reboot`/`select`/`attest` phases is normal, not stuck —
`_prove_net()` waits up to 180s (`TRANSFER_TIMEOUT_S`) before failing
clean with `why: "no-net"`, and that failure path works and self-clears.
Power-cycling the target out-of-band to "unstick" a job that's still
inside that window desyncs the blind digit-type from the POST window it
was aimed at, and the *next* boot lands on the wrong profile — turning a
job that would have self-recovered into one that reliably burns its whole
180s waiting for a network stack that was never going to come up. Once a
`vcctrl_get_file`/reboot job shows `running: true`, leave the target alone
until it finishes on its own. See `docs/lab/OPEN-FAULTS.md` sec. 20.

Separately, `vcctrl_verify_input`'s LED round-trip can false-negative
against a target that's genuinely receiving keystrokes: a game running in
VESA graphics mode may read raw scancodes directly and never touch the
BIOS INT 16h path that would toggle Caps Lock, so "no LED change" there
isn't proof the input path is dead — cross-check with a visible on-screen
response to a keypress (a title-screen dismiss, a sprite moving) before
trusting the LED check's verdict while a game owns the keyboard.

**`vcctrl_verify_input` is not a safe no-op against that same foreground
program — it can end its run.** Found and root-caused in the `dosags` port
repo, 2026-09-16 (commits 5f86091, 1f9790d there; verified against this
repo's own source before being written up here): any SDL3-DOS title
replaces the BIOS keyboard IRQ handler for its whole life
(`DOSVESA_InitKeyboard()`), so the round trip cannot complete while it's
running — but the Scroll-Lock keypress the probe sends still physically
reaches the target and lands on the game's own raw-scancode handler as a
real keystroke. Two REFUSED reboot attempts (`vcctrl_get_file`'s own
reboot goes through this same check) against a still-running game were
followed, in the game's own log, by four logged keypresses and an
unexplained early quit — a call that reported "refused, nothing sent" by
its own account still ended the run. **Do not call `vcctrl_verify_input`
as a liveness poll against a target that might have a foreground program
holding the keyboard directly** (any SDL3-DOS title, likely others) —
reach for `vcctrl_shot`/`vcctrl_burst` (screen content) or
`vcctrl_camera_shot` (a genuinely out-of-band witness, see `vcctrl-camera`)
instead, neither of which sends anything to the target. This probe is
still the right, cheap tool for "no program is running, is the link alive
at all" — see `docs/lab/OPEN-FAULTS.md` sec. 27's third addendum for the
full incident.

Fourth, measured 2026-08-27 after a CPU swap to a 486DX2-50: the daemon's
own automated typing (`_prove_net()`'s `type_line()` inside `send_file`/
`get_file`) dropped characters mid-line on a long (~40-char) command,
producing garbage (`C:\MTCPp.` instead of the real command) and a clean but
wrong `no-net` timeout — twice in a row, on a board where the identical
code path had worked moments before on a faster CPU. Root cause:
`capabilities.input.settings.pace_s` (12ms default) is tuned for the
USB4VC bridge's own event-loop drain rate, not for how fast the target's
BIOS keyboard ISR can service its hardware buffer between characters — a
Pi-side constant standing in for a target-side, CPU-speed-dependent one.
See `docs/lab/FINDINGS.md` sec. 43 for the fix (a `pace_s` bump in the
*deployed* daemon config, not this repo's tracked copy) and why it isn't
automatically re-tuned per installed CPU. **After any CPU swap, budget for
re-tuning `pace_s` by hand** — a pace that was safe on the old CPU is not
guaranteed safe on the new one, in either direction.

**A fetched debug log a DOS program opens in append mode can silently mix
two different runs' data.** Measured 2026-08-27, running the same real-mode
game with only its `.EXE` replaced between rounds (graphics/music/settings
left untouched, matching a normal partial-transfer round trip): its own
debug log opened in append mode, and because nothing on the target ever
deletes it between rounds, a log fetched after the *second* round still
contained the *first* round's lines followed by the second round's —
15 total lines, the first 8 byte-identical to the previous round's full
output. Nothing about the fetch (`vcctrl_get_file`, sha256/size-verified)
signals this; the file is exactly the size and content it claims to be, and
reads as one clean run's data unless you specifically check. Before trusting
a freshly-fetched log's *contents* as belonging entirely to the run that
just happened, diff it against (or otherwise account for) whatever the same
filename held before that run, especially for a target whose `.EXE` gets
replaced more often than its whole environment gets rebuilt.

## Short facts about this rig

One line each; each one has cost a session time before.

- **The DOS console normally sits in VGA mode 12h** (640x480x16, framebuffer
  at segment A000), set by AUTOEXEC so the capture stick can lock. A program
  that writes straight to B000/B800 shows nothing. The BIOS mode byte at
  0040:0049 reads 18 decimal there, which is 12h, not "0x18".
- **In mode 12h, INT 10h AH=0Eh with BL=0 draws invisible text** (colour 0 on
  colour 0). DOS's own output uses BX=0007h. Print through INT 21h, or set
  BL=7.
- **RDTSC from a real-mode or V86 DOS program hard-hangs the Gateway under
  EMM386.** PS/2 dies and Ctrl-Alt-Del does nothing; only a power cycle
  recovers. DJGPP/CWSDPMI protected-mode code has run RDTSC on the same rig
  without a hang.
- **Never enter BIOS/CMOS setup, not even to read a setting.** The operator
  forbade it outright; ask the operator for the value instead.
- **The Gateway's DOS has no MOVE and no directory rename.** COPY, check the
  copy against a byte-exact listing (`vcctrl file-refresh`), then DEL. Type
  one command per prompt: writes to a big directory are slow, and a second
  line typed early overflows the 15-key BIOS buffer.
- **Audio reads exactly -91 dB with the target off** (an all-zero buffer).
  That is not a wedged capture; judge a wedge only by -91 after power-on (the
  live floor is about -65 to -72). The PCM ring holds only about 22 s, so
  sample during a cell, not after it.
- **A VGA splitter in the path costs about 38% amplitude and 32% edge
  sharpness.** It attenuates without distorting, and it is fully reversible;
  every brightness figure taken with it fitted is not comparable to one
  without.
- **`vcctrl_pin` protects only from the moment it is called.** It does not
  grow the ring or bring back frames already evicted. Pin before the moment
  you care about.
- **A pinned, full ring refuses the new frames that would show the picture
  came back.** A `frozen` video state is not trustworthy until the pin is off:
  run `vcctrl pin off`, then read the state again. `vcctrl_shot` and
  `vcctrl_burst` repeat one old frame in that state too. Fixed in the code on
  2026-12-21 (OPEN-FAULTS sec. 28); if `vcctrl_video_state` has no
  `dropped_while_pinned` field, the running daemon predates the fix.
- **`stale: false` on a dinspect reading covers USB4VC board changes only.** A
  PCI card or CPU swap is invisible to the daemon; re-scan after any physical
  swap (see the `vcctrl-dinspect-sysinfo` skill).
- **The staged-file queue is daemon-global and survives a failed send.** It
  may hold another session's payload. List it before staging or sending, and
  clear only your own entries, by name.
- **`vcctrl-cell` never types a boot-profile digit.** It checks the profile
  witness and refuses if the machine is not already there; only
  `vcctrl-collect` and `vcctrl-sweep` select a profile by digit.
- **The rig has two separate FTP servers on the same port**: the daemon's own
  embedded server on the daemon host (the routine VCGET/VCCHK/VCLIST tier) and
  a bootstrap server on the control host (the only repair path for the
  routine tier without a card swap). They have different credentials; don't
  mix them up.
- **Restarting vcctrld takes about 90 s.** The capture ffmpeg child ignores
  SIGTERM and systemd waits out its stop timeout. That is not a hang.
- **After a 512x384 UniVBE program exits on the Mach64, the monitor can stay
  dark for 5+ minutes** while DOS carries on (sdlports, DOSKUTSU FR1,
  2026-12-16: the batch ran FONTDUMP and got back to the prompt unseen). A
  dark frame after such a run is not a hang; check progress another way.
- **The daemon host has no internet route.** Fetch packages and files on the
  control host and copy them over; anything needed at the bench must already
  be on it.
