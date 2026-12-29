"""Talk to a Sony DRU-820A through Linux SCSI generic (/dev/sgN). Only a short list of commands can get out."""
import ctypes, fcntl, os

SIZE = 0x200000                                          # 2 MB of flash
UNLOCK = [0xC9, 0x54, 0x45, 0x41, 0x43, 4, 0x40, 0, 0, 0, 0, 0]   # opens the read command until the drive is switched off
WRITE_TEST = [0xFF, 6, 2] + [0] * 9                      # writes nothing; shows that the write command answers


class Stop(Exception):
    """Something is not as expected. Nothing more is sent."""


def read_cdb(addr, n):
    return [0xC5, 0, 4, addr >> 16 & 255, addr >> 8 & 255, addr & 255, n >> 8, n & 255, 0, 0, 0, 0]


def word_cdb(addr, value):
    """Program one 16-bit word. Bits can only go from 1 to 0. Erases nothing."""
    return [0xFF, 6, 1, 0x40, addr >> 16 & 255, addr >> 8 & 255, addr & 255, value >> 8, value & 255, 0, 0, 0]


class _Hdr(ctypes.Structure):                            # sg_io_hdr_t
    _fields_ = [('interface_id', ctypes.c_int), ('direction', ctypes.c_int), ('cmd_len', ctypes.c_ubyte), ('mx_sb_len', ctypes.c_ubyte),
                ('iovec_count', ctypes.c_ushort), ('dxfer_len', ctypes.c_uint), ('dxferp', ctypes.c_void_p), ('cmdp', ctypes.c_void_p),
                ('sbp', ctypes.c_void_p), ('timeout', ctypes.c_uint), ('flags', ctypes.c_uint), ('pack_id', ctypes.c_int),
                ('usr_ptr', ctypes.c_void_p), ('status', ctypes.c_ubyte), ('masked_status', ctypes.c_ubyte), ('msg_status', ctypes.c_ubyte),
                ('sb_len_wr', ctypes.c_ubyte), ('host_status', ctypes.c_ushort), ('driver_status', ctypes.c_ushort), ('resid', ctypes.c_int),
                ('duration', ctypes.c_uint), ('info', ctypes.c_uint)]


class SgDevice:
    def __init__(self, path):
        self.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)

    def send(self, cdb, n):
        """returns data, status, sense ('' when fine)"""
        c = (ctypes.c_ubyte * len(cdb))(*cdb)
        data = (ctypes.c_ubyte * max(n, 1))()
        sense = (ctypes.c_ubyte * 32)()
        h = _Hdr(ord('S'), -3 if n else -1, len(cdb), 32, 0, n, ctypes.addressof(data), ctypes.addressof(c), ctypes.addressof(sense), 20000)
        fcntl.ioctl(self.fd, 0x2285, h)
        if h.host_status or h.driver_status & 15:
            if not h.status:
                return b'', 0x100, 'host %d driver %d' % (h.host_status, h.driver_status)
        s = bytes(sense)
        return bytes(data)[:n - h.resid], h.status, '%X/%02X/%02X' % (s[2] & 15, s[12], s[13]) if h.status else ''


class Drive:
    def __init__(self, dev):
        self.dev = dev
        self.words = set()                               # the only write commands that may be sent; filled by flash.py

    def cmd(self, cdb, n=0):
        read_ok = (cdb[0] == 0xC5 and cdb[1] == 0 and cdb[2] == 4 and cdb[3] < 0x20 and not cdb[5] & 1
                   and cdb[8:] == [0] * 4 and 0 < n <= 2048 and n == cdb[6] << 8 | cdb[7])
        inquiry = cdb == [0x12, 0, 0, 0, 96, 0]
        if not (read_ok or inquiry or cdb in (UNLOCK, WRITE_TEST, [0] * 6) or tuple(cdb) in self.words):
            raise Stop('this program may not send: ' + bytes(cdb).hex(' '))
        return self.dev.send(cdb, n)

    def must(self, cdb, what, n=0):
        d, st, sense = self.cmd(cdb, n)
        if st or len(d) != n:
            raise Stop('%s failed: status %s, sense %s, %d of %d bytes' % (what, st, sense, len(d), n))
        return d

    def check(self):
        """right model, right firmware, no disc; then open the read command"""
        name = self.must([0x12, 0, 0, 0, 96, 0], 'asking for the model', 96)[8:36]
        if name != b'SONY    DVD RW DRU-820A 2.0c':
            raise Stop('this is not a DRU-820A with firmware 2.0c: %r' % name)
        for _ in range(4):                               # the first answers can be "unit attention"
            _, st, sense = self.cmd([0] * 6)
            if not sense.startswith('6'):
                break
        if not st:
            raise Stop('there is a disc in the drive; take it out')
        if not sense.startswith('2/3A'):
            raise Stop('the drive does not say "no disc": sense %s' % sense)
        _, st, sense = self.cmd(UNLOCK, 0x40)            # answers with fewer bytes than asked; that is normal
        if st:
            raise Stop('opening the read command failed: %s' % sense)

    def read(self, addr, n):
        return self.must(read_cdb(addr, n), 'reading flash at %06X' % addr, n)

    def read_all(self, block=2048):
        return b''.join(self.read(a, block) for a in range(0, SIZE, block))

    def word(self, addr):
        b = self.read(addr & ~63, 64)
        return int.from_bytes(b[addr & 63:(addr & 63) + 2], 'little')
