#!/usr/bin/env python3
"""Add CAN to the HCR vocalizer firmware: splice the Vocalizer CAN wrapper into HCR's hex.

    python3 scripts/firmware/patch_hcr.py R2D2Vocalizer7.hex -o VocalizerCAN.hex \\
        [--wrapper .pio/build/vocalizer/firmware.bin] [--node-id 50] [--label vocalizer]

Flash the result with the Teensy Loader, as you would HCR's own hex.

The input must be an HCR build this repository has a profile for (scripts/firmware/profiles/),
identified by its SHA-256: any other build is refused, because the patch writes to fixed
addresses in HCR's code. It changes HCR in four places, each checked against the bytes the
profile expects before it is written:

- main() becomes a jump to the wrapper's own main, which runs HCR's setup() and then HCR's loop()
  and the CAN bus in turn;
- the entry of HCR's reply sender becomes a jump to the wrapper, which copies the reply for the
  CAN host and carries on in HCR's code;
- HCR's heap limit moves down by the wrapper's RAM (the top of OCRAM);
- the image length in the boot header grows to cover the wrapper.

The wrapper itself goes at its own address in free flash, with the node ID and label written in.
HCR's firmware is Human Cyborg Relations' work: neither it nor a patched image belongs in this
repository.
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hcr_image  # noqa: E402
from hcr_image import num  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_WRAPPER = os.path.join(ROOT, '.pio', 'build', 'vocalizer', 'firmware.bin')

# core/blob_header.h
BLOB_MAGIC = 0x4E414356
BLOB_LAYOUT = 1
BLOB_HEADER = struct.Struct('<10I16s')
# core/wrapper_config.h
CONFIG_MAGIC = 0x47464356
CONFIG_LAYOUT = 1
CONFIG = struct.Struct('<IBB2s33s3s')
LABEL_MAX = 32
VOCALIZER_NODE_ID = 50   # punder_can::node_ids::kVocalizer (PunderCAN v0.12.0); src/version.h


class PatchError(Exception):
    pass


class Blob:
    """The wrapper's binary and what its header says about it."""

    def __init__(self, data):
        if len(data) < BLOB_HEADER.size:
            raise PatchError('wrapper binary is too short to hold its header')
        f = BLOB_HEADER.unpack_from(data)
        (self.magic, self.layout, self.start, self.end, self.ram_start, self.ram_end,
         self.main_entry, self.reply_entry, self.config, self.version) = f[:10]
        self.profile = f[10].split(b'\0')[0].decode('ascii', 'replace')
        self.data = bytearray(data)
        if self.magic != BLOB_MAGIC:
            raise PatchError('wrapper binary has no Vocalizer CAN header (is it firmware.bin?)')
        if self.layout != BLOB_LAYOUT:
            raise PatchError(f'wrapper header layout {self.layout}, this script reads {BLOB_LAYOUT}')
        if self.end - self.start != len(data):
            raise PatchError(f'wrapper header says {self.end - self.start} bytes, binary has {len(data)}')

    def version_text(self):
        return f'{self.version >> 16}.{(self.version >> 8) & 0xff}.{self.version & 0xff}'


def encode_config(node_id, label):
    if not 1 <= node_id <= 127:
        raise PatchError(f'node ID {node_id} is outside 1-127')
    raw = label.encode('ascii', 'strict') if label else b''
    if len(raw) > LABEL_MAX or any(c < 0x20 or c > 0x7e for c in raw):
        raise PatchError(f'label must be at most {LABEL_MAX} printable ASCII characters')
    return CONFIG.pack(CONFIG_MAGIC, CONFIG_LAYOUT, node_id, b'\0\0', raw, b'\0\0\0')


def expect_bytes(image, address, expected, what):
    got = image.read(address, len(expected))
    if got != expected:
        raise PatchError(f'{what} at {address:#x}: expected {expected.hex()}, found {got.hex()}')


