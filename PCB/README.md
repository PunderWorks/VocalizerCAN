# Vocalizer CAN hardware

The electrical design is Stackup KDL in [`stackup/`](stackup/) (`board.kdl`, plus local parts in
`parts.kdl`). The KiCad board `VocalizerShield.kicad_pcb` (the project's working name; the
board is Vocalizer CAN) is synced from it through `VocalizerShield.stackup_sch`; its design rules
and net classes come from DroidCANBridge.
Manufacturer datasheets are in [`datasheets/`](datasheets/), with their source URLs and hashes in
`datasheets/manifest.json`. Photos of the original shield are in [`reference/`](reference/) until
the design no longer needs them. Simulations are in [`../scripts/spice/`](../scripts/spice/).

```sh
stackup check PCB/stackup/board.kdl --locked     # check the design
python3 scripts/spice/line_filter.py             # line-driver gain and response
python3 scripts/spice/level_shift.py             # serial level shifters
```

After changing the KDL, use **Sync PCB from stackup** in KiCad's PCB editor, or sync headless with
the board closed:

```sh
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 \
  <stackup checkout>/kicad-plugin/sync_headless.py PCB/VocalizerShield.kicad_pcb
```

Commit the synced PCB with the KDL. CI fails if syncing would change the committed PCB. The sync
copies library 3D models into `stackup.3dshapes/` (git-ignored; every sync recreates it).

Status (2026-12-31): V1.0 made and assembled; design checked (73 parts, 46 nets; 0 errors, 0
warnings, 0 notes); 80 x 47.25 mm outline, all parts placed (rearranged by hand from
`scripts/pcb/place.py`'s first pass), four layers with GND and +3V3 planes; routed, DRC clean (all
severities, zones refilled: 0 violations, 0 unconnected); PCB sync clean. Fab files generated. Of
the 73 parts, 52 are SMD for the assembler, 12 are through-hole and hand-soldered, 5 are loose
(shunts, Teensy headers) and 4 are mounting holes.

