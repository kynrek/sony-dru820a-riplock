# Faster DVD reading on the Sony DRU-820A

Scripts that back up the firmware of a Sony DRU-820A and remove its read speed limits. They change 29 words in **your own** drive, and they don't erase anything.

**Riplock** is a limit in a drive's firmware that makes it read movies slowly, usually to keep it quiet. This drive reads single-layer data discs at up to 16x, but drops to 8x when it sees a movie. It reads every dual-layer disc at 8x, although the firmware has a 12x mode.

| | Single-layer movies | Dual-layer discs |
|---|---|---|
| Original 2.0c | 8x | 8x |
| **Patched** | **16x** | **12x** |

These are top speeds. A disc only reaches them in part.

In our tests, a single-layer movie took **8 min 10 s** instead of 10 min 58 s, and a dual-layer movie about **13 minutes** instead of 19. The copies were identical, but the computer was also less busy during those two reads: see [Results](#results). One disc could not be read after the patch: see [What went wrong](#what-went-wrong).

## Read this first

- **This can permanently break your drive.** If power is lost between the first and the last word, the drive may not start normally. The way back would be Sony's own updater, which is riskier. We haven't tried that.
- **It has been done on one drive**, the USB version (DRX-820U).
- **Our drive was patched in two steps**: 3 words first, then the other 26. These scripts write the same 29 words in one go. The result is the same, but nobody has done it in one go on a real drive yet.
- **The scripts are a cleaned-up version of the ones that patched our drive.** On the real drive we have run this version for the backup, `--verify` and the start of the practice run, but not for `--write`.
- **You can't undo it with these scripts.** Going back means erasing part of the chip.
- **Only for firmware 2.0c.** The scripts refuse any other version. Don't work around that.
- **Faster means louder**, and worn discs may give more read errors.
- **There is no Sony firmware here. Please don't post yours.** You make your own backup.
- No warranty. You do this at your own risk.

**Only read single-layer discs?** Try the [full speed command](#ask-for-full-speed) first. In our emulator it also lifts the 8x movie limit on the *original* firmware, until the disc is changed or the drive slows down. That needs no patch. It does nothing for dual-layer discs.

## What you need

- A drive that says `SONY DVD RW DRU-820A 2.0c`
- Linux with Python 3.9 or newer. Nothing else to install for the patch itself.
- Power that won't fail during the change
- To test it: a movie disc and a ripping program. We used [MakeMKV](https://www.makemkv.com/).

**On Windows**, use WSL 2 with [usbipd-win](https://github.com/dorssel/usbipd-win). That is how ours was done. In PowerShell as administrator:

```
usbipd list
usbipd bind --busid 1-2
usbipd attach --wsl --busid 1-2
```

Use the bus ID that `usbipd list` shows for your drive. Attach it again each time you switch the drive off and on.

## How to do it

If a command says `Permission denied`, put `sudo` in front of it.

**1. Get the scripts and test them.** This needs no drive. It must end with `ALL OK`.

```
git clone https://github.com/kynrek/sony-dru820a-riplock.git
cd sony-dru820a-riplock
python3 test.py
```

**2. Find your drive.**

```
for d in /sys/class/scsi_generic/sg*; do echo "/dev/${d##*/}  $(cat $d/device/vendor $d/device/model $d/device/rev | xargs)"; done
```

Look for the line `SONY DVD RW DRU-820A 2.0c`. The commands below use `/dev/sg4`: replace it with yours. If nothing is listed, run `sudo modprobe sg` and try again.

**3. Time a movie before you change anything.** Otherwise you can't tell what the patch did. Keep the copy, because you compare with it later.

```
time makemkvcon backup --decrypt disc:0 before.iso
```

`disc:0` is the first drive. If you have more than one, `makemkvcon -r info disc:9999` lists them.

**4. Take the disc out**, stop every program that uses the drive, and switch the drive off and on. The `sg` number can change when you do that, so repeat step 2.

**5. Back up the firmware.** It takes a few seconds. Keep this file somewhere safe.

```
python3 dump.py /dev/sg4 backup.bin
```

**6. Do a practice run.** It checks everything and writes nothing.

```
python3 flash.py /dev/sg4 backup.bin
```

It should say `the drive has: original`, list 29 words, and end with `practice run: 29 words would change; nothing was written`. If it says `STOP`, don't go on.

**7. Write the patch.** Ours took less than a second, plus a few seconds of checks. Don't switch the drive off until it says `DONE`.

```
python3 flash.py /dev/sg4 backup.bin --write
```

**8. Switch the drive off and on, then check it.** Repeat step 2 first if the number changed.

```
python3 flash.py /dev/sg4 backup.bin --verify
```

It should say `the drive has: patched, complete` and `all checksums right`.

**9. Read the same movie again and compare.**

```
time makemkvcon backup --decrypt disc:0 after.iso
cmp before.iso after.iso && echo identical
```

It should be faster, and it must say `identical`. If it isn't faster, [ask for full speed](#ask-for-full-speed).

### If it stops in the middle

**Leave the drive on.** Run `--verify`, then the `--write` command again with `--resume` added. This has only been tested with the pretend drive in `test.py`.

### If it says the log area differs

The drive keeps its own log, which changes with use. If the drive is still original, make a new backup. If it is already partly patched, add `--log-changed-ok`. The scripts never write to the log.

### If you used the older "patch A"

An earlier version of this page also offered a smaller patch A, for single-layer discs only. It is part of this patch. Run steps 6 to 8 with your original backup and `--resume`. In our test it was no faster on single-layer discs, and it left dual-layer discs at 8x, so we dropped it.

### Ask for full speed

The patched drive sometimes starts a movie at 8x anyway. We don't know why. This command, from the `sg3-utils` package, asks for full speed. Send it while the disc is being read:

```
sudo sg_raw /dev/sg4 BB 00 FF FF FF FF 00 00 00 00 00 00
```

It changes no firmware and lasts until the disc is changed or the drive slows down. In one test, the speed went from 5 to 11 MB/s within a minute. We now send it once per disc, when the video starts.

## How we tested

**1. In an emulator.** We ran the drive's own speed code, original and patched, for each type of disc:

| Disc | Original | Patched |
|---|---|---|
| Single-layer movie | 8x | **16x** |
| Single-layer data | 16x | 16x |
| Dual layer, movie or data | 8x | **12x** |
| Dual layer, after the drive slows down once | 4x | **8x** |
| Dual layer that is out of balance | 8x | 8x |
| Recordable discs and CDs | | no change |

**2. With a pretend drive.** `test.py` tries the whole process on made-up firmware. That includes losing power after every single word, lost commands, a word that won't change, the wrong firmware and a disc left in the drive.

**3. On the real drive.** We made two backups, which were identical, then patched the drive and read all 2 MB back. A day of ripping later, we read it again with the scripts on this page. It was still exactly what `patch.py` makes from our backup.

**4. With real movies.**
- MakeMKV on Linux (WSL 2) copied the whole disc. A script noted the progress about every 10 seconds.
- We timed from the start of the rip to the end of the checks.
- We looked for unread parts in the video files.
- If we had an earlier copy of the disc, we compared the MD5 of the whole copy.

## Results

One drive, December 2026. Other drives were ripping on the same computer at the same time. The table shows how many on average, because that can slow a read down. "Top speed" is the highest speed between two progress notes. For DVDs, 8x is 11.1 MB/s, 12x is 16.6 and 16x is 22.2.

**Single layer: the same disc each time, 4.1 GB**

| Firmware | Other rips running | Time | Top speed | Copy |
|---|---|---|---|---|
| Original | 8 | 10 min 58 s | 10.4 MB/s | used as the reference |
| Patched | 3 | **8 min 10 s** | **18.8 MB/s** | identical |
| Patched | 9 | **9 min 55 s** | **15.1 MB/s** | identical |

In the 8 min 10 s run, the disc started at 8x until we asked for full speed.

**Dual layer: five different discs**

| Firmware | Other rips running | Size | Time | Average | Top speed | Copy |
|---|---|---|---|---|---|---|
| Original | 10 | 8.4 GB | 18 min 46 s | 7.4 MB/s | 11.1 MB/s | nothing unread |
| Original | 9 | 8.3 GB | 18 min 45 s | 7.4 MB/s | 10.6 MB/s | nothing unread |
| Patched | 1 | 8.2 GB | **12 min 51 s** | **10.7 MB/s** | **16.3 MB/s** | identical to a copy from another drive |
| Patched | 6 | 8.1 GB | **13 min 49 s** | **9.7 MB/s** | **12.7 MB/s** | nothing unread |
| Patched | 12 | 7.9 GB | 16 min 2 s | 8.2 MB/s | 12.7 MB/s | nothing unread |

**This is not a perfectly fair comparison.** The computer was busier during the original reads than during the fastest patched ones, and we haven't read the same dual-layer disc before and after. With about the same load, the single-layer disc took 9 min 55 s instead of 10 min 58 s, so expect a gain somewhere between small and large.

The top speeds are better proof: the original never went above 8x, and the patched drive went well past it on every disc in these tables.

An audio CD also read without errors after the patch. Every track was read twice, with the same result.

### What went wrong

**One disc could not be read.** A 2.7 GB single-layer movie stopped at the same place twice, 30% of the way in, with copy protection errors (`KEY NOT ESTABLISHED`). Another drive then read it completely. We never tried that disc with the original firmware, so **we don't know whether the patch is to blame**.

**One read failed and then worked.** The 4.1 GB disc stopped once, three quarters of the way through (`NO SEEK COMPLETE`), while still running at 8x. The disc may have had a smudge on it. The next complete reads were identical. That points to the disc, but doesn't prove it.

**One movie was refused by every drive.** MakeMKV couldn't copy it in four different drives, so that wasn't this drive.

**The drive still slows down** when it has trouble reading, and usually stays slow until you change the disc. The patch keeps this.

**Short pauses can be normal.** Some of them are exactly where the disc starts a new group of video files, probably because the ripping program needs a new key there.

## How it works

- **Reading the firmware:** command `C9` with the letters `TEAC` opens a hidden read command, `C5`, until the drive is switched off.
- **Writing a word:** command `FF 06 01` writes one 16-bit word. The drive uses the same routine for its own log. It can only turn 1 bits into 0 bits, so the patch is made to need nothing else.
- **Single-layer movies:** the firmware sets a flag when it finds a movie, and picks a slower speed. Two tests of that flag now test nothing.
- **Dual-layer discs** get a new speed table with the steps 12x, 8x, 2.5x and 1x. The firmware's list of speeds also gets 12x, so that wobbly discs are still slowed down.
- **Checksums:** unused words in the main program are changed so that its checksum stays right.
- **The boot block is never touched**, and a list in `drive.py` limits which commands can be sent at all.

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
