"""Add the copper pours of PCB/VocalizerShield.kicad_pcb and fill them.

4-layer stackup: F.Cu signal + GND pour, In1.Cu solid GND plane, In2.Cu +3V3 plane (the
Teensy's 3.3 V, which feeds the codec, line driver, CAN transceiver and level shifters across the
board), B.Cu signal + GND pour.

Run with KiCad's bundled Python, with the board closed in KiCad:

    /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 \
        scripts/pcb/pours.py PCB/VocalizerShield.kicad_pcb

Replaces any existing zones with the names below. Settings match DroidCANBridge's
pours: 0.3 mm clearance, 0.25 mm minimum width, thermal reliefs (0.3 mm gap, 0.5 mm spokes),
islands removed. The inner planes take a 0.2 mm minimum width instead: the Teensy sockets' 1.7 mm
pads at 2.54 mm pitch leave 0.24 mm of plane between neighbours at 0.3 mm clearance, which a
0.25 mm minimum drops, slotting both planes along each socket row (60.7 x 3.7 mm voids under the
traces that cross the rows). The zone outline is the board outline; the board's copper-to-edge
rule keeps the fill off the edge.
"""

import sys

import pcbnew

# layer: (zone name, net, minimum width mm)
POURS = {
    pcbnew.F_Cu: ("GND F.Cu", "GND", 0.25),
    pcbnew.In1_Cu: ("GND plane In1.Cu", "GND", 0.2),
    pcbnew.In2_Cu: ("+3V3 plane In2.Cu", "+3V3", 0.2),
    pcbnew.B_Cu: ("GND B.Cu", "GND", 0.25),
}


def board_outline(board):
    poly = pcbnew.SHAPE_POLY_SET()
    if not board.GetBoardPolygonOutlines(poly, False):
        sys.exit("Edge.Cuts is not one closed outline")
    return poly


def main(path):
    board = pcbnew.LoadBoard(path)
    for zone in list(board.Zones()):
        if zone.GetZoneName() in {name for name, _, _ in POURS.values()} | {"GND F.Cu", "GND B.Cu"}:
            board.Remove(zone)
    outline = board_outline(board)
    for layer, (name, net, min_width) in POURS.items():
        zone = pcbnew.ZONE(board)
        zone.SetLayer(layer)
        zone.SetNet(board.FindNet(net))
        zone.SetZoneName(name)
        zone.SetOutline(pcbnew.SHAPE_POLY_SET(outline))
        zone.SetLocalClearance(pcbnew.FromMM(0.3))
        zone.SetMinThickness(pcbnew.FromMM(min_width))
        zone.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        zone.SetThermalReliefGap(pcbnew.FromMM(0.3))
        zone.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.5))
        zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        zone.SetHatchStyle(pcbnew.ZONE_BORDER_DISPLAY_STYLE_DIAGONAL_EDGE)
        board.Add(zone)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(path, board)
    print("pours added and filled: " + ", ".join(name for name, _, _ in POURS.values()))


if __name__ == "__main__":
    main(sys.argv[1])
