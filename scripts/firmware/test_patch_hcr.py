"""Tests for patch_hcr.py and hcr_image.py on a synthetic image (no HCR firmware needed).

    python3 -m unittest discover -s scripts/firmware -p 'test_*.py'
"""
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hcr_image  # noqa: E402
import patch_hcr  # noqa: E402
from patch_hcr import PatchError  # noqa: E402

ITCM_LOAD = 0x60010000
MAIN = 0x100
REPLY = 0x200
HEAP_LIT = 0x300
BOOT_LEN = 0x60001024
MAIN_BYTES = bytes.fromhex('08b5f0f725fff4f7')
REPLY_BYTES = bytes.fromhex('4a687f2af0b50d46')
BLOB_START = 0x60700000
RAM_START = 0x20278000


def synthetic():
    """A small image laid out like a Teensy build, and the profile describing it."""
    flash = bytearray(b'\x00' * 0x12000)
    lay = {'itcm_load': hex(ITCM_LOAD), 'itcm_size': '0x1000', 'data_load': '0x60011000',
           'data_end': '0x20000100', 'bss_end': '0x20000200', 'image_end': '0x60012000'}
    profile = {
        'name': 'test', 'description': 'synthetic',
        'layout': hcr_image.Layout(lay),
        'boot_data_length': {'address': hex(BOOT_LEN), 'expect': '0x12000'},
        'hooks': {'main': {'address': hex(MAIN), 'expect': MAIN_BYTES.hex()},
                  'reply': {'address': hex(REPLY), 'expect': REPLY_BYTES.hex()}},
        'heap_end': {'address': hex(HEAP_LIT), 'expect': '0x20280000', 'heap_start': '0x20205000'},
    }
    image = hcr_image.Image(flash, profile['layout'])
    image.write(MAIN, MAIN_BYTES)
    image.write(REPLY, REPLY_BYTES)
    image.put_word(HEAP_LIT, 0x20280000)
    image.put_word(BOOT_LEN, 0x12000)
    flash[-1] = 0x5a  # so trailing-0xFF trimming doesn't shorten it
    profile['sha256'] = hcr_image.image_sha256(flash)
    return flash, profile


def blob_bytes(profile='test', size=0x400, ram=(RAM_START, 0x20280000), main_off=0x41, reply_off=0x81,
               config_off=0x100, magic=patch_hcr.BLOB_MAGIC):
    data = bytearray(b'\xaa' * size)
    header = patch_hcr.BLOB_HEADER.pack(magic, patch_hcr.BLOB_LAYOUT, BLOB_START, BLOB_START + size, ram[0], ram[1],
                                        BLOB_START + main_off, BLOB_START + reply_off, BLOB_START + config_off,
                                        0x000100, profile.encode())
    data[:len(header)] = header
    data[config_off:config_off + patch_hcr.CONFIG.size] = patch_hcr.encode_config(50, 'vocalizer')
    return bytes(data)


