# The Gateway does not find its disk: steps, copy, new card

Written 2026-12-23, after DOSKUTSU hung at about 15:14 PT and the one power
cycle at 15:26 ended on the BIOS screen: both RAM lines passed, a blinking
cursor, no DOS for more than 5 minutes (normal: about 75 s). Off since 15:34.
**That the disk is the cause is likely from where the BIOS stands, not
proven.**

**The second start (15:44, on the owner's word, after 10 minutes off) was
worse**: 3 minutes 40 seconds with no picture at all, not even the BIOS text,
and no keyboard light change, so DOS was not reached. The machine drew its
usual 26 W. Off since 15:48. A bad CF card alone does not normally keep the
BIOS text away. So the card is no longer the first suspect: a loose contact,
the power supply, the processor, the video card, or only a monitor that did
not wake are all open.

## 1. The next start (only on the owner's word)

1. Off for at least 10 minutes at 0 mW. Then on, once.
2. Type nothing, and start no tool that types: `vcctrl-boot --check` presses
   Num Lock. Take a camera picture every few seconds for 3 minutes.
3. It reaches `C:\>`: `DIR C:\`, then `CHKDSK C:` **without /F**. A picture of
   both. Delete nothing and repair nothing.
4. It stands again: off, 0 mW, and it stays off. No third start, no BIOS setup.

## 2. For the owner: what to look at if it stands again

**First, with the machine still off: the monitor.** Is it switched on, what
colour is its light, is the video cable firm at both ends? If the monitor was
off, the second start tells nothing about the machine: say so and stop here.

Then pull the power cord out of the picoPSU brick. Go on only when the fans
are still. Touch bare metal of the case first.

1. **Look and smell**: anything loose, dark, bulged or burnt, or lying on the
   board? The CF adapter lies loose on top: is metal under it?
2. **Power plugs**: picoPSU, the ATX4VC and the plugs on the board. Push each
   one home. Do not turn any plug round.
3. **Processor**: is the OverDrive level in its socket, the lever down, the fan
   plug on?
4. **Cards**: press the video card down firmly, then the others.
5. **The CF card**: pull it out of the adapter, look for a bent pin, push it
   back in. Then the adapter's power plug and both ends of the flat cable.
6. **Read the card in a USB reader** on another computer while it is out
   (section 3). That shows whether the card is alive, and gives the full copy.
7. Power cord in, tell vcctrl; vcctrl switches it on. **Stay for that start**
   if you can: do the fans turn, does the monitor light change, are there beeps
   (count them, long or short)? Nobody can hear them from here.
8. Still no picture: off. Next try, on your word: the flat cable off the board,
   so without any disk. BIOS text then means adapter, cable or card.

How to read the result:

| In the reader | In the machine | Then it is most likely |
|---|---|---|
| card is read to the end | stands again | adapter, cable or power plug |
| card is not seen, or stops with errors | stands | the card |
| card is read to the end | starts | a bad contact, or the card needed time without power |
| either | no picture at all | not the card: power, processor, video card or board |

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
