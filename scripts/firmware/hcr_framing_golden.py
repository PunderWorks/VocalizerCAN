#!/usr/bin/env python3
"""Record how the original HCR firmware splits serial input into tokens.

The wrapper feeds commands from CAN to HCR's token processor itself, so it has to split lines into
tokens exactly as HCR's own serial ports do. This runs the original's USB serial block (the start
of loop()) in an ARM emulator, feeds it each input below, and records every token it hands to the
token processor. The result is test/test_framer/hcr7_framing_golden.h, which the native framer
test checks src/core/command_framer against.

Only inputs and tokens are written: no HCR code. Needs the HCR hex (not in this repository) and
the `unicorn` package:

    python3 -m pip install unicorn
    python3 scripts/firmware/hcr_framing_golden.py path/to/R2D2Vocalizer7.hex
    python3 scripts/firmware/hcr_framing_golden.py path/to/R2D2Vocalizer7.hex --check
"""
import argparse
import os
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, arm_const
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hcr_image  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'test', 'test_framer', 'hcr7_framing_golden.h')
STACK_TOP = 0x20038000
RETURN = 0x1fff0000

# Each case is one chunk of bytes, fed to a fresh port (empty line buffer).
CASES = [
    b'<SH1>',
    b'\n<SH1>\n',
    b'<SH1,MM>',
    b'<SH1,MM,PV50>\r\n',
    b'<,SH1,,MM,>',
    b'<>',
    b'<',
    b'<SH1',
    b'SH1>',
    b'junk<SH1>',
    b'ab,cd<SH1,MM>',
    b'<SH1>junk',
    b'<SH1><MM>',
    b'<SH1>\n<SM0>\n',
    b'<SH1\n',
    b'<SH1\r',
    b'<SH1\x00<SM0>',
    b'<<SH1>',
    b'<A<B>',
    b'<A,<B,C>',
    b'<A<B,C>',
    b'A,<B>',
    b'<A,B<C,D>',
    b'<SH1 ,MM>',
    b'< SH1>',
    b'<,>',
    b',,,<,,,>',
    b'<QL0>',
    b'<QL12>',
    b'<PSV>',
    b'<CA0001>',
    b'<\x80\xff>',
    b'<A\tB>',
    b'<' + b'X' * 30 + b'>',
    b'<' + b'X' * 31 + b'>',
    b'<' + b'X' * 32 + b'>',
    b'<' + b'X' * 40 + b',MM>',
    b'<MM,' + b'Y' * 35 + b',SH1>',
    b'<' + b'Z' * 253 + b'>',
    b'<' + b'Z' * 254 + b'>',
    b'<' + b'Z' * 255 + b'>',
    b'<' + b'Z' * 300 + b'>',
    b'<' + b'Z,' * 127 + b'>',
    b'<' + b'Z,' * 140 + b'>',
    b'<' + b'Z' * 300 + b'>\n<SH1>',
    b'\n\n\r\r<SH1>',
]


def fuzz_cases(count=400, seed=7):
    """Random inputs over the bytes framing cares about, from a fixed seed."""
    import random
    rng = random.Random(seed)
    alphabet = b'<>,,AB \n\r\x00'
    cases = []
    for i in range(count):
        n = rng.randrange(0, 48 if i % 8 else 300)
        out = bytearray()
        while len(out) < n:
            if rng.random() < 0.05:
                out += b'Q' * rng.randrange(25, 40)   # around the 31-byte token limit
            else:
                out.append(rng.choice(alphabet))
        cases.append(bytes(out))
    return cases


CASES += fuzz_cases()


