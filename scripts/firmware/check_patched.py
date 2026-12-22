#!/usr/bin/env python3
"""Run a patched HCR image in an ARM emulator and check the wrapper's glue.

What the native tests can't reach: the jump in HCR's main(), the wrapper's RAM set-up, the CAN
controller's configuration, the node's first NodeStatus, and the reply hook handing control back
to HCR with its registers, flags and stack as they would have been. HCR's setup(), loop() and
yield() are stubbed (they need the real hardware); FlexCAN's handshake bits are simulated.

    python3 -m pip install unicorn
    python3 scripts/firmware/check_patched.py VocalizerCAN-hcr7.hex [--elf .pio/build/vocalizer/firmware.elf]

Needs a patched image (patch_hcr.py), so it runs locally, not in CI. Exits non-zero on any failure.
"""
import argparse
import glob
import os
import struct
import subprocess
import sys

from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, \
    UC_HOOK_MEM_UNMAPPED, arm_const
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R5, UC_ARM_REG_PC, \
    UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_CPSR

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hcr_image  # noqa: E402
from hcr_image import num  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RETURN = 0x1fff0000
STACK_TOP = 0x20038000
CAN3 = 0x401D8000
MCR, CTRL1, IFLAG1, IMASK1 = CAN3, CAN3 + 4, CAN3 + 0x30, CAN3 + 0x28
NODE_STATUS = 341


class Failed(Exception):
    pass


def check(cond, what):
    if not cond:
        raise Failed(what)
    print(f'  ok  {what}')


def nm_symbols(elf):
    tools = glob.glob(os.path.expanduser('~/.platformio/packages/toolchain-gccarmnoneeabi*/bin/arm-none-eabi-nm'))
    nm = tools[0] if tools else 'arm-none-eabi-nm'
    out = subprocess.run([nm, elf], capture_output=True, text=True, check=True).stdout
    syms = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3:
            syms[parts[2]] = int(parts[0], 16)
    return syms


