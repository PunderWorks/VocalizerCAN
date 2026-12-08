# Original shield reference

Photos of the existing HCR vocalizer shield, used as the starting point for this design. Silkscreen:
`T4VOC-310 R30C`.

- `teensy-hcr-vocalizer-v3.jpg`: the Teensy side, with a Teensy 4.1 fitted.
- `teensy-hcr-vocalizer-v3-2.jpg`: the other side, Teensy removed (socket strips visible).

The photos are a working reference only: they get deleted once the design no longer needs them.

## What the photos show

Identified from part markings and silkscreen. "Probably" means the marking was not fully legible or
the function is inferred from where the part sits.

| Ref | Part (marking) | Function |
|---|---|---|
| U4 | SGTL5000 (QFN-20, `SG5000X`) | Audio codec, the Teensy Audio Shield's chip, on board |
| U5, L1, C10-C16 | SOT-23-5 regulator, probably; ferrite | Probably the codec's analog supply and filtering |
| R16, R17 | 2.2 kΩ (`222`) | Probably the codec I2C pull-ups, as on the Audio Shield |
| R18, C17, C18, J10 | 2.2 kΩ, caps, 2-pin header | Microphone input and bias |
| P5, J7 | 3.5 mm jack, 3-pin header | Line out |
| P6, J8 | 3.5 mm jack, 3-pin header | Line in |
| P9 | 3.5 mm jack | Headphones |
| TR1 | TOSLINK transmitter, probably | Optical (S/PDIF) out |
| U1 | SOIC-8/WSON-8 footprint, **unpopulated** | Probably the Audio Shield's optional flash chip |
| U2, R3-R6, R8, Z1, J2 | SP3485E (SOIC-8), header `G 5V A B` | RS-485 |
| J3, Q2, Q3, R1, R2, R7, R14 | 2x4 header `TX3 RX3 5V G` / `SDA SCL 3.3 G`; two SOT-23 FETs | Serial3 and I2C; the FETs are probably a BSS138-style I2C level shifter |
| J4, J5 | 3-pin `5V VIO 3V3` jumper; 3-pin `RX TX G` | Serial port with a selectable logic level |
| U7 | TXB0108 (TSSOP-20, `YF08E`) | 8-bit auto-direction level shifter |
| U8 | SN74LVC8T245 (TSSOP-24, `NH245`) | 8-bit dual-supply bus transceiver |
| 16x3 header | `S 5V G` columns | 16 signal/5 V/GND channels through U7 and U8 |
| J1, D3 | Green 2-pin screw terminal `5V GND`; SMA diode | 5 V power in, probably through D3 to the Teensy |
| U3, Q1, P8, R10 | SOT-23-6, SOT-23, unpopulated footprint | Unknown; near the Teensy's USB-host header |
| D1, D2, R11, R13 | LEDs and resistors | Status LEDs (wired to Teensy pins 13 and 34) |
| SW1 | Tactile switch | Unknown |
| — | 4 mounting holes | |
