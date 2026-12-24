# The Gateway stops in BIOS: finding out which part it is

> This document is one project's record of its own physical system: specific hardware, specific findings, not a general reference.

Written 2026-12-23. What is known is in `CARD-RESCUE.md`: some starts stop after
`Extended RAM Passed`, where the BIOS switches the caches on. The jumpers and
their sources are in `CPU-SWAP-DX266.md`. One change at a time, ten starts after
each in the end (five are enough to see whether a step helps), or nobody knows
what helped. The order, by cost: 5 volts, clamps, clock chip, least load, cache
setting, OverDrive, brick, 486.

## Step 0a: measure the 5 volts, moving nothing

The Gateway's own supply is replaced: a **PicoRC and an ATX4VC** (owner,
2026-12-22), fed by a 12 V brick (`FINDINGS.md`). Only the owner, with a multimeter on
DC volts, at a free drive plug. **The number that counts is the lowest one in the
first minute after power-on**, not the one at `C:\>`: that is when the clock chip
goes silent. Touch only the plug's contacts; two probes must
never touch each other. **Never open the brick.**

| Between | Right | Wrong |
|---|---|---|
| red and black | 4.75 to 5.25 V | below 4.75 V |
| yellow and black | 11.4 to 12.6 V | below 11.4 V |

**First suspect, a guess: a loose clamp.** It would explain everything seen: comes
and goes, a silent chip, a stop under load, the hang in the game. A meter may miss
it, so the clamps are checked in any case (point 3), the black wires too.

**The board's wires go through lever clamps** (WAGO 221, owner's photo): the red,
black, yellow and blue wires between the supply and the board's power plug. A
drive plug probably sits before them, so it can read right while the board gets too
little. So measure at the board's plug too: red probe into its back, at the end
where three red wires sit side by side, the very last one; black probe stays on
the drive plug's black. Not the red wire at the other end: 12 V is beside it.

1. Machine at `C:\>`: read them for a minute. Does the number move?
2. During a start: watch red and black from power-on for a full minute, above all
   when the memory count ends. If the meter has MIN/MAX, use it. An ordinary meter
   shows an average a few times a second, and its MIN misses a dip of a few
   thousandths of a second; the chip does not. Only an oscilloscope sees those.
3. **Always, power cord out:** every clamp's lever flat down, no wire slips when
   pulled gently, no thin or broken strands, no brown or soft plastic. Loose: lever
   up, wire in to the stop, lever down, no bare copper outside, pull again. Then
   press home: the brick's round plug, everything on the PicoRC and the ATX4VC, and
   the power plugs on the board. **Something was loose: stop here**, measure and
   count again before the chip is touched. All tight and still too low, or more than
   0.1 V lower at the board's plug: another 12 V brick first.
4. **Good:** a meter is too slow for short dips, so this lowers the suspicion and
   does not end it. Go on with step 0b.

## Step 0b: the clock chip, before any processor work

Found 2026-12-23 at 18:45, on the running machine: the clock chip in socket
**U60** (nwX287, about a year old) was silent, answered rightly a few seconds
later, and was silent again. All or nothing, with its contents and its battery
good. In that start the BIOS showed `???`, DOS had the year 1980 and 65,345K
instead of 48 MB. Three things can do that, and none is proven:

- **5 volts too low at the chip.** Such chips switch themselves off below about
  4.2 V and keep their contents. Datasheet of the BQ3285, which the nwX287 uses:
  4.0 to 4.35 V, typically 4.17 V; it stays off for up to 0.2 s after that. This
  alone would explain the hang in the game too.
- a bad contact in socket U60;
- the module itself. Its pin 1 chooses the bus type, and its maker warns that some
  boards leave that pin open. Ours has worked for a year, so it is unlikely.

The BIOS keeps its cache and memory settings in this chip, and stops where it
applies them. That a silent chip causes the stop is a guess, but a cheap one to
test:

1. Only the owner, before the case is opened: photograph every page of BIOS
   setup, changing nothing. The recorded values are in the g2k README.
2. **Power cord out.** U60 is in the board corner at the other end of the edge the
   memory is on, beside the BIOS chip U46 (photo of the same model on The Retro
   Web). Photograph how the chip sits, where its notch is.
3. Lift it out evenly at both ends. Look at the legs (bent, dark, one beside its
   hole) and into the socket. **Missing legs are normal:** the maker has 2, 3, 16,
   20, 21 and 22 removed when the chip is a BQ3285. Back in the same way round, pressed home evenly.
