# Vocalizer CAN — Claude Notes

## Design principles

Vocalizer CAN is a carrier board for the Teensy 4.1 that runs the Human Cyborg Relations (HCR)
R2-D2 vocalizer, with the Teensy Audio Shield's codec on board. It is our own version of the
existing HCR vocalizer board: the original (photographed in `PCB/reference/`) is the starting
point, not a spec to copy. The KiCad project files keep the working name `VocalizerShield.*`.

The Teensy device wiring (pins for the audio shield, switch inputs, serial ports, I2C) is what
this board has to match; check [PCB/README.md](PCB/README.md) before assigning a Teensy pin.

Requirements and the decisions behind them are recorded in [PCB/README.md](PCB/README.md). Read it
before changing the hardware, and add to it rather than re-deciding something already settled there.

## Repository layout

- `PCB/` — hardware. `PCB/stackup/` holds the Stackup design, `PCB/datasheets/` the manufacturer
  datasheets (fetched with the `pcb-design` skill's `datasheet.py`), `PCB/reference/` the photos of
  the original board, `PCB/libraries/` project footprints and 3D models, and the KiCad project
  (`VocalizerShield.*`) beside them.
- `standoff/` — 3D-printable mounting standoff: STL, STEP and the Fusion source (`.f3d`). See its
  README; update it if the board outline or mounting holes move.
- `ci/` — the Cargo-locked Stackup CLI (`ci/stackup/`) and the PCB sync check (`check_pcb_sync.py`).
- `src/`, `test/`, `platformio.ini` — the CAN wrapper firmware for HCR's closed vocalizer firmware
  (see [FIRMWARE.md](FIRMWARE.md)): `src/core/` is plain C++ tested natively (`pio test -e native`),
  `src/hw/` the Teensy side, `src/main.cpp` wires them.
- `scripts/firmware/` — the HCR patcher (`patch_hcr.py`), one profile per HCR build (`profiles/`),
  the build's PlatformIO script, and two local checks that need HCR's hex (`hcr_framing_golden.py`,
  `check_patched.py`). HCR's hex and patched images are never committed.
- `scripts/pcb/` — KiCad scripts: the first placement (`place.py`, superseded by hand edits: don't
  rerun it), the copper pours (`pours.py`) and the silkscreen labels (`silkscreen.py`).
- `scripts/spice/` — ngspice simulations (harness copied from the `pcb-design` skill): the
  line-driver filter and the serial level shifters. Rerun them when those parts change.

## Git workflow

**All changes go through pull requests — never push directly to `main`.** History is linear: rebase,
never merge. Land PRs with `gh pr merge --rebase`. The remote is `thePunderWoman`
(`PunderWorks/VocalizerCAN`).

Because PRs land by rebase, `git branch -d` and `--merged` won't recognize a landed branch. Confirm
via `git log --oneline` or `gh pr view <branch> --json state`, then `git branch -D <branch>`.

## Hardware design (Stackup)

The electrical design is Stackup KDL — `PCB/stackup/board.kdl` and `PCB/stackup/parts.kdl` — not
KiCad schematics (there are none). Hardware work follows the `pcb-design` skill.

- Check the design with `stackup check PCB/stackup/board.kdl --locked` (CLI 0.3.0; the Cargo-locked
  copy in `ci/stackup/` is the reference version). The parts library is pinned by commit in
  `manifest.kdl`.
- After any change to the KDL, sync `PCB/VocalizerShield.kicad_pcb` from it with the Stackup KiCad
  plugin (never edit footprint nets by hand) and commit the PCB with the KDL. Footprints record their
  `board.kdl` line, so even reordering lines needs a resync.
- Give every hand-soldered part `hand=#true` in `board.kdl`: the sync then sets its *Exclude from
  position files* and *Exclude from BOM* attributes. Don't set those attributes by hand.
- CI (`.github/workflows/ci.yml`) runs the Stackup check and the PCB
  sync check on PCB changes. The only required check on `main` should be `CI Result`; add any new
  job to its `needs` list.