class PatchTest(unittest.TestCase):
    def setUp(self):
        self.flash, self.profile = synthetic()
        self.blob = patch_hcr.Blob(blob_bytes())

    def patched(self, **kw):
        return patch_hcr.patch(self.flash, self.profile, self.blob, **kw)

    def test_patches_exactly_the_four_places_and_appends_the_wrapper(self):
        before = bytes(self.flash)
        out = self.patched(node_id=42, label='dome')
        img = hcr_image.Image(out, self.profile['layout'])
        self.assertEqual(img.read(MAIN, 8), hcr_image.JUMP_ABS + struct.pack('<I', BLOB_START + 0x41))
        self.assertEqual(img.read(REPLY, 8), hcr_image.JUMP_ABS + struct.pack('<I', BLOB_START + 0x81))
        self.assertEqual(img.word(HEAP_LIT), RAM_START)
        self.assertEqual(img.word(BOOT_LEN), BLOB_START + 0x400 - hcr_image.FLASH)
        changed = [i for i in range(len(before)) if before[i] != out[i]]
        allowed = set()
        for addr, n in ((MAIN, 8), (REPLY, 8), (HEAP_LIT, 4)):
            off = self.profile['layout'].flash_offset(addr)
            allowed.update(range(off, off + n))
        allowed.update(range(BOOT_LEN - hcr_image.FLASH, BOOT_LEN - hcr_image.FLASH + 4))
        self.assertTrue(set(changed) <= allowed, [hex(c) for c in changed if c not in allowed])
        self.assertEqual(bytes(self.flash), before, 'input left untouched')
        # The gap up to the wrapper is erased flash; the wrapper follows with its settings.
        self.assertEqual(set(out[len(before):BLOB_START - hcr_image.FLASH]), {0xff})
        cfg = out[BLOB_START - hcr_image.FLASH + 0x100:][:patch_hcr.CONFIG.size]
        magic, layout, node, _, label, _ = patch_hcr.CONFIG.unpack(cfg)
        self.assertEqual((magic, layout, node), (patch_hcr.CONFIG_MAGIC, 1, 42))
        self.assertEqual(label.rstrip(b'\0'), b'dome')

    def test_refuses_another_build(self):
        self.flash[0x500] ^= 1
        with self.assertRaisesRegex(PatchError, "isn't the HCR build"):
            self.patched()

    def test_refuses_a_wrapper_built_for_another_profile(self):
        self.blob = patch_hcr.Blob(blob_bytes(profile='hcr5'))
        with self.assertRaisesRegex(PatchError, 'built for'):
            self.patched()

    def test_refuses_unexpected_hook_bytes(self):
        for hook in ('main', 'reply'):
            flash, profile = synthetic()
            profile['hooks'][hook]['expect'] = '00' * 8
            with self.assertRaisesRegex(PatchError, f'{hook} hook'):
                patch_hcr.patch(flash, profile, self.blob)

    def test_refuses_an_unaligned_hook(self):
        self.profile['hooks']['reply']['address'] = hex(REPLY + 2)
        with self.assertRaisesRegex(PatchError, 'word-aligned'):
            self.patched()

    def test_refuses_to_move_pc_relative_instructions(self):
        flash, profile = synthetic()
        img = hcr_image.Image(flash, profile['layout'])
        pcrel = bytes.fromhex('a14b1b782de9f043')  # ldr r3, [pc, #...] first
        img.write(REPLY, pcrel)
        profile['hooks']['reply']['expect'] = pcrel.hex()
        profile['sha256'] = hcr_image.image_sha256(flash)
        with self.assertRaisesRegex(PatchError, 'depend on where they run'):
            patch_hcr.patch(flash, profile, self.blob)

    def test_refuses_an_unexpected_heap_limit(self):
        self.profile['heap_end']['expect'] = '0x20270000'
        with self.assertRaisesRegex(PatchError, 'heap limit'):
            self.patched()

    def test_refuses_wrapper_ram_below_the_heap_start(self):
        self.blob = patch_hcr.Blob(blob_bytes(ram=(0x20200000, 0x20280000)))
        with self.assertRaisesRegex(PatchError, 'heap start'):
            self.patched()

    def test_refuses_a_wrapper_overlapping_hcr(self):
        self.profile['layout'].image_end = BLOB_START + 0x10
        with self.assertRaisesRegex(PatchError, 'overlap'):
            self.patched()

    def test_refuses_bad_settings(self):
        for kw in ({'node_id': 0}, {'node_id': 128}, {'label': 'x' * 33}, {'label': 'tab\there'}):
            with self.assertRaises(PatchError, msg=kw):
                self.patched(**kw)
        self.patched(label='')  # no label is allowed

    def test_blob_header_checks(self):
        with self.assertRaisesRegex(PatchError, 'no Vocalizer CAN header'):
            patch_hcr.Blob(blob_bytes(magic=0))
        with self.assertRaisesRegex(PatchError, 'header says'):
            patch_hcr.Blob(blob_bytes()[:-4])
        with self.assertRaisesRegex(PatchError, 'too short'):
            patch_hcr.Blob(b'VCAN')
        blob = patch_hcr.Blob(blob_bytes(main_off=0x40))  # even: not Thumb
        with self.assertRaisesRegex(PatchError, 'Thumb'):
            patch_hcr.patch(self.flash, self.profile, blob)

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as d:
            src, wrapper, out = (os.path.join(d, n) for n in ('hcr.hex', 'fw.bin', 'out.hex'))
            hcr_image.write_hex(self.flash, src)
            with open(wrapper, 'wb') as f:
                f.write(blob_bytes())
            # No profile here matches the synthetic image: refused, nothing written.
            self.assertEqual(patch_hcr.main([src, '-o', out, '--wrapper', wrapper]), 1)
            self.assertFalse(os.path.exists(out))