class Machine:
    def __init__(self, flash, profile):
        self.profile = profile
        lay = profile['layout']
        uc = self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        uc.ctl_set_cpu_model(arm_const.UC_CPU_ARM_MAX)
        for base, size in ((0, 0x80000), (RETURN, 0x1000), (0x20000000, 0x80000), (0x20200000, 0x80000),
                           (0x40000000, 0x2800000), (hcr_image.FLASH, 0x800000), (0xe0000000, 0x100000)):
            uc.mem_map(base, size)
        uc.mem_write(hcr_image.FLASH, bytes(flash))
        off = lay.itcm_load - hcr_image.FLASH
        uc.mem_write(0, bytes(flash[off:off + lay.itcm_size]))
        off = lay.data_load - hcr_image.FLASH
        uc.mem_write(0x20000000, bytes(flash[off:off + lay.data_end - 0x20000000]))
        # HCR's start-up: FPU on, VTOR at its RAM vector table (where _VectorsRam sits).
        uc.reg_write(arm_const.UC_ARM_REG_C1_C0_2, uc.reg_read(arm_const.UC_ARM_REG_C1_C0_2) | (0xf << 20))
        uc.reg_write(arm_const.UC_ARM_REG_FPEXC, 0x40000000)
        sctlr = (15, 0, 0, 1, 0, 0, 0)
        uc.reg_write(arm_const.UC_ARM_REG_CP_REG, sctlr + (uc.reg_read(arm_const.UC_ARM_REG_CP_REG, sctlr) & ~0x80,))
        self.vectors = num(profile['vectors_ram'])
        self.w32(0xE000ED08, self.vectors)
        self.millis_addr = num(profile['millis_count']['address'])
        self.loops = 0
        self.max_loops = 0
        fn = profile['functions']
        self.stubs = {num(fn['setup']): self._setup, num(fn['loop']): self._loop, num(fn['yield']): lambda: None}
        for a in self.stubs:
            uc.hook_add(UC_HOOK_CODE, self._on_stub, begin=a, end=a)
        uc.hook_add(UC_HOOK_MEM_READ, self._on_mcr_read, begin=MCR, end=MCR + 3)
        self.iflag = 0
        uc.hook_add(UC_HOOK_MEM_WRITE, self._on_iflag_write, begin=IFLAG1, end=IFLAG1 + 3)
        uc.hook_add(UC_HOOK_MEM_READ, self._on_iflag_read, begin=IFLAG1, end=IFLAG1 + 3)
        self.unmapped = []
        uc.hook_add(UC_HOOK_MEM_UNMAPPED, lambda uc, a, addr, s, v, d: self.unmapped.append(addr) and False)
        self.setup_called = False

    def w32(self, a, v):
        self.uc.mem_write(a, struct.pack('<I', v & 0xffffffff))

    def r32(self, a):
        return struct.unpack('<I', self.uc.mem_read(a, 4))[0]

    # HCR stubs: return at once. loop() also advances the clock 10 ms and ends the run.
    def _setup(self):
        self.setup_called = True

    def _loop(self):
        self.loops += 1
        self.w32(self.millis_addr, self.r32(self.millis_addr) + 10)
        if self.loops >= self.max_loops:
            self.uc.emu_stop()

    def _on_stub(self, uc, address, size, data):
        self.stubs[address]()
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    # FlexCAN's MCR handshake: resets finish at once, freeze is acknowledged while requested.
    def _on_mcr_read(self, uc, access, address, size, value, data):
        v = self.r32(MCR)
        v &= ~(0x02000000 | 0x00100000 | 0x08000000 | 0x01000000)  # SOFT_RST, LPM_ACK, NOT_RDY, FRZ_ACK
        if v & 0x40000000 and v & 0x10000000:
            v |= 0x01000000
        self.w32(MCR, v)

    # IFLAG1 is write-1-to-clear.
    def _on_iflag_write(self, uc, access, address, size, value, data):
        self.iflag &= ~value

    def _on_iflag_read(self, uc, access, address, size, value, data):
        self.w32(IFLAG1, self.iflag)

    def run_from(self, pc, max_loops=None, until=None, count=20_000_000):
        if max_loops is not None:
            self.max_loops = self.loops + max_loops
        try:
            self.uc.emu_start(pc | 1, until if until is not None else RETURN, count=count)
        except UcError as e:
            raise Failed(f'emulation stopped at {self.uc.reg_read(UC_ARM_REG_PC):#x}: {e} '
                         f'(unmapped: {[hex(a) for a in self.unmapped]})')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('patched_hex')
    ap.add_argument('--elf', default=os.path.join(ROOT, '.pio', 'build', 'vocalizer', 'firmware.elf'))
    ap.add_argument('--profile', default='hcr7')
    args = ap.parse_args()
    profile = hcr_image.load_profile(args.profile)
    flash = hcr_image.read_hex(args.patched_hex)
    syms = nm_symbols(args.elf)
    m = Machine(flash, profile)
    try:
        print('start-up: HCR main() -> vcan_main()')
        m.uc.reg_write(UC_ARM_REG_SP, STACK_TOP)
        m.run_from(num(profile['hooks']['main']['address']), max_loops=300)  # 3 s of loop()
        check(m.setup_called, "HCR's setup() ran")
        check(m.loops == 300, 'the main loop runs HCR loop() and keeps going')
        check(m.r32(0x400FC020) & 0x3FC == 0, 'CAN clock root: PLL3 / 8 (CAN_CLK_SEL 0, PODF 0)')
        check(m.r32(0x400FC084) & 0x3C0 == 0x3C0, 'CAN3 clocks on')
        check(m.r32(0x401F80A4) == 0x19 and m.r32(0x401F80A8) == 0x19, 'pins 30 and 31 on FLEXCAN3 (ALT9)')
        check(m.r32(CTRL1) == 0x02B30007, 'CTRL1: 1 Mbit/s at 80 % from 60 MHz')
        mcr = m.r32(MCR)
        check(mcr & 0x20000000 and mcr & 0x00020000 and mcr & 0x7f == 9 and not mcr & 0x50000000,
              'MCR: RX FIFO, no self-reception, MAXMB 9, out of freeze')
        check(m.r32(IMASK1) == (1 << 5) | (1 << 7) | (1 << 9), 'interrupts: FIFO available, overflow, TX MB 9')
        isr = m.r32(m.vectors + 4 * (16 + 154))
        check(isr & 1 and 0x60700000 <= isr < 0x607C0000, f'CAN3 vector -> wrapper ({isr:#x})')
        check(m.r32(0xE000E100 + 4 * (154 >> 5)) & (1 << (154 & 31)), 'CAN3 interrupt enabled')
        check(m.uc.mem_read(0xE000E400 + 154, 1)[0] == 128, 'CAN3 interrupt priority 128')
        cs, can_id = m.r32(CAN3 + 0x80 + 9 * 0x10), m.r32(CAN3 + 0x80 + 9 * 0x10 + 4)
        check((cs >> 24) & 0xf == 0xC and cs & (1 << 21), 'a frame is loaded in TX MB 9 (extended)')
        check((can_id >> 8) & 0xffff == NODE_STATUS and can_id & 0x7f == 50, 'it is NodeStatus from node 50')
        label_ok = bytes(m.uc.mem_read(syms['vcan_config'] + 8, 33)).split(b'\0')[0]
        print(f'      (patched label: {label_ok.decode()!r})')

        print('reply hook: HCR reply sender -> wrapper -> back to HCR')
        tee_buf = syms['_ZN12_GLOBAL__N_17gTeeBufE']
        text = b'QV,50'
        m.uc.mem_write(0x20030000, text)
        m.w32(0x20030100, 0x20030000)          # std::string: data, length
        m.w32(0x20030104, len(text))
        sp0 = 0x20037000
        m.uc.reg_write(UC_ARM_REG_SP, sp0)
        m.uc.reg_write(UC_ARM_REG_R0, 0x2000beef)
        m.uc.reg_write(UC_ARM_REG_R1, 0x20030100)
        m.uc.reg_write(UC_ARM_REG_LR, RETURN | 1)
        reply = num(profile['hooks']['reply']['address'])
        resume = reply + 8
        m.run_from(reply, until=resume + 2, count=100_000)  # through the trampoline and HCR's sub sp
        check(m.uc.reg_read(UC_ARM_REG_PC) == resume + 2, f'back in HCR at {resume + 2:#x}')
        check(m.uc.reg_read(UC_ARM_REG_R2) == len(text), 'r2 = length (its ldr ran)')
        check(m.uc.reg_read(UC_ARM_REG_R5) == 0x20030100, 'r5 = the string (its mov ran)')
        cpsr = m.uc.reg_read(UC_ARM_REG_CPSR)
        c, z = (cpsr >> 29) & 1, (cpsr >> 30) & 1
        check(not (c and not z), 'flags from cmp r2, #0x7f: bhi not taken for a short reply')
        sp = m.uc.reg_read(UC_ARM_REG_SP)
        check(sp == sp0 - 20 - 0x34, "stack: HCR's push {r4-r7, lr} and sub sp, #0x34, nothing of ours left")
        check(m.r32(sp0 - 4) == RETURN | 1, 'the pushed lr is the caller return address')
        teed = bytes(m.uc.mem_read(tee_buf, 16))
        check(teed.startswith(b'<QV,50>\r\n'), f'the reply is in the tee: {teed[:9]!r}')
    except Failed as e:
        print(f'FAIL {e}')
        return 1
    print('all checks passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
