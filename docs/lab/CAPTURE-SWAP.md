# Capture swap: MS2109 VGA stick → LINDY 38284 + MS2130 HDMI stick

> This document is one project's record of its own physical system -- specific hardware, specific findings, not a general reference. See `docs/HARNESS-STANDARD.md` for the target-agnostic contract this system implements.

Written 2026-12-16, **before the hardware arrived**. Everything below about
the new chain is a plan or a sourced claim until the "Results" section has
a row for it.

## Why

The MacroSilicon VGA stick (USB id `0001:ff02`, by-id
`usb-MACROSILICON_ff02-video-index0`) drops off USB mid-round and never locks
70 Hz, which is why the DOS console is forced into mode 12h. It is unplugged
as of 2026-12-16; only the Innomaker webcam is on the Pi.

**Dead as of 2026-12-21**, stick or its own cable/plug. On 2026-12-16 it
failed with -71 errors on both ports of USB bus 1, dropping about 45 times;
the webcam has run without a drop on bus 3, where something, most likely the
stick, had failed the same way. On 2026-12-21, with the Gateway off, a device
still showed as attached on bus 1 port 2 but could not be enabled, before and
after 20 s with the port disabled. The hub sleeps, so a plain `lsusb` shows an
empty port: `sudo lsusb -v -s 1:1` wakes it and shows `connect`. Sound capture
went with it, being the same device.

The owner ordered, as a returnable test (lab 01M9Z0DHT9; the LINDY ordered 2026-12-16, the MS2130 borrowed from navi):

- **LINDY 38284** VGA + audio → HDMI converter (AG02EX chip). A user report
  says 720x400@70 "works perfectly". It is not documented to buffer frames,
  so it is expected to pass 70 Hz through [inferred].
- **An MS2130 USB 3 HDMI capture stick**, UVC, `345f:2130`: the owner's
  Papeaso stick, borrowed from navi (the Mac rig) while navi is off (owner,
  2026-12-16). navi's config names it `MACROSILICON USB3.0 Capture`, the
  usual MS2130 name [inferred]; confirm `345f:2130` with lsusb in step 1,
  and give it back to navi after the test. No source
  documents that it accepts a 70 Hz HDMI input; that is the open question
  this test answers.

The research behind the choice is on the bus: round 1 `01M9YY1MHE`, round 2
`01M9YZM1AM` and `01M9YZXZWP` (the GBSC Pro was ruled out: gbs-control's
own tested-modes table says an ATi Mach 64's 03h and 13h do not work).

## What vcctrld needs, and what is already in place

Three `capabilities.video.settings` keys, all off by default, so no existing
profile changes:

| Key | Default | For |
|---|---|---|
| `input_format` | `mjpeg` | Another format (e.g. `yuyv422`) is encoded to MJPEG on the Pi's CPU. Only if the stick gives no MJPEG on any port. |
| `nosignal_ref` | none | Path on the Pi to a JPEG of the chain's own "no signal" screen. A frame that matches it is `nosignal`, not `frozen` or `locked`. |
| `nosignal_tolerance` | `6.0` | Mean absolute difference (0-255) on 32x24 greyscale thumbnails at or under which a frame is the reference. A first guess: measure it. |

`vcctrl video` (and `video_state`) reports `input_format`, `nosignal_ref`
(`path`, `loaded`, `tolerance`, `distance` from the last watchdog pass) and a
`hint`. When ffmpeg refuses MJPEG on the stick's current port, the hint says to try
a USB 2 port or set `input_format`: some MS2130 firmware is reported to
offer MJPEG only on USB 2.

Not changed, and deliberately so: `analog` stays `true`. The chain starts
analog (the converter samples VGA), so identical frames should still mean
"the source is repeating"; measure that before trusting it (step 5).

## On arrival

Hold `rig.gateway2000` first and check with lab whether sdlports is on the
rig. A vcctrld deploy and any power action go through their own gates.

1. **Plug in and identify** (read-only, on the Pi):
   `lsusb | grep 345f`, `ls -l /dev/v4l/by-id/`,
   `v4l2-ctl -d /dev/v4l/by-id/<new> --list-formats-ext`. Record which
   formats and sizes are offered **on the USB 3 port and on a USB 2 port**.
2. **Audio.** The old stick also carried the audio
   (`hw:CARD=U0x010xff02`). The LINDY takes 3.5 mm audio in and embeds it
   in HDMI; if the stick enumerates a UAC device, `arecord -l` names the new
   card for `capabilities.audio.settings.device`. If not, audio stays off
   and that is a finding, not a fault.
   Then record it: `bin/vcctrl-soundrec test.wav --seconds 30` with a game's
   music playing, exit 0, and somebody listens to the file. That is the first
   test of the tool on a real source (OPEN-FAULTS sec. 19).
3. **Config** (the deployed `vcctrl.yaml`, not this repo's tracked files):

   ```yaml
   video:
     backend: v4l2-ffmpeg
     settings:
       device: /dev/v4l/by-id/<the MS2130's by-id name>
       resolution: "640x480"     # or 1280x720 if offered; sharper text
       # input_format: yuyv422   # only if no port gives MJPEG
       # usb_recover: true       # only once this stick is seen to wedge
   ```

   Then deploy (`pi/deploy.sh`), which restarts vcctrld (~90 s).
4. **Learn the no-signal picture.** With the Gateway OFF (a rig-power
   action, its own gate) or the VGA cable out:
   `vcctrl video` until the state settles, then `vcctrl burst 4 --out-dir D`.
   Look at the frames. If they are flat black, no reference is needed: the
   existing blank/frozen logic already handles it. If the chain draws a
   screen (a logo, "No Signal"), copy one frame to the Pi as e.g.
   `/var/lib/vcctrl/nosignal.jpg`, set `nosignal_ref` to it and deploy. The file is
   re-read when it changes; changing the setting needs the deploy.
5. **Measure the tolerance.** With the reference set and the Gateway on, at
   a still DOS prompt, read `nosignal_ref.distance` from `vcctrl video` a few times;
   then with the source off. Set `nosignal_tolerance` well between the two.
   Also record whether a still DOS screen gives byte-identical frames (if
   it does, `analog: true` is wrong for this chain and must be `false`).
6. **The mode test**, in this order, each judged from frames (`burst`,
   `framestats`), never one shot:
   1. **640x480@60, mode 12h** -- the console as it is today.
   2. **720x400@70, mode 03h** -- `MODE CO80` at the prompt, or the
      CONFIG.SYS boot menu.
   3. **320x200 mode 13h** (also 70 Hz) -- any VGA program that sets 13h.
   For each: locks / does not, the frame rate seen, and a frame saved as
   evidence. The owner keeps or returns the parts on this result.
7. **Keep the console in 12h** until step 6.2 is seen to lock. Changing
   AUTOEXEC's mode line is a separate, later change.

## Results

_None yet._

| Mode | Locks | fps seen | Evidence | Date |
|---|---|---|---|---|
| 12h 640x480@60 | | | | |
| 03h 720x400@70 | | | | |
| 13h 320x200@70 | | | | |
