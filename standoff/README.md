# Vocalizer CAN standoff

A 3D-printable standoff that holds the board 6 mm above a 4 mm base, 10 mm tall overall. It can be
screwed down through two slots or stuck down with adhesive Velcro.

| File | Use |
|---|---|
| `VocalizerCAN-standoff.stl` | Print (millimetres, base flat on the bed, no supports needed) |
| `VocalizerCAN-standoff.step` | Exchange with other CAD tools |
| `VocalizerCAN-standoff.f3d` | Fusion source, the parametric timeline (sizes are user parameters). Edit this one, then re-export |

## Geometry

Model origin is the board's bottom-left corner seen from the top, X right, Y towards the top edge,
Z up.

- **Base:** 80 × 47.25 mm, the board outline, 4 mm thick, 2 mm corner radius (the board's).
- **Screw posts:** at the board's four M3 holes. They are 6.5 mm across, inside the 6.9 mm hole
  courtyard, and 6 mm tall. Each has a 2.5 mm pilot hole for an M3 self-tapping screw, 9 mm deep, so
  it stops 1 mm short of the bottom face.

  | Hole | x | y |
  |---|---|---|
  | H1 | 3.5 | 43.75 |
  | H2 | 76.5 | 43.75 |
  | H3 | 25.5 | 3.5 |
  | H4 | 76.5 | 3.5 |

- **Support post:** 4 mm across, 6 mm tall, at (3, 3) under the bottom-left corner, which has no
  hole. It stops the board flexing when a cable is pushed into J9 or J11, and clears J11's nearest
  pin by about 0.6 mm.
- **Mounting slots:** two, on the board's horizontal centre line at (20, 23.625) and (60, 23.625),
  40 mm apart and centred on the board. Each is 3.4 mm wide with 6 mm of side-to-side travel
  (9.4 mm long), with a 6.5 mm wide, 2 mm deep counterbore from the top so pan-head M3 or #4 screw
  heads sit below the surface.
- **Velcro:** the underside is flat apart from the two slots, leaving a 21.9 mm band above and below
  them along the full 80 mm length (room for a 20 mm strip on each side).

The posts have no root fillet: every hole is 3.5 mm from a board edge, so a 6.5 mm post leaves only
0.25 mm of base beside it.

## Fitting

Screw the base down first: the board covers the slots once it is on. Then fix the board to the four
screw posts with M3 × 8–10 self-tapping screws (longer than 10 mm can reach the bottom of the pilot
hole).

The 6 mm posts clear the trimmed leads of the through-hole parts (the Teensy sockets, JST-XH, WAGO
and pin headers). All SMD parts are on the top.

If the board outline, the mounting holes or the parts near the bottom-left corner move in
`PCB/VocalizerShield.kicad_pcb`, update the standoff to match and re-export.
