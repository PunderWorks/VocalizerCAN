"""Silkscreen for PCB/VocalizerShield.kicad_pcb, following DroidCANBridge's convention.

Run with KiCad's bundled Python, with the board closed in KiCad:

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 \
        scripts/pcb/silkscreen.py PCB/VocalizerShield.kicad_pcb

- Reference designators are hidden on the silkscreen (each footprint keeps its own on the Fab
  layer for assembly drawings).
- The top labels each connector and its pins, both serial level jumpers, the CAN terminator, the
  power poles, and the Teensy's orientation.
- The back carries the PunderWorks logo, the board name and version, and a QR code linking to the
  repo.

It replaces every board-level text and barcode on F.SilkS / B.SilkS (and moves the logo), so it can be
rerun after the labels change. Positions are mm from the board's top-left corner (KiCad page 100, 100),
centred, 1.0 mm high with a 0.15 mm stroke (JLCPCB's minimums).
"""

import sys

import pcbnew

ORIGIN = (100.0, 100.0)
NAME = "VocalizerCAN V1.0"
REPO_URL = "https://github.com/PunderWorks/VocalizerCAN"

# (text, x, y, rotation°, character width mm). Pin labels use 0.8 mm (or 0.7 mm) wide
# characters, as DroidCANBridge does, so neighbouring labels at 2.5 mm pitch don't touch.
FRONT = [
    # Serial ports on the left edge: pin labels between the connector and the edge.
    ("SER1", 5.9, 23.25, 0, 1.0),
    ("TX", 1.45, 26.9, 90, 0.8), ("RX", 1.45, 29.4, 90, 0.8), ("G", 1.45, 31.9, 90, 0.8),
    ("SER3", 5.9, 48.0, 0, 1.0),
    ("TX", 1.45, 38.9, 90, 0.8), ("RX", 1.45, 41.4, 90, 0.8), ("G", 1.45, 43.9, 90, 0.8),
    # Level jumpers: pin 1 is 3.3 V, pin 3 is 5 V (VIN).
    ("3V3", 11.7, 23.4, 0, 0.8), ("5V", 11.7, 33.95, 0, 0.8),
    ("3V3", 11.7, 35.95, 0, 0.8), ("5V", 11.7, 46.0, 0, 0.8),
    # I2C (Qwiic order), labelled above its pins.
    ("I2C", 25.9, 27.2, 90, 1.0),
    ("G", 30.0, 23.3, 0, 0.7), ("3V3", 32.5, 23.3, 0, 0.7),
    ("SDA", 35.0, 23.3, 0, 0.7), ("SCL", 37.5, 23.3, 0, 0.7),
    # Power: pin 1 (+5 V) is the left pole, pin 2 (GND) the right.
    ("+5V IN", 31.0, 45.0, 90, 1.0), ("GND", 42.2, 47.1, 90, 1.0),
    # Line-out header beside the jack.
    ("L", 50.45, 37.5, 0, 0.8), ("G", 50.45, 40.0, 0, 0.8), ("R", 50.45, 42.5, 0, 0.8),
    ("LINE", 46.3, 46.7, 0, 1.0),
    # CAN on the right: the two connectors stacked, F1 between them, the terminator jumper beside U4.
    # J_CAN1 and J_CAN2 are in parallel; naming them in and out tells the harness which way the
    # bus runs (as on DroidCANBridge). PunderWorks CAN pinout: 1 G (CAN_GND), 2 L, 3 H.
    ("CAN OUT", 67.5, 23.3, 0, 1.0), ("CAN IN", 67.5, 37.27, 0, 1.0),
    ("H", 65.0, 31.8, 0, 0.8), ("L", 67.5, 31.8, 0, 0.8), ("G", 70.0, 31.8, 0, 0.8),
    ("H", 65.0, 45.77, 0, 0.8), ("L", 67.5, 45.77, 0, 0.8), ("G", 70.0, 45.77, 0, 0.8),
    ("TERM", 57.1, 27.76, 90, 1.0),
    # Teensy orientation, between the socket rows.
    ("USB", 10.3, 13.1, 90, 1.0),
    ("TEENSY 4.1", 60.5, 13.1, 0, 1.0),
]

BACK = [
    (NAME, 47.9, 13.5, 0, 1.0),
]

# QR code to the repo, on the back between the socket rows beside the board name: the one clear
# spot about 13 mm square (socket pads above and below, the name text to one side). Lower-case URL
# so every phone scanner takes it as a link; error correction L gives 29 x 29 modules, about
# 0.38 mm each at 11 mm. (centre x, centre y, size) in mm.
QR = (62.5, 13.1, 11.0)

LOGO_LIB = "PCB/libraries/VocalizerShield.pretty"
LOGO = ("PunderWorks_Logo_14mm", 24.0, 13.1)   # on the back, between the socket rows


def at(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(ORIGIN[0] + x), pcbnew.FromMM(ORIGIN[1] + y))


def add_text(board, text, x, y, rot, width, layer):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(width), pcbnew.FromMM(1.0)))
    t.SetTextThickness(pcbnew.FromMM(0.15))
    t.SetTextAngle(pcbnew.EDA_ANGLE(rot, pcbnew.DEGREES_T))
    t.SetMirrored(layer == pcbnew.B_SilkS)
    t.SetPosition(at(x, y))
    board.Add(t)


def add_qr(board, url, x, y, size, layer):
    q = pcbnew.PCB_BARCODE(board)
    q.SetLayer(layer)
    q.SetKind(pcbnew.BARCODE_T_QR_CODE)
    q.SetErrorCorrection(pcbnew.BARCODE_ECC_T_L)
    q.SetText(url)
    q.SetShowText(False)
    q.SetWidth(pcbnew.FromMM(size))
    q.SetHeight(pcbnew.FromMM(size))
    q.SetPosition(at(x, y))
    q.AssembleBarcode()
    board.Add(q)


def main(path):
    board = pcbnew.LoadBoard(path)
    # Footprints first. An existing logo is kept and moved, not removed and reloaded: removing a
    # footprint breaks KiCad 10's Python wrappers for the rest of the run.
    logos = []
    for fp in list(board.GetFootprints()):
        if fp.GetReference().startswith("LOGO"):
            logos.append(fp)
        else:
            fp.Reference().SetVisible(False)
    for item in list(board.GetDrawings()):
        if item.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS) and isinstance(
            item, (pcbnew.PCB_TEXT, pcbnew.PCB_BARCODE)
        ):
            board.Remove(item)
    for spec in FRONT:
        add_text(board, *spec, pcbnew.F_SilkS)
    for spec in BACK:
        add_text(board, *spec, pcbnew.B_SilkS)
    add_qr(board, REPO_URL, *QR, pcbnew.B_SilkS)
    if logos:
        logos[0].SetPosition(at(LOGO[1], LOGO[2]))
    else:
        logo = pcbnew.FootprintLoad(LOGO_LIB, LOGO[0])
        logo.SetReference("LOGO1")
        logo.SetPosition(at(LOGO[1], LOGO[2]))
        board.Add(logo)
        logo.Flip(logo.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    pcbnew.SaveBoard(path, board)
    print(f"{len(FRONT)} front labels, {len(BACK)} back labels, logo and repo QR code on the back; "
          "designators hidden")


if __name__ == "__main__":
    main(sys.argv[1])
