"""Proposed starting placement for PCB/VocalizerShield.kicad_pcb.

Run with KiCad's bundled Python, with the board closed in KiCad:

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 \
        scripts/pcb/place.py PCB/VocalizerShield.kicad_pcb

It moves footprints and redraws the Edge.Cuts outline; it never touches nets (those come from the
Stackup sync). Parts are named by their Stackup path (board.kdl), not their designator. Positions
are each footprint's origin (pad 1 for connectors and the Teensy sockets, the body centre for
SMD parts), in mm from the board's top-left corner. This is a starting point for hand layout:
once the board is edited in KiCad, the board file is the source of truth and this script is not
rerun.
"""

import sys

import pcbnew

ORIGIN = (100.0, 100.0)  # board top-left corner in KiCad page coordinates
W, H = 80.0, 66.0         # board outline, mm
CORNER_R = 2.0            # outline corner radius, mm

# Layout, in zones:
# - Top: the Teensy 4.1, USB end at the left edge side, SD card end at the right. Socket B
#   (VIN, GND, 3.3V, 23-13, GND, 41-33) is the top row, socket A (GND, 0-12, 3.3V, 24-32) the
#   row below. Rotation 90 runs each socket's pads left to right, pad 1 at the USB end.
# - Under the Teensy, between the socket rows (about 11 mm of clear board, 8.5 mm below the
#   Teensy): the codec beside its I2S and I2C pins (B 4-9, A 9-10), and the DRV632 line driver
#   to its right, so the line-out signals run left to right away from the clocks.
# - Bottom edge, below the line driver: the 3.5 mm jack and the line-out header; the switch
#   header below its pins (A 5-8); the I2C header.
# - Left edge: the WAGO power input (short run to VIN, socket B pad 1) and both serial ports with
#   their jumpers and BSS138 shifters beside them.
# - Right: the TCAN334G directly below CTX3/CRX3 (A 23/22), the CAN connectors on the right edge.
TEENSY_X, TEENSY_B_Y, ROW = 9.5, 5.5, 15.24

