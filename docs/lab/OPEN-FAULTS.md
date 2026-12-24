# Open faults, and what to do about them

> This document is one project's record of its own physical system -- specific hardware, specific findings, not a general reference. See `docs/HARNESS-STANDARD.md` for the target-agnostic contract this system implements.

`FINDINGS.md` records what happened. **This file is the forward-looking half:
what is still broken, what is worked around rather than fixed, and what to
check before trusting a result.** If you are picking this up cold, read this
before running anything measured.

Last reviewed 2026-08-27.

---

## 1. `vcctrld` aborts with a glibc double-free  — NOT SEEN SINCE THE 2026-08-24 FIX, cause of the first two inferred

> **Reviewed 2026-12-21.** No abort since 2026-08-24 09:39, and the
> one-thread websocket rewrite below was deployed that evening.
>
> - Cores are armed on the running daemon (`Max core` unlimited, the
>   systemd-coredump socket active) and none is stored.
>   `/var/lib/systemd/coredump` was last modified 2026-08-24 09:39:59, the
>   minute of the third abort. Storing a core changes that time; the tmpfiles
>   clean-up is understood to put it back [not tested].
> - The journal only reaches back to 2026-12-16, so it is not evidence for
>   the months before.
> - **The two aborts of 2026-08-20 probably had the same cause [inferred, not
>   reproduced].** The TLS listener and the websocket on by default landed on
>   2026-08-19 (`9e2d571`, `9dd265e`), the evening before. Both aborting runs
>   had browsers connected; the clean 73.6-minute run had none. Two threads
>   used one `SSL*` on every such connection until the rewrite. What the
>   browser-shaped stress runs connected to (TLS or plain port) is not
>   recorded here, so their clean result does not settle it.
>
> Nothing to do unless it fires again. If it does, start with `pi/core.sh`.

    double free or corruption (top)     23:09, after 32 min / 1m13s CPU
    double free or corruption (!prev)   23:43, after 28 min / 3m10s CPU

Two aborts in 62 minutes on 2026-08-20, both SIGABRT, both auto-restarted by
systemd in ~3 s. `PIL._imaging` is loaded; **no thread was inside PIL at the
abort** — glibc raises on whoever calls `free()` and finds the arena damaged,
so the corrupting write happened earlier on another thread.

**If it fires, do this FIRST, before anything else touches the box:**

    pi/core.sh              # newest vcctrld core, `thread apply all bt`
    sudo journalctl -u vcctrld --since '-45 min'   # faulthandler stacks

Cores are armed and `libc6-dbg` + debuginfod are installed, so Pillow's frames
resolve. **Verify on the RUNNING PROCESS, not the unit** — the unit reports the
*hard* limit and Debian's soft limit is 0:

    grep 'Max core' /proc/$(systemctl show vcctrld -p MainPID --value)/limits

Both columns must read `unlimited`. This is why the first abort left no core
despite the unit looking configured.

**What is ruled out:** not a deploy, not the ring-eviction change (a dict of
names to timestamps, no `free`).

**The daemon lifetimes, from the journal:**

    136204  22:36:51 -> 23:09:03   32.2 min   ABORT (top)     cells + browsers
    143721  23:15:03 -> 23:43:15   28.2 min   ABORT (!prev)   cells + browsers
    167771  23:43:18 -> 00:56:52   73.6 min   clean           12 cells, 2 collects,
                                                              a 216 MB AVI mux,
                                                              NO browsers

**The clean window is 73.6 minutes, not the 55 quoted earlier**, and it
carried more harness load than either aborting window: twelve cells, two
NET-boot collects, and a 216 MB mux, including a period with the ring raised
to 335 MB. It beats both abort intervals by better than 2x.

**What is not ruled out:** the websocket frame streamer, which hands ring
bytes to SSL from a thread that is not the capture reader.

**The combination present at BOTH aborts has never been tested**: cells
running AND streamers connected. vckvm's 12.2-minute stress had streamers and
no cells; the 73.6-minute clean window had cells and no streamers. Neither
arm reproduces it alone, and nobody has run both together. **None of this is a
controlled test and it should not be presented as one.**

**A cell that straddles a restart still finishes and writes a plausible
number** — one did, 122,485 bytes. `roundR/run.sh` pins the daemon's MainPID
and refuses to continue across a change. Keep that guard in any new runner.

### The combination run of 2026-08-21 19:16 — CEILING WRITTEN BEFORE THE RESULT

Three arms together for the first time, daemon 519329:

    real-frame decode stress   ~2,900 decodes/s, ~790/s FAILING on the
                               GENUINE short frame the hardware emitted,
                               interleaved with good frames at the system's ratio
    inputload                  4 threads, uinput + LED reads
    2 browser-shaped tabs      video + audio ws, /state.json, /shot.jpg,
                               reviewing tab on /timeline.json

**What this arm has that no previous one did:**

- **Real byte churn.** 52.0 KB/frame, `distinct 90/90` — ABOVE the game's
  ~44 KB and far above console's ~17. Age eviction is freeing 52 KB objects
  thirty times a second. This is the axis the morning's ceiling said was
  "not the combination at reduced byte churn", and it is finally open.
- **The genuine artifact**, not constructed mutants.
- **All three load types at once**, which neither abort window ever lacked.

**What it still does NOT have, stated in advance:**

- **`inputload` is running at 27-29 ops/s, not the 57 it managed alone** — the
  Pi is saturated by the decode stress. **A null from this arm is a null at
  half the input throughput previously measured.**
- **No cells are running**, so there are no mode transitions. Every real
  malformed frame ever observed came from a cell boundary; here they are
  supplied artificially instead.
- **~790 failures/s against roughly 2 per cell naturally** — about five orders
  of magnitude above the natural rate. That is the point of a stress, but it
  means the *allocator pattern* is not the service pattern however well the
  good/bad ratio is matched.

**If it runs 55 minutes clean:** thousands of synthetic mutants did not abort,
and roughly 2.5 million real-frame failures did not either. **That is about as
strong a negative as this mechanism can be given** — and it is still a bound,
not an exoneration.

### RESULT: it ran clean. 2.69 million real-frame failures, no abort.

    daemon 519329, NRestarts 0, spawns 1, up 2h16m, zero abort lines

    real-frame arm   55.0 min   2,687,682 GENUINE malformed-frame decode
                                failures (814/s), interleaved with
                                7,215,513 good decodes
    input arm        53.6 min   92,009 ops, 0 errors
    browser arm      55.1 min   72,207 video frames, 329,976 audio chunks,
                                1,029 shots, 1,029 lastgood, 253 timelines

Load average north of 7 on a 4-core box for the whole window.

**THE MALFORMED-FRAME HYPOTHESIS IS AS CLOSE TO SETTLED AS IT CAN GET WITHOUT
A CORE.** Thousands of synthetic mutants, then 2.69 million real ones, plus two
genuine truncated frames that reached Pillow through the live system during
actual cells. **A decoder overrunning on a malformed frame is not what aborted
that daemon.**

> **READ IN HINDSIGHT — 2026-08-24, once the SSL_free race was found.** The
> hypothesis was not weak. It was well-formed, cheaply falsifiable, and
> hammered harder than anything else in this file. It was aimed at the wrong
> subsystem. **"We tested it hard and it never reproduced" reads as an
> exoneration of the code under test, when it is equally evidence that the code
> under test was never involved** — and those two want completely different
> next moves. The first says look harder here; the second says look somewhere
> else. Everyone examined the data; the fault was a close racing a read in the
> plumbing, in a path nobody had put an arm on. **The faulting path had no test
> arm, no counter and no stress harness; the exonerated one had all three —
> instrumentation attracts the search to the instrumented side, so the
> best-lit component absorbs the effort while a dark one holds the fault.**
> Where a negative is this comprehensive, spend the next hour widening the
> search rather than deepening it: ask which subsystems have no arm on them at
> all. (Framing from the benchmarking session, now its harness standard 11.1.)

**AND THE COMBINATION IS FINALLY TESTED** — cells-shaped input load, browser
clients and heavy decode simultaneously, which is what was present at both
aborts and had never been run together. **Both aborts happened at 32 and 28
minutes under a load LIGHTER than this one in every dimension we can measure**,
which makes "it is load-related" harder to hold, not easier.

**The model was wrong too, not just the mechanism.** `decode_errs` stayed at 1
for the entire 55 minutes — no new malformed frames, because **nothing changed
video mode**. Both frames ever observed came from a cell teardown, 11 and 13
seconds before exit. **That is a mode-transition artefact on a schedule, not a
rate.** "Malformed frames arrive at some frequency" was never the right model.

**What remains is the armed core.** It fires once and names the frame, and it
is worth more than any further stress either session can design. We have run
out of hypotheses that are cheap to test.

### The hunt of 2026-08-21: four arms, no reproduction

Run against one daemon (214909, `NRestarts 0`, target powered OFF):

    B  well-formed decode   ~3,800 decodes/s          85 min   4.1M decodes
    A  browser-shaped tabs  video + audio ws,
                            /state.json, /shot.jpg,
                            reviewing tab             50 min   65,700 video frames
                                                              299,983 audio chunks
                                                              3,868 polls
    C  input path           56.8 ops/s uinput
                            writes + LED reads      48.6 min   166,021 ops, 0 errs
    D  malformed decode     ~1,500 attempts/s,
                            ~700/s failing,
                            grow-dominant SOF         35 min

Track A logged **966 `http-err` over 50 minutes and every one is the
`/shot.jpg` 503** described above. Expected, not a fault -- recorded here so
nobody later reads the count as one.

**Not reproduced under any of them, alone or combined. This is a bound, not an
exoneration.** What it does NOT cover:

- **A live source.** The ring held the stick's uniform 14.7 KB no-lock
  constant, against 35-54 KB of real game screen. Age eviction was freeing
  roughly a third of the real churn, thirty times a second.
- **`/shot.jpg`**, which returns 503 on an all-duplicate window and
  short-circuits *before* any decode. Never exercised.
- **A real cell**, as opposed to cell-shaped input load: no mid-cell `shot` on
  a live frame, no OCR over real screen content.

### The leading hypothesis, and the measurement that will settle it

A glibc double-free is heap **metadata** damage — characteristically a write
past an allocation. The only third-party C extensions are Pillow's and
evdev's. **The daemon's entire frame validation is SOI + EOI + 128 bytes**, so
a garbled frame off the capture stick reaches `Image.open` in four places, and
**every decode failure is swallowed by a bare `except` with no counter.**

Frames pulled from a recorded AVI are **well-formed by selection** — they
survived being muxed — so a stress built on them cannot test this however fast
it runs. Two measurements that shape the fuzzing:

- **Pillow refuses extreme SOF growth** (`DecompressionBombError` above
  ~178.9M pixels), so those mutants never reach the decoder.
- **Shrinking a SOF makes the decoder read FEWER MCUs and stop early** — safe.
  **Growing it moderately (2x-8x) makes it fabricate output while its input
  runs dry**: a rewrite to 2560x1920 produced 4.9M pixels from entropy data
  for 307,200. That is the direction worth hammering.

`video state` now carries **`decode_errs`** and **`decode_last`**.

**THE PREMISE IS CONFIRMED AND THE MECHANISM IS LOOKING WRONG, 2026-08-21.**

Two malformed frames have now reached the decoder through the real system, and
both were caught:

    T1 / S2B    17:29:12   11 s before the cell exited
    YIELD / YA  18:57:16   13 s before the cell exited

**Both at the same point in a cell: the game tearing down 640x480 and DOS
returning to text.** Not gameplay, not the prompt. A VGA mode change alters
pixel clock, sync polarity and line count mid-capture.

**The artifact is SHORT, not corrupt.** Every marker valid and in order, SOF
correctly declaring 640x480, 23,636 bytes of entropy data, ending `ff d6` RST6
then a genuine `ff d9` EOI. Exactly what a capture device produces when it
flushes a partial frame at a mode change and terminates it cleanly.

**So the daemon's filter can never catch these.** SOI, EOI and >=128 bytes are
all satisfied by a frame missing half its picture. The gate is not wrong; it
checks properties this failure preserves.

**AND THE DAEMON DID NOT FALL OVER — EITHER TIME.** It decoded as far as it
could, raised, counted it, kept the bytes and carried on. The second time,
`/timeline.json` — the site that received it — was under continuous load from
two browser tabs. Together with a fuzz corpus of thousands of far nastier
mutants surviving the same call sequences without an abort:

**The malformed-frame hypothesis has a confirmed premise and a mechanism that
is looking wrong.** Malformed frames reach Pillow in normal operation, roughly
twice per cell, and nothing has ever come apart. **Do not read the confirmed
premise as support for the crash theory** — it is the opposite.

**FIRST LIVE-SOURCE READING, 2026-08-21.** Snapshotted before a restart
destroyed it:

    daemon 388273, up 22,419 s, state locked
    frames 672,372 total, ~37,000 of them live 640x480
    decode_errs 0    decode_last null    spawns 1    no abort

**Zero decode failures across ~37,000 real frames of live game content**, with
age eviction freeing 40-60 KB objects thirty times a second throughout — the
byte-churn condition present at both aborts, sustained for 22 minutes without
incident. Three measurement cells ran inside that window.

**This is a real null on the exact input the hypothesis is about, and the
hypothesis is looking weak.** It is not a week and it does not close the
question, but it is no longer "no data".

**A zero reading only counts with a LIVE SOURCE.** With the target off the
stick emits well-formed JPEG for its no-lock constant, so there is nothing
malformed to count and a clean counter means nothing. **Zero after a week of
real sessions kills the hypothesis; zero on a dark system is an artifact.**

### The abort of 2026-08-24 had a mechanism, and the fix for it was inert

    free(): invalid next size    09:39:57, raised from SSL_free

A different signature from the two above and the first one with a **named
mechanism**. `SSL_free` reached through a Python attribute rebind is an
`SSLSocket` being deallocated. On the TLS port one OpenSSL `SSL*` is shared by
two threads — the frame pump in `_ws_frames` and the input reader in
`_ws_input` — and `serve_ws`'s `finally` closed that socket while the reader
was sitting in `SSL_read` on it. A close racing a read frees the object out
from under a thread that is still inside it.

`wlock` never covered this. It serialises WRITERS against each other; the
reader is neither a writer nor joined.

**55130a3 wrote the right fix into the wrong function and nobody ran it.**
The teardown — stop, join, then close — landed in `TLSServer.get_request`,
which has no `reader` and no `self.lock`, and it removed the `sock.close()`
that was there. So for three days:

- **`serve_ws` still closed the socket under a live reader.** The double-free
  was never actually fixed, while the commit message said it was.
- **Every failed TLS handshake raised `NameError`.** socketserver's
  `_handle_request_noblock` wraps `get_request()` in `except OSError` and
  nothing wider, so that escaped `serve_forever` and killed the accept
  thread — with `tls_up` still True in `/state.json`. **One stray probe on
  8443 takes the KVM off the air while it reports itself up.** That is a
  worse fault than the one being fixed, and it was introduced by the fix.

The commit was never deployed (eight cells were uncollected), which is the
only reason the listener bug was not also observed on the system.

**Both halves are now in the right place, and both are covered by tests that
were checked against the broken code first.** `test_core.py` asserts the
teardown ORDER against a real socketpair rather than the presence of a
`join` — a source-text check for "join" passes against 55130a3, because the
join was in the file the whole time.

**The join closed the teardown race and left the larger one open** —
concurrent `SSL_read` and `SSL_write` on one `SSL*`, which was happening every
connection, all the time, and which no lock in that design touched. `wlock`
serialised the two WRITERS against each other and nothing else. That is fixed
now; see the rewrite below.

**What this does NOT explain:** the two aborts of 2026-08-20. Those were
`double free or corruption`, not `invalid next size`, and the 73.6-minute
clean window carried browsers' predecessors but no streamers. Do not fold
them into this diagnosis because a nearby mechanism was found — that is the
same move that made the malformed-frame hypothesis look strong for a week.

### The rewrite: one thread owns the socket — 2026-08-24, DEPLOYED 19:06

`serve_ws` no longer starts a reader thread. `_ws_frames` and `_ws_input` are
merged into `_ws_pump` plus `_ws_handle_input`, and one thread owns the socket
for the connection's whole life with `select` driving both directions. The
wait between frames is a `select` on the socket with the time until the next
frame as its timeout, so client input still wakes it immediately rather than
waiting out a sleep.

**This removes the hazard rather than serialising it.** There is no second
thread, so there is no read racing a write on one `SSL*`, no teardown race,
and no join. `wlock` and `_NULLLOCK` are gone — they only ever covered
writer-against-writer.

**`ws.reader_stuck` is gone from `/state.json`.** It counted a teardown that
left a descriptor open because a reader would not exit in 2 s. There is no
reader, so it could never increment again, and **a counter that cannot move
reads as "checked, and fine"** — which is worse than not being there. If you
have a check watching that field it will now read as ABSENT, and absent is the
correct answer. Watch `ws.last_error` and `ws.dropped` instead.

**Kept deliberately, and they are load-bearing:** the drop-rather-than-queue
rule, the ten-second continuous-unwritability stall test that closes an
abandoned socket, and the applied-rate echo. The client protocol did not
change; `kvm.html` needed no edit.

**The test asserts ownership, not the presence of a `select`.** Every touch of
the socket records its thread id and there must be exactly one, with a control
first that the connection really carried both directions — a socket nothing
touched trivially has one owner. Against the two-thread version it reports
"2 threads, 13 touches" and fails.

**DEPLOYED 2026-08-24 19:06:44**, committed first as `fdb3472` so the Pi is
running code that exists in a commit.