4. Cord in, ten starts. **Steady means, ten times in a row:** both lights, the
   chip answering at all three points (the DOS date is not 1980, HIMEM hands out
   43,556 KB, `ff=0000` in AUTOEXEC's line), and 48,128 KB fitted. The lights alone
   are not enough, see the next section.
5. Faster than ten starts: `harness/vcctrl-starts chip` reads the chip 120 times
   in thirteen minutes on the running machine and gives a number to compare
   before and after each repair.
6. Silent again: a new module, or its socket. Only then the steps below.

### Eight starts on 2026-12-24, nothing changed inside as far as known

Six reached `C:\>`, two stopped after the memory count. **In five of the six the
chip was silent within the first 40 seconds.** Four of them handed out 60,940 KB
instead of 43,556, two had the year 1980. Later in the same starts 2 of 60 readings
were silent. Off for 1 or for 15 minutes made no difference that eight starts could
show.

**Can the silent chip cause the stop as well?** Phoenix' step list for BIOS 4.0
(manual of 2000, for release 6; ours is 4.04 of 1994, so the order may differ)
names no reading of the chip between the memory count (`60h`) and the shadow
message (`6Ch`). It loads chipset registers with the chip's values earlier
(`3Dh`), and sets up and switches on the caches in that stretch (`66h`, `68h`).

- **For it:** wrong values read at `3Dh` would do no harm until the caches go on.
  That gives one fault, and the same place every time the screen was seen.
- **Against it:** a chip that is silent at any moment should also be caught by the
  configuration check (`72h`) or the time of day (`A0h`). No start on record shows
  a CMOS error message or a wrong time of day, only a wrong date later. And the
  hang in the middle of a game has nothing to do with the chip's settings.

So **one cause for both**, the 5 volts or ground, fits better than the chip causing
the stop. Neither is proven.

## Step 1: the least load

Costs nothing and changes no setting. **Power cord out before every plug or card.**

| Stays | Out |
|---|---|
| video card and monitor, all memory, processor and its fan, case fans | PicoGUS |
| keyboard connection (the usb4vc board) | network card |
| CF adapter with its cable and its power | power plugs of the CD-ROM and the Gotek |

1. Photograph the cards and cables. Take out what is in the right column, and
   nothing else.
2. Five starts: `harness/vcctrl-starts one ... --lights-only`. The machine draws
   less now, so the watt limit would call every good start bad.
3. **A missing card is not a fault.** The start menu still picks PGSB, and
   `PGUSINIT` then complains or waits, because the PicoGUS is out. The BIOS part,
   which is what we count, is over by then: the first change of the lights is
   enough. To work at `C:\>`, pick entry 6, CLEAN.
4. Everything back in before the next step.

**Better** means five good ones in a row: at the present rate (6 of 11 bad) that
happens by luck twice in a hundred. One bad in five happens by luck about once in
eight and proves nothing. Better here points at the supply and its wires, or at one
of the parts taken out: put them back one at a time, five starts each.

## Step 2: External Cache to Disabled

The BIOS stops where it switches the caches on. **Only the owner's own hand; no
agent opens setup.**

1. Everything from step 1 is back in. Photograph every setup page.
2. `External Cache: Disabled`, nothing else. Save.
3. Five starts. After them look into setup again: does it still say Disabled? If
   the clock chip was silent, the setting may not have been read or kept, and then
   the test says nothing.
4. **Five good:** the board's cache, or its sockets (last section). It may stay
   Disabled; a sweep in May found no working second-level cache anyway, so little
   speed should be lost. That is a guess until measured.
5. **No better:** back to `Enabled, 20ns, Write Back` before the next step.

## Step 3: the OverDrive out, look, back in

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

## Step 4: another 12 V brick

Earlier, if a meter shows a dip or a brick is at hand. Same voltage, same plug and
polarity, at least the same amperes, all read from the labels of both. Five starts.

## Step 5: the 486DX2-66 in its place

Only if nothing before settled it. As step 3, and:

- **J22 to 3-4, J19 to 2-3.** Nothing else moves. **Leave J23 (voltage) alone.**
- Its own heatsink and fan. The fan goes on J36 only if its label shows the same
  voltage as the OverDrive's. **If it does not turn, off at once.**
- Ten starts again. The watt limits were measured on the OverDrive; the DX2-66
  drew about 30 W working, and nobody knows what it draws standing. So here the
  lights decide: `--lights-only`.

## What the results mean

| Step | Ten good | A bad one |
|---|---|---|
| 3, OverDrive back in | probably the contact, see below | go to step 4 |
| 5, DX2-66 | the OverDrive, or how it sits. Put it back: bad again means the chip | board, supply or RAM, not the processor |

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

Switching it off in setup is step 2.
