# AGENTS.md: notes for coding agents working on BenchRF

BenchRF is an RF switch matrix for a bench: 4 instrument ports to 8 board ports a board,
chained to 16 or 24, 10 MHz to 6 GHz, with calibration standards at the far end of every
route, a step-attenuator link, a power detector and DC sense on every port.

**Rev A is designed, checked and ordered: submitted to JLCPCB on 2026-12-28, paid by 2026-12-29.** No board is here yet, and nothing is measured.
The board file and `mfg/release_jacks_by_hand/` are the boards that are being made: leave them as they are. A change of copper is a rev B. Start with
[`HANDOFF.md`](HANDOFF.md): where things stand and what is next. [`PLAN.md`](PLAN.md) says what the
board is; [`docs/DESIGN_NOTES.md`](docs/DESIGN_NOTES.md) why.

## Commands

    python3 build.py                 everything, in order, each step with its check
    python3 build.py --only checks   the built board's checks (seconds). --list names the steps
    python3 gen/board.py --planned   placement and the fixed copper without the router (50 s); then tools/pcb_check.py --planned, before a route of 10 minutes
    python3 firmware/build.py --test firmware, simulated board, every test
    python3 tools/readme_figures.py  the schematic's PDF and README.md's pictures (six minutes; `sch` alone: seconds): after any change they show
    python3 tools/render_board.py --quick hero    one of the ray-traced pictures, small, to look at; --keep: with the 3D files of the run before
    python3 tools/plotted.py         the order's Gerbers and drills against the circuit, without KiCad (half a minute; the release runs it). --planted: does it still find its planted faults?
    python3 tools/production_file.py ZIP   JLCPCB's production file against what was uploaded, before anybody confirms it (half a minute)
    python3 tools/pad_overlap.py     each plotted pad against JLCPCB's land for the ordered part, by area: a turned or shrunk pad (seconds; the release runs it; --planted)
    python3 tools/consign_check.py   would a part have to be sent in to JLCPCB? What it answers belongs in ~/pcbs/CONSIGNMENT.md
    python3 tools/consign_check.py --lab   what Jason still has to buy for himself: keep our section of ~/pcbs/BUY_FOR_LAB.md the same, then run ~/pcbs/buy_for_lab.py

RF scripts run in `~/.local/micromamba/envs/em/bin/python`; KiCad's Python is found by `tools/kienv.py`.

## What is made from what

| Change this | And this follows |
|---|---|
| `gen/rfplan.py`: every RF part's place, throw and line; `gen/busplan.json` (by `gen/busplan.py`): the bus | circuit, board, firmware tables, cascade |
| `gen/pins.py`: controller pins, shift-register chain, switch codes | circuit, schematic, firmware |
| `gen/circuit.py`, `gen/lib.py`: parts, nets, order codes | schematic, board, order |
| `gen/place.py`: the parts that are not RF | board, case |
| `gen/copper.py`: fixed copper, ground vias, pours. `gen/routing.py`, `gen/router.py`: the rest | board |
| `gen/silk.py` | silkscreen |
| `gen/board_info.py`: name, revision, date, stack-up, the limits printed at the jacks | title block, silkscreen, lid, schematic notes, order |
| `gen/sheet_*.py`, `gen/sch_root.py`: the drawing; page 1, the block diagram, is drawn from `gen/rfplan.py` | schematic, its PDF |
| `gen/jacks.py`: what each jack is and stands, from the circuit and the printed limits | `bringup/jacks.json`, which the bench's route layer reads |

Never edit what is written by a script: `hardware/*.kicad_*`, `firmware/src/board_tables.*`, `board_pins.h`,
`docs/PATHS.md`, `docs/BenchRF_schematic.pdf`, `docs/images/`, `mech/*.scad`, `mfg/release_jacks_by_hand/`, `bringup/jacks.json`.

## Ground rules

- **The lessons shared by Jason's boards** are in
  [ai-pcb-design](https://github.com/gallicchio/ai-pcb-design) (`../ai-pcb-design` when it
  is cloned beside this repository). Start at its `AGENTS.md`, read what its table lists for
  the stage you are at, and add new lessons there as its `MAINTAINING.md` says, in the session
  that teaches them.
- **Log every prompt** verbatim in [`CLAUDE_CODE_CHAT.md`](CLAUDE_CODE_CHAT.md), followed by
  your response with the real time range of the work.
- **Every number has its source** or is marked as an estimate. Computed is not measured: say which.
- **Read the data sheet of every part before designing its block.** Data sheets go in `datasheets/`,
  which git ignores; [`docs/DATASHEETS.md`](docs/DATASHEETS.md) lists each one and what was read in it.
- **After any change to the board, `build.py --only checks` must pass.** It holds the board file against the
  data sheets' pins, the firmware's tables and the RF limits. A new supply pin needs a row in `tools/pin_audit/BenchRF.py`, a new pull-up, strap or setting resistor one in `tools/straps_check.py`, a part that is moisture level 3 or more one in `MOIST` in `mfg/order_form.py`, a footprint that JLCPCB does not place one in `gen/lands.json`, from the part's outline drawing.
- **Draw which way every calibration standard faces.** A standard on a switch throw is
  seen only from that switch's common pin.
- **Every board port is terminated with no firmware,** by resistors on the switches' control pins.
- **Field solves read a frozen copy of the board** (`EM_BOARD=`), never the file a build may be writing.
- **The jacks, the chaining and the commands stay as they are** in a later revision, so that a rev A board goes on working beside it.

## Other repositories

- **Every other board in `~/pcbs` is read-only.** Copy from them; never edit them.
- **`~/mudd/lab-instrument-control`** drives the bench's instruments, and will hold this
  board's driver in `bench/`. It is public and stands alone: nothing there may need this
  repository. Do not commit or push there unless Jason asks.
- **The bench is shared.** Before switching any instrument output on `bell`: Jason has said,
  in this session, that it is cabled to this board; then claim it with
  `~/mudd/lab-instrument-control/bench_claims.py`. Read that repository's `AGENTS.md` first.

## Git

- This is its own repository and will be public. Commit often. The remote is `origin`,
  `git@github.com:gallicchio/BenchRF.git`. Push at milestones.
- **A push publishes.** Before each one check for vendors' files (`datasheets/` and
  `reference/` are ignored: keep them so), and for anything that names a place on one
  machine: `git grep -I -n -E '/home/|/Users/|/tmp/|/mnt/'`. Paths outside this repository
  are written from the home directory (`~/pcbs/GPiBridge/...`) and only in the hand-off,
  the plan and the chat log.
- Licences: CERN-OHL-P-2.0 for the hardware, MIT for the software (`LICENSE`).
