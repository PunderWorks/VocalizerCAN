#!/usr/bin/env python3
"""SPICE checks for the DRV632 line-driver stage (board.kdl, "DRV632 line driver").

Per channel: SGTL5000 LINEOUT (VAG-biased, 320 ohm output) -> C_IN -> R1 -> node X; R2 from X to
OUT, R3 from X to -IN, C2 from X to GND, C1 from -IN to OUT, +IN to GND. The DRV632's amplifier
is modelled as a single-pole op-amp (an assumption: TI doesn't publish its open-loop gain or
GBW; 100 dB and 10 MHz are used) with the output clamped to VOH 3.1 V / VOL -3.0 V
(SLOS681C 7.5).

    python3 scripts/spice/line_filter.py          # exit 1 on any failing check

Checks: passband gain -2 at 1 kHz; flat (within 1 dB of 1 kHz) from 20 Hz to 20 kHz; and the
largest line-out level that stays under the output clamp.
"""
import math
import sys

from ngspice_harness import NgSpice, report

# ---- Values (keep in sync with board.kdl) ----------------------------------------------------
C_IN, R1, R2, R3, C1, C2 = "2.2u", "15k", "30k", "43k", "22p", "180p"
R_SRC = "320"          # SGTL5000 LINEOUT output impedance (p. 6)
VAG = 1.65             # line-out DC level, VDDIO / 2 (p. 13)
R_LOAD = ("10k", "600")  # DRV632 load range (7.3)

# Teensy Audio library lineOutLevel() settings, volts peak-to-peak at 0 dBFS (from the library's
# documentation; the SGTL5000 datasheet gives 2.53-3.11 Vpp, typ 2.61, at 3.3 V, p. 6).
LINE_OUT_LEVELS = {13: 3.16, 15: 2.83, 29: 1.29}
CLAMP = 3.0            # the lower of |VOH| 3.1 and |VOL| 3.0


def netlist(freq, vpk, rload):
    period = 1 / freq
    tstop = 8 * period if freq >= 100 else 6 * period
    step = period / 400
    return f"""* DRV632 inverting MFB stage
Vs src 0 SIN({VAG} {vpk} {freq})
Rs src lo {R_SRC}
Cin lo drv {C_IN}
R1 drv x {R1}
R2 x out {R2}
R3 x inn {R3}
C2 x 0 {C2}
C1 inn out {C1}
Bgain a 0 V = 1e5 * (0 - v(inn))
Rp a b 1k
Cp b 0 1.59u
Bout out 0 V = max(-{CLAMP}, min(3.1, v(b)))
Rl out 0 {rload}
.ic v(lo)={VAG} v(drv)=0 v(b)=0
.tran {step:.4e} {tstop:.4e} uic
.end
"""


def amplitude(tr, node, periods, freq):
    """Half the peak-to-peak value over the last two periods."""
    t_end = tr.time[-1]
    vals = [v for t, v in zip(tr.time, tr[node]) if t >= t_end - 2 / freq]
    return (max(vals) - min(vals)) / 2


def gain_at(sim, freq, rload, vpk=0.1):
    tr = sim.run(netlist(freq, vpk, rload), ["out", "src"])
    return amplitude(tr, "out", 2, freq) / vpk


def main():
    sim = NgSpice()
    rows = []
    for rload in R_LOAD:
        g1k = gain_at(sim, 1000, rload)
        rows.append((f"gain 1 kHz RL={rload}", abs(g1k - 2) <= 0.06,
                     f"{g1k:.3f} V/V ({20 * math.log10(g1k):.2f} dB; target 2, 6.02 dB)"))
        for f in (20, 20000):
            g = gain_at(sim, f, rload)
            rel = 20 * math.log10(g / g1k)
            rows.append((f"flatness {f} Hz RL={rload}", rel >= -1.0, f"{rel:+.2f} dB vs 1 kHz"))
        g48 = gain_at(sim, 48000, rload)
        rows.append((f"info 48 kHz RL={rload}", True,
                     f"{20 * math.log10(g48 / g1k):+.2f} dB vs 1 kHz (filter corner)"))
    # Full-scale sine at each lineOutLevel: does the output reach the clamp?
    for level, vpp in LINE_OUT_LEVELS.items():
        tr = sim.run(netlist(1000, vpp / 2, "600"), ["out"])
        out = amplitude(tr, "out", 2, 1000)
        clipped = out >= CLAMP - 0.02
        vrms = out / math.sqrt(2)
        ok = not clipped or level == 13
        note = "clips" if clipped else "clean"
        rows.append((f"lineOutLevel {level} ({vpp} Vpp)", ok,
                     f"{2 * out:.2f} Vpp out, {vrms:.2f} Vrms, {note}"
                     + (" (expected: 13 is above the driver's swing)" if level == 13 else "")))
    return report(rows)


if __name__ == "__main__":
    sys.exit(main())
