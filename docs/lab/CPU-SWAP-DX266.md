# CPU swap: Pentium OverDrive 83 to the 486DX2-66, and back

> This document is one project's record of its own physical system: specific hardware, specific findings, not a general reference.

Written 2026-12-22 for the owner's one-evening swap on 12-23 or 12-24 (lab
01MAF6V3WG). `CPU-SWAP-POD83.md` is the record of the swap the other way.

Where each fact comes from:

- **[guide]** the settings guide for this exact board, by Ben Myers, 1999
  (Anigma LP4IP1, Gateway MBDPCI004AxWW):
  https://theretroweb.com/motherboard/manual/gateway-lp4ip1-mbdpci004axww-guide-65abf7ced90c1455298897.pdf
  (sha256 `137ed1503eb192691b73f4d37229b84a018d7e94698dd914b3f1c0e1da8f0ca9`).
  It is not Gateway's own manual, and says to prefer that where you have it.
- **[log]** measured on this machine.
- **[believed]** general knowledge or a deduction, not checked here.

## The jumpers

A small crescent on the board marks pin 1, or pins 1-2, of each block [guide].

| Jumper | What | OverDrive 83 | 486DX2-66 | Source |
|---|---|---|---|---|
| **J19** | Clock multiplier | 1-2 (2.5x) | **2-3** (2x) | owner's card, guide, board print |
| **J22** | CPU type | 5-6 | **3-4** | owner's card, guide, board print |
| J20 | SL type | 2-3 | the same | owner's card, guide |
| J21 | SX type | 1-2 | the same | owner's card, guide |
| J24, J25, J29 | | 2-3 each | the same | owner's card |
| J26, J27, J28 | 33 MHz bus | 2-3, 1-2, 1-2 | the same | owner's card, guide |
| J23 | CPU voltage | 5 V (3-5 and 4-6) | **do not touch** | guide; not on the card |

So two jumpers move, J22 and J19, and nothing else should need to.

- **Never set J23 to 3.3 V** (1-3 and 2-4). On some of these boards the parts
  for it at U50 are missing [guide].
