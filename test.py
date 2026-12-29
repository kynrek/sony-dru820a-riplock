#!/usr/bin/env python3
"""Tests with a pretend drive and made-up firmware. Needs no drive and no Sony files:  python3 test.py"""
import concurrent.futures, contextlib, hashlib, io, os, random, struct, tempfile
import drive, dump, flash, patch


def fake_firmware():
    """random bytes with the few pieces the patch looks for"""
    b = bytearray(random.Random(1).randbytes(drive.SIZE))
    b[0x10AD40:0x110000] = b'\xff' * (0x110000 - 0x10AD40)
    b[0x180000:0x190000] = b'\xff' * 0x10000
    b[0x6928C:0x69294] = bytes.fromhex('f8ec80c907f8ec40')
    struct.pack_into('<8H', b, patch.FAST, 2, 0x105, 0x108, 0x118, 0, 0x108, 0x105, 0x118)
    struct.pack_into('<13H', b, patch.RANK, 2, 0x105, 0x108, 4, 0x10C, 6, 8, 12, 0x10, 0x110, 0x20, 0x120, 0xFFFF)
    for at, code in ((0x3A543, 'fcdcd4b31340'), (0x1BCA6, 'fcdd44b11340'), (0x6849E, 'fcdd44b11340')):
        b[at:at + 6] = bytes.fromhex(code)
    for a, z, _ in patch.SUMS:
        struct.pack_into('<I', b, z, patch.total(b, a, z))
    return bytes(b)


class PowerCut(Exception):
    pass


