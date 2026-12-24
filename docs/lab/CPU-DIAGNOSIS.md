# The Gateway stops in BIOS: finding out which part it is

> This document is one project's record of its own physical system: specific hardware, specific findings, not a general reference.

Written 2026-12-23. What is known is in `CARD-RESCUE.md`: some starts stop after
`Extended RAM Passed`, where the BIOS switches the caches on. The jumpers and
their sources are in `CPU-SWAP-DX266.md`. One change at a time, ten starts after
each, or nobody knows what helped.

## Step 1: the OverDrive out, look, back in

1. Our side: `C:\>`, off through the retroplug, 0 mW, the hold released.
2. **Pull the power cord.** Touch bare metal of the case. Wait until the
   heatsink is cool.
3. Photograph how the OverDrive sits, its pin 1 corner above all. Unplug its fan
   from J36, lever up, lift it straight out.
4. **Look, and photograph:**
   - bent, short or dark pins on the chip;
   - dirt, a dark spot or a pushed-back contact in the socket;
   - heat marks on the board around the socket and the voltage parts;
   - the fan: does it turn freely, is its plug clean and tight?
   - **the cache sockets U5 to U8, U22 and U23: is anything in them?** If so,
     press each chip in.
   - J19 on 1-2, J22 on 5-6, each cap fully on.
5. The same way back in, lever fully down, fan on J36, cord in, monitor on.
6. Ten starts: `harness/vcctrl-starts one`, about 35 minutes. Watch the fan at
   the first one.

## Step 2: the 486DX2-66 in its place

Only if step 1 did not settle it. As step 1, and:

- **J22 to 3-4, J19 to 2-3.** Nothing else moves. **Leave J23 (voltage) alone.**
- Its own heatsink and fan. The fan goes on J36 only if its label shows the same
  voltage as the OverDrive's. **If it does not turn, off at once.**
- Ten starts again. The watt limits were measured on the OverDrive; the DX2-66
  drew about 30 W working, and nobody knows what it draws standing. So here the
  lights decide.

## What the results mean

| Step | Ten good | A bad one |
|---|---|---|
| 1, OverDrive back in | probably the contact, see below | go to step 2 |
| 2, DX2-66 | the OverDrive, or how it sits. Put it back: bad again means the chip | board, supply or RAM, not the processor |

**How sure ten good starts are** (worked out): since the hang about every second
start was bad; at that rate ten good in a row happen once in a thousand. Before
the hang it was 1 in 11; at that rate they happen 4 times in 10 by luck. So go on
counting for some days before calling it cured.

## The board's own cache

Room for 128 KB in the sockets U5 to U8 (20 ns) and U22, U23 (15 ns), says the
board guide. BIOS setup is recorded as `External Cache: Enabled, 20ns, Write
Back` (April 2026). A speed sweep of May 2026 saw **no working second-level
cache**: 64, 256 and 512 KB all ran at the speed of main memory. So the sockets
may be empty, and nobody has written down having looked.

**Only by the owner's own hand, as an option:** `External Cache: Disabled` in
setup, ten starts, then back to `Enabled`. No agent opens setup.
