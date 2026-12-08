# SPICE checks

ngspice through KiCad's bundled `libngspice` (no CLI needed). `ngspice_harness.py` and `spice_lib.py`
are copied from the `pcb-design` skill so these run without it installed.

```sh
python3 scripts/spice/ngspice_harness.py --selftest   # proves the library and harness work
python3 scripts/spice/line_filter.py                   # exit 1 on any failing check
python3 scripts/spice/level_shift.py                   # exit 1 on any failing corner
```

Results and their context are in [PCB/README.md](../../PCB/README.md#simulations-2026-11-16).

## line_filter.py: DRV632 line-driver stage

One channel: SGTL5000 LINEOUT (VAG-biased, 320 Ω) → C_IN 2.2 µF → R1 15 kΩ → node X; R2 30 kΩ
X → OUT, R3 43 kΩ X → −IN, C2 180 pF X → GND, C1 22 pF −IN → OUT, +IN to GND. Loads 600 Ω and
10 kΩ. Checks: gain −2 at 1 kHz, within 1 dB from 20 Hz to 20 kHz, and which Teensy Audio
`lineOutLevel()` settings reach the output clamp.

Not modelled: the DRV632's real open-loop response (a single-pole 100 dB / 10 MHz op-amp stands
in), its charge pump, cable capacitance, and capacitor tolerance.

## level_shift.py: Serial1/Serial3 BSS138 shifters

TX (Teensy push-pull → connector) and RX (device push-pull → Teensy) at 115200 baud, VIO 3.2 /
4.2 / 5.25 V, BSS138 Vgs(th) 0.8 and 1.5 V with worst-case RDS(on), 200 pF of cable and device
on the connector. Checks: low level, rise to VIH within a quarter bit, and the Teensy pin never
above 3.3 V + 0.3 V.

Not modelled: the i.MX RT1062's real thresholds (0.3/0.7 × VDD assumed), driver strengths (50 Ω
assumed), cable inductance.

## Keeping it in sync

The netlists mirror `PCB/stackup/board.kdl` by hand. Update the values at the top of each
script whenever the line-driver or level-shifter parts change.