class PretendDrive:
    def __init__(self, image, disc=False, rev=b'2.0c'):
        self.rom, self.disc, self.rev, self.open = bytearray(image), disc, rev, False
        self.programs, self.fault, self.stuck, self.budget = 0, None, None, None

    def send(self, c, n):
        what = self.fault(c) if self.fault else None
        if what == 'gone':
            raise OSError(19, 'No such device')
        if what == 'refuse':
            return b'', 2, 'B/11/00'
        r = self.go(c, n)
        if what == 'lost':
            raise OSError(110, 'timed out')
        return (r[0][:n // 2], *r[1:]) if what == 'short' else r

    def go(self, c, n):
        if c[0] == 0x12:
            return (b'\x05\x80\0\x32\x5b\0\0\0SONY    DVD RW DRU-820A ' + self.rev).ljust(n, b' '), 0, ''
        if c[0] == 0:
            return (b'', 0, '') if self.disc else (b'', 2, '2/3A/00')
        if c[0] == 0xC9:
            self.open = True
            return b' ' * 40, 0, ''
        if not self.open:
            return b'', 2, '5/20/00'
        if c[0] == 0xC5:
            a = c[3] << 16 | c[4] << 8 | c[5]
            return bytes(self.rom[a:a + n]), 0, ''
        assert c[:2] == [0xFF, 6] and c[2] in (1, 2)
        if c[2] == 1:
            a, v = c[4] << 16 | c[5] << 8 | c[6], c[7] << 8 | c[8]
            if self.budget is not None:
                self.budget -= 1
                if self.budget < 0:
                    raise PowerCut
            if a != self.stuck and v != 0xFFFF:
                self.programs += 1
                self.rom[a] &= v & 255
                self.rom[a + 1] &= v >> 8
        return b'', 0, ''


def is_write(c):
    return c[:3] == [0xFF, 6, 1] and c[7:9] != [255, 255]


def fail_nth(n, what, times=1):
    count = [0]

    def f(c):
        if is_write(c):
            count[0] += 1
            if n <= count[0] < n + times:
                return what
    return f


def setup():
    old = fake_firmware()
    patch.CODE_SHA = hashlib.sha256(old[:patch.CODE_END]).hexdigest()
    return old


def survives_cut(bk, cut):
    """power lost after this many words: the boot block is intact and --resume finishes the job"""
    old = setup()
    d = PretendDrive(old)
    d.budget = cut
    with contextlib.suppress(PowerCut):
        flash.main(['x', bk, '--write'], dev=d, say=lambda _: None)
    d.budget = None
    return (d.rom[:0x10000] == old[:0x10000] and flash.main(['x', bk, '--write', '--resume'], dev=d, say=lambda _: None) == 0
            and d.rom == patch.apply(old))


def main():
    old = setup()
    new = patch.apply(old)
    bad = 0

    def t(name, ok):
        nonlocal bad
        bad += not ok
        print('ok  ' if ok else 'FAIL', name)

    with tempfile.TemporaryDirectory() as tmp:
        bk = os.path.join(tmp, 'backup.bin')

        def run(d, *a):
            out = []
            try:
                return flash.main(['x', bk, *a], dev=d, say=out.append), out
            except PowerCut:
                return 'power cut', out

        quiet = contextlib.redirect_stdout(io.StringIO())
        d = PretendDrive(old)
        with quiet:
            rc = dump.main(['x', bk], dev=d)
            again = dump.main(['x', bk], dev=d)
        t('dump saves the flash and never overwrites', rc == 0 and again == 1 and open(bk, 'rb').read() == old and not d.programs)

        n = 29
        t('changes %d words, not the boot block, only 1 to 0' % n, len(patch.writes(old)) == n and new[:0x10000] == old[:0x10000]
          and all(not y & ~x for x, y in zip(old, new)))
        d = PretendDrive(old)
        rc, out = run(d)
        t('practice run writes nothing', rc == 0 and d.rom == old and not d.programs and 'practice run: 29 words' in out[-1])
        t('verify says original', any('original' in x for x in run(d, '--verify')[1]))
        t('write gives the right result', run(d, '--write')[0] == 0 and d.rom == new)
        d.open = False                                   # switched off and on
        t('verify after switching off and on', any('patched, complete' in x for x in run(d, '--verify')[1]))
        p = d.programs
        t('second write does nothing', run(d, '--write')[0] == 0 and d.programs == p)
        with concurrent.futures.ProcessPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
            good = all(pool.map(survives_cut, [bk] * (n + 2), range(n + 2)))
        t('stopped after any word: boot block intact, --resume finishes it', good)

        d = PretendDrive(old)
        for a, _, v in patch.VIDEO:
            struct.pack_into('<H', d.rom, a, v)
        half = bytes(d.rom)
        t('a drive with the old patch A needs --resume', run(d, '--write')[0] == 1 and d.rom == half and run(d, '--write', '--resume')[0] == 0 and d.rom == new)
        t('the old command with A or B only prints the help', run(PretendDrive(old), 'B', '--write')[0] == 2)

        for name, k in (('a disc in the drive', {'disc': True}), ('another firmware version', {'rev': b'2.0d'})):
            d = PretendDrive(old, **k)
            t('refused: ' + name, run(d, '--write')[0] == 1 and not d.programs)
        for name, at in (('flash differs from the backup', 0x50000), ('log changed since the backup', 0x1FA100)):
            d = PretendDrive(old)
            d.rom[at] ^= 1
            t('refused: ' + name, run(d, '--write')[0] == 1 and not d.programs)
        t('log changed is allowed with --log-changed-ok', run(d, '--write', '--log-changed-ok')[0] == 0)

        for what, times in (('refuse', 1), ('lost', 1), ('refuse', 99), ('gone', 10**6)):
            d = PretendDrive(old)
            d.fault = fail_nth(4, what, times)
            rc = run(d, '--write')[0]
            d.fault = None
            if times == 1:
                t('one "%s" is tried again' % what, rc == 0 and d.rom == new)
            else:
                t('"%s" for good: stops, then --resume works' % what, rc == 1 and run(d, '--write', '--resume')[0] == 0 and d.rom == new)
        d = PretendDrive(old)
        d.stuck = patch.NEW_FAST + 4
        t('a word that will not change: stops', run(d, '--write')[0] == 1)
        d = PretendDrive(old)
        d.fault = lambda c: 'short' if c[0] == 0xC5 else None
        t('short reads: stops before writing', run(d, '--write')[0] == 1 and not d.programs)

        d = drive.Drive(PretendDrive(old))
        refused = 0
        for c in ([0xC5, 0, 0x84] + [0] * 9, [0xFD, 0xF1] + [0] * 10, [0xFA] + [0] * 11, drive.word_cdb(0, 0)):
            try:
                d.cmd(c)
            except drive.Stop:
                refused += 1
        t('other commands can not be sent', refused == 4)
    print('ALL OK' if not bad else '%d FAILED' % bad)
    return bad > 0


if __name__ == '__main__':
    raise SystemExit(main())