class Port:
    def __init__(self, hex_path):
        self.profile = hcr_image.load_profile('hcr7')
        flash = hcr_image.read_hex(hex_path)
        if hcr_image.image_sha256(flash) != self.profile['sha256']:
            sys.exit(f'{hex_path} is not the image the hcr7 profile describes')
        lay = self.profile['layout']
        uc = self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        uc.ctl_set_cpu_model(arm_const.UC_CPU_ARM_MAX)
        uc.mem_map(0x00000000, 0x00080000)
        uc.mem_map(RETURN, 0x1000)
        uc.mem_map(0x20000000, 0x00080000)
        uc.mem_map(0x20200000, 0x00080000)
        uc.mem_map(0x40000000, 0x02800000)
        uc.mem_map(hcr_image.FLASH, 0x00800000)
        uc.mem_map(0xe0000000, 0x00100000)
        uc.mem_write(hcr_image.FLASH, bytes(flash))
        off = lay.itcm_load - hcr_image.FLASH
        uc.mem_write(0, bytes(flash[off:off + lay.itcm_size]))
        off = lay.data_load - hcr_image.FLASH
        uc.mem_write(hcr_image.DTCM, bytes(flash[off:off + lay.data_end - hcr_image.DTCM]))
        # FPU on, and IT blocks allowed on the ARMv8 "max" model (as reverse/emu/original.py).
        uc.reg_write(arm_const.UC_ARM_REG_C1_C0_2, uc.reg_read(arm_const.UC_ARM_REG_C1_C0_2) | (0xf << 20))
        uc.reg_write(arm_const.UC_ARM_REG_FPEXC, 0x40000000)
        sctlr = (15, 0, 0, 1, 0, 0, 0)
        uc.reg_write(arm_const.UC_ARM_REG_CP_REG, sctlr + (uc.reg_read(arm_const.UC_ARM_REG_CP_REG, sctlr) & ~0x80,))

        f, u = self.profile['functions'], self.profile['usb_port']
        self.loop = hcr_image.num(f['loop'])
        self.stubs = {
            hcr_image.num(u['available']): self._available,
            hcr_image.num(u['read']): self._read,
            hcr_image.num(u['digital_write']): lambda: 0,
            hcr_image.num(f['token']): self._token,
        }
        for addr in self.stubs:
            uc.hook_add(UC_HOOK_CODE, self._on_stub, begin=addr, end=addr)
        self.enabled = hcr_image.num(u['enabled'])
        nxt = hcr_image.num(u['next_port_enabled'])
        uc.hook_add(UC_HOOK_MEM_READ, self._on_next_port, begin=nxt, end=nxt + 3)

    def _available(self):
        return len(self.pending) - self.pos

    def _read(self):
        if self.pos >= len(self.pending):
            return 0xffffffff
        self.pos += 1
        return self.pending[self.pos - 1]

    def _token(self):
        addr = self.uc.reg_read(UC_ARM_REG_R0)
        raw = bytes(self.uc.mem_read(addr, 64))
        self.tokens.append(raw.split(b'\0')[0])
        return 0

    def _on_stub(self, uc, address, size, data):
        r = self.stubs[address]()
        uc.reg_write(UC_ARM_REG_R0, r & 0xffffffff)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def _on_next_port(self, uc, access, address, size, value, data):
        uc.emu_stop()   # the USB block is done; the rest of loop() isn't needed

    def run(self, data):
        """Tokens the original produces for `data`, from a fresh line buffer."""
        lay = self.profile['layout']
        # Fresh port: zero the zeroed-data region, then turn on USB only.
        self.uc.mem_write(lay.data_end, b'\0' * (lay.bss_end - lay.data_end))
        self.uc.mem_write(self.enabled, struct.pack('<I', 1))
        self.pending, self.pos, self.tokens = data, 0, []
        self.uc.reg_write(UC_ARM_REG_SP, STACK_TOP)
        self.uc.reg_write(UC_ARM_REG_LR, RETURN | 1)
        self.uc.emu_start(self.loop | 1, RETURN, count=5_000_000)
        if self.pos != len(data):
            raise RuntimeError(f'only {self.pos} of {len(data)} bytes read')
        return self.tokens


def c_bytes(b):
    out = []
    for c in b:
        if c in (0x22, 0x5c):
            out.append('\\' + chr(c))
        elif 0x20 <= c < 0x7f:
            out.append(chr(c))
        else:
            out.append(f'\\x{c:02x}""')
    return '"' + ''.join(out) + '"'


def render(results):
    lines = [
        '// hcr7_framing_golden.h',
        '// GENERATED by scripts/firmware/hcr_framing_golden.py from the original HCR v7 firmware',
        '// running in an emulator. Do not edit: rerun the script.',
        '// Each case: the bytes fed to one fresh serial port, and the tokens the original handed',
        '// to its token processor, in order.',
        '#pragma once',
        '#include <stddef.h>',
        '',
        'struct FramingGolden {',
        '  const char *input;',
        '  size_t inputLen;',
        '  size_t tokenCount;',
        f'  const char *tokens[{max(len(t) for _, t in results)}];',
        '};',
        '',
        'static const FramingGolden kFramingGolden[] = {',
    ]
    for data, tokens in results:
        toks = ', '.join(c_bytes(t) for t in tokens)
        lines.append(f'    {{{c_bytes(data)}, {len(data)}, {len(tokens)}, {{{toks}}}}},')
    lines += ['};', '']
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('hex', help='R2D2Vocalizer7.hex')
    ap.add_argument('--check', action='store_true', help='fail if the committed header is out of date')
    args = ap.parse_args()
    port = Port(args.hex)
    results = [(c, port.run(c)) for c in CASES]
    text = render(results)
    if args.check:
        with open(OUT) as f:
            if f.read() != text:
                sys.exit(f'{OUT} is out of date: rerun without --check')
        print('up to date')
        return
    with open(OUT, 'w') as f:
        f.write(text)
    for data, tokens in results:
        print(repr(data[:48]), '->', [t.decode('latin1') for t in tokens][:8])


if __name__ == '__main__':
    main()
