# AGENTS.md: notes for coding agents working on BenchRF

BenchRF is an RF switch matrix for a bench: 4 instrument ports to 8 board ports a board,
chained to 16 or 24, 10 MHz to 6 GHz, with calibration standards at the far end of every
route, a step-attenuator link, a power detector and DC sense on every port.

**Rev A, not yet designed (2026-12-22).** Start with [`HANDOFF.md`](HANDOFF.md): it says
where things stand, what to read and what to do first. [`PLAN.md`](PLAN.md) is the brief.
Rewrite this file as the project takes shape; `~/pcbs/GPiBridge/AGENTS.md` shows what it
should grow into.

## Ground rules

- **The lessons shared by Jason's boards** are in
  [ai-pcb-design](https://github.com/gallicchio/ai-pcb-design) (`../ai-pcb-design` when it
  is cloned beside this repository, as it is at `~/pcbs/ai-pcb-design`). Start at its
  `AGENTS.md`, read what its table lists for the stage you are at, and add new lessons
  there as its `MAINTAINING.md` says, in the session that teaches them.
- **Log every prompt** verbatim in [`CLAUDE_CODE_CHAT.md`](CLAUDE_CODE_CHAT.md), followed by
  your response with the real time range of the work.
- **Generated, not drawn.** The KiCad files will be written by scripts in `gen/`, as on
  Jason's other boards: change the generator and rebuild. One command builds everything.
- **Solve before placing.** The stack-up, the line, the via and the launch are solved
  first, and the routed board's own cascade is a gate before the order.
- **Read the data sheet of every part before designing its block.** Only the two switches
  are read, and only in part. Data sheets go in `datasheets/`, which git ignores;
  [`docs/DATASHEETS.md`](docs/DATASHEETS.md) lists each one and what was read in it.
- **Every number has its source** or is marked as an estimate.
- **Draw which way every calibration standard faces.** A standard on a switch throw is
  seen only from that switch's common pin (`PLAN.md` section 4).
- **Every board port is terminated with no firmware,** by resistors on the switches'
  control pins.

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