**VERIFIED ON HARDWARE, and the handshake one is the fix demonstrated rather
than argued.** Three stray plaintext probes at :8443 make `wrap_socket` raise
inside `TLSServer.get_request` — the exact path that raised `NameError` before.
`/state.json` returned 200 before and after all three. Under the previous code
the FIRST probe kills the accept thread while `tls_up` goes on reporting True.

    :8443 /state.json          200 before and after 3 failed handshakes
    ws.reader_stuck            ABSENT from the payload, not zero
    rate echo                  asked 40 -> told 30.0; asked 2 -> told 2.0
    ping/pong                  correct payload, 0 ms (the pong changed threads)
    pacing, idle box           asked 2.0 fps, got 2.00; 41/41 distinct
    a keypress                 typed at the prompt, READ OFF THE SCREEN,
                               then backspaced away

**Under adversarial load it is indistinguishable from an idle box.** A
14-file transfer job ran alongside a watched stream — 78 s of driving input
(14 typed lines, LED polls at 2 Hz, the target running FTP.EXE) between two
reboots. Alignment is not fitted: the job's own boundaries at +0 s and +136.4 s
land on independently logged `frozen` transitions at monitor t=69.4 and
t=205.8.

    frames        4-6/s against an asked 5.0, never sagged
    distinct      equal to the frame count every second
    worst gap     0.25 s, against 0.24 s on the quiet baseline
    ping RTT      0 ms; over 118 pings the MAXIMUM was 1 ms
    after         ws opened 4 / closed 4, last_error null, decode_errs 0

**What that is worth, stated plainly: it is one 78-second window with 14
transitions.** It bounds the starvation question — frames stalling while input
is driven, or input queueing behind frames — on the one shape that was run. It
does not prove the race gone and was never going to. **The argument for the
race is constructive: there is no second thread, so there is no read racing a
write.** The run's real job was catching what the rewrite BROKE, and it caught
nothing.

### Coordination hazard: a change-detector cannot tell an upgrade from a fault

`pi/inputload.py` and `roundR/run.sh` both halt on a MainPID change and print
"run pi/core.sh before anything else touches the box". **A deliberate restart
fires that banner verbatim**, and it lands in the log as a false reproduction
that outlives everyone's memory of the evening. Stop PID-watching runners
before any planned restart, and confirm they are down first.

### Ruled out

- **Not a bad deploy.** 167771 is byte-identical to 143721 and ran 73.6 min
  clean. The code did not change between an aborting run and a clean one.
- **Not `_read_pcm`/audio, on stack evidence.** There is only ONE stack dump —
  faulthandler was armed after the first abort — and the PCM reader is a
  permanent thread that sits in a healthy daemon's stack right now. The audio
  *streaming* path is still untested; the stack is simply not evidence for it.
- **Not `self._chg`.** Concurrent `/timeline.json?change=1` could raise
  `RuntimeError: dictionary changed size during iteration`. Real bug, now
  locked — but it raises, it does not corrupt.

---

## 2. `type_text` cannot produce a requested case  — FIXED 2026-08-24

`vcctrl type` makes uppercase by holding SHIFT; **Caps Lock inverts SHIFT**;
and `at_prompt()` toggled Caps Lock as its probe. The case of everything the
harness typed depended on a bit the prompt detector was flipping. It cost a
transfer: a verification copy asked for as `HELLO.TXT.CHK` arrived as
`hello.txt.chk`, and the wait then timed out on a transfer the server log
showed completing.

**THE FIX: `at_prompt()` PROBES WITH NUM LOCK.** The daemon's character map
contains no keypad codes at all, so `type` is immune to Num Lock state, while
Caps Lock inverts every letter. INT 09h services all three lock keys
identically, so the probe keeps the only real signal it has — detecting a
program that has hooked the vector. Caps Lock and Scroll Lock were both spoken
for: `arm_leds()` arms Caps Lock HIGH so POST clearing it is the reboot edge,
and RDYPULSE sets Scroll Lock as readiness. Num Lock was the free bit.

**The cost, and it is the only one:** anything that SENDS a keypad key becomes
sensitive to Num Lock where it was not before. Checked in both directions
before landing — no path in this repo sends a `kp*` key, and the boot-menu
digit, the one keystroke that decides which hardware profile a measurement
runs under, resolves to `KEY_1`..`KEY_9` on the number row. Both are asserted
by tests so a future keypad user finds out from a red suite.

**`FIND /I` REMAINS MANDATORY.** The harness has stopped being *a* cause of
case corruption; it has not become the only possible one. The operator can
press Caps Lock at the KVM and a DOS program can set it, and a case mismatch
still returns "not found", which is indistinguishable from a real absence. Do
not rely on the case of a `SET` *value* either.

> **THE FIX THIS FILE USED TO PRESCRIBE WOULD HAVE MADE THINGS WORSE, and
> that is worth more to you than a corrected sentence.** It said: *"the daemon
> should read the LED and invert the shift for letters."* **That fix was built
> on the phantom below.** It would have inverted the case of everything typed
> on the strength of a value that may never have been a reading of the target
> at all — silently, confidently, on a fresh daemon, in exactly the conditions
> where that value is least trustworthy. A prescription can be wrong in a way
> that is invisible until you find the thing underneath it, and this one sat
> here looking sensible for as long as the file has existed. The fix that
> landed removes the dependency instead: nothing has to read a lock-key state
> to know what case it typed.

### The Caps Lock reading is a phantom — GATE FIXED, ACCURACY STILL OPEN

**`vcctrl leds` reported `capslock: 1` while the target's Caps Lock was OFF.**
Found by prediction rather than by noticing: before typing at the prompt the
prediction was written down — unshifted `vcctrl6` should render `VCCTRL6` if
caps is on — and it came back **lowercase** on the glass.

The tell was in the same payload all along: **`changes: 0` and
`changed_at: null`.** The daemon had witnessed ZERO lock-key transitions that
lifetime. The byte only arrives on a change, so with no change ever seen that
`1` is the Pi's virtual keyboard device default and **has never been a reading
of the target at all.** Scroll Lock reads 1 the same way.

