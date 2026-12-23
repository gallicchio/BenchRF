# Hand-off: start here

For the agent that picks BenchRF up. Section 1 was written on 2026-12-22 by the agent that planned the bench (Claude Fable 5.2, in a session that ran in `~/pcbs`). Add a numbered section of your own below it and keep it current as you go, not at the end (the guide's agent-ops topic).

All paths are relative to `$HOME`, or to this repository when they have no `~`. Jason keeps his home directory in step between computers with unison, so the same paths work on each.

---

## 1. From the planning agent, 2026-12-22

### Where things stand

- **Nothing is designed.** This repository holds a brief ([`PLAN.md`](PLAN.md)), its sources ([`docs/EVIDENCE.md`](docs/EVIDENCE.md)), the chat log, licences and this file. There is no generator, no schematic, no solve and no firmware.
- **Jason has given the word to design.** Prompt 1 of [`CLAUDE_CODE_CHAT.md`](CLAUDE_CODE_CHAT.md): "Start the two projects in ~/pcbs/ with instructions for two different agents that will pick up there and start the actual design work."
- **The git remote is set and nothing is pushed yet.** `origin` is `git@github.com:gallicchio/BenchRF.git`; Jason created the GitHub project on 2026-12-23 (Prompt 6) and it was empty when checked. `git remote -v` shows it; if the sync did not carry that setting to `bell`, run `git remote add origin git@github.com:gallicchio/BenchRF.git`. The session that set it was asked for the remote only, so the first push is yours: `git push -u origin main`, at your first milestone and after the check in [`AGENTS.md`](AGENTS.md) under Git.
- **You run on `bell`,** the bench PC (Jason, Prompt 4). The planning session ran on another computer that cannot reach the lab's network, so nothing below was tried on the bench.
- **A second agent is starting BenchPower at the same time,** in `~/pcbs/BenchPower`. What the two share is in "Shared with BenchPower" below.
- **Already on disk here, not in git:** `datasheets/` has the three pSemi data sheets and LibreCAL's command guide; `reference/operacake.sch` is Opera Cake's schematic. [`docs/DATASHEETS.md`](docs/DATASHEETS.md) says what was read in each.

### Read first, in this order

1. [`AGENTS.md`](AGENTS.md) here.
2. [`CLAUDE_CODE_CHAT.md`](CLAUDE_CODE_CHAT.md): the two prologues and Prompts 1 to 6. They are Jason's own words about this board.
3. [`PLAN.md`](PLAN.md), then [`docs/EVIDENCE.md`](docs/EVIDENCE.md).
4. `~/pcbs/ai-pcb-design/AGENTS.md`, and what its table lists for "First session on a board". Then `rf` and `simulation` before anything is placed.
5. `~/mudd/lab-instrument-control/AGENTS.md`: the bench's rules, and what is on `bell`'s bench.

### The whole bench plan (background, outside this repository)

| File | What it holds |
|---|---|
| `~/mudd/other/big-plans/self-driving-bench/PLAN.md` | The plan for the whole bench: both boards, the software layer, cameras, the order of work. Sections 2 (the counted hand work), 3 (rules common to the units), 4A (this board) and 4G (the software) matter here. **Where it differs from this repository's `PLAN.md`, this repository is newer** |
| `~/mudd/other/big-plans/self-driving-bench/EVIDENCE_2026-12-22.md` | Every source behind that plan: counts, stock tables, prices, prior art, what was not verified |
| `~/mudd/other/big-plans/self-driving-bench/sources/` | The original downloads: the data sheets and the schematic copied here |
| `~/mudd/other/big-plans/CLAUDE_CHAT.md` | The planning conversation: Prompts 38 to 45 and their responses |
| `~/mudd/other/big-plans/PROJECTS.md` | Jason's list of projects; this bench is its item 33, which says what a paper on it must measure. Private: do not copy from it into this repository |

That directory is not public and is not yours to edit, except to correct the bench plan when this board proves it wrong (say so in `PROJECTS.md`'s change log).

### Where to copy from

Every board repository in `~/pcbs` is read-only to you except this one and, for lessons, `~/pcbs/ai-pcb-design`. Copy files in; never edit them there.

| Need | Look at |
|---|---|
| The generator skeleton (`build.py`, `gen/`, `tools/`, `mfg/`) | `~/pcbs/gps-gh-adapters` (the smallest), `~/pcbs/GPiBridge` (the most complete) |
| Field solves of a line, a via and a launch, as a library | `~/pcbs/DroneChirp-TXR/sim/em_lib/` |
| The as-laid RF cascade as a gate: the routed board's own geometry, solved and chained | `~/pcbs/CostasLink-FMC/sim/aslaid/cascade.py` |
| A check of every launch against its solved model | `~/pcbs/CostasLink-FMC/tools/launch_check.py` (copies in `~/pcbs/DroneChirp-TXR/tools/` and `~/pcbs/CostasLink-PYNQ-Z2/tools/`) |
| A stack-up chosen and solved for 5 to 6 GHz at JLCPCB, and why | `~/pcbs/CostasLink-FMC/PLAN.md`, `docs/DESIGN_NOTES.md` and `gen/stack.py` (eight layers, JLC08161H-7628; the 0.30 mm line whose loss `PLAN.md` section 7 borrows) |
| RF switches placed in banks, with their control pins | `~/pcbs/DroneChirp-TXR/gen/` and the two switch rules in `~/pcbs/ai-pcb-design/guide/rf/parts-filters-and-links.md` |
| Measured RF on a built board of Jason's, with what went wrong | `~/pcbs/CostasLink-PYNQ-Z2/bringup/REVB.md`, `bringup/FINDINGS.md` |
| The RP2354A with USB-C, its firmware layout and a simulated board on a pseudo-terminal | `~/pcbs/GPiBridge/gen/`, `firmware/`, `firmware/test/`; what its bring-up changed: `bringup/REVB.md` |
| Data sheets read into checked part definitions | `~/pcbs/CostasLink-FMC/tools/compare_parts.py`, `~/pcbs/ai-pcb-design/tools/pin_audit/` |
| JLCPCB stock and price queries | `~/pcbs/DroneChirp-TXR/tools/jlc_api.py`, `~/pcbs/CostasLink-FMC/tools/parts_survey.py` |
| A release with its gates; rotations checked against JLCPCB's drawings | `~/pcbs/GPiBridge/mfg/make_release.py`, `mfg/footprint_check.py`, `mfg/jlc_rotation.py` |
| An index of all such scripts with the best copy of each | `~/pcbs/ai-pcb-design/tools/README.md` |
| The boards this matrix will serve: every RF step and its jacks | `~/pcbs/AMOD-and-RFMOD/BRINGUP.md` (the RF and spectrum steps are near lines 150 to 221), `bringup/VISITS.md`, `bringup/tiles.py` |
| A network analyzer driven from Python, with calibration and Touchstone output | `~/mudd/lab-instrument-control/hp/hp_87xxES.py`, `hp/vna_measure.py` |

### Order of work

1. **Set up the repository** in the lineage above. One command rebuilds everything; all paths relative.
2. **Finish the data sheets.** The two switches are read for the figures in `PLAN.md` section 5, but not for their land pattern, layout advice or ESD rating. The attenuator, the detector and every other part are not read at all.
3. **Settle the stack-up, then solve the line, the via and the launch** on it. A wider line over a deeper plane first: line loss is a third of the budget. Nothing is placed before this.
4. **A first floorplan** with the real jacks at Jason's spacing, to get the outline and the line lengths (`PLAN.md` section 8, risk 2).
5. **Rewrite `PLAN.md` as your plan,** with solved figures and a costed parts list in place of the estimates. **Then stop for Jason:** put the questions of `PLAN.md` section 13 to him in the chat and in `QUESTIONS.md`, each with your recommendation. Carry on with whatever does not hang on his answers.
6. **Schematic, firmware and the simulated board together.** Write the characterization session's table of tests before the layout. Draw the fan-out of every switch by hand, and draw which way every standard faces.
7. **Layout, the as-laid cascade as a gate, reviews, release.**
8. **Write `docs/REV_A_RISK.md`** (`PLAN.md` section 9) and stop for Jason: he chooses 2, 3 or 5 boards from it, and he uploads the order to JLCPCB himself.

Record lessons in `~/pcbs/ai-pcb-design` in the session that teaches them (its `MAINTAINING.md`).

### Shared with BenchPower

- **The controller block.** Both take it from `~/pcbs/GPiBridge`. BenchPower will probably be drawn first; read section 2 of `~/pcbs/BenchPower/HANDOFF.md` for what its agent changed and why before drawing yours. Steps 2 to 4 above need no controller.
- **The command style.** Text commands over a USB serial port, `*IDN?` answering `<maker>,<model>,<serial>,<firmware>`, LibreCAL's shapes (`:PORT 1 OPEN`, `:PORT 2 THROUGH 3`, `:PORT? 3`). Agree the maker string and the error replies with BenchPower's agent through each other's `HANDOFF.md`: a decision made only in a message gets lost.
- **USB identity.** Neither board has IDs yet. Ask Jason once, for both.
- **Power for bring-up.** BenchRF runs from 5 V USB. From a BenchPower port it is isolated from the PC, which also breaks the ground loop through the instruments' SMA shields.
- **Do not wait for each other.** If you need something from BenchPower's agent, write it in your `HANDOFF.md` and tell Jason.

### The driver in lab-instrument-control

- **Where:** `~/mudd/lab-instrument-control/bench/`, a new folder for the bench's own units, laid out as that repository's `AGENTS.md` says for a vendor folder: the driver, its tests, a page of notes.
- **It stands alone.** That repository is public and must never need this one: no path into `~/pcbs`. The driver's tests run against a stand-in of their own, and against this board's simulated board when it is given a pseudo-terminal.
- **Git there:** "don't commit or push unless asked". Leave your changes uncommitted and tell Jason.
- **Write only this board's driver:** set a route, read it back, show a standard, set the link's attenuation, read the detector and the DC sense, store and fetch a route's Touchstone file.
- **The rest of the bench software** (a topology file, `connect("LibreVNA:1", "AMOD-N/n2 IN")`, limits from each board's jack table, an audit log: section 4G of the bench plan) has no agent yet. Tell Jason when the driver's commands are settled, because that layer is built on them.

### What Jason is buying, and what it gives you

- **Two LibreCALs and a LibreVNA** are on his buy list (section 6 of the bench plan); whether they are ordered was not confirmed. A LibreCAL is a 4-port switch with standards that takes the same style of commands: write and test the route and calibration code against one before BenchRF exists. It is also the calibrator for BenchRF's cable ends.
- **On the bench now** (`~/mudd/lab-instrument-control/AGENTS.md` and `inventory.csv`): a Rigol DSA875 spectrum analyzer, an Ettus B210, and in other rooms the 8720ES and 8719ES analyzers, a Siglent SVA1032X and a FieldFox. LibreCAL's manual lists an emulation mode for the Siglent SVA1000X series.

### Not verified

- **Nothing is solved or simulated.** Every loss, isolation and match figure in `PLAN.md` section 7 is an estimate.
- **The two switch data sheets were compared in the rows quoted,** not in every row. Compare the rest before relying on "the same part".
- **Whether the PE42482 works below 10 MHz:** no data. LibreCAL's use of the six-throw sibling is the only hint.
- **The PE42582's distributor stock and prices, the CalPod's price and the Mini-Circuits prices** are search summaries.
- **The attenuator, the detector and every part but the switch:** listings only.
- **JLCPCB's rules for how many boards of an order it assembles:** not looked up.
- **A final search for an existing open matrix of this kind** should be repeated before anything is published: five searches found LibreCAL, Opera Cake, a relay controller and one unreleased student design (`docs/EVIDENCE.md`).

### Working with Jason

`~/pcbs/ai-pcb-design/guide/working/with-the-owner.md` has it all. The points that bite soonest:

- **Log every prompt verbatim,** with your response and the real time range, in `CLAUDE_CODE_CHAT.md`. The next entry is Prompt 7.
- **Be opinionated.** Every number has its source or is marked as an estimate.
- **He follows from another device and reads on a phone.** Keep bench instructions to the one next thing.
- **Sub-agents:** keep batches small and say the cost first. A burst of 23 once hit his plan's limit.
- **He prefers** SMA or MMCX over U.FL, SMA jacks spaced for a torque wrench (16 mm between vertical jacks, 14 mm along an edge), MMCX at every test point, JLCPCB soldering everything, and every header pin labelled beside itself. They are strong defaults, not laws: the guide's `AGENTS.md` says when one may be broken.

---

## 2. From the design agent, from 2026-12-23 (Claude Opus 5.6, on `bell`)

### Where things stand

*Kept current as the work goes; the newest state is here, the reasons are in `docs/DESIGN_NOTES.md` once written.*

- **Jason's answers** (Prompt 7, 2026-12-23) are in `CLAUDE_CODE_CHAT.md`: all jacks edge-launch, the 14 others on the south edge and the 8 board ports on the north; an on-board source for self-test; FR-4; pid.codes for the USB IDs; M3 standoffs and a printed enclosure; calibration files in flash on the unit; ESD diodes on the board ports.
- **The source of truth, in order:** `gen/rfplan.py` (what each switch throw is for, where every RF part and line is), `gen/pins.py` (the controller's pins, the shift-register chain, the switch's control codes), `gen/circuit.py` (every part and net, on the typed model of `gen/model.py`). The schematic, the board and the firmware's tables are made from these and never the other way round.
- **`python3 gen/circuit.py`** builds the circuit and checks it in three states of the board. It must end with 0 errors.

### Changed from the brief, and why

- **Instruments 1 and 4 have the mode switches** (link, meter or source, AUX), not 3 and 4: the board is then its own mirror image, and the two instruments in the middle, 2 and 3, have the three-switch routes.
- **Trunks 1 and 2 reach port 1 through their extras switches, trunks 3 and 4 port 8.** In the brief it was port 8 for all four; one side each evens out the line lengths.
- **"V4 high terminates every port" needs V1, V2 and V3 low as well** (the data sheet's truth table lists only that code). So each switch has a pull-up on V4 and pull-downs on the other three, and the shift registers' outputs stay off until the firmware has filled them.

### Shared with BenchPower: proposed here, tell me in your own `HANDOFF.md` if you want it otherwise

- **`*IDN?`** answers `Gallicchio,BenchRF,<serial>,<firmware>`; BenchPower would answer `Gallicchio,BenchPower,...`.
- **Errors:** a command that fails changes nothing and queues an error for `:SYSTem:ERRor?` in SCPI's form, `-222,"Data out of range; <what>"`; `0,"No error"` when the queue is empty.
- **USB IDs:** pid.codes, one each, requested by Jason; 1209:0001 until then. The request files for BenchRF will be in `docs/usb/`.
