# CPU swap: 486DX2-66 back to the Pentium OverDrive 83

> This document is one project's record of its own physical system: specific hardware, specific findings, not a general reference.

Written 2026-12-17 for the swap after DOSKUTSU FR3 (owner, via oyakata
01MA12F6MS). The owner fits the chip by hand. vcctrl powers on only when
oyakata passes on the owner's word that the swap is done (01M9ZQRA1F,
01MA11BQ38 item 4). The Gateway's board is an Anigma LP4IP1, Socket 3, and
has run this OverDrive before (all of August and September 2026).

## Before the swap

- FR3 has ended and the Gateway is off: the plug reads off at 0 mW.

## After the swap, in this order

1. **Hold** `rig.gateway2000` and ask services to pause the .117 pings.
   Power on through the retroplug only. Log the switch on the card.
2. **POST and boot**, through the webcam, since the capture stick can't
   lock the 70 Hz BIOS and text screens:
   - draw rises past the 8 W standby line within a few seconds;
   - the BIOS screen comes and goes, with no beep code;
   - the boot reaches `[PGSB] ready.` and `C:\>` within about 60 s, as it
     did on the 486.
   - **VGA capture lock**, moved here from FR3 (owner 01MA138C76): at
     `C:\>` in mode 12h (60 Hz), `vcctrl_video_state` should read a live
     picture, not `nosignal` or `unavailable`. The MS2109 gave no frames
     from 16:12:53Z on 2026-12-16, then flapped on the Pi's USB (about
     every 9 s) through the owner's replugs. If it still flaps at 60 Hz,
     the stick or its port is at fault, not the game's 70 Hz mode. Then
     the LINDY test (`CAPTURE-SWAP.md`) is also the stick's replacement.
3. **Input**: `vcctrl_verify_input` once at `C:\>`. No program is running
   there, so the Scroll Lock round trip is safe.
4. **Stage the new dinspect.** `vendor/dinspect.exe` is dinspect 9c926c4
   (33,568 bytes, sha256
   `f37daaaf1d37c7ec606029f51c0290c4356118f683df959b523e6041ab4bcb52`). The
   card still has the ef039d9 build. Stage it as `DINSPECT.EXE`, send it,
   and check the sha. This send is also the **typing-pace check**: it
   types several 40-character lines blind. The running `pace_s` is 0.012,
   which the OverDrive ran all day without a dropped character (FINDINGS
   sec. 43). If a line lands mangled, raise `pace_s` in the deployed
   config, not this repo's copy.
5. **Rescan**: `vcctrl_file_scan(mode="return", confirm="scan")`, then
   `vcctrl_sysinfo`. Expect:
   - `CPU: Intel Pentium OverDrive` (CPUID GenuineIntel family 5 model 3);
   - `CPU Speed: ~83 MHz`. EMM386 puts DOS in V86 mode, so dinspect skips
     RDTSC (it hung this chip on 2026-09-03) and snaps a loop estimate to
     the OverDrive's own 63/83 grades;
   - `CPU Features` with FPU and TSC; `Floating Point Unit: YES`;
   - `L1 Cache: 32 KB` (16 KB code + 16 KB data, new in 9c926c4);
   - `L2 Cache: UNKNOWN` (on the board, no CPUID leaf).
   - Write-back: not visible to dinspect. The P24T's L1 runs write-back
     only when the board signals it, and nothing in DOS can read that.
     Don't claim either way.
6. **Release the hold**, log the scan on the card, and send kanban the
   correction for `Systems/gateway2000.md`'s CPU line (fitted now: the
   OverDrive 83, as measured). Hand the rig to lab.

## If it fails

Power off at once, through the retroplug, and log it. Then:

- **No POST** (draw stays low or flat, no BIOS screen): the chip isn't
  seated, or the OverDrive's fan/heatsink plug isn't on. Ask the owner to
  reseat it, check the pin-1 corner, and check that the board's jumpers are
  back on the OverDrive's settings: J22 on 5-6, J19 on 1-2, 5 V on J23
  (table and source in `CPU-SWAP-DX266.md`).
- **POST but a hang before `C:\>`**: note the last line on the webcam. A
  hang at EMM386 or a driver, rather than the BIOS, points at the software
  side, not the seating. Don't power-cycle to retry more than once (the
  one-shot rule in the rig hazards skill).
- **Never enter BIOS setup**, not even to read a setting: ask the owner.

## What to expect from DOSKUTSU on it

`docs/BENCHMARKS.md` in doskutsu, on the S3 ViRGE: the OverDrive 32.2
fps against the DX2-66's 24.0, about 1.34x. The Am5x86-133 ties the
OverDrive, so the machine is bound by something besides clock, and round
N put about 78% of the OverDrive's frame in the video path
(`VIDEO-SWAP.md`). Tonight's card is the Mach64, so the round measures a
new pairing. It is not a repeat of the ViRGE figures.