**AND SOMETHING ACTS ON IT.** `type_line()` on the transfer path reads that LED
and TOGGLES Caps Lock if it reads True. So a phantom 1 means every transfer
has been sending a real Caps Lock keystroke to the target before its first
command. Harmless in DOS and invisible on screen — but it is **an input the
machine receives**, not a number sitting in a dict, so do not write it up as
cosmetic. (That half is the vckvm session's finding, on its own code.)

**The rule that follows, and it is broader than the case question:** the LED
value has never been witnessed to change this daemon lifetime, so **nothing
that reads it should be treated as reading the target until somebody proves an
edge.** Same discipline that fixed the return reboot on the same day — arm the
bit first, so that clearing it is an edge rather than a level that was already
set.

**IT IS NOT STALENESS, AND IT IS NOT THE PROBE MUTATING ITS CHANNEL.** Those
are the two failures already on the books — a reading from the wrong epoch, and
`at_prompt()` toggling the bit whose value it is reporting. This is a third and
it is worse than either: **a value that belongs to NO epoch.** Nothing ever
wrote it. It is the virtual keyboard's initial state, published in the same
shape as a measurement, and no amount of re-reading it will improve it.
(Distinction from the benchmarking session, which has since written it into
the harness standard as 7.2.2f, `f84d958`.)

**So the requirement, for anything that maintains state by observing changes:**
publish the transition count and the last-changed time BESIDE the value, and
**treat zero observed transitions as UNKNOWN rather than as the initial
value.** The daemon already does the first half, which is the only reason this
was catchable — `changes: 0` was sitting next to the phantom the whole time.
It is the second half that was missing, here and in every consumer.

**So `FIND /I` stays mandatory, for a different reason than section 2 gives.**
Not only because Caps Lock inverts SHIFT, but because the harness's belief
about Caps Lock may be unrelated to the target's. **A reading nothing has ever
witnessed still prints as a number, and gets quoted later as though somebody
looked.** The typed character on the screen is the only direct evidence.

#### The root cause: one line outside one `if`

`_sample()` guarded the change RECORD with "the first sample of a daemon's
life is not a transition" and did **not** guard the PROOF FLAG three lines
above it:

    if values != prev:
        LedsCapability._seen_values = dict(values)
        LedsCapability._proven_epoch = epoch     <-- set by the FIRST sample
        if prev is not None:
            ...the change record...              <-- correctly guarded

The first sample always differs from `None`, so **every daemon proved its own
channel by reading it once.** The field's name said proven; its value meant
"a sample differed from the one before it". That is why `changes: 0` could sit
beside `available: true` — two facts from the same deque, disagreeing, three
lines apart.

**IT TOOK BOTH HALVES AND EITHER ALONE WAS A NO-OP.** Measured against four
builds, on a device whose lock LEDs never move:

    neither fix          available=True   capslock=1   changes=0
    move the line only   available=True   capslock=1   changes=0
    fix the gate only    available=True   capslock=1   changes=0
    both                 available=False  why=unproven values ABSENT

Moving the line makes `_proven_epoch` stay `None` — and the old gate skipped
its check entirely when it was `None`. Fixing the gate alone leaves the first
sample setting a real epoch, which matches and passes. **A half-fix reproduces
the phantom's exact signature**, so anyone verifying this by observing that
the symptom is gone can be looking at an unchanged system. Check both halves.

**The invariant that now makes them unable to disagree: `available: true`
implies `changes >= 1`.** It is asserted directly, with a positive control, so
a gate that refused everything for ever would not score full marks either.

**Two consumers were reading the phantom and acting on it**, which is what
made it dangerous rather than merely wrong:

- `type_line()` reads the LED and PRESSES Caps Lock if it reads set, so a
  phantom sent a real keystroke to the target before every transfer's first
  command.
- `arm()` SKIPPED its press when a retained value said "already set", so POST
  cleared a bit that had never been armed, no edge occurred, and the run
  refused `no-reset` — "the machine never reset" about a machine that rebooted
  perfectly.

**And `arm_leds()` classified the honest new answer in the wrong bucket.** It
mapped `unproven` to `False`, which its own docstring reserves for "the LED
would not take the state" — a fault in the machine — rather than to `None`,
"could not look". Left alone it would have reported a healthy Gateway as an
arming failure and refused every boot-profile selection on it. **A gate made
honest upstream will be misread downstream by whatever was written against the
dishonest version.**

**`unproven` must also be answered AFTER `unknown`.** Put first it swallowed
it, and an unidentified board reported "nothing has been observed to move on
this channel" — a stronger claim than the daemon can make, because it asserts
the channel exists. `unknown` sends a reader to look at the board; `unproven`
sends them looking for something to press.

#### AND PROOF OF LIVENESS IS NOT PROOF OF ACCURACY — measured 2026-08-24

**The gate above is necessary and it is NOT sufficient.** Measured on the live
system, with the target booted and the channel showing `changes: 8` — proven,
available, publishing:

    nodes (caps,num,scroll)   target caps, READ OFF THE SCREEN
    1, 0, 1                   OFF    (typed `vcctrl6` -> vcctrl6)
    1, 1, 1                   ON     (typed `vcctrl6` -> VCCTRL6)  num moved
    0, 1, 1                   OFF    (typed `vcctrl6` -> vcctrl6)  caps moved

**The target's Caps Lock followed the presses exactly: OFF, ON, OFF. The node
named `capslock` did not** — it read 1 while caps was off, and only moved on
the second press.

**READ THE WORD, NOT THE BITS, AND IT IS NOT ERRATIC — IT IS STALE.** The first
write-up of this said "which node moves was not consistent between two
identical keypresses", which invites the alarming conclusion that a keystroke
has side effects on unrelated bits. **It does not, and the data never said so.**
Decompose the same readings against a true word of `{caps 0, num 1, scroll 1}`:

    nodes {1,0,1}   caps OFF     caps and num are STALE; scroll is right
    press caps ->   caps ON      true word caps=1; node already 1, so no
    nodes {1,1,1}                change there — and num 0->1 is the stale
                                 bit catching up, not a side effect
    press caps ->   caps OFF     true word caps=0; node 1->0; num already
    nodes {0,1,1}                right; scroll never moved

Every reading is explained, deterministically, by: **the node word was stale,
and each Set-LEDs wrote the truth.** What varied between the two presses was
which bits were already correct — which is not the same thing as inconsistency.
The distinction matters because the two readings have very different
consequences: *a press moves unrelated bits* means the keystroke path is unsafe
and everything is in question; *a stale word is refreshed by a round trip*
means only reads taken BEFORE the first round trip are untrusted. **It is the
second.** (Decomposition from the vckvm session, correcting this file's first
account.)

**So `changes >= 1` proves the channel carries traffic; it does not prove the
CURRENT VALUE IS CURRENT.** A channel can be demonstrably alive and still be
publishing a word from before the last thing that changed it. That is weaker
than the gate's wording implies: the gate stops the worst case, where nothing
was ever witnessed at all. It does not make the values fresh.

**Mechanism, still a hypothesis:** a PS/2 Set-LEDs command carries all three
bits at once, so the node set is refreshed wholesale whenever the target sends
one, and the first press of a session is what corrects it. It fits every
reading here and is not proved by them.

**Num Lock behaved correctly under the same test** — two presses moved the
`numlock` node 1 -> 0 -> 1 cleanly, with nothing else moving.

**THIRD INSTANCE, AND THE CLEANEST, 22:26:** a NUM LOCK press moved the CAPS
bit. `{1,0,1} -> {0,0,1}` on a press that should have touched neither of those
— the stale word correcting itself on the first Set-LEDs. The two presses after
it, on a now-fresh word, moved `numlock` cleanly and reversibly. Pressing one
bit and watching a different one move is the reading that cannot be explained
any other way. Three instances, three code paths, one mechanism — and still no
measurement of how long the freshness holds. That matters
because the prompt probe now uses Num Lock; it is a reason to keep watching
that bit, not a proof that it is immune.

#### IT IS NOT COSMETIC. IT BROKE A TRANSFER — 2026-08-24 21:37

The first version of this section treated the accuracy fault as a reporting
problem. **It is not confined to reporting, and the demonstration cost a real
run.** `get-file --from C:\DOSKUTSU\LOGS` refused with `no-net` after 230 s —
"nothing arrived from the target, so NET is not up" — on a machine that was in
NET with the network working perfectly. The proof file transferred: the screen
showed `226 Transfer complete`, and the FTP server log agreed, `130 bytes`.

The chain, every link checkable:

    1  Caps Lock read 1 on an AVAILABLE channel -- the value was stale
    2  `type_line` "corrected" it by pressing Caps Lock, which turned caps
       ON, because it was really OFF
    3  everything typed after came out inverted; the proof landed as
       `netproof.txt` rather than `NETPROOF.TXT`
    4  `_find()` returned the FIRST case-insensitive match and stopped
    5  a stale `NETPROOF.TXT` from an earlier session matched first, the
       freshness guard correctly rejected it as too old, and the fresh
       lowercase file two entries away was never examined

**A COMPENSATION DRIVEN BY AN UNTRUSTWORTHY VALUE CREATED THE EXACT FAULT IT
EXISTS TO PREVENT**, and the verdict blamed the target for the harness's own
leftovers. `available: true` was not enough to make that press safe, which is
the whole content of "proof of liveness is not proof of accuracy" and is why
the heading above says the accuracy half is still OPEN.

**Do not build a new compensation on the refresh hypothesis.** That hypothesis
has three supporting observations and no mechanism. This file already
prescribed one fix built on an untrusted lock-key value — "read the LED and
invert the shift" — and that prescription would have made things worse.
Reaching for "refresh, then press" before the instrumented sitting establishes
how long a refresh lasts would be the same mistake with a fresher number.

**THE SCREEN IS THE ONLY DIRECT WITNESS OF THE TARGET'S LOCK STATE.** Everything
else on this system is an inference from a node two things can write.

**AND A ROUND TRIP APPEARS TO REFRESH THE VALUES, NOT ONLY PROVE THEM.**
Independently reproduced after the 20:48 deploy. `verify_input` reported

    before {caps 1, num 0, scroll 1}  ->  after {caps 0, num 1, scroll 1}

from a press and its restore — **net zero at the target, and the word still
moved, because the word was WRONG BEFORE IT.** Identical start word and
identical correction to the 19:5x readings. The values then AGREED with the
screen: the channel said `capslock: 0` and unshifted text came back lowercase,
where the identical prediction had failed an hour earlier on a channel that was
equally "proven".

So the practical rule, offered as the hypothesis it is: **`verify_input` is
worth running not only to open the gate but because the values are least stale
immediately after it.** One agreement does not establish that, and it does not
tell you how long the refresh lasts — which is the question the instrumented
session should answer.

#### THE RULE THAT GENERALISES ALL OF IT: a value read before the target spoke is not a baseline

Every fault in this section, and two outside it, is a version of trusting one.
Three instances in one evening, in three different files, on three different
bits:

    arm()       do not trust the level read BEFORE the press. Press, then
                look. A retained "already set" made it skip the press, POST
                cleared a bit that was never armed, and the run refused
                `no-reset` about a machine that had rebooted perfectly.
    the listing do not trust the TEXT about which directory it describes. On
    store       the failure path DOS re-read a missing path as a filename
                pattern and printed `Directory of C:\`, so the record of the
                failure was filed where nobody would look for it. Key it by
                the path that was ASKED for.
    `restored`  do not compare against a word read before the round trip.
                `before` may be stale; the first sample that post-dates the
                target answering is the only usable baseline.

**The generalisation is not "LED values are unreliable".** It is that a
reading taken before the target has said anything is a reading of the
INSTRUMENT, not of the target — true about itself, and worth nothing as a
comparison. Anything that needs a baseline must take it from the first
observation the target actually produced, or arm the bit itself and watch for
the edge. (Formulated by the vckvm session after the third instance; none of us
had it in the morning, and it would have caught all three.)

#### The sitting that would settle this has four tenants, and an order

Four separate questions now wait on the same thing — the PS/2 traffic
instrumented between the board and the target. **Four is past the point where
accumulating is cheaper than scheduling.**

    1  the accuracy fault above: what writes those nodes, and when
    2  how long a refresh holds after a round trip
    3  `wait_prompt`'s exposure -- a single toggle-and-look, the one consumer
       that cannot arm an edge, so it is exposed to exactly (1)
    4  the `--from` fetch path, which has never run on hardware

**ORDER MATTERS AND IT IS NOT THE OBVIOUS ONE.** Items 1-3 want the machine
QUIET and observed; item 4 needs it POWERED and driven hard. **Within the
sitting**, instrument first against a quiet target and let the transfer path
drive it afterwards — the other way round contaminates the very traffic the
instrument is there to read.

**THE CONSTRAINT IS CONDITIONAL ON THE INSTRUMENT BEING PRESENT, and the first
version of this note left that out.** Read as an absolute it says the fetch leg
must always come last, which **can never be satisfied**: the sitting wants that
leg as LOAD, and it cannot be load until it is known to work. With no
instrumentation running there is nothing to contaminate, so walking it
beforehand costs the sitting nothing and turns an unknown being tested
alongside the instrument into a known quantity being used as one. That is
strictly better. (Constraint and its correction both from the vckvm session,
whose path item 4 is.)

#### The unproven window arrives on its own — recognise it, do not engineer it

**`arm_leds()` presses to prove an unproven channel rather than refusing.**
That path has NOT been exercised on hardware, and the reason is worth knowing
because it tells you when to look.

Measured 2026-08-24: powering the target up produces `available: true,
changes: 2` **before anything else runs**. POST clearing the LEDs and RDYPULSE
setting Scroll Lock are real transitions, and the poller witnesses both. So a
cold boot PROVES the channel as a side effect, every time.

    daemon restarts while the target is UP     -> unproven window EXISTS
    target boots under a running daemon        -> boot proves it, no window

So the window is a deploy-while-powered, or a daemon crash with the machine
left running. That is not rare — it is most deploys that are not late at
night. **Nobody should schedule one for this.** At 21:23 the target was up and
the window existed; at 22:23 it was dark and it did not.

**WHOEVER NEXT DEPLOYS WHILE THE RIG IS POWERED:** take `vcctrl leds`
immediately afterwards, before anything presses a key, then select a boot
profile. That is the whole reading, it costs a minute, and the window closes
the moment any lock key moves. (Suggested by the vckvm session, whose point
was that recognising the moment is cheaper than manufacturing it.)

What IS confirmed on hardware is the mechanism the blind press depends on:
three single Num Lock presses, each producing a transition the poller
witnessed, `changes` 2 -> 3 -> 4 -> 5. That is not the path, and the fix stays
labelled confirmed-in-code only.

**To open the channel: `vcctrl verify_input`.** It proves by round trip and
reads the nodes directly, so it works while the gate is refusing — otherwise
there would be no way out of a gate that has closed. It now records what it
proved through `_sample()`, the one place that decides what counts as a
change, rather than observing a transition off a raw read and telling nobody.

---

## 3. `CLRENV.BAT` — the generator exists and the CARD never got it  — FIXED 2026-08-24

Including `SHOT_TICKS`, `BACKDROP_CACHE`, `BG_SUBREGION_BLIT`,
`PIN_NATIVE_MODE` and every `TAS_*`. **Any cell that runs without a reboot in
front of it inherits every lever any earlier cell set.** This invalidated a
whole eight-cell round: all eight ran with the patch under test stood down,
including the four meant to be stock, and every summary statistic looked
healthy because the comparison was empty.

**A refusal is not a rollback** — a cell that sets its variables and then
refuses at a later gate has still set them.

**Do not rely on enumerating levers.** The two guards that work:

    --forbid VAR        clears the name AND verifies it absent, positively,
                        after BLASTER has proven the pipeline
    --expect-log STR    requires the ENGINE to have reported this arm in its
                        own log, read off the card after the cell

`--expect-log` is the one that survives a lever nobody enumerated, because the
engine's log is downstream of the environment, the config file, the defaults
and every killswitch. **Give the control arm the same rigour as the treatment
arm** — forbid the *other* arm's lever, not just the ones that spoil the class
of measurement.

**MEASURED ON THE CARD 2026-08-24, and this is the live half of the fault.**
`tests/qa/gen-clrenv.sh` was written, `CLRENV.BAT` in the repo was regenerated
to **189 names / 13,800 bytes**, and `--check` reports it up to date. **The card
still has the old one.**

    repo  tests/qa/CLRENV.BAT   13,800 bytes   189 names
    card  C:\DOSKUTSU\CLRENV.BAT  7,608 bytes  ~104 names, dated 8-20-26

Read by size rather than by name, deliberately — sizes OCR reliably on this
console font and names do not. The arithmetic corroborates it independently:
at ~73 bytes per name (two spellings, CRLF) 7,608 bytes is ~104 names, against
the documented ~102 of the stale file.

**The repo being fixed says nothing about the machine being fixed**, and the
generated file's own header says so: *"this file only reaches the card on a
populate"*. `install-qa.sh` populates, and it runs on the operator's laptop with
the CF physically mounted.

**There may be a path that avoids a card swap.** `C:\MTCP\FTP.EXE` is driven by
a response file (`PUT.RSP`), and mTCP's client supports `get` as well as `put` —
so a `GET.RSP` could pull the new `CLRENV.BAT` onto the card over the network.
**Not attempted.** It writes to a file every cell `CALL`s, and a truncated
transfer breaks every future cell, so it wants the operator's go-ahead and a
size check after.

**What limits the damage today:** `--expect-log` makes the engine attest its own
arm from its log, so a round using it is valid whatever `CLRENV` did. `--forbid`
clears and verifies named levers on top. The stale file is a missing layer of
defence, not an active corruption of rounds that attest.

### Resolved on the card, 2026-08-24

**Done by hand, and that sequence is now superseded — see
`FILE-TRANSFER.md`.** A future `CLRENV.BAT` update should go through
`vcctrl file-stage` + `send-file`, which renames before the bytes move,
refuses to serve a partial file, and proves arrival by round-trip sha256
rather than by reconciling a `DIR` total off the screen. **The hand-run
version below worked, which is exactly why it is worth replacing: it worked
while skipping checks the standard path makes unskippable.**

Written over the network rather than by a card swap. `C:\MTCP\GET.BAT` pulls
from the FTP server's `stage/` directory, so the file went
`stage/CLRENV.BAT` -> `C:\DOSKUTSU\CLRENV.BAT` with a `.BAK` taken first.

**Verified three ways, because no single reading on this console is worth
trusting:**

- **Arithmetic.** The `DIR` total reads 21,408, and 13,800 + 7,608 = 21,408
  exactly. A sum that reconciles cannot be produced by a lucky misread of one
  field, which is what makes it the strong witness. Both individual sizes were
  in fact misread (`13,800` as `13,808`, the same `0`->`8` as everywhere else).
- **Content.** `THRASH_CENTRE` reads `count: 2` in the new file and `count: 0`
  in the `.BAK`; `TAS_REPLAY` reads `count: 4`. All three match the repo
  exactly, and the `.BAK` difference proves the swap actually happened rather
  than the file merely looking right.
- **By eye.** The counts were read from the screenshots directly, because OCR
  dropped every one of them -- see 11 below.

**Two things that went wrong and are worth carrying:**

**`GET.BAT` takes ONE argument, and I passed it two.** CORRECTED 2026-08-24
after reading the source at `g2k:MTCP/GET.BAT` instead of inferring from
behaviour: its interface is `GET [name]`, and it builds
`get %GETF% C:\DOSKUTSU\%GETF%` — **destination always equals source name, by
design.** There is no second parameter; `%2` is never referenced. So it did not
"ignore" anything and nothing was defective — I invented an interface and then
recorded its absence as a fault.
The plan was to fetch to `.NEW`, verify, then swap, so the live file could
never be truncated. That safety never executed and nobody was told -- the
transfer simply landed on the real filename. **The `.BAK` is the only reason
this was safe**, which is an argument for taking the backup even when the plan
says you will not need it.

**The first "control" was not a control.** `THRASH_ROWS` was chosen as a name
known to be in both files; it is in neither, and returned `count: 0` from a
perfectly healthy read. A control has to be verified present, not assumed
present, or a genuine zero looks like a broken pipeline.

A generated `CLRENV` is owed from the doskutsu side and rides the next
populate. Until it lands, the guards above are the only protection.

---

## 4. Ring dumps are bounded by the ring, not the cell  — FIXED 2026-08-25

`GMQ3-glass.avi` shared **18,871 of 19,976 frame packets with `GMQ2`** — 94.5%,
byte-identical. Its window opened twelve seconds after GMQ2's. An analysis
found real game frames in a file named GMQ3 that belonged to MQ2, and produced
a confident wrong refutation.

Cause was the ring overrunning `target_span_s` (480 s asked, 1193 s held)
because eviction ran on bytes and not age. **Fixed** — but the habit still
matters:

- **Record with an explicit seq range** and log `first_seq`/`last_seq` beside
  the file. `vcctrl record --out F.avi <a> <b>`.
- Check `first_seq` against neighbouring cells before treating a recording as
  evidence. One pass over the `.meta` files catches this for a whole archive.
- `written/fps` well under `span_s` means the ring **thinned**, so AVI time is
  not wall time in that file and any t-to-wall arithmetic on it is wrong.
  (A good file looks like `RGA-glass.avi`: 11 repeats in 6,301 frames.)

**BUILT AND WIRED, 2026-08-23.** `buffer_avi(since=, clip=)` refuses a window
that opens before the caller's own start time, naming how many frames are
foreign and by how long; `--clip` takes only your own and reports
`clipped_frames` so a shortened recording says so. Exposed as
`vcctrl record --out F.avi [--since T|now] [--clip]`, refusing with exit 4.

**It shipped undiscoverable.** The daemon had it, the client parsed it, a test
covered it — and the usage text mentioned neither flag, so nobody reading
`vcctrl` help would learn the guard existed. **A guard nobody is told about is
a guard nobody uses**, which is the same family as a check whose output nothing
consumes. Documented 2026-08-23.

**"MOSTLY" because the guard was still opt-in — CLOSED 2026-08-25.** Being
documented did not stop it being *skippable*: `--since` stayed an optional
flag, so `vcctrl record --out F.avi` with nothing else silently walked back
into the exact hazard the whole fix exists to prevent, with no error, no
warning, nothing — `since` just stayed `None` and the refusal logic never
engaged. **`bin/vcctrl-client`'s `record` now REQUIRES `--since`**, refusing
with exit 3 and a message naming what's missing if it's left off, matching
what `agent/vcctrl_mcp.py`'s `vcctrl_record` MCP tool already enforced (its
`since` parameter was never optional). The daemon-level primitive itself,
`VideoCapability.buffer_avi(since=None, ...)`, keeps supporting no-`since` as
a valid call shape -- `test_a_recording_refuses_a_window_that_predates_its_
caller` exercises that directly and legitimately, at a layer below where a
human or script can forget a flag. New test: `test_record_refuses_without_
since`.

**USE IT** is no longer a request anyone can quietly decline. `--since now` at
the start of a run, keep the value, pass it to `record` -- or the CLI declines
to run at all.

---

## 5. A new websocket streams at 20 fps until told otherwise  — BY DESIGN, KNOW IT

A page intending 8 fps still pulls 20 fps of ~35 KB frames on connect.
Harmless on an idle system; **during a 150 s timed cell it is ~700 KB/s of
unbudgeted work on the machine doing the measuring.**

**Do not attach a streaming client during a cell, and do not leave a KVM tab
open.** An open tab is not only a ring-pin hazard, it is load.

Two clamps are now echoed rather than silent: asked 40 → 30, asked 0.2 → 1.0.

---

## 5b. THE VGA SPLITTER — what it costs, if it is used again

**Fitted and removed 2026-08-21. NOT currently in the path.** Measured
properly while it was in, so the next person does not have to.

Measured on **identical content** — a screen reproduced from a pre-splitter
capture, not whatever happened to be showing. First attempt compared a full
PGSB boot log against a near-empty-prompt baseline and read 55.2 KB/frame
against ~17: an alarming number that meant nothing.

    state            lit px   mean-lit   edge   noise
    no splitter        2063      174.5   96.1    0.07
    WITH splitter      2063      108.9   65.2    0.07
    after removal      2063      174.5   97.9    0.07

**Amplitude and sharpness recovered 100% on removal, and the lit pixel count
is identical at all three points.** The splitter causes it, and it is fully
reversible.

### What it costs

    signal amplitude   -38%   (mean lit brightness 174.5 -> 108.9)
    edge sharpness     -32%   (mean edge step 96.1 -> 65.2)

A passive splitter halves the drive into two loads. **It ATTENUATES rather
than DISTORTS** — identical geometry, no added noise — which is the difference
between a splitter you can live with and one that quietly corrupts what the
system sees.

### What it does NOT cost — checked, not assumed

    lock                  locked, spawns 1, last_error null
    distinct / n          90 / 90    healthy analog source
    bytes/frame, matched  ~17.0 -> 17.6 KB
    OCR + read_count()    'count: 1' reads as 1 -- ARGUABLY CLEANER
                          (straight quotes where the pre-splitter image
                          produced curly ones)
    decode_errs           no new errors across ~75k post-fit attempts

**The attestation pipeline survives it.** Every arm attestation in every round
depends on OCR reading a `count:` line off the glass, and at -38% amplitude
that was the likeliest thing to break. It does not.

### THE HAZARD: brightness is discontinuous across the boundary

**Round R's game cells read 24.6. The same content reads dimmer with the
splitter in.** A pre-splitter brightness and a with-splitter brightness are
**different instruments wearing the same units**, and nobody reading a table in
three weeks will know the cable changed.

No threshold is at risk — `_is_picture` needs a range of 4 and text still
spans ~109 — but comparing the *numbers* across the boundary is invalid.

**If it goes back in: re-baseline every brightness figure, and say in the
writeup which side of the swap each number came from.**

---

## 6. Volume measures cannot see the signal die  — INSTRUMENT HAZARD

A stress harness logged **a flat 111 fps straight through the target losing
mains.** The stick keeps emitting at 30 fps; the frames merely become uniform
and tiny. Frames per second, socket liveness, spawn count and
`last_frame_age_s` all survive the source dying.

**Use a content measure**: `framestats` distinct-count, per interval, never
cumulative.

    distinct ~= n    a real analog source (90 of 90 on a static DOS prompt --
                     sensor noise makes every frame differ)
    distinct ~= 1    no lock; the stick's own constant, frames still arriving
    n == 0           starved pipe

Measured both arms: target off gives 1 distinct at 14.7 KB/frame; live 640x480
gives distinct ≈ n at ~35 KB/frame. **The volume columns are identical between
those two rows.**

---

## 7. A cell inherits whatever boot profile it finds  — GATED

NET and the sound profile are **indistinguishable from the harness**: same
prompt, same `at_prompt`, same screen. A cell died with
`sdl_init failed: No BLASTER environment variable` because the machine was
still in NET from a hand-run FTP transfer an hour earlier.

`vcctrl-cell` now refuses unless BLASTER is set. **After any hand-run NET
session, reboot to the menu default** — ctrl-alt-del, let the 5 s timeout land
on PGSB.

BLASTER does double duty: boot-profile guard, *and* the known-present probe
that makes every absence check under it non-vacuous.

---

## 8. Mach64 capture regression  — NOT REPRODUCING, CAUSE UNKNOWN

For a period on 2026-08-20 no Mach64 game mode would lock. Since a reboot to
the default profile and a daemon restart it has locked on **every** attempt —
16 of 16 cells plus a 210 s recording at full 30 fps.

**What cleared it is not established.** Candidates: the reboot, the daemon
restart, the ring age-eviction fix. Nothing separated them.

If it returns: **try a reboot first.** That cheap experiment was never run,
because the fault was assumed to be the capture stick latching. See
`docs/history/PLAN-NEXT.md`, which is marked superseded for exactly this
reason.

---

## Cross-cutting rules earned the hard way

- **Never prove an absence on a pipeline that has not just proved a presence.**
  A pipeline carrying only questions whose wrong answer is silent has no way
  to tell you it is broken.
- **A check may not pass on an empty population.** Report the sample size
  beside every verdict.
- **Could-not-look is not a finding.** Keep three states, never two.
- **Attest from the thing that ran it**, not from what it was asked to run.
- **Prefer a check with no units and no glyphs.** A PID comparison caught a
  restart that a timestamped journal query missed entirely — integers carry no
  timezone, no locale, no font.
- **A null result is what comparing a thing with itself produces**, and it
  arrives dressed as a clean measurement.
- **A pre-registered wrong answer is worse than an unplanned one**, because the
  plan supplies the permission not to look again. When writing an outcome
  table, ask what a third state would look like.

---

## 9. The arm attestation polls blind through a mode transition  — FIXED 2026-08-24

**Twice now** an `--expect-log` attestation has refused with `COULD NOT READ`
on a cell that was fine: Phase 0's `D3` and the confirming round's `CX3B`. Both
times the identical `FIND` run by hand seconds later returned `count: 1`.

**Mechanism, from `grab()`'s own docstring:** it returns `(None, None)` for no
picture, and that includes *"a stream that is frozen -- frames arriving but all
byte-identical, which is what DOS text mode 03h produces"*.

**The attestation runs immediately after the game exits**, which is the
640x480-to-text mode transition — the same window both recorded decode errors
came from (11 s and 13 s before a cell exited). If the stick has not re-locked,
every `read_env_text_raw()` returns `None`, all 20 polls fail, and the cell
refuses.

**It fails SAFE** — an unreadable answer never becomes a pass, which is why
this has cost minutes rather than a round. But it is a check polling blind
through the one window where the thing it polls is least reliable.

**Fix, not yet applied:** wait for `video state == locked` before starting the
attestation polls, rather than beginning them the instant the game exits. Do
not simply raise the poll count — that treats a timing problem as a patience
problem, and 30 s is already 20x the transition.

**Do not change `vcctrl-cell` while a round is running on it.** A cell that
straddles a harness change is the same hazard as one that straddles a daemon
restart.

### Fixed, after the confirming round landed

`wait_video_locked()` in `vcctrl_common.py`, called once before the attestation
polls begin. **Three states, deliberately** — `True` locked, `False` asked and
never locked, `None` could not ask at all — because a refusal has to be able to
say whether the instrument or the target was the problem. The two failures look
identical from the read itself, so if the distinction is not made here it does
not exist anywhere.

**Waiting is not polling more.** The retry count is unchanged; what changed is
that the polls now start from a screen known to be readable.

**Not yet exercised against a live transition.** It returns `True` in 60 ms
against the healthy system, and the unlocked and unreachable paths are covered by
`test_wait_video_locked_reports_which_of_three_things_happened` with invented
systems — including a well-formed reply carrying no `state` field, which must be
`None` rather than `False`. **The real proof is the next cell that exits a game
into text mode**, and until one has, this is fixed in the sense that the code is
right, not in the sense that the fault has been observed to go away.

## 10. `started_rtc_local` is corrupt — PROVENANCE HAZARD, ANALYSIS ONLY

**The manifest's `started_rtc_local` field cannot be trusted, and every writeup
that cites it for provenance is citing a fabrication.**

Found 2026-08-24 while trying to establish which archived cells shared a
sitting. Two independent proofs from data already on disk:

    CX2B.LOG   started_rtc_local=2026-12-02T18:40:00
    CX2B.LOG   its own log lines read [08:54:56] ... [08:57:04]

The cell ran that morning. The manifest dates it to December. And the field is
not merely offset — it is **incoherent**:

    GPU0B   started_rtc_local=2026-11-28T21:25:03
    GPUAB   started_rtc_local=2026-11-28T21:25:41

**Thirty-eight seconds apart, for two cells that take 164 s each.** They cannot
both be true and they cannot overlap. Some cells carry a plausible date
(`GPU0` reads `2026-08-20`, `CX1A` reads `2026-08-24T08:49:10`, both correct),
so the field is *sometimes* right, which is worse than always wrong: it looks
reliable in exactly the spot-check a reader would perform.

**The in-log `[HH:MM:SS]` prefixes are the good clock.** They are coherent,
monotonic, and spaced like real cells:

    CX1A  08:49:10   CX2B  08:54:56   CX3B  09:00:42   CX4A  09:08:25

**What it cost:** nothing yet, but only by luck. A variance claim was one
message from entering the benchmarking standard, and the archive comparison
that killed it was **only possible after abandoning this field** — grouping
cells by `started_rtc_local` puts same-sitting cells in different months and
would have made the refuting comparison unbuildable.

**Rule:** for anything that depends on WHEN a cell ran — sitting membership,
ordering, drift, elapsed time — read the log-line timestamps. Treat
`started_rtc_local` as unverified until the RTC is understood.

**Not yet diagnosed.** Candidates: a dead CMOS battery resetting on cold boot,
a profile that sets the clock and one that does not, or the field being written
from a different source than the log prefixes. Cheap to investigate — the DOS
`DATE`/`TIME` at a prompt, against the Pi, on a warm and a cold start.

**2026-12-21: the clock chip gives bad reads now and then.** On one start DOS
came up dated 01-01-80 with the right time of day (the clock runs 57 minutes
fast, and the file times fit that), and the BIOS gave one impossible memory
size, 65472 KB. PhoenixBIOS 4.04.D works INT 15h E801h out from CMOS bytes
17h/18h and 36h/37h on every call; its own arithmetic, read from a copy of the
ROM, gives exactly 65472 when all four read FFh, and 48128 with the real
bytes. The date was right again after a restart with nobody setting it, so the
chip had kept it: reading it had failed. INFERRED, not caught in the act:
the three later starts that were checked, one of them cold after 60 s off,
read correctly, two of them through 32,768 E801 and CMOS reads each. Why the chip goes quiet (its
battery, a contact, the bus) is not known. dinspect 8644a47 no longer reports a
size while the chip is silent. This explains a date of 1980.

**The other wrong dates above are not the chip.** The same kind of date
(2027-03, 2069) is in logs from DOSBox-X rehearsals on the VM, where there is
no such chip, with the time stamps in the same log right. On the Gateway,
2035 and 2078 sit beside files DOS dated correctly that day. So they come from
the game's own `started_rtc_local`, and the rule above stands.

**Starts with a 1980 date on record: two.** 2026-12-21, a start
the owner made by hand between 13:34 and 14:26 PT while checking the hardware,
and one before 2026-11-12, when `C:\UV.TXT` was written, dated 01-01-80 5:26p. A long time
off is not enough to cause it: after 6 hours off on 2026-12-16 the date was
right. The chip is an nwX287 replacement about a year old (owner, 2026-12-21).

**2026-12-23, caught in the act.** On the start of 18:40:57 RTC.LOG says FF in
every register, 4096 of 4096 reads, date 1980-01-01; MEM gives 65,345K extended.
`C:\RTCLOG` by hand at 18:45:44: all right, `D=80`. Again a few seconds later:
silent, 4096 of 4096. So it comes and goes on a running machine, all or nothing,
and keeps its contents: too little voltage at the chip, a contact in socket U60,
or the chip itself, not the battery.
The BIOS line of that start was `CPU = ??? ??? MHz`. What it may have to do with
the starts that stop in BIOS: `CPU-DIAGNOSIS.md`, steps 0a and 0b.

**Every start is now logged** (2026-12-21): `C:\RTCLOG.COM` (`dos/rtclog.asm`),
first line of `AUTOEXEC.BAT`, adds a line to `C:\XFER\OUT\RTC.LOG`. `D=80`
is a good battery and `D=00` a bad one; `D=FF` or a non-zero `ff=` is a chip
not answering. It only reads the chip.

**Guard, since 2026-12-23: `CLOCKOK.COM`** (`dos/clockok.asm`). Exit 1 when a
reading of the chip within one second is FF, the DOS year is before 2026, or free
XMS is more than the chip says is fitted, or not the number given behind it
(43556 in PGSB; not read in PGGUS and PGADLIB). `vcctrl-demo` asks before every
scene and shows a red STOP card; `VCGET.BAT` asks before it writes; kits call it
before their first line. Not yet on the card: `C:\DRIVERS` and the new `VCGET.BAT`
wait for a machine that starts reliably. Tried in the emulator with the chip there
and with a build that finds it silent (`-DSILENT`), never on the Gateway.

**Check for a round:** a boot dated 01-01-80, or XMS free other than 43556 KB
under PGSB, means the chip misread during that boot. Restart before measuring.

**This is an analysis-side fault, not a measurement one.** No fps figure
depends on it. Every conclusion keyed on ordering does.


## 11. The screen reader drops the line its caller wants  — FIXED 2026-08-24

**Tesseract's default page-segmentation mode omits the `count:` line from
`FIND /C` output, deterministically, 3 captures out of 3.** On the glass:

    C:\>FIND /I /C "THRASH_CENTRE" C:\DOSKUTSU\CLRENV.BAT
    ---------- C:\DOSKUTSU\CLRENV.BAT
    count: 2                        <-- read by a human, dropped by the OCR

The default is PSM 3, which analyses page layout; it reads the command line and
the dashed header, then stops. PSM 6 -- *"a uniform block of text"* -- recovers
it every time. That is not luck: **a DOS console IS a uniform block of
monospaced text**, and PSM 3's newspaper-column heuristics have nothing to work
with.

**Why the existing retry loop could never have saved it.** The attestation
polls twenty times. Twenty identical reads of an identical frame reproduce an
identical omission — **retrying is only a fix for flakiness, and this is not
flaky.** The cell then refuses with `COULD NOT READ` against a screen anyone
could read at a glance. Same shape as 9, different cause, and it would have
been diagnosed as 9.

**Fix:** `read_env_text_raw(psm=...)`, with both polling loops alternating —
even tries use the default, odd tries use PSM 6. **A fallback, not a swap.**
Every read that works today keeps its exact behaviour on the first try;
changing the mode globally under readers that are currently fine is a larger
risk than the bug. Covered by
`test_psm3_drops_the_count_line_and_psm6_recovers_it` against a real capture,
and that test asserts the DEFAULT still fails — if PSM 3 ever starts reading
the fixture, the fixture has stopped demonstrating anything and the test says
so rather than passing on both branches.

**How it was found:** by looking at the screenshot after the OCR returned
`None` for a reading that had a plainly visible answer. The harness has eyes;
the OCR is one instrument and not the only one.


## 12. The frame dumps go flat — the binary predates patch 0322  — OPEN

**The binary every measurement has been taken on, `a674802dcab4`, does not
contain patch 0322.** It writes frame dumps to a flat `LOGS\S<tick>.PPM`, which
is 0318's behaviour and exactly the collision hazard 0322 was written to fix.

Attested by the engine itself, cell `DMPA`, 2026-08-24:

    [shot-dump] ARMED n=4 first=1000 last=4000
    [shot-dump] want=1000 got=1000 skew=0 WROTE LOGS\S01000.PPM bytes=230415

**No mkdir warning anywhere in the log**, and 0322 emits one on a failed mkdir
before falling back to flat. So this is absence of the patch, not failure of it.
The working tree HAS 0322 at `Renderer.cpp:5146`; the shipped binary does not.

### What it cost, and it was not nothing

`vcctrl-cfclean` was scoped to `LOGS\<TAG>\` directories as its FIRST design
decision, specifically so a directory-scoped delete could never reach the flat
backlog. **On this binary there are no tag directories, so the tool had no
targets at all** — it would have reported "nothing on the card" indefinitely
while the backlog grew. **A guard aimed at a layout that does not exist is
indistinguishable from a guard that works, right up until you measure it.**

Found only because a cell was run specifically to produce the directory the
tool was built around, and it did not appear.

### Resolved on the harness side, not the engine side

Attribution now comes from **the engine's own log** — `dumps_from_log()` parses
the `WROTE <file> bytes=<n>` lines, which name each file individually with its
size, arrive as exact bytes over FTP, and **remove OCR from the attribution
entirely**. That is strictly stronger than the directory listing it replaced,
and it works on the flat layout.

### Still open on the engine side

**Two cells dumping at the same ticks still overwrite each other on the card**,
which is the hazard 0322 exists to remove. Not hypothetical: `GMQ0` overwrote
`GVS2`'s `S02400.PPM` on 2026-08-20. The fix is a rebuild carrying 0322 — which
changes the binary, so it does not happen mid-campaign without a new baseline.

**Until then, dump-producing cells must not reuse tick values**, and the flat
backlog must be pulled between them. `DMPA` was safe by luck rather than
design: the flat total went 2,304,150 -> 3,225,810, a delta of exactly
921,660 = 4 x 230,415, proving four NEW files and no overwrite. **Had it
collided the delta would simply have been smaller, with nothing announcing it.**


## 13. Caps Lock is harness-controlled state, and short commands do not know it

**Two sessions disagreed about Caps Lock on 2026-08-24 and both were right.**
One saw typed commands arriving inverted; the other read `capslock: 0` from the
LED channel with `available: true`. Neither channel was lying, and the
resolution is that **Caps Lock is deliberately driven by the harness itself.**

Three places move it, all on purpose:

    at_prompt()      TOGGLES it as the liveness probe, and its own docstring
                     says it "does not always restore it"
    arm_leds()       SETS it high -- POST clears it, so caps 1 -> 0 IS the
                     reboot edge
    type_command()   FORCES it high before typing, because mode 12h lowercase
                     OCRs as "he L Lowor Ld" and the echo check then rejects
                     commands that arrived perfectly

**The trap is the asymmetry.** `type_command()` only runs for commands longer
than `SHORT_CMD_CHARS`; anything shorter goes straight to `vc("type", ...)`,
which does not touch Caps Lock and does not know what the last long command
left behind. **So a short command arrives in whatever case the previous long
one happened to set** — and the case a command arrives in is a function of
history, not of the caller.

Observed exactly this: a `DIR ... | FIND "bytes"` typed after a cell arrived as
`dir ... | find "BYTES"`. The unquoted half did not matter. **The quoted
pattern did**, and without `/I` it would have searched for `BYTES` against DOS
output that says `bytes`, matched nothing, and returned a well-formed zero.

The disagreement itself resolved the same way: the LED read `0` later because
two reboots had happened in between, and POST clears it.

### The rule

**Always `FIND /I`. Never let a typed pattern's case carry meaning.** This is
already the convention in `vcctrl-cell`; it is written down here so the reason
survives, because the failure it prevents produces a zero rather than an error.

**After a boot the reading is often simply false (2026-12-21).** RDYPULSE.COM
asks for Num + Scroll (3) and the lights often end at Caps + Scroll (5), the
low bits of its own 0xED command byte. A copy of it with interrupts on was
wrong in 5 of 9 runs; with interrupts off, 36 of 36 were right. So the BIOS
most likely cuts in between its two bytes. That is where the "CAPS LOCK LED
READ ON WHILE TYPING" warning after a restart comes from: Caps Lock is off,
and the next real lock-key press corrects the light. RDYPULSE itself is left as
it is, because Scroll Lock, the only light the boot check reads, is right in
both. CELLDONE.COM does it with interrupts off.

**And a Caps Lock reading is a reading of the harness, not of the target.**
Comparing it between sessions says nothing unless both know which of the three
writers ran last.


## 14. `git bundle verify` passes on a bundle that cannot be restored

**Measured 2026-08-24.** A 1.4 MB bundle, truncated and each fragment tested:

    95% of the file:  verify=PASS  clone=BROKEN
    75% of the file:  verify=PASS  clone=BROKEN
    50% of the file:  verify=PASS  clone=BROKEN
    25% of the file:  verify=PASS  clone=BROKEN
    10% of the file:  verify=PASS  clone=BROKEN

**A bundle missing ninety percent of its bytes still reports "The bundle
records a complete history."** `verify` reads the header and checks that the
prerequisite commits exist in the LOCAL repo. **It never validates the
packfile.** Only a clone touches the objects.

This matters because it is the check anyone reaches for before an irreversible
operation. **It is not weaker than a restore — it passes on files that cannot be
restored**, which is worse than having no check at all, because it manufactures
confidence at exactly the moment confidence is expensive.

**Acceptance criterion for any bundle relied on before a history rewrite:**

1. `git clone` from the bundle into a scratch directory.
2. Confirm HEAD, commit count and tags match the source.
3. Resolve every SHA cited in docs **inside the clone**.
4. Run the test suite **from the clone**.

**A second trap, found afterwards and worse.** The citation guard read `docs/`
off the FILESYSTEM, so an untracked 41 KB draft supplied 15 of its 22
citations. The same guard therefore reported **19 across 7 docs** in the
working tree and **7 across 6** in a clone of the same commit — and two
sessions produced two different wrong explanations for the gap before either
looked at the instrument.

**A bundle cannot hold untracked files.** So a citation guard run over the
working tree partly validates prose that no backup contains and no clone will
ever see — which is precisely the number somebody would quote to argue a
restore is sound. Fixed to use `git ls-files`, which its sibling
`test_the_docs_index_cannot_rot_silently` already did; the lesson had been
learned once and applied to only one of the two.

**One trap while measuring this:** `git bundle verify` must run from inside a
git repo. Run anywhere else it errors, and `verify | grep -c "complete history"`
then returns 0 — which reads as *failed* rather than as *never ran*. Same shape
as every other well-formed zero in this document.


## 15. The profile witness labels more than it measures  — FIXED 2026-08-25

Every cell log carries this line, and it has been read as provenance all week:

    -- profile witness --
      BLASTER                          set (profile is PGSB)

**`PGSB` is a hardcoded string in `harness/vcctrl-cell`, not a reading.** The
check is:

    SET | FIND /I "BLASTER" | FIND /C "="

**Presence, one or zero.** It proves *a* profile that sets `BLASTER` is loaded.

**CORRECTED 2026-08-24, from `g2k:AUTOEXEC.BAT` rather than from a screen
read.** The first version of this section said four of the six profiles set
`BLASTER`. **Only TWO do**, and their strings differ:

    :VIBRA    SET BLASTER=A220 I5 D1 H5 T6 P330
    :PGSB     SET BLASTER=A220 I7 D3 P330 T3
    :PGADLIB  :PGGUS  :NET  :CLEAN   -- none

**That is a correction in the SAFE direction and it narrows the fault
sharply.** A cell booted into `PGADLIB` or `PGGUS` does not silently report
`PGSB` — it gets `count: 0` and the guard REFUSES, correctly. **The only
profile that can masquerade as `PGSB` is `VIBRA`**, and the two are
distinguishable by the value the check throws away.

I reached "four of six" by reading two `SET BLASTER` lines off a `FIND` on the
screen and assuming the sound profiles each had one. **The file was in a git
repo the whole time** (`g2k:AUTOEXEC.BAT`), exact and greppable, and reading it
took one command.

**The information to do better is already on screen and thrown away.**
`AUTOEXEC.BAT` carries exactly two `BLASTER` strings and they are distinct, so
the VALUE names the profile UNIQUELY where the presence cannot. This is now
strong enough to build on rather than merely suggestive. Reading the value instead
of counting it would turn a label into a measurement, at no extra round trip.

**Why it has not bitten yet:** the menu default is `PGSB` (`menudefault=PGSB,5`,
read off the card), and nothing has deliberately selected another sound profile
during a measured run. **So the label has been accidentally true, which is the
worst way for a claim to survive** — it is indistinguishable from a checked one
right up until somebody boots `PGADLIB` and gets a cell that says `PGSB`.

**Not yet fixed and not yet urgent**, but every fps figure this week rests on a
profile assertion that was never made. **Which BLASTER string belongs to which
block needs a boot of each profile to establish** — that is real system time and
has not been spent.

### FIXED IN CODE 2026-08-25, NOT YET PROVEN ON HARDWARE

`harness/vcctrl-cell`'s profile witness now runs a second `FIND`/count round
trip after the presence check passes, searching for PGSB's own value string
rather than the bare variable name:

    SET | FIND /I "BLASTER=A220 I7 D3 P330 T3" | FIND /C "="

Same primitive as every other check on this path — a pattern piped to
`FIND /C "="`, read back as a single OCR-friendly digit — so this closes the
gap without ever asking the console to read an arbitrary alphanumeric string
(which this system's own OCR cannot do reliably). `count: 0` here means BLASTER
is set to something OTHER than PGSB's string — almost certainly VIBRA, the
only other profile that sets it — and the cell now REFUSES rather than
printing "profile is PGSB" on the strength of presence alone.

**The two strings are the same ones already in `daemon/vcctrld.py`'s
`TargetProfile.BLASTER_PROFILES`**, which independently corroborates them —
that class maps a value obtained over a different, file-based channel, so it
cannot be imported across the control/daemon host boundary; both files now
carry a comment pointing at the other so they cannot silently drift apart.

**Not yet run against real hardware.** The existing presence check this
extends has none either (no `FakeTarget`-style harness exists for
`vcctrl-cell`'s typed-command loop, unlike `daemon/vcctrld.py`'s PullJob/
TransferJob tests) — this is fixed in the sense that the logic is right and
matches values already verified from `g2k:AUTOEXEC.BAT`, not in the sense
that a VIBRA-booted cell has been observed to refuse. The next boot into
VIBRA (deliberate or accidental) is the real proof.

---

## 16. A `_leg()` fetch can type over its own unfinished command — FIXED 2026-08-25

**2026-08-25, during a live Phase 0 repeat (`D1B`).** `vcctrl-collect`'s
per-file fetch (`FilesCapability._leg()`, `daemon/vcctrld.py:6141`) types one
`C:\MTCP\VCCHK.BAT <src> <name>` command per file and waits up to
`TRANSFER_TIMEOUT_S` (180s) for the named file to land in `incoming/`. Fetching
two files (`D1B.LOG` then `D1BSDL.LOG`) in the same collect run, the first
command was truncated by the BIOS keyboard buffer — a screenshot caught the
prompt showing only `C:\MTCP\VCCHK.B` (15 characters), the exact same
truncation-length signature already documented and fixed once in this file's
own comments for `VCGET.BAT` (section 2's neighbourhood, `daemon/vcctrld.py`
around line 6247: *"a 50-character command went into a machine that was not
reading, fifteen characters fit in the BIOS buffer"*). Because the first
command's Enter never landed, DOS was still sitting on that unfinished input
line when `_leg()` moved on and typed the second file's full command — the two
concatenated into `C:\MTCP\VCCHK.BC:\MTCP\VCCHK.BAT C:\DOSKUTSU\LOGS\D1BSDL.LOG
D1BSDL.LOG`, and DOS answered `Bad command or file name`. Caught live by two
`vcctrl_shot` frames a few seconds apart, not inferred from logs alone.

**Neither file actually arrived** — confirmed by listing `incoming/`,
which held only the run's `.HW` manifest. The collect job did not hang
forever: each leg's own 180s timeout fired in turn and the job returned a
failure after both legs had exhausted their timeouts (~400s total for a
2-file tag, against ~13s/file when nothing races).

**Not data loss.** The underlying `D1B.LOG`/`D1BSDL.LOG` were confirmed still
present on the card (the same collect run's own directory listing saw 226
files) and were fetched cleanly on a later attempt.

**CORRECTED, same session: recovery was not a plain immediate retry.** The
first retry was refused outright — `"REFUSED: target did not answer the LED
probe. It is not at a prompt, or something is still running"` — while a
`vcctrl_shot` taken at the same moment showed the machine genuinely idle at
`[PGSB] ready` / `C:\>`. This is the LED-channel staleness hazard section 2
already documents at length (*"a channel can be demonstrably alive and still
be publishing a word from before the last thing that changed it"*), not a new
fault — it was simply never seen from this particular caller before. A second
retry got further (through the reboot/NET/attest/list-request steps) but then
failed at the list step itself: `"refused the target never sent back a DIR of
C:\DOSKUTSU\LOGS, so what is on the card is unknown"` — a third, differently-
shaped failure, still refusing safely rather than reporting a wrong answer. A
third retry hit the same LED-probe refusal as the first. **Only after an
explicit `vcctrl_verify_input()` round trip** (which proved the channel and
left it fresh, per section 2's own "least stale immediately after a round
trip" finding) did the next retry succeed cleanly, first attempt, at normal
speed. **Five collect attempts total, three distinct failure shapes, before
one clean run** — worth stating plainly rather than rounding up to "retried
and it worked," since a future reader deciding whether this is worth fixing
should see the real cost, not a tidied version of it.

**Why `VCGET.BAT`'s fix (verification rides in the same BAT, one typed
command) doesn't already cover this:** `_leg()` already IS one typed command
per file — the bug isn't a second command chasing the first inside one
fetch, it's the NEXT file's fetch starting before the FIRST file's command has
actually been consumed by DOS. `_leg()` waits for the *file to arrive*
(`_await_incoming`), which is the wrong signal when the command that would
produce that arrival was itself truncated and never ran — there is nothing to
wait for, so the 180s is spent doing nothing before the caller (wrongly)
treats the leg as over and starts the next one on a DOS prompt that was never
actually free.

**FIXED 2026-08-25, in both directions.** Of the three candidate directions
originally listed here (confirm the echo, send a synchronizing Enter on
timeout, or re-verify the prompt before continuing), none of them turned out
to be necessary. **The actual fix is smaller: stop treating "no-return" as
safe to continue past.** `wait_prompt()`'s own docstring already says what it
proves -- "the BIOS keyboard ISR is alive", explicitly "NOT is DOS at a
prompt" -- so a "no-return" leg (ISR alive, file never arrived) gives no more
assurance that DOS is at a clean line than "no-prompt" does; it is simply a
different way of not knowing. Both `PullJob.run()`'s fetch loop and
`TransferJob.run()`'s send loop (the identical hazard exists symmetrically on
the push side, confirmed by reading the code -- not yet reproduced live there)
only aborted the whole batch on `why == "no-prompt"`, continuing to the next
file on `why == "no-return"`. Both now abort on either value:

    if r.get("why") in ("no-prompt", "no-return"):
        ...stop, same as the existing "no-prompt" abort...

This does not add any new probing or recovery mechanism -- it removes the
false confidence that let the loop type over an unfinished line in the first
place. A batch that hits a "no-return" leg now stops there and reports the
remaining files as `remaining`/un-fetched, exactly as a "no-prompt" batch
already did; a caller (`vcctrl-collect`) retries the whole tag, which is
already what section 16's original write-up did by hand.

**Two new regression tests**, mirroring the existing `no-prompt` test for each
job class: `test_a_no_return_leg_also_stops_the_send_run_rather_than_typing_
over_it` and `test_a_no_return_leg_also_stops_the_pull_run_rather_than_typing_
over_it` (`tests/test_core.py`). Both pass; the full suite (162 of 164 tests,
the other 2 pre-existing and unrelated) is unaffected.

**Not yet proven on real hardware.** This closes the mechanism the live
failure demonstrated (continuing past a leg that cannot prove the prompt is
clean), verified against `FakeTarget`, not against the system -- the operator
has held further system time pending this fix, so the next real `D1B`-shaped
retry is the actual proof.

**How to recognize the hazard this fix removes, if it or something like it
recurs:** if a multi-file collect fails, check whether the files actually
landed in `incoming/` before assuming a real transfer failure — the data on
the card is unaffected. Separately, a retry may itself be refused by the
stale-LED-probe hazard (section 2); if so, run `vcctrl verify-input` (or the
MCP `vcctrl_verify_input`) once to prove and refresh the channel, THEN retry.
Take a screenshot before concluding a refusal reflects a real machine state —
twice in the same session the refusal was wrong and the screen showed a
healthy idle prompt.

## 17. Fit to Screen no longer works — REPORTED 2026-08-26, NOT YET DIAGNOSED

Operator report during a live session, not yet reproduced or root-caused.
Logged here as a TODO rather than investigated on the spot because a real
hardware ABBA round was in progress at the time.

**Not confirmed, but worth checking first given the timing:** `daemon/kvm.html`
had two rounds of edits the same day this was reported -- `108eb6f` added a
10px `#scroll` padding that `applyZoom()`'s fit calculation is supposed to
subtract, and this session's own popover-height fix (:not([hidden]) CSS
specificity, plus `matchPopHeight()` measuring Sound/Power instead of
Capture) touched code in the same area of the file, though not `applyZoom()`
itself. Either could be an unrelated coincidence; nobody has looked yet.