PLACE = {
    # Teensy sockets (pad 1 at the USB end).
    "J_TEENSY_B": (TEENSY_X, TEENSY_B_Y, 90),
    "J_TEENSY_A": (TEENSY_X, TEENSY_B_Y + ROW, 90),

    # M3 holes in the corners.
    "H1": (3.5, 3.5, 0),
    "H2": (W - 3.5, 3.5, 0),
    "H3": (3.5, H - 3.5, 0),
    "H4": (W - 3.5, H - 3.5, 0),

    # ── Codec block, under the Teensy (x 12-31) ──────────────────────────────────────────
    # Clocks on the codec's right side (pins 13-15), I2S data and I2C on top (16-19), line outs
    # at the bottom (6-7), VDDA/VAG on the left (3, 5).
    "codec": (24.0, 12.8, 0),
    "C_VDDA": (20.9, 12.8, 90),         # beside pin 3
    "C_VDDA_BULK": (18.5, 12.8, 90),
    "C_VAG": (21.2, 15.9, 0),           # beside pin 5
    "C_VDDIO": (27.3, 13.6, 90),        # beside pin 12
    "C_VDDD": (22.5, 9.4, 0),           # beside pin 20
    "U_VDDD": (18.5, 9.2, 0),           # AP7313-18: IN/OUT face left
    "C_VDDD_IN": (14.6, 8.5, 0),
    "C_VDDD_OUT": (14.6, 10.8, 0),
    "FB_CODEC": (14.6, 13.3, 0),
    "C_CODEC_3V3": (14.6, 16.0, 0),     # Teensy-side bulk, ahead of FB_CODEC
    "R_MCLK": (29.6, 13.0, 90),         # MCLK series, beside pin 13
    "R_SDA": (26.4, 8.6, 0),            # below B pads 8/9 (SCL 19, SDA 18)
    "R_SCL": (30.0, 8.6, 0),

    # ── Line driver block, under the Teensy (x 31-52) ────────────────────────────────────
    # Right-channel filter on the DRV632's left (pins 1-3), left channel on its right
    # (pins 12-14); charge-pump and supply caps along the bottom (pins 6-9).
    "U_LINE": (40.0, 12.8, 0),
    "R3_R": (33.7, 8.6, 0),
    "C1_R": (36.9, 8.6, 0),
    "R_MUTE": (40.1, 8.6, 0),           # pull-down on pin 5
    "C1_L": (43.3, 8.6, 0),
    "R3_L": (46.5, 8.6, 0),
    "R2_R": (34.6, 11.6, 90),
    "C2_R": (34.6, 14.8, 90),
    "R1_R": (32.6, 11.6, 90),
    "C_INR": (32.5, 15.4, 90),
    "R2_L": (45.4, 11.6, 90),
    "C2_L": (45.4, 14.8, 90),
    "R1_L": (47.4, 11.6, 90),
    "C_INL": (47.5, 15.4, 90),
    "C_LINE_VSS": (36.7, 17.4, 0),      # pin 6
    "C_LINE_FLY": (40.0, 17.4, 0),      # CN (7) to CP (8)
    "C_LINE_VDD": (43.3, 17.4, 0),      # pin 9
    "FB_LINE": (50.5, 9.0, 0),
    "C_LINE_BULK": (50.5, 12.0, 0),

    # ── Bottom edge ──────────────────────────────────────────────────────────────────────
    # Jack: mouth down; the board edge 3.5 mm in front of the sleeve pin, as in Same Sky's
    # recommended layout (the bushing overhangs the edge).
    "J_LINE": (40.0, H - 3.5, 0),
    "J_LINE_HDR": (50.0, H - 4.5, 0),   # L, GND, R
    "J_SW": (20.7, H - 4.5, 0),         # GND, pins 3-6, under their Teensy pins
    "J_I2C": (61.5, H - 4.5, 0),        # GND, 3.3V, SDA, SCL

    # ── Left edge: power and serial ──────────────────────────────────────────────────────
    # WAGO wire entry from the left (as on DroidCANBridge); pin 1 (+5V) is the upper pole.
    "J_PWR": (7.4, 26.0, -90),
    "D_IN": (21.5, 27.0, 0),
    "C_VIN": (21.5, 30.5, 0),
    "J_SER1": (4.4, 42.0, 90),          # GND, RX, TX upward
    "J_VIO1": (10.5, 36.5, 0),          # 3V3 | VIO | 5V downward
    "Q_TX1": (14.5, 37.0, 180),         # drain (connector side) on the left
    "Q_RX1": (14.5, 42.5, 180),
    "R_TX1_LV": (19.0, 36.0, 0),
    "R_TX1_HV": (19.0, 38.0, 0),
    "R_RX1_LV": (19.0, 41.5, 0),
    "R_RX1_HV": (19.0, 43.5, 0),
    "J_SER3": (4.4, 54.0, 90),
    "J_VIO3": (10.5, 48.5, 0),
    "Q_TX3": (14.5, 49.0, 180),
    "Q_RX3": (14.5, 54.5, 180),
    "R_TX3_LV": (19.0, 48.0, 0),
    "R_TX3_HV": (19.0, 50.0, 0),
    "R_RX3_LV": (19.0, 53.5, 0),
    "R_RX3_HV": (19.0, 55.5, 0),

    # ── CAN, right ───────────────────────────────────────────────────────────────────────
    # Rotated so TXD (pin 1) and RXD (pin 4) face CTX3/CRX3 directly above; CANH/CANL face down.
    "U_CAN": (63.5, 28.0, 270),
    "U_CAN/supply/Cvcc": (58.9, 27.0, 90),
    "J_CAN1": (W - 4.4, 26.0, -90),     # CANL, CANH downward
    "J_CAN2": (W - 4.4, 35.0, -90),
    "J_TERM": (67.5, 36.0, 0),
    "R_TERM": (67.5, 43.0, 90),
}


def mm(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(ORIGIN[0] + x), pcbnew.FromMM(ORIGIN[1] + y))


def outline(board):
    for item in list(board.GetDrawings()):
        if item.GetLayer() == pcbnew.Edge_Cuts:
            board.Remove(item)
    r = CORNER_R

    def seg(a, b):
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(pcbnew.FromMM(0.05))
        s.SetStart(mm(*a))
        s.SetEnd(mm(*b))
        board.Add(s)

    def arc(center, start, angle):
        s = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_ARC)
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(pcbnew.FromMM(0.05))
        s.SetCenter(mm(*center))
        s.SetStart(mm(*start))
        s.SetArcAngleAndEnd(pcbnew.EDA_ANGLE(angle, pcbnew.DEGREES_T), True)
        board.Add(s)

    seg((r, 0), (W - r, 0))
    seg((W, r), (W, H - r))
    seg((W - r, H), (r, H))
    seg((0, H - r), (0, r))
    arc((r, r), (0, r), 90)
    arc((W - r, r), (W - r, 0), 90)
    arc((W - r, H - r), (W, H - r), 90)
    arc((r, H - r), (r, H), 90)


def main(path):
    board = pcbnew.LoadBoard(path)
    by_path = {fp.GetFieldText("Stackup Path"): fp for fp in board.GetFootprints()}
    missing = sorted(set(by_path) - set(PLACE))
    unknown = sorted(set(PLACE) - set(by_path))
    if missing or unknown:
        sys.exit(f"placement table out of date: unplaced {missing}, not on board {unknown}")
    for name, (x, y, rot) in PLACE.items():
        fp = by_path[name]
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(mm(x, y))
    outline(board)
    pcbnew.SaveBoard(path, board)
    print(f"placed {len(PLACE)} footprints on a {W:g} x {H:g} mm board")


if __name__ == "__main__":
    main(sys.argv[1])
