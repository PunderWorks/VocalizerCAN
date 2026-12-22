"""Teensy 4.1 firmware images as Intel HEX: read, change and write.

Shared by the HCR patcher (patch_hcr.py), the framing golden generator and their tests. An image
is the flash contents from 0x60000000 up, held as a bytearray; ITCM code and initialized data are
addressed by their run-time addresses through the image's layout (where the start-up code copies
them from).
"""
import hashlib
import json
import os
import struct

FLASH = 0x60000000
FLASH_END = 0x607C0000      # the Teensy 4.1's EEPROM emulation starts here; programs stay below it
ITCM_END = 0x00080000
DTCM = 0x20000000
DTCM_END = 0x20080000
OCRAM = 0x20200000
OCRAM_END = 0x20280000

PROFILES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'profiles')


class HexError(ValueError):
    pass


def read_hex(path_or_text):
    """Flash bytes from an Intel HEX file (path) or its text. Gaps are 0xFF."""
    text = path_or_text
    if '\n' not in path_or_text and os.path.exists(path_or_text):
        with open(path_or_text) as f:
            text = f.read()
    base, chunks = 0, []
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        if not line.startswith(':'):
            raise HexError(f'line {number}: not an Intel HEX record')
        try:
            b = bytes.fromhex(line[1:])
        except ValueError:
            raise HexError(f'line {number}: bad hex digits')
        if len(b) < 5 or len(b) != b[0] + 5:
            raise HexError(f'line {number}: wrong length')
        if sum(b) & 0xff:
            raise HexError(f'line {number}: bad checksum')
        addr, kind, data = (b[1] << 8) | b[2], b[3], b[4:4 + b[0]]
        if kind == 0:
            chunks.append((base + addr, data))
        elif kind == 1:
            break
        elif kind == 4:
            base = ((data[0] << 8) | data[1]) << 16
        elif kind == 2:
            base = ((data[0] << 8) | data[1]) << 4
        elif kind in (3, 5):
            pass  # start addresses: the Teensy ignores them
        else:
            raise HexError(f'line {number}: unknown record type {kind}')
    if not chunks:
        raise HexError('no data records')
    lo = min(a for a, _ in chunks)
    if lo < FLASH:
        raise HexError(f'data below flash at {lo:#x}')
    end = max(a + len(d) for a, d in chunks)
    if end > FLASH_END:
        raise HexError(f'data past {FLASH_END:#x} (EEPROM area) at {end:#x}')
    flash = bytearray(b'\xff' * (end - FLASH))
    for a, d in chunks:
        flash[a - FLASH:a - FLASH + len(d)] = d
    return flash


def write_hex(flash, path=None):
    """Intel HEX text for `flash` (based at 0x60000000), 16 bytes a record, trailing 0xFF left out."""
    end = len(flash)
    while end and flash[end - 1] == 0xff:
        end -= 1
    out, upper = [], None

    def record(kind, addr, data):
        b = bytes([len(data), (addr >> 8) & 0xff, addr & 0xff, kind]) + bytes(data)
        out.append(':' + (b + bytes([(-sum(b)) & 0xff])).hex().upper())

    for off in range(0, end, 16):
        addr = FLASH + off
        if addr >> 16 != upper:
            upper = addr >> 16
            record(4, 0, [upper >> 8, upper & 0xff])
        record(0, addr & 0xffff, flash[off:min(off + 16, end)])
    record(1, 0, [])
    text = '\n'.join(out) + '\n'
    if path:
        with open(path, 'w') as f:
            f.write(text)
    return text


def image_sha256(flash):
    """The identity of an image: SHA-256 of its flash bytes, trailing 0xFF left out."""
    end = len(flash)
    while end and flash[end - 1] == 0xff:
        end -= 1
    return hashlib.sha256(bytes(flash[:end])).hexdigest()


def num(v):
    return int(v, 0) if isinstance(v, str) else v