**Fab files** are in [`production/`](production/): Gerbers + job file (4 layers, 1.6 mm, ENIG) and
PTH/NPTH drills with maps in `production/gerbers/`; the full purchasing BOM (`stackup bom`,
`VocalizerShield-bom.csv`), the SMT-only assembly BOM (`VocalizerShield-bom-smt.csv`, omitting all
`Hand`/`DNP` parts and mounting holes for assemblers like PCBWay), and the placement file
(`VocalizerShield-pos.csv`) in `production/bom/`. The placement file and SMT BOM list only the 52
assembler-placed SMD parts, all on the top: every `hand=#true` footprint is marked *Exclude from
position files*, so the through-hole and loose parts (the full BOM's DNP column) stay out. JLCPCB
matches the BOM on its LCSC column. `bom_check.py --fab jlc` flags only the mounting holes (no part)
and J4's package (its LCSC number, C668605, names one part).
Regenerate after any board change. **Refill and save the pours first**, because the exporters plot
the fills stored in the board file:

```sh
K=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli; B=PCB/VocalizerShield.kicad_pcb
$K pcb drc --refill-zones --save-board --severity-all -o /tmp/drc.rpt $B   # refill, save, and check
$K pcb export gerbers --board-plot-params -o PCB/production/gerbers/ $B
$K pcb export drill --excellon-separate-th --generate-map --map-format gerberx2 -o PCB/production/gerbers/ $B
$K pcb export pos --format csv --units mm --side both -o PCB/production/bom/VocalizerShield-pos.csv $B
stackup bom PCB/stackup/board.kdl --locked -o PCB/production/bom/VocalizerShield-bom.csv
python3 -c 'import csv; r=list(csv.DictReader(open("PCB/production/bom/VocalizerShield-bom.csv"))); f=[k for k in r[0] if k not in ("Hand","DNP")]; o=open("PCB/production/bom/VocalizerShield-bom-smt.csv","w",newline=""); o.write(",".join(f)+"\n"); w=csv.DictWriter(o,f,quoting=csv.QUOTE_ALL,lineterminator="\n"); [w.writerow({k:x[k] for k in f}) for x in r if x["Hand"]!="Yes" and x["DNP"]!="Yes" and x["Value"]!="MountingHole"]'
```

Order from a tagged commit (`vocalizer-can-rev1`) so the order traces back to its source.

## Layout

80 x 47.25 mm, four layers, four M3 holes. The first placement came from `scripts/pcb/place.py`;
the board has since been rearranged by hand, so the board file is the source of truth and
`place.py` must not be rerun. The bottom edge is set by the WAGO (body 2.45 mm inside the edge,
levers overhanging, as on DroidCANBridge) and the jack (body front on the edge, 2 mm barrel
overhanging). Three holes are in corners; the bottom-left one sits between
the shifters and the WAGO (x = 25.5 mm), because J_SER3 fills that corner.

| Where | What | Why |
|---|---|---|
| Top edge | Teensy 4.1 sockets, USB end left, SD card end right | Both ends stay reachable; USB plug and SD card clear everything below. |
| Under the Teensy, left | Codec (U1), its decoupling, AP7313, FB_CODEC, MCLK resistor, I2C pull-ups | Beside its I2S pins (B 4/6/7 = MCLK/BCLK/LRCLK, A 9/10 = TX/RX) and I2C (B 8/9). |
| Under the Teensy, middle | DRV632 (U3) and both filter networks, charge-pump caps along its bottom, FB_LINE | Line outs run left to right from the codec, away from the clocks coming down from socket B. |
| Bottom edge, centre | 3.5 mm jack (J4) under the DRV632, line-out header (J5) beside it | Short output runs, down through spare socket-A pins 9-12. |
| Below the lower socket row, middle | I2C header (J13) | |
| Left edge | WAGO (J3) with D1/C1, then Serial1 (J9) and Serial3 (J11) with their VIO jumpers and BSS138 shifters | Short VIN run to socket B pad 1; the two serial ports side by side. |
| Right | TCAN334G (U4) with the TERM jumper (J8) and resistor (R11) beside it; CAN OUT (J7) and CAN IN (J6) stacked at the right, pins aligned, with F1 (CAN_GND PTC) between them | The 5-pin switch header's removal freed the space. |

Parts under the Teensy are all ≤ 1.3 mm tall; the sockets leave about 8.5 mm. The jack's
footprint origin is its body front face, placed on the bottom edge, so only the barrel overhangs.
The WAGO's levers overhang the bottom edge as on DroidCANBridge.

Silkscreen (`scripts/pcb/silkscreen.py`, DroidCANBridge's convention, JLCPCB's 1.0 mm / 0.15 mm
minimums): reference designators are hidden (they stay on the Fab layer for assembly drawings).
The top labels every connector and its pins (serial G/RX/TX, I2C G/3V3/SDA/SCL,
line L/G/R, CAN G/L/H, with the two CAN connectors named CAN IN and CAN OUT), both level jumpers (3V3 and 5V ends), TERM, the WAGO poles (+5V IN, GND),
and the Teensy's orientation (USB, TEENSY 4.1). The back carries the PunderWorks logo,
"VocalizerCAN V1.0" (the board's name), and an 11 mm QR code linking to the repo
(https://github.com/PunderWorks/VocalizerCAN), between the socket rows: the one clear spot that
size. It is error correction L, 29 x 29 modules of about 0.38 mm, checked by decoding a render of
the back.

Routing notes: VIN runs from D1 up the left side, past socket A's GND pad, to socket B pad 1.
Serial3 (B 12/13) and the mute line (B 23) start on the top row and have to cross under the
Teensy or go round its right end; the open middle of the board is the corridor for them and for
I2C to J13.

Four layers, 1.6 mm, JLCPCB's standard build (JLC04161H-7628 as remembered: 1 oz outer, 0.5 oz
inner, 0.2104 mm 7628 prepreg, 1.065 mm core; confirm on the order page):

| Layer | Use |
|---|---|
| F.Cu | Parts and signals, GND pour |
| In1.Cu (`GND`) | Solid GND plane |
| In2.Cu (`PWR`) | +3V3 plane (the Teensy's 3.3 V: codec bead, line-driver bead, AP7313, TCAN334G, shifters, pull-ups, I2C header) |
| B.Cu | Signals, GND pour |

Pours are scripted in `scripts/pcb/pours.py` (DroidCANBridge's settings: 0.3 mm clearance, which
also meets JLCPCB's 0.3 mm inner-layer PTH-to-copper rule; 0.25 mm minimum width outside, 0.2 mm
on the inner planes; thermal reliefs; islands removed). The inner planes' 0.2 mm keeps the 0.24 mm
of plane between neighbouring Teensy socket pads (1.7 mm at 2.54 mm pitch): at 0.25 mm the fill
dropped it, slotting both planes along each socket row (60.7 x 3.7 mm) under the I2C, line-out and
Serial3 traces that cross the rows. Through-hole GND and +3V3 pads already land on their planes; every SMD GND and
+3V3 pad needs a via beside it, added while routing. Keep In1.Cu unbroken (no traces on it), route
the codec and DRV632 on F.Cu over it, and refill zones (`B`) after routing. VIN (about 0.25 A),
+3V3_CODEC, +3V3_LINE and +1V8_VDDD are traces.

## Requirements

Starting points: the original shield (`T4VOC-310 R30C`, parts listed in
[`reference/README.md`](reference/README.md)).

| Area | Requirement |
|---|---|
| Host | Teensy 4.1, socketed. The audio codec is on this board (no separate Audio Shield). |
| Size / outline | Our own layout; it does not have to match the original's outline or holes. |
| Assembly | SMD parts machine-assembled (assembler not fixed; JLCPCB is one option). Connectors, headers and the Teensy sockets are through-hole, hand-soldered. |
| Power | 5 V in on one WAGO 2601-1102 lever terminal (no passthrough), through a Schottky diode into the Teensy's VIN. The Teensy needs no modification. |
| Audio codec | SGTL5000 on I2S1 (MCLK 23, BCLK 21, LRCLK 20, TX 7, RX 8) and I2C `Wire` (18/19), as on the Teensy Audio Shield. Line out only: no line in, headphones, mic, optical out or flash. |
| Line out | SGTL5000 line out → DRV632 line driver (ground-referenced, up to 2 Vrms) → 3.5 mm stereo jack (main) and a JST-XH header (secondary). |
| Serial | Serial1 (RX 0, TX 1) and Serial3 (RX 15, TX 14) on adjacent connectors, each with its own 3.3 V / 5 V logic-level jumper. Teensy pins are not 5 V tolerant, so both directions are level-shifted. |
| I2C | `Wire` (18/19) on a header at 3.3 V, the same bus as the codec, as on the original. |
| CAN | The PunderWorks CAN bus standard (below) on CAN3 (CRX3 pin 30, CTX3 pin 31; PJRC pinout card). |
| Indicators | None on this board: the Teensy's own pin-13 LED shows speaking. No reset button (SW1 on the original). |

## CAN bus standard

Every PunderWorks CAN board follows the reference design, **DroidPowerSense v1** (the only one in
production); boards not yet made are updated in place without a version bump. The reference sets
the protocol, connector, pinout and circuit; its parts are a guideline, not a bill of materials.
Other boards (most of them far lower power) may use different parts with equal or better ratings.

- **Protocol:** classic CAN 2.0 for now (classic frame format with FD mode off, not just a matching
  data rate; payloads up to 8 bytes). One bit rate on the bus, set by the motor controllers; sample
  point about 87.5 % on every node. The hardware stays FD-capable, so moving to FD later is
  firmware and segmenting only.
- **Connector:** two 3-pin JST-XH per board (daisy-chain in and out), pin 1 CAN_GND, 2 CANL,
  3 CANH, printed on the silkscreen (G, L, H). The CAN_GND wire is optional for the builder, but
  the pin is always on the board. No power on the CAN connector: boards are powered separately.
- **Circuit:** TI TCAN334GDR (LCSC C189939), STB/SHDN on their internal pull-downs (normal mode).
  CAN_GND runs straight from connector 1 to connector 2 and reaches board GND through a PTC
  resettable fuse, so it can never carry a load's return current. The standard doesn't name the
  PTC: each board picks a stocked one with Vmax above its highest voltage, Imax above the current
  that could flow through the pin if the board's own ground came off (its load, bounded by its
  upstream fuse), Ihold well above the ~1 mA reference current and well below the JST-XH contact's
  3 A. This board uses a Bourns MF-NSMF020X-2 (1206), as DroidCANBridge does (see Decisions).
  120 Ω termination on a 2-pin jumper (silkscreen TERM), fitted only at the two ends of the bus,
  with a Würth 60900213421 shunt.

## Circuit

| Block | Parts | Notes |
|---|---|---|
| Teensy | J_TEENSY_A, J_TEENSY_B (1x24 sockets) | Two separate sockets 15.24 mm apart; each pin carries the Teensy's name (`D30`, `VIN`, `P3V3`). |
| Power in | J_PWR (WAGO 2601-1102), D_IN (SS14), C_VIN | D_IN is reverse-polarity protection and stops USB feeding the droid's 5 V bus. |
| Codec | codec (SGTL5000XNLA3R2, QFN-20), FB_CODEC, U_VDDD (AP7313-18), R_MCLK, R_SDA/R_SCL | The Audio Shield Rev D2 circuit: VDDA/VDDIO from the Teensy's 3.3 V through a 600 Ω bead, VDDD at 1.8 V from an AP7313, 100 Ω on MCLK, 2.2 kΩ I2C pull-ups. |
| Line driver | U_LINE (DRV632), FB_LINE, C_INL/R, R1-R3_L/R, C1-C2_L/R, R_MUTE | Per channel, TI's inverting multiple-feedback filter: gain −2, flat 20 Hz-20 kHz. Own ferrite-filtered 3.3 V. |
| Line out | J_LINE (PJ-327A SMD jack, as on the original: tip L, ring R), J_LINE_HDR (JST-XH 3: L, GND, R) | The jack's tip switch (pin 5) is unused. |
| CAN | U_CAN (TCAN334G), J_CAN1/J_CAN2 (JST-XH 3: CAN_GND, CANL, CANH), F_CAN_GND (Bourns MF-NSMF020X-2, 1206), R_TERM + J_TERM | STB/SHDN on internal pull-downs (normal mode). CAN_GND runs J_CAN1.1 to J_CAN2.1 and reaches GND only through F_CAN_GND. Fit the TERM shunt at the ends of the bus. |
| Serial | J_SER1/J_SER3 (JST-XH 3: GND, RX in, TX out), J_VIO1/J_VIO3, Q_TX1/Q_RX1/Q_TX3/Q_RX3 (BSS138) | 10 kΩ to 3.3 V on the Teensy side, 4.7 kΩ to the chosen level on the connector side. |
| I2C | J_I2C (JST-XH 4: GND, 3.3V, SDA, SCL; Qwiic order) | |
| Loose parts | SH_VIO1, SH_VIO3, SH_TERM (Würth 60900213421 2.54 mm jumper shunts); HDR_TEENSY_A/B (XFCN PZ254V-11-40P 1x40 male headers) | BOM-only, `hand=#true`: in the purchasing BOM, DNP for the assembler, no pads (outline-only footprints on F.Fab). Fit a shunt on J_VIO1 and J_VIO3 (without one, that port's TX has no pull-up and never goes high) and on J_TERM at the bus ends. Cut each header to 24 pins and solder it to the Teensy; skip them for a Teensy bought with pins. Standard 0.025 in square-post headers mate with the SSW sockets (Samtec lists TSW as SSW's mate). |

Jumpers: **J_VIO1 / J_VIO3** shunt on 1-2 = 3.3 V, 2-3 = 5 V (VIN). A shunt must be fitted: without
one the port's connector lines have no pull-up. **J_TERM** shunt fitted = 120 Ω terminator in.

## DC bias and budgets

Supply limits: VIN 3.6-5.5 V and 3.3 V out ≤ 250 mA (PJRC Teensy 4.1 pinout card and product
page); 5 V in assumed 4.75-5.25 V.

| Node | Range | Notes |
|---|---|---|
| VIN | 4.2-5.25 V | 5 V in less D_IN (≤ 0.55 V at 1 A, MDD SS14; ≈ 0.25 A here), or USB VBUS. Above the Teensy's 3.6 V minimum. |
| +3V3 (Teensy) | 3.3 V | Tolerance not stated by PJRC; 3 % assumed. |
| +3V3_CODEC, +3V3_LINE | 3.3 V less a few mV | Through BLM18KG601 beads. |
| +1V8_VDDD | 1.8 V | AP7313-18; inside VDDD's 1.1-2.0 V (SGTL5000 Table 3). |
| SER*_VIO | 3.3 V or 4.2-5.25 V | Jumper. At 4.2 V, a 5 V CMOS input's VIH (0.7 × 5 V = 3.5 V) is still met. |
| LINE_MUTE_N | 0 V until firmware sets pin 34 high | VIL ≤ 40 %, VIH ≥ 60 % of VDD (DRV632 7.3). |

Teensy 3.3 V load (worst case): TCAN334G 70 mA (library figure; TI gives 60 mA dominant, high bus
load), DRV632 25 mA + about 10 mA into a 600 Ω load, SGTL5000 VDDA/VDDIO 20 mA (estimate: the
datasheet has no supply-current table), VDDD 11 mA, pull-ups about 7 mA: **about 145 mA of 250
mA**. VIN load: the Teensy's own ~100 mA (PJRC, at 600 MHz) plus that, about 250 mA; D_IN
dissipates about 0.1 W.

## Line-out level

| Firmware setting | Codec line out (Teensy Audio library, measured) | Jack output | vs the original |
|---|---|---|---|
| Default (`codec.enable()` writes level 29) | 1.29 Vpp, 0.46 Vrms | 0.89 Vrms | +5.8 dB |
| `codec.lineOutLevel(15)` | 2.83 Vpp | 1.96 Vrms, clean | +12.6 dB |
| `codec.lineOutLevel(13)` (the library's maximum) | 3.16 Vpp | clips at about 2.16 Vrms | |

The original shield drives its jack straight from the codec, so it plays at 0.46 Vrms with the
default setting. With this board, the existing firmware is about 12 dB louder with no change.
Don't go to 13: the DRV632's output (VOH 3.1 V, VOL −3.0 V) clips first.

## Simulations (2026-11-16)

`scripts/spice/line_filter.py`: one channel of the line driver, with the DRV632 modelled as a
single-pole op-amp (100 dB, 10 MHz: an assumption) clamped at its datasheet swing.

| Check | Result |
|---|---|
| Gain at 1 kHz, 600 Ω and 10 kΩ loads | 1.958 V/V (5.84 dB; −2 less the codec's 320 Ω source) |
| 20 Hz / 20 kHz vs 1 kHz | −0.23 dB / −0.15 dB |
| 48 kHz | −1.42 dB (corner about 70 kHz) |
| lineOutLevel 15 / 29 full scale | 1.96 / 0.89 Vrms, no clipping |

`scripts/spice/level_shift.py`: the BSS138 shifters at 115200 baud, VIO 3.2 / 4.2 / 5.25 V,
Vgs(th) 0.8 and 1.5 V, worst-case RDS(on), 200 pF on the connector. All 12 corners pass: lows
≤ 0.083 V, edges cross their thresholds within 0.56 µs (limit a quarter bit, 2.17 µs), and the
Teensy pin never goes above 3.30 V.

## Decisions

- **Keep the SGTL5000 and add a DRV632 rather than switch to a PCM5102A DAC** (2026-11-16): leaves
  the codec, and so the firmware's audio setup, untouched.
- **Dropped from the original:** line in, headphones, mic input, optical out, the flash footprint,
  RS-485 and the 16x3 level-shifted `S 5V G` header (not needed for our build).
- **Filter C1 is 22 pF, not TI's 47 pF.** TI's example values (10.2.2.2) have a Q of 0.44 and are
  −1.9 dB at 20 kHz; 22 pF gives Q ≈ 0.65 and −0.15 dB, with the corner near 70 kHz.
- **The DRV632 is muted until firmware sets pin 34 high.** The HCR vocalizer firmware drives pin 34
  high once start-up is complete, so the codec's power-up never reaches the output. A firmware that
  never sets pin 34 gets no sound; R_MUTE (10 kΩ, strong enough to beat the i.MX RT pad keeper) is
  the part to change if that's ever wanted.
- **Power through a diode into VIN, not by cutting the Teensy's VIN-VUSB pads.** PJRC's pinout
  card says to cut them when using external power. With them joined, USB powers the whole board
  when 5 V in is the lower source, and D_IN stops USB from back-feeding the droid's 5 V bus. The
  remaining limit: if 5 V in less D_IN's drop is above the computer's VBUS (a 5.25 V supply
  against a 4.75 V port, say), the terminal pushes current into the computer's VBUS. Anyone who
  often has USB plugged in while the droid is powered should cut the pads.
- **Serial levels: two BSS138 per port**, because Teensy pins are not 5 V tolerant (open-drain TX
  with a pull-up to 5 V, as DroidCANBridge does with its STM32's FT pins, isn't allowed here).
- **The jack is the original shield's slim SMD PJ-327A** (SHOU HAN PJ-327A 5JJ, LCSC C668605),
  replacing the through-hole SJ1-3523N, which was twice as wide (12 mm vs 6 mm). Footprint and 3D
  model are project files drawn from SHOU HAN's drawing (`datasheets/PJ-327A.pdf`, p. 1):
  `libraries/VocalizerShield.pretty/Jack_3.5mm_SHOUHAN_PJ-327A_SMD` (five 2 × 3 mm pads, two
  Ø1 mm locating holes) and `libraries/3dmodels/PJ-327A.wrl` (a simplified body, barrel, tabs and
  clip; LCSC has no model). Pins, read from the drawing's schematic and side view: 1 and 2 sleeve,
  3 ring, 4 tip, 5 tip switch (unused). It is SMD, so it is machine-assembled with the rest.
- **Codec pins 14/15:** PJRC's Audio Shield schematic labels pin 14 BCLK and 15 LRCLK; the
  SGTL5000 datasheet (Figure 3, Table 1) has 14 I2S_LRCLK and 15 I2S_SCLK. The board follows the
  datasheet and is wired by signal name.
- **VAG cap 0.1 µF** (the datasheet's typical application) rather than the Audio Shield's 0.15 µF.
- **SGTL5000 supply is tight** (checked 2026-11-17): the 32-QFN XNAA3 is obsolete; this board uses
  the 20-QFN XNLA3. SGTL5000XNLA3R2 (reel): 901 at LCSC, 960 at JLCPCB (C2651833, Extended), 31 at
  Mouser; SGTL5000XNLA3 (tray): 10,335 at DigiKey; Mouser's next delivery is 2027-11-29. About
  $8-9 each. Fine for small runs.
- **The jack overhangs the bottom edge by 2.25 mm and is machine-placed.** Accepted (2026-11-17):
  the overhang is the design (the jack's mouth at the edge), and JLCPCB's edge-rail handling is left
  to the order.
- **The codec's ground is one via.** The 20-QFN SGTL5000 has no ground pin (AGND is on the 32-QFN
  only, Table 1); its exposed pad is its ground, and one 0.6/0.3 via at the pad's centre, between
  the four paste windows, ties it to In1.Cu 0.21 mm below. That is ample for the codec's current; a
  second via would sit under paste. Accepted (pre-fab audit, 2026-11-17).
- **Jack ground vias.** The jack's sleeve pads (J4.1, J4.2) return both line outputs; each has a
  0.8/0.4 GND via 0.3 mm off its outer edge, with a 0.5 mm track to the pad, rather than reaching
  the plane through the pour (the nearest plane tie was J5.2, about 8 mm away).
- **DRV632 capacitors at 3.3-3.5 mm.** TI asks for the VDD and PVSS capacitors "as close as
  possible" (DRV632 12.1, Figure 15); C10 (VDD) and C13 (VSS) sit 3.3 and 3.5 mm from their pins,
  each with its own GND via. Accepted for a part switching at audio-board speeds.
- **MCLK's 100 Ω (R1) is by the codec**, not the Teensy: the run is about 24 mm, far shorter than
  matters for the Teensy's edges, so its position doesn't.
- **No fiducials.** Not needed for a small JLCPCB run; add them if an assembler asks.
- **ENIG finish** (set in the board's stackup) for the 0.4 mm-pitch QFN's flat pads. HASL also works
  if cost matters; choose on the order page.
- **F_CAN_GND is a Bourns MF-NSMF020X-2 (1206), sized for this board** (2026-11-18): the CAN
  standard now leaves the PTC to each board, sized to the board rather than the bus. It replaces
  the TECHFUSE mSMD014 (1812, 60 V / 100 A), which matched DroidPowerSense's battery-rail
  MF-MSMF014/60X-2. This board sees at most 5.25 V and has no power passthrough, so if its GND
  came off with a CAN cable connected, the return current through F_CAN_GND is its own load,
  about 0.25 A (DC bias), and at most whatever the droid's 5 V supply and its fuse allow. The
  MF-NSMF020X-2 has Vmax 30 V, Imax 60 A, Ihold 0.20 A / Itrip 0.40 A at 23 °C, Ihold 0.10 A at
  85 °C, R 0.60-3.3 ohm (`datasheets/MF-NSMF.pdf`, pp. 1, 3), so at the ~1 mA reference current
  it drops under 4 mV. At 0.25 A it may not trip (between Ihold and Itrip); that current is
  far below the 3 A JST-XH contact, and the PTC dissipates at most ~0.2 W (3.3 ohm). A larger
  fault trips it (max 0.6 s at 1.0 A). It is the part DroidCANBridge uses, so the two 5 V
  boards share a BOM line, and it is stocked everywhere (Sourcing). The footprint is
  DroidCANBridge's, from the datasheet's Style 2 land pattern (1.0 x 1.6 mm pads, 2.0 mm gap,
  p. 8). F1 moved 0.89 mm left so pad 1 lands on the existing CAN_GND traces; pad 2 sits in the
  GND pour.
- **Switch-input header removed** (2026-11-17): the 5-pin J_SW (pins 3-6) wasn't needed; those
  pins are now spares. Its GND pad had stitched the B.Cu pour between the LINE_L and LINE_R traces,
  so a GND via now sits where it was (without it, DRC reports a starved thermal on J5.2).
- **Accepted finding:** `stackup bom` reports the four mounting holes (H1-H4) without an MPN; they
  are drill only, as on DroidCANBridge.

## Sourcing (checked 2026-11-17)

Parts with a single source or thin stock somewhere. The SMD parts come from JLCPCB's stock when it
assembles, so that column is the one that matters for an order; recheck every line on the day.

| Part | Stock | Second source |
|---|---|---|
| SGTL5000XNLA3R2 | see Decisions | none (single-source NXP part) |
| DRV632PWR | JLCPCB 1,306 (C88714, Extended), LCSC 1,295, DigiKey 4,057, Mouser 136 | none (TI only) |
| TCAN334GDR | JLCPCB 779 (C189939, Extended), LCSC 708, DigiKey 7,278, Mouser 103 (5,000 due 2026-11-27) | |
| AP7313-18SAG-7 | JLCPCB 1,425 (C460373, Extended), LCSC 1,425, DigiKey 10,490, Mouser 6,802 | any 1.8 V SOT-23 LDO with the same IN 1 / OUT 2 / GND 3 pinout, checked against its datasheet |
| PJ-327A 5JJ (jack) | JLCPCB 10,434 (C668605, Extended), LCSC 10,180; not at Mouser or DigiKey | XKB PJ-327A0-SMT (C381135, JLCPCB 1,638): its drawing not yet checked against this footprint |
| CC0603JRNPO9BN181 (YAGEO 180 pF ±5 % NP0 50 V 0603: C16, C19) | JLCPCB 304,845 (C107041, Extended), LCSC 278,000, DigiKey 26,774, Mouser 649 | Samsung CL10C181JB8NNNC (JLCPCB 5,774, C17096), the part this board first used; replaced 2026-11-17 for stock. Checked against YAGEO's datasheet (`datasheets/YAGEO-CC0603-NP0.pdf`, V.21, 2025-03-14): p. 2 decodes CC/0603/J/R/NPO/9/BN/181 as 0603, ±5 %, 7-inch paper reel, NP0, 50 V, 180 pF; Table 5 (p. 7) lists 180 pF in 0603 at 50 V, 0.8 mm thick |
| SSW-124-01-T-S (Teensy sockets, hand) | DigiKey 1,466, Mouser 760 | Sullins PPTC241LFBN-RC (DigiKey 19,682) |
| WAGO 2601-1102 (hand) | DigiKey 8,544, JLCPCB 7,982 (C7509568); Mouser on order (2,786 due 2026-12-11) | |
| PZ254V-11-40P (Teensy headers, hand) | LCSC/JLCPCB 6,991 (C2895846) | any 2.54 mm male header with 0.64 mm square posts, e.g. Samtec TSW-124-07-T-S |
| Würth 60900213421 (shunts, hand) | Mouser 266,101, DigiKey 110,591, JLCPCB 1,135 (C6823945, Extended) | any 2.54 mm jumper shunt, e.g. BOOMELE C5305 (LCSC 722,302) |
| Bourns MF-NSMF020X-2 (F_CAN_GND, SMD; checked 2026-11-18) | JLCPCB 10,208 (C210358, Extended), LCSC 9,850, DigiKey 28,416, Mouser 11,420 | Littelfuse 1206L020YR (JLCPCB 27,033, C207035; DigiKey 61,157, Mouser 10,723): ratings and land pattern not yet checked against its datasheet |

## Bench checklist

- [ ] Fit the shunts: J_VIO1 and J_VIO3 at the droid's logic level (1-2 = 3.3 V, 2-3 = 5 V), J_TERM
      only if this board is at an end of the CAN bus.
- [ ] Before fitting the Teensy: 5 V on a current-limited supply; nothing on +3V3 (the Teensy makes
      it); reverse the supply briefly: no current.
- [ ] Teensy fitted, no firmware: VIN about 4.6 V; +3V3, +3V3_CODEC, +3V3_LINE at 3.3 V; +1V8_VDDD
      at 1.8 V; total current about 100-150 mA.
- [ ] LINE_MUTE_N low at reset, high once the vocalizer finishes starting up. Listen for a pop at power-up
      and at unmute.
- [ ] Line out: 1 kHz full-scale tone, default firmware: about 0.89 Vrms at the jack; with
      `lineOutLevel(15)`: about 1.96 Vrms, no clipping on a scope. Both channels, tip = left.
- [ ] Jack pins: with a plug inserted, continuity from the plug's tip to pad 4 (LINE_L), ring to
      pad 3 (LINE_R), sleeve to pads 1 and 2 (GND). The pin reading comes from the drawing.
- [ ] Line out into a 600 Ω load and into a real droid amplifier: no oscillation on a scope (a
      long cable is a capacitive load the simulation didn't include).
- [ ] Serial1 and Serial3 at 115200 baud with a 5 V and a 3.3 V device, each jumper position.
- [ ] I2C: a master on J_I2C sends commands to the vocalizer's DeviceID while the codec runs.
- [ ] Classic CAN 2.0 to another node (e.g. DroidCANBridge) with and without TERM fitted.
- [ ] CAN_GND: J_CAN1.1 to J_CAN2.1 continuity; J_CAN1.1 to GND about 0.65-6 Ω (F_CAN_GND).
- [ ] USB plugged in with 5 V in present: note which source powers the board.
- [ ] Codec enabled: VAG (C9) at about VDDA/2 (about 1.65 V), which shows the codec is powered and
      its exposed pad (its only ground) is soldered.
- [ ] HCR vocalizer firmware: the banner on USB serial, a stimulus over
      Serial1 speaks, and pin 34 goes high after start-up.
- [ ] Scan the QR code on the back: it opens the repo.

Not verified: the SGTL5000's supply current (no datasheet table; budgeted), the i.MX RT1062's
VIL/VIH (taken as 0.3/0.7 × VDD in the shifter simulation), the Teensy 3.3 V tolerance, the
DRV632's open-loop gain and bandwidth (TI doesn't publish them), and pop behaviour at power-up.
