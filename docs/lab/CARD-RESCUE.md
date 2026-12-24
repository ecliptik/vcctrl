# The Gateway does not start: steps, card copy, new card

Written 2026-12-23. **What happened:** DOSKUTSU hung between 15:13:37 and
15:14:37 PT after 8 hours of work. The next three starts failed. After the
owner had pulled the plug for 10 seconds it started, about 16:08.

**It was not the disk.** The pictures of a good and a bad start differ before
the BIOS gets that far:

| Good (12-21) | Bad (12-23, 15:26) |
|---|---|
| CPU = Pentium 80 MHz | CPU = ??? ??? MHz |
| both RAM lines passed | both RAM lines passed |
| System BIOS shadowed, Video BIOS shadowed, PS/2 Mouse detected, Plug and Play | nothing more, a cursor |

**`???` is not what stops it.** At 18:04 the same day the BIOS said
`Pentium 80 MHz` and stood at the same place; at 17:47 it said `???` and went on.
Every bad start stops after `Extended RAM Passed` and before
`System BIOS shadowed`. The PhoenixBIOS 4.0 manual (test point table, edition of
2000, ours is 4.04 of 1994) lists there: 62h address lines of extended memory,
66h advanced cache registers, **68h enable external and CPU caches**, 69h system
management memory, 6Ch the shadow message. Keyboard and disk come later.

**First suspect: the clock chip in socket U60**, which holds the BIOS's cache and
memory settings. On a start that reached DOS at 18:41 it went silent, came back
and went silent again within seconds. That it causes the stop is not proven, and the
5 volts it gets are to be measured first. Then the OverDrive, its contact, its voltage; then the board. Steps:
`CPU-DIAGNOSIS.md`.

**Year 1980 or more than 48 MB of memory: run nothing big**, switch off. DOS then
hands out memory that is not there, and rubbish could reach the card.

**How often** (24 power-ons from 12-16 to 12-23 18:04, from the plug's log and the keyboard
lights): 0 of 5 bad before 12-21 13:23, 1 of 11 until the hang on 12-23 15:14, at
least 4 of 8 after it. The time without power makes no difference: good after
23 seconds and after 4.6 days, bad after 1, 11 and 13 minutes.

**A start is good when 2 and 3 are true.** The BIOS line is worth noting, no more:

1. the BIOS picture says `Pentium 80 MHz`;
2. the plug reads 28.3 to 30 W at `C:\>`. About **26 W** means that the processor
   stands: so it was in the hung game, and in the bad starts;
3. the keyboard lights change twice, within a minute or so of power-on. Once is
   enough right after a start that was cut short: the BIOS's pattern is then
   still standing (seen 2026-12-23, 17:50).

A dark picture alone proves nothing: on the 15:44 start the monitor was off. Its
blue light at the lower right of the camera picture shows whether it is on.

Pulling the plug for 10 seconds came before one good start; after the counts above
that is most likely chance.

## 1. The next start (only on the owner's word)

1. Off for at least 10 minutes at 0 mW. Then on, once.
2. Type nothing, and start no tool that types: `vcctrl-boot --check` presses
   Num Lock. Type nothing ahead either: DOS keeps 15 keys and drops the rest.
   Take a camera picture every few seconds for 3 minutes.
3. It reaches `C:\>`: `DIR C:\`, then `CHKDSK C:` **without /F**. A picture of
   both. Delete nothing and repair nothing.
4. It stands again: off, 0 mW, and it stays off. No third start, no BIOS setup.

## 2. For the owner: what to look at if it stands again

**First, with the machine still off: the monitor.** Is it switched on, what
colour is its light, is the video cable firm at both ends? If the monitor was
off, a black picture tells nothing about the machine.

Then pull the power cord out of the picoPSU brick. Go on only when the fans
are still. Touch bare metal of the case first.

1. **Processor**: is the OverDrive level in its socket, the lever fully down,
   its fan plug on, does the fan turn freely? This is the first suspect.
2. **Look and smell**: anything loose, dark, bulged or burnt, or metal lying
   on the board or under the loose CF adapter?
3. **Power plugs**: picoPSU, the ATX4VC and the plugs on the board. Push each
   one home. Do not turn any plug round.
4. **Cards**: press the video card down firmly, then the network card and the
   others. The clock chip (nwX287) too: is it level in its socket?
5. Power cord in, tell vcctrl. **Stay for that start** if you can: does the
   processor's fan turn, and what does the line `CPU =` say?
6. `???` again: pull the plug for 10 seconds, once, and look again. Write down
   both results.

## 3. The full copy

**A USB reader is the better way.** It copies every sector, boot sector
included, and the result can be written to a new card. The card holds
2,017 MB; at an ordinary reader's 10 to 20 MB/s that is 2 to 4 minutes
(worked out, not measured).

On Linux. Find the name first (`lsblk`, the 1.9G one) and do not mount it:

    sudo dd if=/dev/sdX of=gateway-card.img bs=1M status=progress
    sudo cmp /dev/sdX gateway-card.img && sha256sum gateway-card.img

On a Mac (`diskutil list` shows the name). Finder mounts the card by itself
and may write a few hidden files to it, so unmount it at once:

    diskutil unmountDisk /dev/diskN
    sudo dd if=/dev/rdiskN of=gateway-card.img bs=1m
    sudo cmp /dev/rdiskN gateway-card.img && shasum -a 256 gateway-card.img

`cmp` silent means that the copy is equal. If `dd` stops with an error, stop
there: use `ddrescue` with a map file, never `dd` with "ignore errors" first.

The copy goes to `gateway-card/` in the control host's data folder.

**Over the network** is the second choice. The machine must run, in the NET
profile. The card had more than 5,100 files in August and has more now. The
fastest measured rate is 685 KiB/s to 880 KB/s for big files, so about 1.9 GB
takes at least 40 minutes and small files make it several times that. Our own
transfer has never fetched a whole folder tree, big files have failed at its
180 s limit (OPEN-FAULTS 26), and the boot sector is not in it. Use it only for the
part that matters: `C:\DKTD\LOGS` first, then what is newer than the August
copy.

**Older full copies of this card** (same serial number, 3654-1DF2), on the
control host:

- `~/cf-recovery.img`, 2026-08-12, 2,017,460,224 bytes.
- `~/g2k-cf.img`, 2026-05-18. The 86Box runs of doskutsu may have
  written to it, so it is not a clean copy.

## 4. A new card

**Sensible either way**: C: had about 22 MB free before the hang, and there is
only one card with this setup.

- The BIOS entry for the disk is "User": 3909 cylinders, 16 heads, 63 sectors,
  LBA on, multi-sector transfers **Disabled** (g2k README, read 2026-04-23).
- **With that entry unchanged**, a copy written to any card of at least
  2,017,419,264 bytes should start, and the machine then sees a 2 GB disk.
  Expected from the geometry, not tried. "2 GB" cards differ in size: a 4 GB
  card is the safe buy.
- **A 4 GB card works in this machine**: the Windows 95 card is one. To use all
  of it, DOS 6.22 needs two drives of up to 2 GB each. That means a new BIOS
  entry (the owner's hand only), a new FDISK and FORMAT, and copying files
  instead of the sector copy: the old copy is laid out for 64 heads, a 4 GB
  card with its own entry most likely gets 128.
- A second drive becomes D:, and the CD-ROM moves from D: to E:. Everything
  that names D: must be checked.
- More than 4 GB: not tried here, and nothing needs it.
- Buy a card that names "True IDE" or "fixed disk", industrial if possible.
  Test multi-sector again only if the new card does not start.
