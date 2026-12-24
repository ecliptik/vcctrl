# The Gateway's card in an emulator

`harness/gateway-emu` starts a copy of a full card image in DOSBox-X, from the
card's own boot sector, with its own MS-DOS 6.22 and its own menu.

    harness/gateway-emu IMAGE                          # a window, until closed
    harness/gateway-emu IMAGE --headless --for 200     # for scripts

`IMAGE.sha256` has to lie beside the image. The script checks it, wants 5 GB
free, makes a sparse working copy, and removes that copy afterwards: **whatever
is saved inside is lost**, and the image is only read. Put `GATEWAY_EMU_DIR` on
a big disk if `TMPDIR` is not on one.

`--add FOLDER=NAME` puts what is in FOLDER into `C:\NAME` of the working copy: a
kit can be tried before it goes on the card.

**One change to the card's own files, in the working copy only:** `menudefault` in CONFIG.SYS becomes
`CLEAN,2`, because the other entries look for sound cards that are not there.
`--profile NAME` picks another entry, `--profile ask` changes nothing.

**Geometry that starts:** 977 cylinders, 64 heads, 63 sectors. The partition
begins at sector 63 and its boot sector is laid out for 64 heads. 3909/16/63,
which the Gateway's BIOS setup shows, was not tried here.

Tried 2026-12-23 with that day's image: start to `C:\>`, `DIR C:\` (20,873,216
bytes free, as CHKDSK said on the machine), DINSPECT, and DOSKUTSU to its title
after `SET BLASTER=A220 I5 D1 H5 T6`. The same with the cleaned card's image
(851,935,232 bytes free), and DOSAGS v0.1.2: `CD \DOSAGS`, `PLAY`, `PLAY 1`,
`PLAY 6`. Shards of God is black for 70 to 105 s first, even with
`--cycles 120000`. Only CLEAN was tried, and only without a window.

| Good for | Not for |
|---|---|
| menus and batch files, does a program start | speed of any kind |
| crashes that are not the hardware's | the real video cards: here it is an S3 Trio64 |
| is a file there, is a kit complete, does it fit | PicoGUS, Vibra, the network card, sound quality |
| trying a clean-up before it is done on the card | why the Gateway does not start: it never gets to the disk |

A crash here is worth a look. No crash here proves nothing about the Gateway.