- **On the board now, with the OverDrive** [the owner's photos, 2026-12-22]:
  J19 1-2, J20 2-3, J21 1-2, J22 5-6. All four match the table.
- **Prints on the board:** J19 `1-2 2.5X, 2-3 2X, NONE 3X`; J22 `5-6 P24D, 3-4
  SX,DX`, 1-2 an SX OverDrive.
- **A write-back DX2-66 runs at 3-4 too**, in write-through mode [believed], so
  the marking on the chip does not matter.
- **J19 may make no difference on a DX2**, whose multiplier is fixed inside the
  chip [believed]. Set it as the guide says all the same.
- A 486 too old to know CPUID never finishes POST on this board [guide]. This
  DX2-66 knows it [log], so use the same chip as last time.

### The owner's own card, all four processors

Copied from the photo of the handwritten card [2026-12-22]. J23, the voltage,
is not on it.

| | J19 | J20 | J21 | J22 | J24 | J25 | J26 | J27 | J28 | J29 |
|---|---|---|---|---|---|---|---|---|---|---|
| POD | 1-2 | 2-3 | 1-2 | 5-6 | 2-3 | 2-3 | 2-3 | 1-2 | 1-2 | 2-3 |
| 5x86 | 2-3 | 1-2 | 1-2 | 5-6 | 2-3 | 2-3 | 2-3 | 1-2 | 1-2 | 2-3 |
| 66 MHz | 2-3 | 2-3 | 1-2 | 3-4 | 2-3 | 2-3 | 2-3 | 1-2 | 1-2 | 2-3 |
| 50 MHz | 2-3 | 2-3 | 1-2 | 3-4 | 2-3 | 2-3 | 2-3 | 2-3 | 2-3 | 2-3 |

## Before

What we do:

1. The last run ends and its logs are off the card.
2. `C:\>`, nothing writing: off through the retroplug, 0 mW read twice.
3. Release `rig.gateway2000`. Lab parks sdlports and dosags, and nobody takes
   the hold until the owner says the chip is in.
4. Tell the owner it is safe to start. Services pauses the .117 ping.

What the owner does:

1. **Pull the power cord.** The plug being off is not enough to work inside.
2. **Photograph how the OverDrive sits** (its pin 1 corner). The jumpers are
   photographed already. The CF adapter lies loose on top: do not pull its cable.
3. Swap the chip (the socket has a lever), move J22 and J19.
4. **Cooling:** the DX2-66 has its own heatsink and fan, labelled "66Mhz"
   [owner's photo]. The heatsink stays on the chip. The OverDrive's fan runs
   from J36, printed `J36 FAN` [owner's photo]. The DX2-66's fan may go there
   **if its label shows the same voltage as the OverDrive's fan.** If it does
   not, or the plug does not fit, do not plug it in; ask us.
   **See the fan turn right after power-on. If it does not, switch off at once.**
5. While the case is open: press the clock module (U60) firmly into its socket
   and check its battery sits tight. It misread once on 12-21, five days after
   the last swap [log].
6. At the Pi: push the room camera's USB plug in firmly, or better, give it
   another cable (OPEN-FAULTS sec. 31). It is the only picture we have
   overnight, and it dropped to under one a second twice this week.
7. Cord back in. The monitor must be on, or the camera sees nothing.
8. **Stay until the fan turns and `C:\>` appears**, about a minute. If the BIOS stops and
   asks for a key, only the owner answers it: no agent goes into BIOS setup. No BIOS
   setting is known to differ between the two chips. That is an absence of
   notes, not a check.

## After, in this order (about 10 minutes)

The same checks took 6 minutes on 12-17 with the machine already on [log].

| Step | Expect on the DX2-66 | Expect on the OverDrive |
|---|---|---|
| Hold, power on by the retroplug, card log | about 30 W | about 30 W |
| Camera: POST, then `[PGSB] ready.` | within about 60 s | the same |
| `harness/vcctrl-boot --check PGSB` | exit 0 | exit 0 |
| `DATE`, last line of `C:\XFER\OUT\RTC.LOG` | right date, `D=80`, `BC00` twice | the same |
| `MEM` | 49,152K total, 43,556K XMS free, 618K conventional | the same |
| `vcctrl file-scan --return`, then `sysinfo` | `Intel 486DX2`, `~66 MHz`, FPU, L1 8 KB | `Intel Pentium OverDrive`, `~83 MHz`, FPU TSC MSR CX8, L1 32 KB |
| One transfer, sha checked | typing lands whole | the same |

- **The watts do not tell the chips apart**: 30.9 W on the DX2-66 on 12-16, 29.5
  to 30.3 W on the OverDrive [log]. Only the scan does.
- **We cannot see the board's cache (L2) from here**: dinspect reads UNKNOWN.
  The check for it is a run with a known answer. DOSKUTSU's shipped build gave
  25.2, 25.9 and 25.8 fps on the DX2-66 with this Mach64 card (FR1) [log].
- The scan and the transfer restart the machine twice each.
- If `MEM` shows another free XMS than 43,556K in PGSB: `ECHO @SET XMSKB=nnnnn >
  C:\DK6\XMSKB.BAT` once the kit is on the card, or sdlports' kit stops for
  nothing. More than 48,128K is the silent clock chip, not a new number.

## What to do differently on the DX2-66

- **The restart after a transfer.** Reported as sometimes having no effect: two
  cases at `--return`, on 2026-09-16 and 09-17, both cured by one power cycle
  (OPEN-FAULTS sec. 23). Another session reported them; the cause is unknown.
  On 2026-12-16 we sent 17 restarts between 00:15 and 20:27 and none needed a
  power cycle [log]. A chord can take 85 s to
  act, so wait that long before calling it dead. Use `vcctrl-cell --batch` and
  fetch the logs once at the end: fewer restarts, fewer chances.
- **Typing pace: start at the 0.012 s it has now.** It ran the DX2-66's transfers
  on 12-16 [log]. Long lines were cut short on the DX2-50 in August, and once on
  the DX2-66 in September even at 0.04 s; the job noticed, recovered, and a plain
  retry worked (FINDINGS secs. 43 and 56). So: after a `no-net`, look for a
  cut-off command on the screen and retry once. If it happens again, set
  `pace_s: 0.04` in the Pi's config, which needs a vcctrld restart (90 s, never
  during a run), and put 0.012 back with the OverDrive.
- **Clock readings.** 11 of FR1's 17 runs recorded a nonsense date (2027, 2035,
  2078) [log], cause unknown. Do not order or match runs by the machine's date.
- **Time limits.** The DX2-66 ran DOSKUTSU at about 3/4 of the OverDrive's speed
  (24.0 against 32.2 fps, on the ViRGE). Stretch run limits by at least 1.4.
- **Builds.** One tuned for a Pentium still runs, but slower: building for the
  486 gained about 2.4 fps in FR1. A build that needs Pentium instructions will
  not start.
- **Tag every log with the CPU.**

## Until the first valid run

| | Checks | Then | Total from power-on |
|---|---|---|---|
| DX2-66 in | 10 min | one warm-up run, thrown away | 15 to 20 min |
| OverDrive back | 10 min | one warm-up run, thrown away | 15 to 20 min |

The estimate adds up the measured steps; the whole chain has not been timed on
the DX2-66. The warm-up is there because FR1's first run read low, which fits a
cold disk cache. The owner's own work with the case open comes on top.

## Leaving the DX2-66 in overnight

Nothing found against it, but no overnight batch on this chip is on record
either. On 2026-12-16 it was on from before 00:15 to 06:21, mostly idle at the
prompt, and ran rounds of 30 to 90 minutes later that day, with no hang [log].
Conditions:

- the owner has seen the fan turn: there is no temperature reading here;
- the known-answer run passed;
- an agent is on call who can work the plug, with the usual rule: one power
  cycle, and a second hang ends the night;
- runs go in batches, for the restart reason above;
- `vcctrl-watch --still 10` is running (RIG-OPERATIONS.md). The longest still
  screens are 6 minutes (dosags) and about 2 minutes inside a batch (sdlports).
  Transfers and the prompt after a batch stand still too: those alerts are not
  hangs.

The OverDrive goes back the next day with the same steps: J22 to 5-6, J19 to
1-2, and the right-hand column of the checks.

## If it does not start

Off at once through the retroplug, and log it.

- **No BIOS screen:** seating, the pin 1 corner, then J22 and J19 against the
  table. Do not try other jumper positions one by one.
- **BIOS screen, then a hang before `C:\>`:** note the last line, one power
  cycle, no more. `CLEAN` (menu item 6) starts without sound, UniVBE or TSRs.
- **Still nothing:** put the OverDrive and its jumpers back as photographed.