def patch(flash, profile, blob, node_id=VOCALIZER_NODE_ID, label='vocalizer'):
    """HCR's flash bytes, patched. Raises PatchError, changing nothing, on any mismatch."""
    if hcr_image.image_sha256(flash) != profile['sha256']:
        raise PatchError(f"this isn't the HCR build the {profile['name']} profile describes")
    if blob.profile != profile['name']:
        raise PatchError(f"wrapper was built for {blob.profile!r}, the hex is {profile['name']!r}: rebuild it")
    lay = profile['layout']
    out = bytearray(flash)
    image = hcr_image.Image(out, lay)

    # Where the wrapper goes: free flash above HCR, below the EEPROM area.
    if blob.start < lay.image_end or blob.start % 0x1000:
        raise PatchError(f'wrapper at {blob.start:#x} would overlap HCR (ends {lay.image_end:#x})')
    if blob.end > hcr_image.FLASH_END:
        raise PatchError(f'wrapper ends at {blob.end:#x}, past the EEPROM area at {hcr_image.FLASH_END:#x}')
    if not (blob.start <= blob.config and blob.config + CONFIG.size <= blob.end):
        raise PatchError('wrapper settings are outside the wrapper')
    for entry in (blob.main_entry, blob.reply_entry):
        if not (entry & 1 and blob.start <= entry < blob.end):
            raise PatchError(f'wrapper entry {entry:#x} is not Thumb code inside the wrapper')

    # The wrapper's RAM comes off the top of HCR's heap.
    heap = profile['heap_end']
    heap_start = num(heap['heap_start'])
    if not (heap_start < blob.ram_start < blob.ram_end <= hcr_image.OCRAM_END):
        raise PatchError(f'wrapper RAM {blob.ram_start:#x}-{blob.ram_end:#x} is not above the heap start')
    if image.word(num(heap['address'])) != num(heap['expect']):
        raise PatchError(f"heap limit at {num(heap['address']):#x} isn't {num(heap['expect']):#x}")
    if blob.ram_end != num(heap['expect']):
        raise PatchError('wrapper RAM must end where the heap did')

    boot = profile['boot_data_length']
    if image.word(num(boot['address'])) != num(boot['expect']):
        raise PatchError('boot header image length is not what the profile expects')

    hooks = profile['hooks']
    for name in ('main', 'reply'):
        h = hooks[name]
        address = num(h['address'])
        if address % 4:
            raise PatchError(f'{name} hook at {address:#x} is not word-aligned')
        expected = bytes.fromhex(h['expect'])
        if len(expected) != 8:
            raise PatchError(f'{name} hook must record the 8 bytes the jump replaces')
        expect_bytes(image, address, expected, f'{name} hook')
    if not hcr_image.position_independent(hcr_image.halfwords(hooks['reply']['expect'])):
        raise PatchError('the reply hook would move instructions that depend on where they run')

    # All checked: write.
    image.write(num(hooks['main']['address']), hcr_image.JUMP_ABS + struct.pack('<I', blob.main_entry))
    image.write(num(hooks['reply']['address']), hcr_image.JUMP_ABS + struct.pack('<I', blob.reply_entry))
    image.put_word(num(heap['address']), blob.ram_start)
    image.put_word(num(boot['address']), blob.end - hcr_image.FLASH)

    data = bytearray(blob.data)
    off = blob.config - blob.start
    data[off:off + CONFIG.size] = encode_config(node_id, label)
    if len(out) < blob.start - hcr_image.FLASH:
        out.extend(b'\xff' * (blob.start - hcr_image.FLASH - len(out)))
    image.write(blob.start, bytes(data))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument('hcr_hex', help="HCR's firmware, e.g. R2D2Vocalizer7.hex")
    ap.add_argument('-o', '--output', required=True, help='the patched hex to write')
    ap.add_argument('--wrapper', default=DEFAULT_WRAPPER, help='the wrapper binary (default: %(default)s)')
    ap.add_argument('--node-id', type=int, default=VOCALIZER_NODE_ID,
                    help='CAN node ID, 1-127 (default %(default)s, the Vocalizer CAN ID)')
    ap.add_argument('--label', default='vocalizer',
                    help='label the host sees, at most 32 printable ASCII characters (default %(default)s)')
    args = ap.parse_args(argv)

    try:
        flash = hcr_image.read_hex(args.hcr_hex)
        profile = hcr_image.find_profile(flash)
        if profile is None:
            raise PatchError(f'{args.hcr_hex} is not an HCR build with a profile here '
                             f'(SHA-256 {hcr_image.image_sha256(flash)})')
        with open(args.wrapper, 'rb') as f:
            blob = Blob(f.read())
        out = patch(flash, profile, blob, args.node_id, args.label)
    except (PatchError, hcr_image.HexError, OSError) as e:
        print(f'patch_hcr: {e}', file=sys.stderr)
        return 1
    hcr_image.write_hex(out, args.output)
    print(f"{args.output}: {profile['description']} + Vocalizer CAN {blob.version_text()}, "
          f"node {args.node_id}, label {args.label!r}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