class Layout:
    """Where the start-up code copies code and data from, as a profile records it."""

    def __init__(self, d):
        self.itcm_load = num(d['itcm_load'])
        self.itcm_size = num(d['itcm_size'])
        self.data_load = num(d['data_load'])
        self.data_end = num(d['data_end'])
        self.bss_end = num(d['bss_end'])
        self.image_end = num(d['image_end'])

    def flash_offset(self, address, length=1):
        """Offset into the flash bytes that holds `address` at run time (ITCM, data or flash)."""
        if 0 <= address and address + length <= self.itcm_size:
            return self.itcm_load - FLASH + address
        if DTCM <= address and address + length <= self.data_end:
            return self.data_load - FLASH + address - DTCM
        if FLASH <= address and address + length <= FLASH_END:
            return address - FLASH
        raise ValueError(f'{address:#x} is not in ITCM code, initialized data or flash')


class Image:
    def __init__(self, flash, layout):
        self.flash = flash
        self.layout = layout

    def read(self, address, length):
        off = self.layout.flash_offset(address, length)
        if off + length > len(self.flash):
            raise ValueError(f'{address:#x} is past the end of the image')
        return bytes(self.flash[off:off + length])

    def write(self, address, data):
        off = self.layout.flash_offset(address, len(data))
        if off + len(data) > len(self.flash):
            self.flash.extend(b'\xff' * (off + len(data) - len(self.flash)))
        self.flash[off:off + len(data)] = data

    def word(self, address):
        return struct.unpack('<I', self.read(address, 4))[0]

    def put_word(self, address, value):
        self.write(address, struct.pack('<I', value))


def load_profile(name_or_path):
    path = name_or_path
    if not os.path.exists(path):
        path = os.path.join(PROFILES, name_or_path + '.json')
    with open(path) as f:
        p = json.load(f)
    p['layout'] = Layout(p['layout'])
    return p


def find_profile(flash):
    """The profile whose image hash matches `flash`, or None."""
    digest = image_sha256(flash)
    for name in sorted(os.listdir(PROFILES)):
        if name.endswith('.json'):
            p = load_profile(os.path.join(PROFILES, name))
            if p['sha256'] == digest:
                return p
    return None


def halfwords(hexbytes):
    """Little-endian instruction bytes ("4a687f2a...") as 16-bit halfwords."""
    b = bytes.fromhex(hexbytes)
    if len(b) % 2:
        raise ValueError('odd number of instruction bytes')
    return [b[i] | (b[i + 1] << 8) for i in range(0, len(b), 2)]


def position_independent(hws):
    """True if these Thumb instructions do the same wherever they run.

    Conservative: only 16-bit instructions, and none that reads the PC, branches or opens an IT
    block. A displaced instruction that fails this can't be moved to the trampoline as it is.
    """
    for h in hws:
        if h >= 0xe800:
            return False                         # first half of a 32-bit instruction
        if 0x4800 <= h <= 0x4fff:
            return False                         # LDR (literal)
        if 0xa000 <= h <= 0xa7ff:
            return False                         # ADR
        if 0xd000 <= h <= 0xdfff or 0xe000 <= h <= 0xe7ff:
            return False                         # B, B<cond>, SVC, UDF
        if (h & 0xf500) == 0xb100:
            return False                         # CBZ, CBNZ
        if (h & 0xff00) == 0xbf00 and (h & 0x000f):
            return False                         # IT
        if 0x4400 <= h <= 0x47ff:                # special data: ADD/CMP/MOV (high regs), BX, BLX
            op = (h >> 8) & 3
            rm = (h >> 3) & 0xf
            rdn = (h & 7) | ((h >> 4) & 8)
            if op == 3 or rm == 15 or rdn == 15:
                return False
    return True


# LDR.W PC, [PC, #0] at a word-aligned address: jumps to the word after it.
JUMP_ABS = bytes.fromhex('dff800f0')
