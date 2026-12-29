# Faster DVD reading on the Sony DRU-820A

Scripts that back up the firmware of a Sony DRU-820A and remove its read speed limit for movies. They change a few words in **your own** drive, and they don't erase anything.

**Riplock** is a limit in a drive's firmware that makes it read movies slowly, usually to keep it quiet. This drive reads single-layer data discs at up to 16x, but drops to 8x when it sees a movie. It reads every dual-layer disc at 8x, although the firmware has a 12x mode.

| Patch | Single-layer movies | Dual-layer discs | Words changed |
|---|---|---|---|
| None | 8x | 8x | |
| **A** | 16x | 8x | 3 |
| **B** (includes A) | 16x | 12x | 29 |

These are top speeds. A disc only reaches them in part.

## Results

One drive, USB version (DRX-820U), firmware 2.0c. Times run from the start of the rip to the end of the checks.

| Disc | Before | With A | With B |
|---|---|---|---|
| Single layer, 4.1 GB | 10 min 58 s | **7 min 58 s** | **8 min 10 s** |
| Single layer again, after wiping it, with 14 other drives busy | | | 9 min 55 s |
| Dual layer, about 8.3 GB | 18 min 46 s (7.4 MB/s) | not tested | **12 min 51 s (10.7 MB/s)** |

The dual-layer times are from **two different discs**, so that row is only a rough comparison. All four patched reads were identical to an earlier rip of the same disc, down to the last byte. One other read with B failed: see [Slow-downs](#slow-downs).

### A or B?

- **Single-layer discs: about the same.** Both allow 16x. A was 12 seconds faster in our test, but that is one good run each, and the B run started at 8x until we asked for full speed.
- **Dual-layer discs: B is faster.** A leaves them at 8x, and B allows 12x. Many movie discs are dual layer.

So B is the better choice if you have dual-layer discs. If you only read single-layer discs, A gives you the same speed with far fewer changes. We kept B.
### Slow-downs

The drive drops to a lower speed when it has trouble reading, and usually stays there until you change the disc. The patches keep this.

**It can still start a movie at 8x.** With patch B, our single-layer disc started at 8x on two loads in a row. On the second one we asked for full speed during the read, and it went from 5 to 12 MB/s within a minute:

```
sudo sg_raw /dev/sg4 BB 00 FF FF FF FF 00 00 00 00 00 00
```

That command is in the `sg3-utils` package. It changes no firmware and lasts until the disc is changed. We now send it once per disc, when the video starts. We don't know yet what makes the drive start slowly.

**One read failed.** It was the first of those two loads, still at 8x, about three quarters of the way through the disc (`NO SEEK COMPLETE`). The disc may have had a smudge on it. After that, the same spot read without errors every time, and the read after wiping the disc was clean from start to finish. That points to the disc, but doesn't prove it.

**Short pauses can be normal.** Some of the pauses we saw are exactly where the disc starts a new group of video files, probably because the ripping program needs a new key there.

## Read this first

- **This can permanently break your drive.** If power is lost between the first and the last word, the drive may not start normally. The way back would be Sony's own updater, which is riskier. We haven't tried that.
- **It has been done on one drive.** It got A first, then B on top. Both worked the first time.
- **You can't undo it with these scripts.** Going back means erasing part of the chip.
- **The scripts here are a cleaned-up version of the ones that patched our drive.** They send the same commands and make the same result. On the real drive, we have run this version for backup, practice run and `--verify`, but not for `--write`.
- **Only for firmware 2.0c.** The scripts refuse any other version. Don't work around that.
- **Faster means louder**, and worn discs may give more read errors. The drive still slows down by itself when a disc is hard to read.
- **There is no Sony firmware here. Please don't post yours.** You make your own backup.
- No warranty. You do this at your own risk.

## What you need

- Linux with Python 3, and access to `/dev/sgN` (root, or the `cdrom` group on some systems)
- A drive that says `SONY DVD RW DRU-820A 2.0c`
- Power that won't fail during the change

On Windows, WSL 2 with [usbipd-win](https://github.com/dorssel/usbipd-win) works. That is how ours was done.

Find your drive and its `sg` number:

```
for d in /sys/class/scsi_generic/sg*; do echo "/dev/${d##*/}  $(cat $d/device/vendor $d/device/model $d/device/rev | xargs)"; done
```

## How to do it

Take the disc out and stop every program that uses the drive. Replace `sg4` with your own number.

**1. Switch the drive off and on.**

**2. Back up the firmware.** Keep this file somewhere safe.

```
python3 dump.py /dev/sg4 backup.bin
```

**3. Do a practice run.** It checks everything and writes nothing.

```
python3 flash.py /dev/sg4 backup.bin A
```

**4. Write the patch.** It takes about a second. Don't switch the drive off until it says `DONE`.

```
python3 flash.py /dev/sg4 backup.bin A --write
```

**5. Switch the drive off and on, then check it.**

```
python3 flash.py /dev/sg4 backup.bin --verify
```

**6. Test it with a movie** before you go further.

To add B later, repeat steps 3 to 5 with `B --resume`.

### If it stops in the middle

**Leave the drive on.** Run `--verify`, then the same command again with `--resume`. This has only been tested with the pretend drive in `test.py`.

### If it says the log area differs

The drive keeps its own log, which changes with use. If the drive is still original, make a new backup. If it already has patch A, add `--log-changed-ok`. The scripts never write to the log.

## How it works

- **Reading the firmware:** command `C9` with the letters `TEAC` opens a hidden read command, `C5`, until the drive is switched off.
- **Writing a word:** command `FF 06 01` writes one 16-bit word. The drive uses the same routine for its own log. It can only turn 1 bits into 0 bits, so the patch is made to need nothing else.
- **Patch A:** the firmware sets a flag when it finds a movie, and picks a slower speed. Two tests of that flag now test nothing.
- **Patch B:** dual-layer discs get a new speed table with the steps 12x, 8x, 2.5x and 1x. The firmware's list of speeds also gets 12x, so that wobbly discs are still slowed down.
- **Checksums:** unused words in the main program are changed so that its checksum stays right.
- **The boot block is never touched**, and a list in `drive.py` limits which commands can be sent at all.

The new speeds were first checked by running the drive's own code in an emulator, then on the real drive.

## Files

| File | What it does |
|---|---|
| `dump.py` | Backs up the firmware |
| `patch.py` | Works out the changes. Never talks to a drive |
| `flash.py` | Practice run, write and verify |
| `drive.py` | Sends commands to the drive |
| `test.py` | Tests everything with a pretend drive and made-up firmware |

## Other drives

This is only for the DRU-820A. For two slim LG drives, see [lg-slim-riplock-firmware](https://github.com/kynrek/lg-slim-riplock-firmware).
