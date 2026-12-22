# Vocalizer CAN firmware

The Human Cyborg Relations (HCR) vocalizer firmware is closed: HCR ships it as a hex file for the
Teensy 4.1, and it has no CAN support. The Vocalizer CAN wrapper adds CAN to it. A small program
of our own (this repository's `src/`) is spliced into your copy of HCR's hex, and runs alongside
HCR on the same Teensy. HCR keeps doing everything it did before: sounds, `Config.txt`, Serial1/3/4/7,
USB serial and I2C all work as before. The vocalizer also joins the PunderWorks CAN bus as its own
node.

To the bus host (Amidala) the vocalizer looks like a DroidCANBridge with an HCR Vocalizer on its
serial port: a serial bridge port (PunderCAN's `punderworks.serial`) with the HCR Vocalizer
profile (Amidala needs to accept node 50 as a bridge: see [Amidala](#amidala)). Commands the host
sends are run exactly as if they had arrived on a serial port, and
every reply HCR sends to its ports also goes to the host.

**Status:** builds, tested natively and in an emulator against HCR v7. Not yet run on hardware
(see [Bench checklist](#bench-checklist)).

## Supported HCR versions

| Profile | HCR build | SHA-256 of the image |
|---|---|---|
| `hcr7` | `R2D2Vocalizer7.hex` (v7, banner `----- Human-Cyborg Relations R2-D2 Vocalizer v7 -----`) | `7cdda118…f30238c` |

The patch writes to fixed addresses in HCR's code, so it only accepts a build it has a profile for,
identified by the SHA-256 of its flash contents. Each new HCR release needs a new profile (see
[A new HCR release](#a-new-hcr-release)).

## Building and flashing

You need your own copy of HCR's hex. It is HCR's work: don't commit it or a patched image to this
repository, and don't publish patched images. `hcr/` and `*.hex` are git-ignored, so `hcr/` is a
good place to keep it.

```bash
HCR_HEX=hcr/R2D2Vocalizer7.hex pio run -e vocalizer
# -> .pio/build/vocalizer/VocalizerCAN-hcr7.hex
```

Or patch with the wrapper from CI (the `vocalizer-can-wrapper` artifact, `firmware.bin`):

```bash
python3 scripts/firmware/patch_hcr.py hcr/R2D2Vocalizer7.hex -o VocalizerCAN-hcr7.hex \
    --wrapper firmware.bin --node-id 50 --label vocalizer
```

Flash `VocalizerCAN-hcr7.hex` with the Teensy Loader, exactly as you would HCR's own hex. To go
back, flash HCR's original hex. Firmware updates over CAN aren't supported: the Teensy has no
bootloader of ours, so updates go through the Teensy Loader over USB.

### Settings

| Option | Default | Meaning |
|---|---|---|
| `--node-id` | 50 | The CAN node ID: PunderCAN's `node_ids::kVocalizer`, reserved for the vocalizer. Leave it at 50: a droid has exactly one vocalizer, either this one at node 50 or an HCR behind a DroidCANBridge (70–99), never both. The option is there for test benches. |
| `--label` | `vocalizer` | The port's label (GetPortInfo), at most 32 printable ASCII characters. Amidala finds the vocalizer by it. |

They are written into the image when it is patched. They can't go in HCR's `Config.txt`: v7
removes keys it doesn't know. If they are unusable, the wrapper runs with the defaults and reports
a NodeStatus warning.

### Amidala

Set the HCR link to the CAN bridge and name the vocalizer's label, as for an HCR behind a
DroidCANBridge: `hcrlink=2` and `hcrbridge=vocalizer`. This needs an Amidala that accepts node 50
(`com.punderworks.vocalizercan`) as a one-port bridge. Until that lands in Amidala,
`hcrbridge=vocalizer` won't resolve.

## How it works

### The patch

`scripts/firmware/patch_hcr.py` changes four things in HCR's image. It checks each one against the
bytes the profile expects before writing anything:

| Where (v7) | Was | Becomes |
|---|---|---|
| `main()`, ITCM `0x30400` | `setup(); for (;;) { loop(); yield(); }` | A jump to `vcan_main()` |
| Reply sender entry, ITCM `0x1f6cc` | Its first four instructions | A jump to `vcan_reply_hook` |
| `_sbrk`'s heap limit, literal at ITCM `0x30a54` | `0x20280000` (the end of OCRAM) | `0x20278000` |
| Boot header image length, `0x60001024` | `0x512c00` | Covers the wrapper |

The wrapper goes at `0x60700000`, in free flash between HCR's image (which ends at `0x60512c00`)
and the Teensy's EEPROM area (`0x607C0000`). It runs from flash, as HCR's MPU setup allows, and
keeps its data in the top 32 KB of OCRAM (`0x20278000`–`0x20280000`). That RAM comes off HCR's heap,
which still has about 460 KB (it starts at `0x202052c0`).

### At run time

HCR's start-up code runs unchanged (clocks, its data, its static objects) and calls `main()`, which
now jumps to `vcan_main()` (`src/main.cpp`). This sets up the wrapper's RAM and runs HCR's `setup()`.
It then starts CAN and loops: HCR's `loop()`, HCR's `yield()`, then one CAN poll.

- **CAN:** FLEXCAN3 on pins 30 (RX) and 31 (TX), the TCAN334G on this board. It runs classic CAN at
  1 Mbit/s with an 80 % sample point, the PunderWorks bus timing: a 60 MHz CAN clock, 20 time quanta of
  1 + 8 + 7 + 4, and a resync jump of 3 (`src/core/can_timing.h`). HCR never touches the CAN controller or its clock.
- **Receive:** the RX FIFO's interrupt (priority 128, above the audio library's 208) moves frames
  into a 256-frame ring. A long vocalization build or audio render therefore can't make the
  6-frame FIFO overflow.
- **Transmit:** one message buffer, refilled in order from the transmit-complete interrupt. Every
  frame of a DroneCAN multi-frame transfer has the same CAN ID, and FlexCAN would send equal IDs
  from several buffers in buffer order, not queue order.
- **Commands from the host** go through `src/core/command_framer`, which splits lines into tokens
  exactly as HCR v7 splits its serial input. That was checked against the original running in an
  emulator, on 446 cases (`test/test_framer`). Each token goes to HCR's own token processor from
  the main loop, the same context HCR's ports use.
- **Replies:** the hook on HCR's reply sender copies each reply, framed as on a serial port
  (`<` text `>` CR LF), for the host. It then runs the four instructions it displaced and carries
  on in HCR. HCR sends every reply to all its enabled ports, so a query on any port is answered
  on CAN as well.

### Code

| Path | What |
|---|---|
| `src/core/` | The logic, plain C++ tested natively (`pio test -e native`): framer, reply tee, bridge port glue, bus timing, FlexCAN buffer packing, settings, frame rings, health. |
| `src/hw/` | The Teensy side: the FLEXCAN3 driver, the hook trampoline (`hooks.S`), the blob header and default settings (`header.c`), the linker script and the HCR interface (`hcr.h`). |
| `src/main.cpp` | Wires them together; `vcan_main()`. |
| `scripts/firmware/` | `patch_hcr.py` (the patcher), `hcr_image.py` (hex and image helpers), `profiles/`, `hcr_profile.py` (the build's PlatformIO script), `hcr_framing_golden.py` and `check_patched.py` (local checks against HCR's hex), and `test_patch_hcr.py`. |
| `test/` | `test_core`, `test_framer` (against `hcr7_framing_golden.h`), `test_bridge` (the node end to end with a host on a simulated bus). |

The wrapper builds without the Teensy core, because HCR's copy is already in flash. HCR's
functions are called by address through pointers (`src/hw/hcr.h`), since they're in ITCM, out of
a `bl`'s reach from flash. The patcher reads a header at the start of the wrapper's binary
(`src/core/blob_header.h`), not the ELF.

## Checks

CI runs the native tests, the patcher's tests (on a synthetic image) and the wrapper build. Two
more checks need HCR's hex and the `unicorn` package (`python3 -m pip install unicorn`), so they run
locally. Run them after any change to the wrapper's start-up, the hooks, the driver's
initialization or a profile:

```bash
# The framer's golden data is still what the original does (and regenerates it without --check).
python3 scripts/firmware/hcr_framing_golden.py hcr/R2D2Vocalizer7.hex --check

# The patched image in an emulator: main() hook, RAM set-up, CAN configuration, first NodeStatus,
# and the reply hook returning to HCR with its registers, flags and stack intact.
HCR_HEX=hcr/R2D2Vocalizer7.hex pio run -e vocalizer
python3 scripts/firmware/check_patched.py .pio/build/vocalizer/VocalizerCAN-hcr7.hex
```

## A new HCR release

The addresses move with every HCR build (`setup()` alone moved about 16 KB between v5 and v7), so
each release needs its own profile. The decomp repository's Ghidra pipeline finds them:

1. Read the new image's layout from its boot header and `ResetHandler` literals: where ITCM code
   and initialized data load from, and their sizes. Run Ghidra with that layout.
2. Find `main()` (calls `setup()`, then loops on `loop()` and `yield()`), the token processor
   (called once per token from each port block in `loop()`), and the reply sender (wraps its
   `std::string` in `<` and `>` and writes it to each enabled port). Then find `_sbrk`'s limit
   (the literal `0x20280000`) and `systick_millis_count` (read by `micros()`).
3. Copy `profiles/hcr7.json` to the new name and fill it in. The reply hook's first 8 bytes must be
   instructions that don't read the PC or branch: the build and the patcher refuse them otherwise.
   If they do, pick another hook point.
4. Point `hcr_framing_golden.py` at the new build, rerun it and compare. A difference means the
   framing changed and `command_framer` needs to follow.
5. Build with `custom_hcr_profile` set to the new name, patch, run `check_patched.py`, then test
   on the bench.

## Bench checklist

None of this has run on a Teensy yet. To check on the first board:

- [ ] The patched image boots and HCR behaves as before: banner on USB, sounds, `Config.txt`
      read, Serial1 commands.
- [ ] The vocalizer appears on the bus as node 50 (`com.punderworks.vocalizercan`) with health OK,
      and Amidala's bus view shows it.
- [ ] `hcrlink=2`, `hcrbridge=vocalizer`: Amidala's HCR commands play sounds, and the WAV list
      (`QL`) comes back over CAN.
- [ ] A query on Serial1 is also answered on CAN, and CAN commands don't disturb Serial1.
- [ ] No lost frames or audio glitches with sound playing while the bus is busy. Watch NodeStatus
      for gaps, and for the vocalizer dropping off Amidala's table during long vocalizations.
- [ ] With Amidala unplugged: the vocalizer keeps working, goes error-passive (a NodeStatus
      warning) and recovers when the bus returns.
- [ ] Long run (over 72 minutes, past the `micros()` wrap) with CAN traffic.