**Next step:** reproduce in a real browser (not just the headless-chromium
harness in `tests/test_core.py::test_zoom_layout_in_a_browser`, which was
still passing its `fit`-mode checks as of this entry -- so if this is real,
the harness either doesn't cover the failing path or something differs
between the harness's synthetic page and a live session against the real
daemon).

**UPDATE, same day, real-browser attempt: NOT REPRODUCED under the
conditions tried.** Live headless-chromium session (CDP, not the
synthetic-page test harness) against the actual deployed daemon at
the system's tailnet host, three sequences: (1) fresh load,
default fit mode -- canvas measured 842.0x632.0 against a 994x652
`#scroll` box, which is exactly what `applyZoom()`'s own math predicts
(994-20)x(652-20) fitted to a 640x480 source, height-constrained, matches
to the pixel; (2) fit clicked again from fit -- same result; (3)
fit -> 200% -> 400% -> fit -- 200% measured exactly 1280x960, 400% exactly
2560x1920, and returning to fit landed back on 842.0x632.0. No JS errors in
any of the three. **Caveat that keeps this open rather than closing it:**
the target was powered off throughout, so there was no live video feed --
if the real bug is tied to a specific video/crop state (the "no signal"
veil, a crop adopted after an actual mode change on the target, or
something that only shows up with real frames arriving), a synthetic
session with no signal would not exercise that path. Needs either the
target powered back on for a live-signal repro, or more specific steps from
whoever saw it (which browser/device, and what sequence of clicks --
immediate on load, or after some other interaction).

