#!/usr/bin/env python3
"""SPICE checks for the Serial1/Serial3 BSS138 level shifters (board.kdl, "Serial1 and Serial3").

Each line: gate at +3V3; source on the Teensy side with R_LV to +3V3; drain on the connector
with R_HV to the jumper-selected VIO (3.3 V or VIN, 4.2-5.25 V); a cable plus device input on
the drain.

    python3 scripts/spice/level_shift.py          # exit 1 on any failing corner

Scenarios:
  tx   Teensy pin (push-pull) -> connector: low level and rise time at the device.
  rx   device (push-pull) -> Teensy pin: low level, rise time, and the pin never above 3.3 V.
"""
import sys

from ngspice_harness import NgSpice, first_above, report
from spice_lib import corners, nmos, peak, run_matrix

# ---- Values (keep in sync with board.kdl) ----------------------------------------------------
R_LV = "10k"        # R_TX1_LV / R_RX1_LV / ...: source pull-up to +3V3
R_HV = "4.7k"       # R_TX1_HV / R_RX1_HV / ...: drain pull-up to VIO
C_CABLE = "200p"    # cable and device input on the connector side (assumption: ~1 m of wire)
C_PIN = "15p"       # Teensy pin and trace (assumption)
R_DRIVE = "50"      # push-pull driver output resistance, Teensy or device (assumption)

# ---- Limits -----------------------------------------------------------------------------------
BAUD = 115200
BIT = 1 / BAUD
RISE_LIMIT = 0.25 * BIT            # an edge must cross its threshold within a quarter bit
V3V3 = 3.3
VIL_DEVICE = 0.8                   # strictest common VIL: 3.3 V LVCMOS / 5 V TTL
VIH_FRACTION = 0.7                 # CMOS VIH = 0.7 x VIO (5 V CMOS; 3.3 V LVCMOS is lower)
VIL_TEENSY = 0.3 * V3V3            # i.MX RT1062 VIL taken as 0.3 x VDD (assumption, not checked)
VIH_TEENSY = 0.7 * V3V3            # i.MX RT1062 VIH taken as 0.7 x VDD (assumption, not checked)
PIN_MAX = V3V3 + 0.3               # no Teensy pin above its rail (not 5 V tolerant)

# BSS138 (onsemi BSS138/D): VGS(th) 0.8-1.5 V; RDS(on) <= 6 ohm at VGS 4.5 V gives a level-1
# KP of 1 / (6 x (4.5 - 1.5)) = 0.056 A/V^2 (worst case); Ciss 27 pF, Crss 6 pF.
VTH = (0.8, 1.5)
KP_WORST = 0.056
VIO = (3.2, 4.2, 5.25)             # 3.3 V jumper at its low end; VIN's range on the 5 V jumper


def netlist(driver, vio, vth):
    """`driver` is "tx" (Teensy drives the source) or "rx" (device drives the drain).
    Bit pattern: idle high, then 0 1 0 1 at BAUD."""
    b = f"{BIT:.4e}"
    if driver == "tx":
        src = f"Vd drv 0 PULSE({V3V3} 0 {b} 5n 5n {b} {2 * BIT:.4e})\nRd drv src {R_DRIVE}"
        drn = ""
    else:
        src = ""
        drn = f"Vd drv 0 PULSE({vio} 0 {b} 5n 5n {b} {2 * BIT:.4e})\nRd drv drn {R_DRIVE}"
    return f"""* BSS138 level shifter, {driver}
{nmos('BSS', vth, kp=KP_WORST)}
.model DBODY D(IS=1e-12 N=1.5 RS=0.1)
V3 v3 0 {V3V3}
Vio vio 0 {vio}
{src}
{drn}
Rlv v3 src {R_LV}
Cpin src 0 {C_PIN}
Rhv vio drn {R_HV}
Ccab drn 0 {C_CABLE}
M1 drn v3 src src BSS W=1 L=1
Dbody src drn DBODY
Cgs v3 src 21p
Cgd v3 drn 6p
Cds drn src 7p
.tran 5n {6 * BIT:.4e}
.end
"""


def check_edges(tr, out, vlow_max, vhigh_min):
    """Low level during the first low bit; high crossing after the first rising edge."""
    t, v = tr.time, tr[out]
    low = peak(t, v, start=1.6 * BIT, stop=1.95 * BIT)
    rise_at = 2 * BIT
    cross = first_above(t, v, vhigh_min, after=rise_at)
    rise = None if cross is None else cross - rise_at
    ok = low <= vlow_max and rise is not None and rise <= RISE_LIMIT
    rise_txt = "never" if rise is None else f"{rise * 1e6:.2f} us"
    return ok, low, rise_txt


def tx(sim):
    def build(vio, vth):
        return netlist("tx", vio, vth)

    def check(tr, c):
        ok, low, rise = check_edges(tr, "drn", VIL_DEVICE, VIH_FRACTION * c["vio"])
        return ok, (f"connector low {low:.3f} V (<= {VIL_DEVICE}), "
                    f"rise to {VIH_FRACTION:.0%} VIO in {rise} (<= {RISE_LIMIT * 1e6:.2f} us)")
    return run_matrix(sim, "tx", build, corners(vio=VIO, vth=VTH), ["drn", "src"], check)


def rx(sim):
    def build(vio, vth):
        return netlist("rx", vio, vth)

    def check(tr, c):
        ok, low, rise = check_edges(tr, "src", VIL_TEENSY, VIH_TEENSY)
        top = peak(tr.time, tr["src"])
        ok = ok and top <= PIN_MAX
        return ok, (f"pin low {low:.3f} V (<= {VIL_TEENSY:.2f}), rise in {rise}, "
                    f"pin peak {top:.2f} V (<= {PIN_MAX:.1f})")
    return run_matrix(sim, "rx", build, corners(vio=VIO, vth=VTH), ["drn", "src"], check)


def main():
    sim = NgSpice()
    return report(tx(sim) + rx(sim))


if __name__ == "__main__":
    sys.exit(main())