class HexTest(unittest.TestCase):
    def test_round_trip(self):
        flash = bytearray(os.urandom(0x2345)) + b'\xff' * 7
        text = hcr_image.write_hex(flash)
        back = hcr_image.read_hex(text)
        self.assertEqual(back, flash[:0x2345])
        self.assertEqual(hcr_image.image_sha256(back), hcr_image.image_sha256(flash))

    def test_rejects_bad_records(self):
        good = hcr_image.write_hex(bytearray(b'\x01\x02\x03\x04'))
        bad = good.replace(':0400', ':0500', 1)
        with self.assertRaises(hcr_image.HexError):
            hcr_image.read_hex(bad)
        with self.assertRaises(hcr_image.HexError):
            hcr_image.read_hex(':020000040000FA\n:0400000001020304F2\n:00000001FF\n')  # below flash

    def test_layout_addresses(self):
        _, profile = synthetic()
        lay = profile['layout']
        self.assertEqual(lay.flash_offset(0x10), ITCM_LOAD - hcr_image.FLASH + 0x10)
        self.assertEqual(lay.flash_offset(0x20000010), 0x11010)
        self.assertEqual(lay.flash_offset(0x60000400), 0x400)
        with self.assertRaises(ValueError):
            lay.flash_offset(0x20000180)  # zeroed data: not in the image


class InstructionTest(unittest.TestCase):
    def test_position_independent(self):
        pi = hcr_image.position_independent
        self.assertTrue(pi(hcr_image.halfwords('4a687f2af0b50d46')))  # ldr imm, cmp, push, mov
        self.assertFalse(pi([0x4b01]))   # ldr r3, [pc, #4]
        self.assertFalse(pi([0xa001]))   # adr
        self.assertFalse(pi([0xd001]))   # beq
        self.assertFalse(pi([0xe7fe]))   # b
        self.assertFalse(pi([0xb108]))   # cbz
        self.assertFalse(pi([0xbf18]))   # it ne
        self.assertTrue(pi([0xbf00]))    # nop
        self.assertFalse(pi([0x4478]))   # add r0, pc
        self.assertFalse(pi([0x4770]))   # bx lr
        self.assertFalse(pi([0x46f7]))   # mov pc, lr
        self.assertFalse(pi([0xf8df, 0xf000]))  # 32-bit
        self.assertTrue(pi([0x4408]))    # add r0, r1

    def test_profiles_record_movable_reply_hooks(self):
        for name in os.listdir(hcr_image.PROFILES):
            if name.endswith('.json'):
                p = hcr_image.load_profile(os.path.join(hcr_image.PROFILES, name))
                self.assertTrue(hcr_image.position_independent(hcr_image.halfwords(p['hooks']['reply']['expect'])),
                                name)
                self.assertEqual(len(bytes.fromhex(p['hooks']['main']['expect'])), 8, name)


if __name__ == '__main__':
    unittest.main()