**UPDATE, same day, target powered back on: STILL NOT REPRODUCED, with a
real live video signal this time.** Identical test against the same live
deployed page, now with the target actually booted and a real captured
picture streaming (`vcctrl_shot` confirmed `state: locked, picture: true`
moments before): canvas measured 842.0x632.0 against the same 994x652
box, byte-for-byte the same result as the no-signal run. Five total
real-browser reproduction attempts across two power states have now found
nothing wrong in this code path. Whatever produced the operator's report,
it isn't reproducible via headless chromium at any window size tried so
far — next step, if this recurs, is capturing which real browser/device
and the exact click sequence, since a rendering-engine-specific or
viewport-specific trigger is now the more likely remaining explanation
than a code defect in `applyZoom()` itself.

**UPDATE 2026-09-11, the harness's own vouching stopped being true, and the
cause is now known.** While preparing this repository for publication, the
same synthetic-page harness (`test_zoom_layout_in_a_browser`) was found
failing three checks that were passing when this entry was written:
`fit fills one axis exactly`, and both `recentre` checks. Root cause,
measured directly rather than guessed: the harness requests
`--window-size=1580,900` and the actual delivered viewport, printed by the
test itself, is **1174x708** on this host's current Chromium
(152.0.7977.82) — headless Chromium is no longer honoring the requested
window size at all, on a build considerably newer than whatever was current
on 2026-08-26. This is the same class of drift as
[[headless-chromium-clamps-to-500px]] (a different memory note, same
mechanism: a headless top-level window's viewport can silently stop
matching the `--window-size` flag across Chromium versions).

**This does not overturn the "not reproduced" conclusion above** — five
live-browser attempts against the real page found `applyZoom()`'s own math
correct at every window size actually tried. It DOES mean the harness's
"still passing its fit-mode checks" statement, offered above as evidence,
is no longer current, and could not have been trusted on this host without
first checking the delivered viewport against the requested one. **Not
fixed in this pass** — the general fix is to size the page inside an
`<iframe>` at a known dimension rather than relying on `--window-size` for
the top-level headless window (the technique
[[headless-chromium-clamps-to-500px]] already established), which needs
retrofitting into all three `--window-size=` call sites in
`tests/test_core.py`, not just this one. Until then, the test itself
detects the mismatch and skips only the affected assertions with a printed
reason, rather than failing red on a Chromium version difference that has
nothing to do with `kvm.html`.

## 18. A crashed MCP client's input lock has no lightweight MCP-side recovery — OPEN, WORKAROUND KNOWN

Measured 2026-08-26: an MCP-mode session's input lock (`mcp:<host>:<pid>`)
sat held for 2.3+ hours. `vcctrld`'s own log showed the story plainly —
that owner issued a normal power-off, then never called anything again; a
killed/crashed MCP client process, not a live session doing work. Nobody
else on the system (three other live peer sessions, checked directly) held it
either.

