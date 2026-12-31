# Vocalizer CAN

A carrier board for the Teensy 4.1 that runs the Human Cyborg Relations (HCR) R2-D2 vocalizer:
our own take on the existing HCR vocalizer board, keeping the minimal features most commonly used by droid builders, adding CAN bus, and using a slightly different hardware component that increases line output volume.

The assembled V1.0 board:

| Front | Back |
|---|---|
| ![Assembled Vocalizer CAN V1.0, front: blue board with a Teensy 4.1 and microSD card fitted, white JST-XH connectors, orange WAGO power terminal and 3.5 mm jack](PCB/assets/vocalizer-v1-assembled-front.JPG) | ![Assembled Vocalizer CAN V1.0, back: soldered through-hole joints, QR code to this repo, board name and PunderWorks logo](PCB/assets/vocalizer-v1-assembled-back.JPG) |

The KiCad renders:

| Front | Back |
|---|---|
| ![Vocalizer CAN V1, front: Teensy 4.1 sockets, codec and line driver, serial, I2C, power, line-out and CAN connectors](PCB/assets/vocalizer-v1-front.png) | ![Vocalizer CAN V1, back: QR code to this repo, board name and PunderWorks logo](PCB/assets/vocalizer-v1-back.png) |

- **Audio:** the Teensy Audio Shield's SGTL5000 codec, line out only, through a DRV632 line driver
  (2 Vrms, ground-referenced) to a 3.5 mm stereo jack and a JST-XH header
- **CAN:** the PunderWorks CAN bus standard on the Teensy's CAN3 with a TCAN334G (classic CAN 2.0
  for now, FD-capable hardware); two 3-pin JST-XH connectors (G, L, H) and a termination jumper
- **Serial:** Serial1 and Serial3 side by side, each with a 3.3 V / 5 V level jumper
- **I2C:** 3.3 V, Qwiic pin order
- **Power:** 5 V in on a WAGO lever terminal, reverse-polarity protected

Compared with the original board, it drops the headphone and line inputs, mic, optical out,
RS-485, the switch-input header and the 16-channel servo-style header, and runs the codec's line
out through a 2 Vrms line driver: about 12 dB louder in total.

Status: V1.0 boards made and assembled; bench checks not yet recorded. 80 x 47.25 mm, four layers,
routed with a clean DRC (0 violations, 0 unconnected).

Hardware is in [`PCB/`](PCB/) (see [PCB/README.md](PCB/README.md) for requirements, design
decisions, the layout and the bench checklist). The KiCad project files keep the working name
`VocalizerShield.*`.

## Firmware

The HCR vocalizer firmware has no CAN support. The Vocalizer CAN wrapper (in [`src/`](src/)) adds it:
`scripts/firmware/patch_hcr.py` splices it into your copy of HCR's hex, and the vocalizer then
joins the PunderWorks CAN bus as its own node (ID 50). Amidala drives it as it would an HCR behind a
DroidCANBridge, once Amidala accepts node 50 as a bridge. HCR's serial ports, USB and I2C keep working. See [FIRMWARE.md](FIRMWARE.md) for
building, flashing, how it works, and the bench checklist.
