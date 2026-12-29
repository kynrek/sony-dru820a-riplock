#!/usr/bin/env python3
"""Work out the speed patch for a Sony DRU-820A firmware 2.0c dump. Never talks to a drive.

  python3 patch.py backup.bin A|B [patched.bin]

A  single-layer movies read at up to 16x instead of 8x
B  A, and dual-layer discs read at up to 12x instead of 8x

Every change only turns 1 bits into 0 bits, so the drive never has to erase anything."""
import hashlib, struct, sys
from drive import SIZE, Stop

CODE_END = 0x1D0000                                      # boot block + main program, with their sums
CODE_SHA = '5acca8ecfa0e9f2998de3581c53b5bfa92736a8e13bb038030d3b7c64000a34a'
SUMS = ((0, 0xFFFC, 'boot'), (0x10000, 0x1CFFFC, 'main'), (0x1F0000, 0x1F3FFC, 'settings'))
SPARE = 0x188000                                         # unused words in the main area; they keep its sum right
FAST, NEW_FAST = 0x13B134, 0x10B144                      # the drive's own 12x table; empty space for ours
RANK, NEW_RANK = 0x13B3D4, 0x10B3D4                      # list of speeds from slow to fast; empty space for ours

# (address, old word, new word)
A = [(SPARE + 2, 0xFFFF, 0x407F),                        # keeps the sum
     (0x6928E, 0xC980, 0xC900), (0x69292, 0x40EC, 0x00EC)]   # two tests of the "this is a video disc" flag now test nothing


def word(b, a):
    return struct.unpack_from('<H', b, a)[0]


def total(b, a, z):
    return sum(struct.unpack('<%dI' % ((z - a) // 4), b[a:z])) & 0xFFFFFFFF


def check_sums(b):
    for a, z, name in SUMS:
        if total(b, a, z) != struct.unpack_from('<I', b, z)[0]:
            raise Stop('the checksum of the %s area is wrong' % name)


def load(path):
    b = open(path, 'rb').read()
    if len(b) != SIZE:
        raise Stop('%s is not a 2 MB dump' % path)
    if hashlib.sha256(b[:CODE_END]).hexdigest() != CODE_SHA:
        raise Stop('%s is not the 2.0c firmware this patch was made for' % path)
    check_sums(b)
    return b


def expect(ok, what):
    if not ok:
        raise Stop('the firmware is not as expected: ' + what)


def writes(b, variant):
    """the words to change, in a safe order: new tables first, the pointers to them last"""
    if variant == 'A':
        return list(A)
    fast = [word(b, FAST + i) for i in range(0, 16, 2)]
    expect(fast == [2, 0x105, 0x108, 0x118, 0, 0x108, 0x105, 0x118], '12x table')
    fast[2] = 0x110                                      # steps 1x 2.5x 8x 12x; the drive's own go straight from 12x to 4x
    rank = [word(b, RANK + i) for i in range(0, 24, 2)]
    expect(rank[9:] == [0x110, 0x20, 0x120] and 0x118 not in rank and word(b, RANK + 24) == 0xFFFF, 'speed list')
    rank.insert(10, 0x118)                               # without 12x in it, wobbly discs would not be slowed down
    tables = [(NEW_FAST + 2 * i, 0xFFFF, v) for i, v in enumerate(fast)] + [(NEW_RANK + 2 * i, 0xFFFF, v) for i, v in enumerate(rank)]
    pointers = []
    for at, code in ((0x3A543, 'fcdcd4b31340'), (0x1BCA6, 'fcdd44b11340'), (0x6849E, 'fcdd44b11340')):
        expect(b[at:at + 6].hex() == code, 'instruction at %06X' % at)
        o = (at + 4) & ~1
        n = bytearray(b[o:o + 2])
        n[at + 4 - o] = 0x10                             # address 0x4013.... becomes 0x4010....
        pointers.append((o, word(b, o), n[0] | n[1] << 8))
    t = bytearray(b)
    for a, _, n in tables + pointers:
        struct.pack_into('<H', t, a, n)
    fix = (total(b, 0x10000, 0x1CFFFC) - total(t, 0x10000, 0x1CFFFC) - 1) & 0xFFFFFFFF
    return A + tables + [(SPARE + 16, 0xFFFF, fix & 0xFFFF), (SPARE + 18, 0xFFFF, fix >> 16)] + pointers


def apply(b, variant):
    expect(b[0x6928C:0x69294].hex() == 'f8ec80c907f8ec40', 'video disc test')
    expect(b[SPARE - 256:SPARE + 256] == b'\xff' * 512 and b[0x10B000:0x10C000] == b'\xff' * 4096, 'empty space')
    p = bytearray(b)
    for a, old, new in writes(b, variant):
        expect(word(p, a) == old and old & new == new, 'word at %06X' % a)
        struct.pack_into('<H', p, a, new)
    check_sums(p)
    return bytes(p)


def main(argv):
    if len(argv) not in (2, 3) or argv[1] not in ('A', 'B'):
        print(__doc__)
        return 2
    try:
        b = load(argv[0])
        p = apply(b, argv[1])
        for a, old, new in writes(b, argv[1]):
            print('%06X: %04X -> %04X' % (a, old, new))
        print('patch %s: %d words, all checksums right' % (argv[1], len(writes(b, argv[1]))))
        if len(argv) == 3:
            with open(argv[2], 'xb') as f:
                f.write(p)
            print('saved', argv[2], '(to look at; flash.py works from the backup, not from this file)')
        return 0
    except (Stop, OSError) as x:
        print('STOP:', x)
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
