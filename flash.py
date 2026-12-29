#!/usr/bin/env python3
"""Put the speed patch on a Sony DRU-820A with firmware 2.0c. READ THE RISKS IN README.md FIRST.

  python3 flash.py /dev/sgN backup.bin A|B            practice run: checks everything, writes nothing
  python3 flash.py /dev/sgN backup.bin A|B --write    change the words. Erases nothing and never touches the boot block
  python3 flash.py /dev/sgN backup.bin --verify       read the drive and say which patch it has

  --resume           go on after an interrupted run, or put B on a drive that has A
  --log-changed-ok   the drive's own log changed since the backup (it changes by itself; this program never writes it)"""
import signal, sys
from drive import Drive, SgDevice, Stop, WRITE_TEST, word_cdb
from patch import SPARE, apply, check_sums, load, word, writes

LOG = 0x1FA000                                           # from here on the drive keeps its own log


def done_words(now, old, todo):
    """which of the words already have the new value; None if anything else outside the log is different"""
    t, done = bytearray(old), []
    for a, _, new in todo:
        if word(now, a) == new:
            done.append(a)
            t[a:a + 2] = now[a:a + 2]
    return done if t[:LOG] == now[:LOG] else None


def describe(now, old):
    for v in 'BA':
        w = writes(old, v)
        d = done_words(now, old, w)
        if d is not None and len(d) == len(w):
            return 'patch %s, complete' % v
    d = done_words(now, old, writes(old, 'B'))
    if d is None:
        return 'UNKNOWN: it is not your backup, with or without a patch'
    return 'only partly patched (%d words)' % len(d) if d else 'original'


def program(d, old, variant, todo, say):
    spare = SPARE + 0x40
    d.words = {tuple(word_cdb(a, new)) for a, _, new in todo} | {tuple(word_cdb(spare, 0xFFFF))}
    if d.word(spare) != 0xFFFF:
        raise Stop('the test word is not empty')
    d.must(word_cdb(spare, 0xFFFF), 'write test (an empty word stays empty)')
    if d.word(spare) != 0xFFFF:
        raise Stop('the write test changed the flash')
    signal.signal(signal.SIGINT, signal.SIG_IGN)         # Ctrl+C is ignored from here on
    try:
        for a, was, new in todo:
            for attempt in range(4):                     # sending a word twice is harmless: bits only go from 1 to 0
                try:
                    _, st, sense = d.cmd(word_cdb(a, new))
                    why = 'status %s, sense %s' % (st, sense)
                except OSError as x:
                    why = str(x)
                if attempt:                              # push old data out of the drive's memory before looking again
                    d.read(0x20000, 2048)
                    d.read(0x30000, 2048)
                v = d.word(a)
                if v == new:
                    break
                if v & ~was or new & ~v:
                    raise Stop('%06X reads %04X, which is neither old nor new' % (a, v))
            else:
                raise Stop('%06X did not change (%s)' % (a, why))
        end = d.read_all()
        if end[:LOG] != apply(old, variant)[:LOG]:
            raise Stop('the final check found a difference')
        check_sums(end)
    except (Stop, OSError) as x:
        raise Stop('%s\nSTOPPED IN THE MIDDLE. Do not switch the drive off. Run --verify, then run this again with --resume.' % x)
    say('DONE. Read back: %s; all checksums right.' % describe(end, old))
    say('Switch the drive off and on, then run --verify.')


def main(argv, dev=None, say=print):
    opts = {a for a in argv if a.startswith('--')}
    args = [a for a in argv if not a.startswith('--')]
    verify = '--verify' in opts
    if opts - {'--write', '--verify', '--resume', '--log-changed-ok'} or len(args) != (2 if verify else 3) or not verify and args[2] not in ('A', 'B'):
        say(__doc__)
        return 2
    try:
        old = load(args[1])
        d = Drive(dev or SgDevice(args[0]))
        d.check()
        say('reading the flash ...')
        now = d.read_all()
        say('the drive has: ' + describe(now, old))
        if verify:
            check_sums(now)
            say('all checksums right')
            return 0
        variant = args[2]
        apply(old, variant)                              # checks every word and sum before anything is sent
        if now[LOG:] != old[LOG:] and '--log-changed-ok' not in opts:
            raise Stop('the log area differs from the backup. Make a new backup if the drive is original, or use --log-changed-ok')
        todo = writes(old, variant)
        done = done_words(now, old, todo)
        if done is None:
            raise Stop('the drive does not match the backup and this patch')
        todo = [w for w in todo if w[0] not in done]
        if not todo:
            say('nothing to do')
            return 0
        if done and '--resume' not in opts:
            raise Stop('%d words are already changed; use --resume to go on' % len(done))
        d.must(WRITE_TEST, 'asking whether the write command answers')
        for a, was, new in todo:
            say('  %06X: %04X -> %04X' % (a, was, new))
        if '--write' not in opts:
            say('practice run: %d words would change; nothing was written' % len(todo))
            return 0
        program(d, old, variant, todo, say)
        return 0
    except (Stop, OSError) as x:
        say('STOP: %s' % x)
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
