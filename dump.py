#!/usr/bin/env python3
"""Save the firmware of a Sony DRU-820A (2.0c) to a file. Reads the whole flash twice and writes nothing to the drive.

  python3 dump.py /dev/sgN backup.bin"""
import hashlib, sys
from drive import Drive, SgDevice, Stop
from patch import check_sums


def main(argv, dev=None):
    if len(argv) != 2:
        print(__doc__)
        return 2
    try:
        d = Drive(dev or SgDevice(argv[0]))
        d.check()
        print('reading the flash twice ...')
        a, b = d.read_all(2048), d.read_all(1024)
        if a != b:
            raise Stop('the two reads differ; no file was written')
        check_sums(a)
        with open(argv[1], 'xb') as f:                   # never overwrites a file
            f.write(a)
        print('saved %s, SHA-256 %s\nKeep this file. It is the only copy of your drive\'s own firmware.' % (argv[1], hashlib.sha256(a).hexdigest()))
        return 0
    except (Stop, OSError) as x:
        print('STOP:', x)
        return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