**Root cause, not a bug in the sense of wrong code, but a real gap:** the
"300s idle auto-release" documented in this project's own skills lives
entirely client-side, in `LockManager._idle_watch`
(`agent/vcctrl_mcp.py:239-292`) — a background thread inside *that specific
MCP server subprocess*, polling every 15s and calling `release()` after
300s untouched. `atexit.register(self.release)` covers a clean process
exit. Neither fires if the process is killed any harder than that (SIGKILL,
OOM, a host-level crash, or whatever actually happened here). `Arbiter`
(`daemon/vcctrld.py:1034`), the daemon-side lock this all wraps, has **no
idle logic of its own at all** — `acquire`/`release`/`check`/`status` are
the entire class, so from the daemon's own vantage a lock held for 2.3 hours
and one held for 20 seconds look identical. This isn't a latent daemon
defect so much as a documented safety property (the skills say "releases
after 300s idle") that is actually a property of one client process
staying alive, stated as if it were a property of the lock itself.

**The lightweight fix already exists and isn't reachable over MCP.**
`bin/vcctrl-client` has `lock break --as <name>` — force-clears the lock
and marks the run tainted, exactly the audited, purpose-built escape hatch
this situation calls for. But the MCP tool surface only exposes
`vcctrl_lock_status`/`_acquire`/`_release` — no `vcctrl_lock_break`. An
MCP-only session (daemon mode or control mode, both) hit this scenario
with no lightweight recovery available through its own tools.

**What was actually done, and why it's heavier than necessary:** with
operator authorization, restarted the `vcctrld` systemd service on the
daemon host over SSH. This works — a fresh process means a fresh
in-memory `Arbiter` with no owner — but it is not audited the way `lock
break` is (no taint marker), and it is a bigger blast radius than the
situation needed (anything else `vcctrld` was mid-doing gets dropped too,
though nothing was in flight this time).

**Not yet fixed:** no `vcctrl_lock_break` MCP tool exists. Adding one is
the obvious fix, gated the same way other consequential MCP actions are
(a named `confirm`, per `vcctrl-mcp-workflows`) — flagged here rather than
implemented, since it's a new capability decision, not a bug fix, and
wants the operator's sign-off on exposing a force-break primitive over MCP.

## 19. No raw audio ever leaves the daemon — OPEN, WORKAROUND NONE

Measured 2026-08-26, during a peer session's real-hardware audio check on a
DOS port: `vcctrl_record` was assumed to capture audio alongside video
(reasonable — both are "the scrub buffer" conceptually, and the daemon runs
an audio capture the whole time a video one runs). It does not.
`ffprobe` on the resulting AVI shows exactly one stream, `mjpeg`/video —
no audio stream at all, silently. Nothing in the tool's response or
docstring says so; a caller who doesn't independently check the file with
`ffprobe` would reasonably believe they'd captured what they asked for.

**What audio access actually exists**, all in `AudioCapability`
(`daemon/vcctrld.py` `_audio`/`_level`/`_levels`): `state`/`acquire`/
`release` (device lifecycle only) and `_levels()` (mean/peak dBFS + a
histogram bucket count over a requested window, computed on demand from
the in-memory PCM ring). **There is no command that returns the PCM
samples themselves** — no WAV export, no raw-bytes fetch, nothing
equivalent to `vcctrl_frame`/`vcctrl_burst` for the audio ring. `_levels()`
reads `self.ring` directly and only ever returns statistics derived from
it, never the ring's contents.

**Consequence:** vcctrl can tell you *how loud* something was over a
window (and therefore rule silence in or out, and catch a level that goes
flat mid-run), but cannot answer "does this sound right" — tempo, pitch,
melody, pops/clicks — for anything, ever, without a human listening live
through whatever the KVM's audio output is physically connected to. A
request from a peer session for "a recording to judge audio quality" has
no tool-level answer today; say so rather than sending the video-only
`vcctrl_record` output and calling it audio evidence.

**Not yet fixed:** a WAV-export command on the audio ring (mirroring
`vcctrl_record`'s "snapshot with `since`, refuse if the window predates the
caller" discipline, applied to `AudioCapability.ring` instead of the video
ring) would close this — flagged here rather than implemented, same reason
as sec. 18: a new capability, not a bug fix, wants operator sign-off.

## 20. `vcctrl_get_file`'s blind reboot can silently miss its own menu digit  — OPEN, PARTLY FIXED 2026-09-11

**2026-09-11:** the specific sub-mechanism where the loop kept sending the
menu digit after an earlier attempt had already landed -- corrupting the
DOS prompt with stray commands and sometimes the next real command too --
is fixed; see `FINDINGS.md` sec. 57. **Same evening, sec. 57's own fix
turned out incomplete** (`FINDINGS.md` sec. 58): its early-stop polls a
signal (RDYPULSE, full boot completion, ~16s after reset) that arrives
later than the loop's own ~14s span, so on this rig's ordinary timing it
almost never fires in time and the loop fell back to sending every
attempt regardless -- reproduced live by a peer session hitting the
identical six-stray-"5" failure after sec. 57 was already deployed. Fixed
properly by porting the OTHER half of `spam_menu()`'s design sec. 57 had
left out: a hard 3-attempt cap independent of whether the LED ever comes
true, verified against real hardware with an actual `send-file --return`
run, not just a restart and a status check. The core hazard this entry is
about is still unchanged either way: the keystroke into the menu is
genuinely blind (the menu cannot be captured), so neither fix makes
landing itself observable, only bounds how much damage a mistimed
early-stop can do. Everything below, including the out-of-band-power-cycle
workaround, still applies exactly as written.

Measured 2026-08-27, fetching `SDLDBG.LOG` from a DOSSAGE session while the
game was still running in VESA graphics mode. `_reboot_to_net()`
(`daemon/vcctrld.py:5540-5570`) sends the reboot chord, then — its own
comment says this outright — types the menu digit **blind**, "the same way,
retried," because the CONFIG.SYS multi-config menu is text mode 03h at
70 Hz and cannot be captured, so nothing can confirm the selection landed.
`_prove_net()` then waits up to `TRANSFER_TIMEOUT_S` (180s,
`vcctrld.py:5112`) for the target to phone home over the network it just
told the target to bring up.

One run of that wait genuinely timed out at 180s and failed clean —
`why: "no-net"`, exactly as designed, and a plain retry from a confirmed
`C:\>` prompt succeeded a moment later. That part worked as documented.

**The part worth a hazard entry:** mid-wait, with no visible progress in
`vcctrl_file_status` for well over a minute, this session power-cycled the
target out-of-band (`vcctrl_power` action=cycle) to "unstick" what looked
like a hung reboot. That was the wrong move, and it explains why the *next*
attempt landed on the default profile instead of NET: the out-of-band
power cycle raced the job's own `_reboot_edge()`/menu-digit timing, so the
blind digit-type almost certainly fired at the wrong point in POST (or was
consumed by a boot the job never expected to happen). The job's `attest`
step then waited the full 180s for a network stack that provably never
loaded — confirmed by re-checking the screen directly, which still showed
the SB/PGSB default-profile banner, not the NET profile's Novell
ODI/ODIPKT lines. **A blind, unconfirmable keystroke into a boot sequence
is not something an external actor can safely race against** — including
this session, and including a human at the KVM.

Also observed on this same target while the game was actively running,
before any of the above: `vcctrl_verify_input` returned exit 1 ("no LED
change — the PS/2 link is not carrying keystrokes") even though the game
was visibly responding to keypresses moments earlier (title→gameplay
transition, walking). Plausible read: a VESA-mode game reading raw
keyboard scancodes directly bypasses the BIOS layer that would normally
toggle Caps Lock, so the LED round-trip this tool relies on isn't evidence
of a dead input path here — it's evidence the game isn't going through
BIOS INT 16h. Not fully confirmed; flagged rather than asserted, per
[[compare-against-the-reference-before-calling-it-a-bug]].

**Workaround:** once a `vcctrl_get_file`/reboot job is started, let it run
to its own timeout or completion. Don't power-cycle or otherwise touch the
target out-of-band while `vcctrl_file_status` shows `running: true` — the
180s `no-net` failure path is safe and self-clearing; an external power
cycle mid-job is not, and desyncs the very state machine that's supposed
to recover cleanly on its own.

**Not yet fixed:** the menu-digit type is blind by design (the CONFIG.SYS
menu genuinely cannot be captured), so there may be no cheap fix beyond
documenting the hazard and the 180s self-clearing timeout. A
`vcctrl_file_cancel` that could actually abort mid-reboot (not just
"after the file in flight," which doesn't apply before a file transfer
even starts) is the closest thing to a real fix and isn't implemented —
flagged here rather than built, same sign-off reasoning as sec. 18-19.

## 21. The multi-profile daemon (`gateway2000`/`modernpc`): known gaps — PARTLY FIXED 2026-09-02

See `docs/PROFILES.md` for the architecture this section assumes. Three
specific things still worth checking before trusting this further, none
of them blocking today's actual use; two more that used to be here were
found and closed in the same review that found the rest of this section.

**Non-video capabilities aren't profile-fresh yet, and it hasn't been
tested because it hasn't needed to be.** `AudioCapability`/
`CameraCapability`/`PowerCapability`'s own device/path class attributes,
and `BoardCapability.FILE`, were left un-fixed by the single-process
rewrite (`daemon/vcctrld.py`, commit `c81cc25`) — only `VideoCapability`
and `Devices`/`Registry.start_web()` got the "resolve fresh per profile"
treatment `_profile_scope()` needs. This is safe TODAY only because
`modernpc`'s config sets all four of those to `backend: none`, so the
capability is never instantiated for it at all — not because the code
enforces the separation. A future profile that wants its OWN camera or
audio device while `gateway2000`'s equivalent capability is also active
would silently share `gateway2000`'s class-attribute value instead of
its own. Nothing catches this at config time; it would just be wrong.

**The hub-backfed power path had one confirmed brownout under full
combined load, 2026-09-01** (`docs/lab/FINDINGS.md` #44's own caveat named
this risk before it happened). Real undervoltage events, real full
power loss requiring a physical re-seat — not a simulation. Clean for
17+ hours afterward under normal/idle-ish use (`vcgencmd get_throttled`
reads `0x0`, no `dmesg` undervoltage lines), so this reads as
load-triggered rather than a baseline inability to sustain the system, but
it has not been deliberately stress-tested since (both profiles' video
+ audio + camera + HID gadget all active at once, sustained, the way it
was when it actually browned out). Don't assume this is settled just
because it's been quiet.

### FIXED 2026-09-02: CFG was never bound per profile, and eight endpoints never carried the prefix at all

A live review of `gateway2000`/`modernpc` found two more bugs in the same
family as the two `a0bc492`/`1320b88` already fixed here, both a request
resolving against the WRONG profile's state:

**`self.registry` was bound per web request; `CFG` was not.** Every
`CFG.optional(...)`/`CFG.default(...)` read reached from inside a
request — `configured_targets()`, `_configured_keyboards()`, any
capability's own request-time code that reads `CFG` rather than the
`settings` it captured at `start()` — resolved against whichever
profile's config a previous request had left bound on that THREAD, not
the profile the `/p/<name>/` prefix named. Measured live: `GET
/p/modernpc/state.json` reported `gateway2000`'s two-board `targets`
list. Fixed in `daemon/vcweb.py`'s `Handler._route_profile()` (now also
binds `vcctrld.py`'s `_CFG_CTX`, handed in from `_start_web()` alongside
the existing `registries` dict) — confirmed live afterward:
`/p/modernpc/state.json` now reports `targets: []`, `/state.json`'s own
is unchanged.

**Eight `kvm.html` requests were hard-coded absolute paths, never
routed through `apiPath()`**: `/keymap.json`, `/timeline.json`,
`/frame.jpg`, `/shot.jpg`, `/lastgood.jpg`, `/buffer.avi`, `/pulled`,
`/cam.mjpg` — a client omission, not a server one; `_route_profile()`
already stripped any `/p/<name>/` prefix generically. CAPTURE, the scrub
bar and screenshots on `modernpc` all showed `gateway2000`'s ring. Fixed
by routing all twelve call sites through `apiPath()`.

**`shot`'s duplicate-frame rejection applied the ANALOG rule to a
digital source.** `VideoCapability._select()` treats a byte-identical
frame as evidence of a settle/no-lock artifact — true for analog
capture (sampling noise means real content never repeats exactly),
false for HDMI, where a genuinely static picture legitimately repeats
forever. `vcctrl_shot profile=modernpc` refused a perfectly healthy
locked desktop with "every frame in the window was a duplicate".
`a057114` already fixed the analog/digital distinction for the STATUS
label; this was the same rule still live in the shot judgement itself.
Fixed by branching on `self.ANALOG` in `_select()` — every frame in the
window is now a live candidate on a digital source, and `_is_picture`'s
flat-frame floor is what still catches a genuinely blank capture.

Three new tests guard these:
`test_web_request_binds_cfg_to_its_own_profile` builds a two-profile
`WebCapability` the way `_start_web()` does and asserts a capability's
own request-time code sees the right config for the request in flight
(this would also have caught a `registries[None]`-shaped regression, the
first of the two bugs this section already named, since a missing entry
there 500s the same request);
`test_page_never_bypasses_the_profile_prefix` statically scans
`kvm.html` for a bare literal reaching one of the eight endpoints
outside `apiPath(...)`; `test_a_digital_sources_duplicates_are_not_a_no_signal`
exercises `_select()` on both `ANALOG` settings. None of the three loads
`kvm.html` in an actual browser and drives it end to end — that fuller
integration test (constructing a fake registry, rendering the page,
and asserting on live WebSocket/fetch traffic) is still not written,
and is the one thing from this paragraph that remains open.

**`examples/vcctrl-macintosh.example.yaml`/`profile-kinds/rgb2hdmi-usb4vc.yaml` are
entirely unmeasured.** No RGB2HDMI board has ever been wired to this
system; the config is a scaffolded placeholder grounded in
`docs/BOARD-IDENTITY.md`'s existing ADB findings, not in anything run
against real hardware. Treat every value in it as a guess until proven
otherwise, the same discipline this file already asks for everywhere
else.

### FIXED 2026-09-02: modernpc had no keyboard layout at all

Reported live: opening the on-screen keyboard against `modernpc` drew
nothing and the TYPE tab warned in the daemon's own backend jargon
("backend is `none` -- not configured..."). `board: backend: none` means
no `BoardCapability` instance exists for a board-less profile, so there
was no `targets:` row for a keyboard id to come from either -- the two
existing mechanisms both assumed a protocol board.

Fixed with a `machine:` config block (schema in `common/vcconfig.py`,
optional -- see `Registry.configured_machine()`'s own comment on why {}
is a real answer for a profile written before this existed) whose
`keyboard` field is a DECLARED fact, the same "asserted, not detected"
shape `BoardCapability`'s own `static` backend already uses --
`vcweb.py`'s `_absent_board()` reaches for it when there is no board
capability to ask at all. A new `pc-104` layout (`kvm.html`) adds the
Windows/GUI and Menu keys a plain `pc-at-101` board does not have.
`vcctrl.yaml` and `vcctrl-modernpc.yaml` on the Pi both carry a real
`machine:` block now (backups taken before editing); every example file
and `profile-kinds/*.yaml` template does too, so a newly scaffolded
profile gets one from the start.

**Also published**: `state.json` now carries the whole `machine` block
directly (label/kind/os/keyboard/mouse/native), and Settings gained a
collapsed-by-default Machine section showing it alongside each hardware
capability's three-state answer -- the read-only half of WP2 item 6 in
`internal/KVM-MACHINES-PLAN.md`. **Not built**: the interactive
`vcctrl profile new` wizard (item 2), a live `vcctrl config check`
(item 3), and removing the per-profile systemd unit (item 4) -- and
the hardware-groups mechanism section 1 of that plan describes (one
active profile per group of profiles sharing exclusive hardware) is
UNBUILT, since there is no second real usb4vc-kind profile on this system
to verify it against; `examples/vcctrl-macintosh.example.yaml` still cannot coexist with
`gateway2000` today (B11, unchanged).

**Not yet fixed:** none of the above blocks `gateway2000`/`modernpc`
working as they do today. They're the specific places a NEXT change to
this system (a third profile, a camera on `modernpc`, a heavier
simultaneous load test) is most likely to find a surprise.

### FIXED 2026-09-02: a modernpc-only hardware condition crashed gateway2000 too

Found live, the hard way, during an unrelated deploy (WP7, H.264 video):
modernpc's HID gadget was left with its USB link unattached (`/sys/class/
udc/*/state` reading `not attached`, from an earlier gadget rebuild
session-1 was still investigating -- unrelated to this bug). Restarting
`vcctrld` for the deploy hit `Devices.__init__`'s own "clear the initial
HID report" write (`_write_hid_kbd_report()`, called unconditionally for
the `hid-gadget` backend) which raised `BrokenPipeError: [Errno 108]
Cannot send after transport endpoint shutdown` -- UNCAUGHT, before any
`Capability`'s own `start()` ever ran, so Rule 2 ("a capability that
fails to start is recorded as failed, the daemon carries on") never got
a chance to apply. The daemon crash-looped (`systemctl` restart counter
climbing every ~3s).

**The consequence was worse than "modernpc is down while its cable is
like this."** `main()`'s `_build_instance` constructs ONE `Devices`
object per profile inside the SAME process startup sequence, and a crash
building modernpc's took the WHOLE PROCESS down before gateway2000's own
build step ever ran -- a hardware condition on one machine, with nothing
wrong with the other, made BOTH unreachable for as long as it lasted.

Fixed in `Devices.__init__`: the two init-time report-clearing writes are
now wrapped in `try/except OSError`, logging and continuing rather than
raising. Deliberately narrow -- only the CONSTRUCTOR's own clear-state
writes are tolerated; `_write_hid_kbd_report`/`_write_hid_mouse_report`
called later, for a real keystroke or mouse move, still raise normally,
so a genuine failure to reach the target during actual use is not
silently swallowed. Guarded by `test_devices_survives_a_hid_gadget_that_is_not_attached_yet`
(`tests/test_core.py`), which reproduces the exact failure shape with
`/dev/full` (open succeeds, write raises `OSError`) rather than needing
real unattached hardware.

**Still true, and worth naming plainly**: this fix stops a daemon
RESTART from crash-looping while modernpc's link is like this. It does
not attach modernpc's gadget -- that is a separate, still-open condition
(the operator's own working theory: modernpc suspended long enough that
its USB host controller stopped listening; see
`internal/KVM-MACHINES-PLAN.md`'s WP4 status note and the memory this
session filed on it) -- and modernpc's own `input`/`msd` capabilities will
report against a device that is not really reachable until that clears.

## 22. `test_one_thread_owns_the_websocket_for_its_whole_life` is flaky under full-suite load — OPEN, NOT REPRODUCED IN ISOLATION

Found 2026-09-11 while preparing this repository for publication: a full
`pytest` run intermittently fails this test; five consecutive isolated runs
of the same test never have (`pytest tests/test_core.py::test_one_thread_owns_the_websocket_for_its_whole_life`,
repeated).

The test drives a real thread, a real `socketpair()`, and two real
wall-clock deadlines (a 6 s wait for an echoed rate change, a 6 s wait for
clean shutdown) against `WebCapability.serve_ws` running at `fps=20.0`/`7`.
Nothing about it is synthetic-timing-free, which is exactly the shape of
test that degrades under whatever CPU contention the other ~200 tests in
the suite create (several of which shell out to a headless Chromium or
`ffmpeg`), rather than revealing an actual ownership violation in
`serve_ws` itself.

**Not fixed, because it has not been caught in the act.** Speculatively
widening the two deadlines without ever having reproduced a failing run
would be tuning a number against a guess, not a measurement -- exactly the
mistake `docs/HARNESS-STANDARD.md` warns against elsewhere in this repo. If
this recurs, the useful next step is capturing the actual `touches` list
and thread-count from a failing run (not just the pass/fail), since the
test's own docstring explains a specific historical failure shape
(`SSL_free` racing `SSL_read` on one `SSL*`) that this would rule in or out.

## 23. A hard hang that only `vcctrl_power(action="cycle")` recovers — OPEN, WORKAROUND KNOWN

**Confirmed 2026-09-03**, with the Pentium OverDrive 83 installed: executing
RDTSC from a **real-mode** DOS program wedges the g2k completely -- PS/2
fully unresponsive, Ctrl-Alt-Del does nothing, only a power cycle recovers
it. Reproduced independently the same session by `dinspect`'s TSC-calibration
path and by HWiNFO for DOS, both real-mode/V86 tools. **Narrower than "any
RDTSC under EMM386"**: an audit across sdl-dos-ports found DJGPP/CWSDPMI
protected-mode code (a DPMI client, own GDT/IDT, CR0.PE unconditionally set)
executing RDTSC constantly on the same chip -- doskutsu's SDL audio-IRQ timer,
every session, under EMM386 -- with no hang recorded. The real-mode/V86 case
and the DPMI/protected-mode case are different execution contexts and this
rig's evidence currently distinguishes them; only the former is confirmed to
wedge. `dinspect`'s fix probes CR0.PE via SMSW (unprivileged, never traps)
before touching RDTSC and falls back to a PIT-timed estimate under a V86
monitor; this guard is real-mode-only and cannot port to DJGPP code (CR0.PE
is always 1 there). `SDL_HINT_DOS_AUDIO_TIMER_RDTSC=0` exists in the shared
sdl-dos-ports patch hub as an unwedge-without-rebuild escape hatch for the
protected-mode case, default unchanged, not yet validated by an A/B on real
hardware.

**2026-09-11, a second hang, and it does NOT cleanly match the confirmed
signature above.** Investigating a `send_file`/`get_file` failure reported
as `no-reset` on gateway2000 (a different session's job, this one dosags's
own AGS.EXE port): PS/2 keyboard link tested **alive**
(`vcctrl_verify_input` succeeded, "the target acknowledged a keystroke") --
the opposite of the confirmed case's "PS/2 goes fully unresponsive." Video
capture reported `state: frozen`, every frame in a 100-frame window
identical. The second, physical UVC camera (independent of the capture
stick entirely -- see the `vcctrl-camera` skill) showed the real monitor
displaying a featureless, uniform blue field, not the frozen capture
stick's black and not a normal DOS/game screen -- consistent with a
monitor's own "lost sync" placeholder. Scroll Lock had been stuck at one
value with zero LED transitions recorded despite `_reboot_edge()`'s normal
chord-and-resend sequence. `vcctrl_power(action="cycle")` recovered it
completely -- clean POST edge, RDYPULSE, live video, normal boot banner.

The port's own author confirmed their newest patch's timing code
(`uclock()`) is PIT-driven on this DJGPP toolchain, not RDTSC -- ruling out
their own new instrumentation as the specific trigger, though not ruling out
RDTSC use elsewhere in AGS/Allegro's own code, nor a different cause
entirely. **Recorded as a second confirmed instance of "power cycle is the
only recovery," explicitly NOT as a second confirmed RDTSC hang** -- the
PS/2-responsiveness mismatch with the 2026-09-03 case is real and
unresolved. If this recurs: check `vcctrl_verify_input` (PS/2 alive or
not?), pull a shot from the second camera before concluding "frozen" means
"dead" -- a flat-black capture-stick frame proves the capture stick lost
lock, not that the target is showing black, and the physical camera is the
only witness that doesn't share the capture stick's own failure mode -- and
treat "the target hard-hung and power-cycled clean afterward" as the
actionable fact even when the mechanism isn't nailed down.

**Addendum, 2026-09-16 and 2026-09-17, reported by a peer session (`sdldos`/
`dosags`) — a specific trigger pattern emerging across two more instances,
still not root-caused.** Both hit the g2k 486DX2-66 at the `--return` chord
(`send_file`/`get_file` rebooting back OUT of the NET profile after a file
transfer), immediately after the FTP session itself completed cleanly (the
screen sat on mTCP's own "226 Transfer complete" / "221 Goodbye" / "Server
closed control connection" footer, no prompt after it, a genuine link
failure rather than a slow chord — the peer session gave the real ~85s
window per `docs/lab/FINDINGS.md` sec. 7 before concluding anything). No
SDL3-DOS program was running either time, so `vcctrl_verify_input` was the
right tool to reach for (see sec. 27's addenda for when it is not) and
correctly read `verified: false`, "no LED change" both times. **New detail
worth recording, not yet interpreted:** the second instance (2026-09-17,
14:30 PDT) had BOTH lock LEDs latched at a fixed, unchanging value —
`{capslock:1, numlock:0, scrolllock:1}` before and after the round trip —
raised by the reporting session as a possible clue (a toggle left
half-done by an earlier round trip?) rather than an established fact.
Both instances recovered with the standing one-power-cycle policy (sec.
23's own "workaround known"); the 2026-09-15 S32B5 case (already recorded
above) shares the identical `verify_input` signature but struck mid-run
rather than at a `--return` chord, so a peer session's own read is that
"post-FTP/NET" may be a trigger rather than the cause — **not confirmed
here, and not this repo's own reproduction**, flagged as a pattern for
whoever picks up sec. 23's root cause next. Reported alongside a concrete
ask: `send_file`/`get_file`'s `--return` path has no positive "the reboot
actually took" witness of its own (the screen leaving the FTP footer and
reaching the boot banner within a bound sized past the ~85s a working
chord takes) — today a caller that hits this just gets the same generic
refusal as any other verify-input failure, and the fault costs exactly as
long as it takes a human to notice, same shape as sec. 20's own "not yet
fixed" note about the blind INTO-NET half of this same round trip. **Not
yet built, flagged rather than implemented**, same sign-off reasoning as
sec. 18-20: a reboot-took witness plus a distinct named result (rather
than folding it into the generic refusal) is a real capability addition,
not a bug fix, and the peer session is shipping the equivalent unattended
recovery on their own port's side in the meantime
(`sdl-dos-ports` `975eaf7`, `shared/skills/dos-rig-operations/references/
power-management.md` — read and confirmed accurate about vcctrl's own
behavior before being cited here).

## 24. A `no-reset` that cleared on a plain retry, mechanism unknown — OPEN, NOT DIAGNOSED

**2026-09-11, same evening as sec. 23**, a separate attempt (same rig, same
port, one run later) reported `no-reset` again after the hard hang above
had already been recovered by a power cycle. This time the screen showed a
**completely healthy boot** -- CuteMouse, PicoGUS init, Sound Blaster mode,
MSCDEX, a clean prompt -- just sitting in the CONFIG.SYS menu's non-NET
default profile rather than NET. Two explanations were considered and
neither is confirmed:

1. The job never actually attempted a reboot (some state caused it to skip
   straight to the attest check). Checked and ruled out for this specific
   run: the caller's own script does not pass `already_net` anywhere, by
   grep.
2. A real Ctrl-Alt-Del was sent and, as sec. 20 already documents can
   happen, genuinely failed to register a reset -- in which case the
   machine was simply still sitting wherever the *previous* recovery had
   left it (the menu's default profile), never having rebooted since.

**Zero LED transitions were recorded in the window this job ran**, which
was read at the time as evidence favoring explanation 2 -- but that
reasoning has a hole worth naming: if Scroll Lock was already sitting at
the value `arm()` wants, `arm()` correctly returns without pressing
anything, and that alone produces no transition either. Absence of a
transition therefore does not by itself distinguish "no attempt was made"
from "an attempt was made and the press step, needing no press, produced
none" from "a reset was sent and genuinely didn't land." A plain retry one
run later (no code change, no manual intervention) succeeded cleanly.
**Not diagnosed -- flagged because a `no-reset` that clears on retry with
no config change in between is a real fact worth someone reproducing
deliberately, not a coincidence to wave off.**

## 25. Primary video capture wedged silently for hours after one failed spawn — FIXED 2026-09-13

**2026-09-13**, a peer session (`sdldos`) running a real-hardware GUS DMA
test reported two `vcctrl_burst` calls, minutes apart with real reboot/type
activity in between, returning the identical stale seq range and identical
frames. `vcctrl_video_state` confirmed it independently: `frames` (the
running decode counter) read exactly the same value across three separate
checks spanning ~20 minutes, `last_frame_age_s` climbed in lockstep with
real wall-clock time (not a fixed offset), while `state` stayed `"locked"`
throughout and `last_error` stayed `null` — a channel reporting perfect
health while producing nothing. `ps` on the Pi confirmed it directly: **no
ffmpeg process existed at all** for the primary capture device, though the
second camera's and the audio capture's ffmpeg processes (spawned at the
same daemon startup) were both still running fine.

**Root cause, confirmed by reading `VideoCapability._watchdog`/`_acquire`:**
the watchdog's very first check every 0.5s is `if not owned: continue`. The
respawn logic living a few lines below only ever runs from the branch that
notices `proc.poll() is not None` **after** a successful spawn — it is
never reached if `_acquire()` itself fails (`subprocess.Popen` raising, as
opposed to a process starting fine and dying later). A single failed spawn
attempt, at any point in a daemon's uptime, therefore left `owned` False
forever with nothing left to ever call `_acquire()` again — not a respawn,
not even the classifier that would have moved `state` to `nosignal`, since
that also lives below the same early `continue`. **Identical bug,
independently, in `AudioCapability` and `CameraCapability`'s own
`_watchdog` methods** — same shape, never factored into one copy (see
`spam_menu`'s own docstring for this codebase's earlier version of the same
lesson).

Exactly what made this one failed `_acquire()` call fail is not established
— no traceback reached `journalctl` (the exception is caught and stored in
`last_error`, by design, so nothing propagates to stderr), and `last_error`
itself read `null` by the time this was noticed, hours later. The
multiple target reboots in this rig's own recent history (a target reboot
changes video mode repeatedly in a few seconds) are the leading suspect for
whatever transient condition made `ffmpeg`'s `-i /dev/v4l/by-id/...` open
fail exactly once, but this is not confirmed and does not need to be to fix
the actual bug: the watchdog must not treat "never successfully owned" as a
permanent, un-retried state.

**Fixed**: each of the three `_watchdog` methods now retries `_acquire()`
from the `if not owned` branch itself, with the same capped exponential
backoff (`fast_failures`, 2s/4s/8s/16s/30s) already used for the
process-died case, gated on a new `_started` flag set only by `start()` —
never by a test constructing the capability directly to exercise
`_watchdog()` in isolation, which is how every existing watchdog test in
`tests/test_core.py` works and would otherwise start spawning real `ffmpeg`
processes. `test_not_owned_keeps_retrying_instead_of_wedging_forever`
covers both the retry and the test-safety guard.

**If this recurs**, `vcctrl_video_state`'s `frames` counter staying bit-for-
bit identical across calls spread over real elapsed time — not
`last_frame_age_s` alone, and not `state` alone, both of which this
incident showed can look perfectly healthy — is the tell. Confirm with `ps`
on the daemon host for the actual ffmpeg process before assuming the target
is at fault: this was a capture-pipeline bug with the real machine sitting
at a normal prompt the entire time, verified only because the second,
independent camera was still working.

## 26. Two file-transfer failure shapes above 44 MB — ONE HAS A STRONG EXPLANATION, ONE DOES NOT

**2026-09-15**, hours after `REFUSE_BYTES` was raised 64→150 MB (commit
`3b766a0`, operator-approved for exactly this transfer) so a peer session
(`sdldos`) could stage a real ~126 MB dosags/AGS payload on `gateway2000`,
three `send-file` attempts of the same batch each failed with `no-return` on
a *different* file, none of them a wedge — the daemon detected the
non-arrival and cleanly aborted every time, confirmed by live capture. Raw
`vcctrl_file_status` job logs, not a narrated summary:

    ACSETUP.CFG=219B  AGS.EXE=8,186,338B  AUDIO.VOX=44,618,063B
    CWSDPMI.EXE=21,325B  OPL3BANK.DAT=1,548B  RUN.BAT=239B  SHARDS.AGS=72,782,284B

    S32B1: AUDIO.VOX verified 135.7s into that leg, then SHARDS.AGS never
           came back — abort at 190.8s elapsed on that file, no-return.
    S32B2: AUDIO.VOX verified fine (135.7s) again, then RUN.BAT (239 BYTES)
           never came back — abort at 181.6s elapsed on that file, no-return.
    S32B3: AUDIO.VOX verified fine again (156.2s), then SHARDS.AGS never
           came back — abort at 190.8s elapsed, no-return, same shape as S32B1.

AUDIO.VOX (44.6 MB) verified 3 for 3, no retries — the standard push check
(`FileSendJob._send_one`, `daemon/vcctrld.py`), which is sha256-proved
end-to-end because the staged copy was hashed before anything moved (see
`docs/FILE-TRANSFER.md`'s "What the upload path does"). SHARDS.AGS (72.8 MB,
the single largest file) failed 2 of 3; the one file that failed instead
of it was a 239-byte batch script, in a run where every other file had
already gone through cleanly.

**Shape 1 (SHARDS.AGS) has a strong, arithmetic-grounded explanation that
does NOT require inventing a link reliability cliff.** `VCGET.BAT`
round-trips the FULL file — a `get` from the daemon host followed by a
`put` of the target's own copy straight back, inside the one typed command
(`daemon/vcctrld.py`'s `VCGET_BAT` template) — so the real time budget for
one file is roughly **twice** its one-direction transfer time, not once.
That whole round trip is timed against a single FLAT constant,
`TRANSFER_TIMEOUT_S = 180.0` (`daemon/vcctrld.py:8021`, read via
`transfer_timeout()`), used by both the fetch leg and `_send_one`'s push
leg — **it does not scale with file size and was never touched when
`REFUSE_BYTES` moved, either to 64 MB or to 150 MB today.**

AUDIO.VOX's own measured round trip gives the yardstick: 44.6 MB out and
back (89.2 MB total) in 135.7–156.2 s is ~558–642 KiB/s aggregate, matching
`docs/FILE-TRANSFER.md`'s historical ~685 KiB/s figure closely enough to
trust. SHARDS.AGS's round trip is 145.6 MB total; at the same rates that is
**~215–255 s** — past the 180 s ceiling every time, by 35–75 s. Both
SHARDS.AGS aborts landed at 190.8 s elapsed on that file (180.0 s window
plus ~10.8 s for the `wait_prompt()` tiebreaker that runs only after the
timeout fires) — identical to the second past four decimal places between
S32B1 and S32B3, which is the signature of a watchdog firing on schedule,
not of a stalled link. **Most likely reading: the transfer was still
healthy and still running when the fixed clock ran out**, and the "abort
rather than type blind" guard did exactly its job on a false alarm. This is
an inference from AUDIO.VOX's own rate, not a direct observation of the
FTP session continuing past 180 s — nobody watched it — so it is filed as
the leading hypothesis, not a confirmed diagnosis, and **no code has been
changed here.** A concrete test that would settle it: temporarily pass a
larger timeout for one retry of SHARDS.AGS alone and see whether it
verifies past 180 s.

**Shape 2 (RUN.BAT) is NOT explained by the above and is genuinely open.**
239 bytes round-tripped should take a couple of seconds under any rate seen
in this data, yet the daemon waited the full window and got nothing back —
in a run (S32B2) where AUDIO.VOX had verified cleanly moments before it in
the very same NET session, and where the very next attempt (S32B3) sent
every small file, including RUN.BAT, without issue. Not explained by "the
session degrades permanently after a big transfer" either: S32B2's own
AGS.EXE leg ran at roughly half S32B1's rate, yet AUDIO.VOX right after it
recovered to S32B1's speed — the noise is per-file, not a one-way ramp.
**Not diagnosed. Flagged, same reasoning as sec. 24: a real `no-return` on
a trivial file, sitting in the middle of an otherwise clean run, is a fact
worth someone reproducing deliberately, not a coincidence to wave off.**

**Deliberately NOT folded into `LARGEST_VERIFIED_BYTES`/`WARN_BYTES`.**
Those constants document a specific, stronger claim — a matched STOR+RETR
pair read from the file server's own transfer log (`docs/FILE-TRANSFER.md`,
"What has actually been measured"). AUDIO.VOX's 3-for-3 push-verify success
is real and is past that constant's 10 MB, but it is provenance of a
different shape (job-log timestamps, not the server's own transfer log),
and rolling it in without that would be exactly the kind of two-things-one-
word conflation this file's own comments are careful to avoid. Left for
whoever next revisits that constant with matching server-log evidence in
hand.

Raw data (job logs, byte counts, sha256s for SHARDS.AGS and AUDIO.VOX)
supplied by the `sdldos` peer session; `docs/FILE-TRANSFER.md`'s "What has
NOT been tested" section is updated to match.

## 27. A third hard hang matching sec. 23's confirmed signature, mechanism still not nailed down

**2026-09-15**, after sec. 26's fix let a real dosags/AGS push through
cleanly (SHARDS.AGS's own round trip completed and verified -- confirmed by
reading the target's own screen), the same real-hardware campaign hit a
hard hang on `gateway2000` a few jobs later. A peer session (`sdldos`)
reported `vcctrl_status` reading `capslock:1, scrolllock:1` and a `no-reset`
("the machine never reset -- Scroll Lock did not clear") on its next reboot
attempt. **Verified independently before acting, not taken on the report
alone:** `vcctrl_lock_status`/`vcctrl_activity` showed nothing in flight,
`vcctrl_verify_input` (a real Caps Lock round trip, not a cached LED read)
came back `verified: false` -- *"no LED change -- the PS/2 link is not
carrying keystrokes, whatever the device status says"* -- and a `vcctrl_shot`
showed the screen sitting on an old, unchanging FTP scrollback. This is the
**confirmed** signature from sec. 23's 2026-09-03 case (PS/2 fully
unresponsive), not that section's ambiguous second case (PS/2 alive, video
frozen). `vcctrl_power(action="cycle")` recovered it completely -- clean
POST, `verify_input` succeeding again, live video showing a normal boot
banner (CuteMouse, PicoGUS, MSCDEX) at a bare prompt. Operator approved the
cycle before it ran, same as sec. 23 and sec. 25's incidents.

**Mechanism NOT confirmed as RDTSC, and there is a real reason to doubt it
this time.** `dosags` ships `CWSDPMI.EXE` alongside `AGS.EXE`, meaning
AGS is a DJGPP/CWSDPMI protected-mode client -- and
[[rdtsc-wedges-under-emm386]] / this section's own sec. 23 entry both record
protected-mode RDTSC use as *"observed not to hang"* on this rig (doskutsu's
SDL audio-IRQ timer, every session). If AGS/Allegro does execute RDTSC
somewhere and this is that bug, it would be the first protected-mode
counterexample to that observation -- worth someone auditing AGS/Allegro's
own timing code for real-mode fallback paths rather than assuming DPMI
protects it. Filed as a third instance of "power cycle is the only known
recovery, confirmed; mechanism not," same epistemic status as sec. 23's
second case.

**A separate, NOT resolved question: what actually happened to the game
launch that preceded the hang.** The job that ran before the hang
(`S32B5`) fetched back a `STDOUT.TXT` reporting AGS had loaded
`notes.ags` ("Trilby's Notes") rather than `SHARDS.AGS` -- initially read as
"the wrong game ran." The raw data does not support that reading cleanly:
the fetched file's own `Path arg:` field is **empty**, meaning whatever
process produced it was never invoked with any argument at all, and its
whole banner format doesn't match any of the session's other real runs
that day; `C:\DOSAGS` is independently known to still hold `HW1.LOG`/
`HW7.LOG`/`HW8.LOG`/`HW10.LOG` dated 09-11-26, four days stale. The more
likely reading is that this `STDOUT.TXT` is *itself* a stale leftover from
that same 09-11-26 era, and `RUN.BAT` produced no fresh output at all this
run -- not that AGS opened the wrong file.

**RESOLVED: two separate open questions, not one incident.** The initial
theory was that PS/2 was already dead before the launch's own typed
`CD`/`RUN.BAT`/Enter sequence, so none of it reached the target, and the
harness's `wait_for_stable_screen` (screen-diff only, no input-liveness
check of its own) could not tell "genuinely idle" from "wedged" and reported
success regardless -- which would make the no-op launch and the hang one
continuous event. Checked against `FilesCapability._file_pull`'s own
comment (`daemon/vcctrld.py:9802-9803`): fetching `STDOUT.TXT` back shares
the identical job slot and reboot-into-NET mechanism as a push ("Both
directions reboot the machine, so they cannot run at once"), and that
fetch *succeeded*, returning real (if stale) content. Had PS/2 already been
in the confirmed-dead state at launch time, that same reboot-into-NET
would have hit the identical `no-reset` condition the next job did, not
succeeded. **So PS/2 was still alive through the collect step, and
whatever killed it happened afterward, before the next job's own reboot
attempt.** The no-op launch (still unexplained) and the confirmed hang
(mechanism still not nailed down either) are two separate open questions
that happened to land close together in time, not one incident.

`sdldos` has since added a `vcctrl verify-input` round trip to `run-rig.sh`
right after its stability wait and before collecting, so a future case
where the screen looks settled but the target is not actually responsive
gets refused rather than silently collecting stale data. That is a
`dosags`-side harness change, outside this repo, mentioned here only
because it directly addresses the blind spot named above.

**Addendum, same day: `verify_input`'s OWN false-negative, found by the
same harness change immediately paying rent.** The retry (`S32B7`) first
reported "input verification failed" -- a real bug in the new check itself
(a missing `--as` argument collided with `run-rig.sh`'s own held lock, not
a hardware fault), fixed on the `dosags` side. With the lock genuinely
released, `verify_input` **still** read `verified: false` on a machine
that was demonstrably alive: ~30 minutes of screenshots showed Shards of
God's own title screen genuinely animating, mouse cursor sprite included.
Reasoned root cause, not yet independently confirmed: AGS/Allegro likely
hooks the keyboard IRQ directly for its own input polling and does not
chain through to the BIOS's default handler, which is what actually
toggles the Caps Lock LED -- so the LED round trip has nothing to observe
while a program like this holds the keyboard, regardless of how alive the
machine is. **This does NOT retroactively cast doubt on this section's own
earlier power-cycle** -- that diagnosis had independent corroboration a
foreground game cannot fake (a *reboot attempt's* Scroll Lock refusing to
clear, which is BIOS/POST-level, before any DOS program has loaded) and a
static, unchanging screen rather than a visibly live one. The two
incidents together are the actual lesson: `verified: false` means "the
BIOS's own keyboard ISR did not toggle the LED," full stop -- reading it as
"the machine is dead" is only safe back at a plain prompt, and needs a
second, foreground-independent signal (screen content actually changing,
or Scroll Lock's behavior during a real reboot attempt) whenever something
else might be holding the keyboard. Documented directly in
`LedsCapability._verify_input`'s own docstring (`daemon/vcctrld.py`), so
this is visible from the tool itself and not only from this incident
record.

**Second addendum, same session, LATER CORRECTED BELOW: initially read as a
genuine hang.** `verify_input` on the same still-visible title screen read
`verified: false` again -- independently confirmed here, and, per the
addendum above, uninformative on its own while AGS holds the keyboard.
Two content-level checks were read as establishing a real hang instead:
`sdldos` sent two `mouse-move` commands 45 s apart and the cursor did not
move between them, and mean brightness across four screenshots spanning
~15 minutes was flat at 37.46-37.49, after climbing steadily (3.1 to 37.5)
for a genuine ~20 minutes beforehand. That reasoning was sound as far as
it went; it was wrong about what it was measuring, corrected below.

**RESOLVED: not a hang. Extreme render lag, ~0.05 fps (one frame per ~20
seconds), and input was reaching the game the entire time.** Holding the
lock and re-testing with patience found cumulative cursor movement across
repeated `mouse-move` calls (just at extreme lag) and a hover-highlight
change on the QUIT menu item -- both proofs of life a single 45-second
window or a 15-minute span of 4 screenshots is simply too short to catch
at this render rate: **the two checks that read as "flat, therefore dead"
were sampling far more frequently than the one thing they were trying to
observe actually changes.** Confirmed conclusively by getting the game to
quit cleanly and reading the real result out of the target's own log --
see below. **There is no display-path correctness bug here** -- the
earlier paragraph's suspicion of `patches/ags/0075` was a reasonable
hypothesis at the time but does not survive the actual resolution, and is
left above only so the reasoning trail stays honest about what was
believed and when, per this project's own commit-message convention.

**The actual finding, and it is a real one:** `patches/ags/0075`'s native
32-bit display path, exercised under sustained real operation for the
first time, renders this title screen's complexity at roughly 0.05 fps on
a 486DX2-66 -- a genuine, valid KPI result (`exit_code=0`, `fps_p50=0.05`,
`tick_rate=0.32`, `duration_s=3147`), not a defect in either the rig or
the port. Getting a clean quit needed one more real finding of its own:
an instant `mouse click` fell between this game's own widely-spaced input
polls three times running and was never seen at all, while `mouse down`
(held across a full poll interval) followed by `mouse up` registered
immediately -- confirmed in `STDOUT.TXT` ("Mouse click over GUI 2" x3,
then "Quitting the game..." / "ENGINE HAS SHUTDOWN"). Written up on its
own terms in `docs/MOUSE.md` sec. 9, since it generalizes past this one
game. Committed to `dosags` (`9349514`) with the full raw logs; the target
was fetched clean and the rig powered down afterward on the operator's
instruction.

**The lesson worth keeping, independent of AGS or this rig specifically:**
a liveness check's sampling interval has to be longer than the target's
own slowest legitimate update period, or a target that is genuinely alive
but slow reads identically to one that is dead. Both checks used here
(cursor movement across 45 s, brightness across four shots in 15 minutes)
were real, correctly-executed, content-level checks -- exactly what the
first addendum recommends over trusting `verify_input` alone -- and both
still gave the wrong answer, because 45 seconds and even several minutes
between samples is not patient enough against a ~20-second-per-frame
target. The fix was not a better check; it was the same checks, run for
longer before concluding "flat."

**Third addendum, 2026-09-16, in the `dosags` port repo (commits 5f86091,
1f9790d there — read and independently verified against this repo's own
source before being written up here) — root cause found, and it is worse
than "uninformative":** `SDL_dosevents.c`'s `DOSVESA_InitKeyboard()`
replaces the BIOS IRQ-1 handler outright for the whole life of an SDL3-DOS
process, confirming by source (not just by observation) that the earlier
addendum's `verified: false` against Shards of God was structural, not a
timing fluke — this round trip **cannot** succeed against any running
SDL3-DOS title, healthy or hung, for as long as the game holds the
keyboard. That would only make the check uninformative. The costlier part:
the Scroll-Lock keypress this probe sends is not a safe no-op just because
the BIOS never echoes it back to complete the round trip — it still lands
on the running game's own raw-scancode handler as a real keystroke. Two
REFUSED reboot-chord attempts (`vcctrl_get_file`'s own reboot, which routes
through the identical LED check) against a still-running Shards cell were
immediately followed, in the game's own fetched log, by four
`on_key_press` events and an unexplained "Quitting the game..." with no
completion record — a call that reported REFUSED, changing nothing by its
own account, ended a legitimately-running program as a side effect of
having been asked. `dosags` has since removed its own standalone
`verify-input` liveness probe entirely (`1f9790d`) rather than work around
this. Documented directly in `LedsCapability._verify_input`'s own
docstring (`daemon/vcctrld.py`) alongside the false-negative caveat above,
so both are visible from the tool itself: **do not call this as a
liveness poll against a target that may have a foreground program holding
the keyboard directly — reach for a channel that injects nothing instead**
(`vcctrl_shot`/`vcctrl_burst` for screen content, `vcctrl_camera_shot` for
a genuinely out-of-band witness, `vcctrl_video_state` for raw feed
health). This probe remains the right, cheap tool for "no program is
running, is the link alive at all" — the case it was built for, and where
this hazard does not apply because nothing is listening on the target side
to misinterpret the keystroke.

## 28. `vcctrl_shot` returned the identical frame for 50+ seconds while the ring was fresh — FIXED AND DEPLOYED 2026-12-21, live pin check open

**Deployed 2026-12-21 15:03 PT (66bd90e).** The daemon came up clean and input
passed. The case itself, a full pinned ring, cannot be tried until a VGA
capture stick is fitted.

**2026-12-21: a mechanism that produces exactly this, reproduced offline.**
A pin (`vcctrl_pin`, or a KVM tab holding the picture) stops eviction, so a
pinned ring fills, and `_push` then drops every new frame. It still stamped
`last_frame_t` on each drop, so `last_frame_age_s` stayed near zero while the
ring's tail, which `_shot` reads, stood still at the moment the ring filled.
Same `t`, same bytes, "fresh" feed. The reading below missed it by taking
`last_frame_age_s` as proof of insertion; it only proves arrival.

That this is what happened on 2026-09-15 is INFERRED. Nobody recorded the pin
state then, and the Pi's journal now starts on 2026-12-16.

The fix: the last 32 frames to arrive are also kept outside the ring, and
every "what is on the screen now" reader (`shot`, `burst`, `framestats`,
`lastgood`, the live view, the H.264 feed, the pointer finder, the watchdog's
locked/frozen verdict) reads those when a pin is dropping frames. The scrub
history is still held still. `video_state` now carries `dropped_while_pinned`.
Test: `test_a_full_pin_does_not_stop_the_present`, which failed on the old
code with this symptom. **Still to do:** deploy to the Pi, then pin a full
ring on the live feed and check that `vcctrl_shot`'s `t` advances.

On a daemon without the fix: `vcctrl_pin` status shows
`dropped_while_pinned` above zero, and `vcctrl pin off` clears it.
`vcctrl_burst` reads the same ring there, so it is not a way round this; the
camera is.

The original report, as written then:

**2026-09-15**, unrelated to this session's other incidents: `sdldos`
(after the sec. 27 power-cycle, during the retry) reported `vcctrl_shot`
returning the **identical** frame -- same `t`, same byte count -- across 4+
consecutive calls spanning ~50 seconds, while `vcctrl_video_state` showed
`last_frame_age_s: 0.023` the whole time (the raw feed was actively
receiving new frames, not stalled). Cross-checked independently with
`vcctrl_camera_shot` (the second, physical webcam, entirely out-of-band
from the primary capture pipeline -- see the `vcctrl-camera` skill): the
real monitor showed genuinely current content (`CD C:\DOSAGS`,
`ECHO HELLO123` echoing `HELLO123`), matching keystrokes typed during
that exact window. **The target and the raw capture were both fine; only
`_shot`'s own frame *selection* was stuck.**

Read against `VideoCapability._shot`/`_recent`/`_select`
(`daemon/vcctrld.py`), this does not look like expected behavior of a
large ring: `TARGET_SPAN_S` defaults to 30 s, but `_recent(n)` (default
`n=16`) takes `list(self.ring)[-16:]` -- the 16 **most recently inserted**
frames, roughly half a second of real time at a healthy 30 fps rate, not
a sample across the whole 30 s span. With `last_frame_age_s` confirming
continuous fresh insertion, `_select`'s input window should have been
made entirely of new frames on every one of the 4+ calls, and its
duplicate-hash rejection (`self.ANALOG` branch) is specifically justified
by this rig's own measurement that a static analog picture still produces
zero repeated hashes at 30 fps (this method's own docstring, citing
2026-08-19). None of that explains a `best` frame whose `t` does not
advance for 50 real seconds. **Not diagnosed** -- no live reproduction was
attempted here (the incident had passed by the time this was written up),
so this is a precise description of the symptom and a note that the
obvious explanations (a slow ring, expected duplicate-hash behavior) do
not fit the evidence, not a confirmed mechanism.

**Workaround, already in use**: `vcctrl_camera_shot` is unaffected (a
separate capture pipeline entirely) and is what caught this live. Prefer
it, or a `vcctrl_burst` fresh read, over trusting a single `vcctrl_shot`
during any stretch where the picture matters and the target is suspected
unhealthy -- consistent with this skill's existing guidance that `shot()`
can lag a fast-changing screen ([[headless-screenshots-miss-canvas]]-
adjacent, though this is a different and more severe symptom than the
previously-documented 12.85 s lag). **If this recurs**: capture the actual
`out` filenames/bytes across repeated calls (to rule out an MCP-client-
side cache rather than the daemon's own selection) and, if reproducible
live, add temporary logging to `_select` to see whether `items` genuinely
differs between calls or whether the ring itself is not advancing the way
`last_frame_age_s` claims.

## 29. The harness's blocking workflows are doskutsu/profile-shaped, not generic — OPEN, WORKAROUND KNOWN (peer-side)

Reported by a peer session (`sdldos`, handing off two days of real-hardware
benchmarking on `dosags`, 2026-09-16) working against a different DOS
program shape than this repo's own `doskutsu` target: an AGS/Allegro game
launched with real CLI arguments and stdout redirection, run for anywhere
from 1 to 70 minutes. Two related gaps, not independently confirmed by
this repo's own hardware (no `dosags`-shaped target exists here to
reproduce against), but consistent with reading `harness/vcctrl-cell` and
`harness/vcctrl-collect` directly:

**No blocking, input-free "wait until done."** `vcctrl_run_cell`/
`vcctrl_run_sweep`/`vcctrl_collect` launch detached and return a `job_id`
immediately; the caller polls `vcctrl_job_status`. That's a fine shape for
an agent turn that's still active, but an agent waiting on a 1-70 minute
run tends to end its turn once it's polled a few times, and nothing wakes
it back up — the peer session reported burning many coordinator round
trips on exactly this. What's missing is a single call that blocks (no
keystrokes sent, nothing else touched) until a named condition is true: a
file appears or stops growing on the target, the screen returns to a
known idle state, or a timeout passes. Whether `vcctrl_job_status` already
covers this well enough for `run_cell`'s own tag-shaped case is untested
here; the reported gap is specifically the next point.

**`run_cell`/`run_sweep`/`collect` are shaped for a known tag against a
known profile (`set_vars`/`forbid`/`expect_log`, `profiles/doskutsu.yaml`),
not "stage this exe and this batch file, run an arbitrary command line
with redirection, collect one named output."** A target running a
different program with its own CLI-args-and-redirection launch shape has
no vcctrl-side primitive for that and has to drive `stage_file`/
`send_file`/`get_file` by hand around it — which is exactly what cost the
peer session a lost working directory across a transfer reboot on a first
hand-driven attempt. Their workaround lives in their own repo
(`tests/harness/run-probe-rig.sh`, `dosags` commit dca41d9) and is
reported here, not copied in, since it depends on that port's own layout.
**Not yet fixed, flagged rather than implemented, same reasoning as sec. 18
and sec. 19**: whether "stage an exe + a batch file, run it, collect one
output file" belongs as a generic vcctrl harness primitive (available to
any port, not just `doskutsu`) is a real capability question, and wants a
decision on scope before code, not a guess at what a second, unseen target
shape needs.

## 30. Lock-status age is already exposed; auto-expiry is not — reinforces sec. 18, not a new gap

A peer session (`sdldos`/`dosags`, 2026-09-16) reported hitting an
orphaned input lock after a wrapper script's own failure-exit path skipped
its cleanup, and asked (independent of that specific bug, which was
theirs and is already fixed on their side, commit 48f3948) for `vcctrl` to
make an orphaned lock more self-healing: a lease/TTL, or `lock_status`
showing the lock's age prominently. **The second half already exists** —
`Arbiter.status()` (`daemon/vcctrld.py`) returns `held_s` directly, and
`vcctrl_lock_status` surfaces it; nothing to add there. The first half
(auto-expiry) does not exist and is the same gap sec. 18 already names —
`Arbiter` has no idle logic of its own, by design, so nothing daemon-side
ever un-sticks a lock left by a dead client except the lightweight
`vcctrl lock break --as <name>` CLI escape hatch (not yet an MCP tool —
see sec. 18 for why). This report is corroboration that the gap sec. 18
already flags is a real cost to more than one caller, not a new finding on
its own; no code change made here.

## 31. The room camera loses most of its frames to USB errors, on and off — OPEN, seen 2026-12-21 and 12-22

The camera sends 30 frames a second. At 21:03 PT, with the Gateway on, one or
two arrived. It is not the software: a new camera process and a reset of the
USB device changed nothing. The kernel names it: `USB isochronous frame lost
(-71)`, about three lost packets per frame, and each one marks its whole frame
as damaged (`V4L2_BUF_FLAG_ERROR`). ffmpeg drops those without a word at
`-loglevel error`.

| When | Gateway | Good frames a second |
|---|---|---|
| 15:03 to 18:42, average | on, one 32 s break | 25.7 |
| 21:03 to 21:05, seven readings | on | 0.9 to 2.1 |
| 21:06, 20 s after the plug went off | off | 29.5, twice |

| 12-22 08:27, 11:04, 14:48 | on | 29.2, 28.5, 29.5 |
| 12-22 09:20, four readings | on | 3.0 to 3.6 |
| 12-22 15:12 to 15:14, nine readings | **off** since 15:11 | 0.2 to 0.9 |

**CORRECTED 2026-12-22: it is not the Gateway.** On 12-21 switching it off seemed
to cure it at once, and this section blamed the Gateway. A day later the same
-71 came with the plug off (276 lost packets in 2 s of kernel trace), so the
cure was a coincidence. It comes and goes by itself within hours. What is left:
the camera's plug, its cable, the camera, or something else on the mains. The black picture is
also smaller (42 KB against 155 KB), which could explain a part of the
difference but not all of it: larger pictures of a lit screen came through fine
in the afternoon.

The capture stick failed with the same -71 before it died (CAPTURE-SWAP.md).
One cause for both is possible and not shown. **Read the camera's `fps` before
and after plugging in the new capture device.**

To check: `vcctrl camera state` has `fps`, good frames a second over 10 s. For
the kernel's reason, write 0x80 to `/sys/module/uvcvideo/parameters/trace` for a
second or two and read `dmesg`, then put 0 back.

To try, in this order, with `fps` read after each: seat the camera's USB plug
again; another cable, or a ferrite on it; the Pi and the Gateway on the same
power strip.
