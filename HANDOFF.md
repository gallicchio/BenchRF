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

## 2. From the design agent, 2026-12-23 (Claude Opus 5.6, on `bell`)

### Where things stand

- **Rev A is designed and passes every check here. It is ordered from JLCPCB and paid (below); no board is here yet, and nothing is measured.** `python3 build.py` makes and checks all of it.
- **A change near the bus or the jacks can cost several routing passes:** `gen/board.py` puts nets that found no way first and routes again, up to five
  times, 10 minutes each. It keeps the order in `gen/route_first.json`. Look at the fixed copper first: `gen/board.py --planned`, then `tools/pcb_check.py --planned`.
- **A label that sits on something needs no new route:** `gen/board.py --silk` makes the silkscreen again on the board as it is routed, in seconds.
- **Section 1 is history** from "Where things stand" to "Order of work"; what it says of Jason, the shared bench and the other repositories holds.
- **What the board is:** [`PLAN.md`](PLAN.md). **Why:** [`docs/DESIGN_NOTES.md`](docs/DESIGN_NOTES.md). **What may go wrong:** [`docs/REV_A_RISK.md`](docs/REV_A_RISK.md).

### The field solves of 2026-12-23 and 24 are done (Prompt 22)

- **Every window of [`sim/field/`](sim/field/NOTES.md) is solved as it is laid, the last (`T4M4`) at 16:13 on 2026-12-24,** and `chain.py` has written the final
  `sim/field/routes.json`. Only 19 vias that stand alone are still taken from others of their kind. One change of copper came of them, on
  2026-12-25 (the leak between jacks, below); it is in the board and in both release folders. The solves no longer hold the order.
- **The final figures:** a route loses 3.5 to 5.6, 4.4 to 7.3 and 6.3 to 10.1 dB at 1, 3 and 6 GHz; the worst pair of routes stands at 58.7 dB at 1 GHz (2 of 336 under
  the wanted 60) and 46.8 dB at 6 GHz with the jacks' leak at its most, 59.5 and 47.8 dB without it. Computed, not measured.
- **What the second level has shown** ([`sim/field/NOTES.md`](sim/field/NOTES.md), items 17 and 18):
  - **The 63 windows solved in place of mirror images and likenesses changed nothing that limits the board by more than the solver's own error.**
  - **Two jacks side by side leak into each other, whatever is routed.** Jason, on 2026-12-25: no specification "other than as good as is reasonably possible". At 6 GHz it went
    through In3's 3.3 V plane between two instruments' jacks, so **In3 is ground along both jack edges since then** (`EDGE_GROUND` in `gen/copper.py`; no track, via or part
    moved): -47 dB became **-56 dB** at 6 GHz. Between two board ports it stays at **-50 dB**: that is mostly the air. Two apart it is -64 dB or less. The worst pair of routes, with it
    at its most, stands at 46.8 dB at 6 GHz. A link between two neighbouring ports is still good to a setting of 5 dB at 6 GHz, between ports two apart to 20 dB.
  - **A wall can be added to a finished rev A:** a strip soldered to a jack's leg, 4 to 6 dB better (computed, not tried; measures in `sim/field/NOTES.md`, item 17).
  - **Order files made before 19:43 on 2026-12-25 have the old In3: do not upload any.**
- **Where:** results in `build/field/` (git ignores it; they are lost only by deleting the folder: 337 files, two days of solving). After a change of copper `$PY sim/field/left.py`
  (a minute; `PY=~/.local/micromamba/envs/em/bin/python`) names the windows to solve again, `$PY sim/field/run.py <names>` solves them, and
  `OMP_NUM_THREADS=1 nice -n 19 $PY sim/field/chain.py --jobs 8` (3 to 6 minutes) writes `routes.json`. Stop a queue only with `$PY sim/field/run.py stop`.
  `$PY sim/field/two_jacks.py I1 I2` prints the pairs' table from the kept result; with `--vias x,y x,y ...` it solves it with ground vias added.

### Ordered: submitted 2026-12-28, paid by 2026-12-29

- **Paid,** by Jason's word of 2026-12-29 (Prompt 44): 5 boards, 3 of them assembled, without the 24 jacks. Submitted on 2026-12-28 at 03:09 in one batch of eight boards with the RACON's, BenchPower and GPiBridge rev B.
  The batch: `~/pcbs/raconDigitalPCB/hardware/mfg/ORDERED.md`, kept by the RACON's session. JLCPCB's numbers for BenchRF: its section of `~/pcbs/CONSIGNMENT.md`.
- **What is being made** is `mfg/release_jacks_by_hand/` and the board file as they are: leave both. `mfg/make_release.py` refuses to write there while `ORDERED` or `SUBMITTED` stands in `tools/consign_check.py`
  (so `python3 build.py` stops at its last step). Git does not keep that folder: a read-only copy is in `mfg/as_uploaded_2026-12-28/`, on this disk only.
- **JLCPCB's production file came on 2027-01-01 and must NOT be confirmed as it is:** rails and V-cuts on the two long edges, and the 22 RF jacks' centre pads cut 0.40 mm short. The rest is right. [`mfg/PRODUCTION_FILE_CHECK.md`](mfg/PRODUCTION_FILE_CHECK.md)
  has the message to JLCPCB; the corrected file goes through `tools/production_file.py` too. The placement file has not come yet.
  **Jason rejected it on 2027-01-01, with that note and the zip** (Prompt 48). Now waiting for JLCPCB's corrected file.
- **What JLCPCB may still ask:** $10.59 after its review for baking and taking the rails off; a charge for the many holes; that somebody confirms the **production file and the placement file.** Before that is confirmed:
  rails and tabs only on the two short edges, clear of J51 and of the jacks' pads; the 252 holes in the QFN-24s' centre pads among the filled ones; the RF lines still 0.32 mm; the parts as in the preview.
- **The price:** $926.07 for BenchRF by JLCPCB's quote page. With its share by price (26 %) of the batch's shipping, duty, fee and sales tax, and the $10.59, about $1,396, $465 a board. What was charged in the end Jason has not said.
- **The parts seem to be taken:** the PE42482 stood at 172 free on 2026-12-28 at 03:33 and at 93 on 2026-12-29 at 16:54; the order takes 78.
- **When the boards come:** the jacks (`JACKS_BY_HAND.txt`), `bringup/jack_test.py`, then the first tests, `PLAN.md`, section 10.

### Waiting for Jason

0. **The push**, if `git status` still says that `main` is ahead: `git push -u origin main`, here and in `~/pcbs/ai-pcb-design`. The SSH key forwarded from his login was gone by the morning.
1. **JLCPCB's questions,** if any come (above): he has the account.
2. **The USB ID request** in [`docs/usb/`](docs/usb/README.md): he sends it, once both repositories are public.
3. Nothing about the driver: `bench/benchrf.py`, its tests and page are committed in `~/mudd/lab-instrument-control` (`6b64d2f`, Prompt 29) and pushed with the
   route layer on it (`e9bf063`, by the big-plans session on Jason's word, 2026-12-24). It has not met a real unit. Its 21 tests pass against the firmware's simulator.
4. **The jacks: decided.** Jason buys them and solders them, and the order without them is the only release (his answer of 2026-12-25, about 23:28, given to the big-plans session): `mfg/release_jacks_by_hand/`,
   which `make_release.py` and the `release` step of `build.py` write. Its files were read by a reviewer of the big-plans session on 2026-12-24, who found layers, drills,
   copper against netlist, codes and polarity right; since then only In3 has changed. **Left for him: buy 76 of Amphenol RF 132322** (Digi-Key ACX1652-ND: 2,918 there, $7.96 each from 50, $7.58 from 100, read 2026-12-26). They stand in `~/pcbs/BUY_FOR_LAB.md`, the shared list of what
   he buys for himself (Prompt 34), with those of the other boards: 102 in one order, about $773, since he solders the RACON's ten too (Prompt 35). When he has bought them: `LAB_BOUGHT` in `tools/consign_check.py`, and the Status there.
   `JACKS_BY_HAND.txt` in that folder says how they go on: five joints a jack, 72 jacks; a board used alone needs 14 of its 24 (B1 to B8, I1 to I4, the triggers). The lands carry no paste. After the
   soldering: `python3 bringup/jack_test.py`, because `*TST?` does not see an open centre pin (simulated).
   JLCPCB is sold out of the jack (C42394535: none free, 72 needed, 2026-12-25). `make_release.py --jacks-at-jlcpcb` still makes the files as if it fitted them, for a question to JLCPCB, in
   `build/release_jacks_at_jlcpcb/`: not to be uploaded. It ends with exit 1: the jacks' lands carry no paste, which `tools/plotted.py` counts as a fault there. `make_release.py` asks for the stock itself, whatever the cache holds, and fails with a shortage on the notes' first line.
5. **Reviewers from outside:** GPT-6.3-Astra (53 findings) and Kimi (19) have read the board; each finding has its answer in
   [`design_reviews/README.md`](design_reviews/README.md). Grok waits for January 1 (Prompt 15). A run costs money: only when he says so. No person has reviewed the board.
   **The corrected board was reviewed on 2026-12-24 by Claude Fable 5.2** (Prompt 25): the concept, the parts, and everything again from the data sheets. No blocker.
   A reader by eye the same evening (an agent of the big-plans session) found nothing high either.

### The review of 2026-12-26 changed the board and the order (Prompt 36, Claude Opus 5.6)

- **Upload only order files made after this review** (since then: of 2026-12-28, above all). The report: [`design_reviews/2026-12-26_Claude-Opus-5.6/`](design_reviews/2026-12-26_Claude-Opus-5.6/REPORT.md); the shared guide's gates one by one: [`docs/GATES.md`](docs/GATES.md).
- **The board was routed again:** three fiducials, 0.5 mm round the M3 holes on every layer, silkscreen ink under the USB socket's shell, 134 more ground vias (`loosen` in `gen/copper.py`). `tools/same_copper.py` against the board before:
  only ground and supply pours differ, on every layer; no track, pad or part moved, so the field solves of the lines stand (on a frozen copy of the new board `sim/field/left.py` names 32 windows with changed ground, none of it within 1.9 mm of a line; three were solved again and differ by 0.0043 at most in any S-parameter. `routes.json` stays that of 58cd335).
- **The order:** "Bake Components: Yes" (the lights are moisture level 5a; `MOIST` in `mfg/order_form.py`: look up the level of any new chip, light or module and add it there), and JLCPCB is asked to solder the USB socket's four shell legs.
- **`tools/plotted.py`** reads the order's Gerber and drill files with neither KiCad nor the board file and holds them against `gen/circuit.py`: nets, necks, gaps, holes, mask, paste, parts, copper balance, net classes, fiducials, loose pour, the USB
  shell. `make_release.py` runs it and stops at a fault; `--planted` shows that it still finds its planted ones. `tools/pad_overlap.py`, run there too, compares every pad with JLCPCB's land by area.
- **A step added after the router:** try it with `gen/board.py --planned` in a copy first; and a step that sets ground vias needs `second_vias` after it, or small islands that were dropped before now hang on one via (`tools/ground_check.py` found it).

### Jason wants to order (2026-12-28, Prompt 37): one crystal exchanged, the files made again

- **Upload only `mfg/release_jacks_by_hand/` of 2026-12-28, 00:17, or later.** Enough of all 61 codes for 3 boards. No part needs Global Sourcing, none has to be sent in.
- **JLCPCB's quote page for it, 01:35 (Prompt 41): $926.07,** 61 items, plus $10.59 for baking and taking the rails off; with 35 % duty and shipping about $1,315 (computed, shipping an estimate). A remark or the drilling may add to it at the review.
  `make_release.py` now counts with that page's fees; the files of 00:17 still print the older estimate, $1,235.
- **The placement preview is read (Prompts 40 and 41): every kind of part stands right,** and `mfg/jlc_rotation.py` has each as "read". **Still to come from JLCPCB:** a corrected production file (above) and the placement file.
- **The files of 2026-12-26 cannot be ordered any more:** their 12 MHz crystal, Abracon ABM8-272-T3 (C20625731), went from 1,351 free to 185 oversold in 30 hours. **Y1 is now Starwave X322541201210A (C5128505)** on the
  same pads. By the data sheets it asks no more of the chip to start than Raspberry Pi's own (computed, [`sim/spice/NOTES.md`](sim/spice/NOTES.md) h; BenchPower's session found the part). Not measured: five ABM8-272-T3 stand in
  `~/pcbs/BUY_FOR_LAB.md` in reserve; how a crystal that does not start would show is in [`docs/REV_A_RISK.md`](docs/REV_A_RISK.md).
- **Copper, mask, paste and drills are the same** as in the files of 2026-12-26: all 20 Gerber, drill and note files compared line by line, but for their dates; of the parts list one line differs, of the placements none.
- **The switch PE42482 sells too:** 253 free on 2026-12-26 at 17:57, 172 on 2026-12-28 at 00:16 at the last asking, 78 needed, and nothing in JLCPCB's stock takes its place. If it falls short before the order, that is the one part for Global Sourcing.

### Before the order: nothing in the design is open (2026-12-26, Prompts 35 and 36)

- **One part is running out at JLCPCB:** the ESD diode ESD103-B1-02EL (C535146, D1 to D8), 24 needed: 106 free on 2026-12-24 at 16:45, 84 at 23:36, 75 on 2026-12-26 at 07:47. Less than 24 in three to seven days at that pace (an estimate).
  Order before then, or buy 30 into the account's own parts library. **If it is sold out all the same:** C600804 (BORN BDFN2C181R, 4,391 free on 2026-12-26) goes on the same pads, chosen in that line of JLCPCB's parts page; the order's notes say so.
  It costs about 1 dB of match and 0.1 dB of loss at 6 GHz (computed; its data sheet has no figure at RF). No file changes: `INSTEAD` in `mfg/order_form.py`.
- **What is left happens in the order itself,** and is Jason's: "To order", below. The jacks need not be there first: they go on after the boards have come.
- `make_release.py` refuses an option that it does not know. Before, `--help` or a slip of the pen emptied the folder and made the default order.
- **The solder mask is measured on the plotted files** (`tools/mask_dams.py`, a copy of ECP5-white-rabbit's; `make_release.py` runs it and stops at a fault): no fault. The narrowest strip between two openings is 0.100 mm where JLCPCB
  asks 0.10, at the trigger jacks' diodes D41 and D42; their maker's land pattern has one opening over both pads and no strip at all, so nothing is lost if JLCPCB takes it away. Everywhere else 0.14 mm; to other copper 0.104 mm, 0.09 asked.

### Changed on 2026-12-25 (Claude Opus 5.6)

- **In3 is ground along both jack edges** (`cbd1322`), and the order's files were remade at 19:43: see "Two jacks side by side" above. The other five copper layers have the same shapes
  as before (compared as shapes and Gerber by Gerber), so the field solves of the routes stand; `windows.py` goes on reading 58cd335, `two_jacks.py` the new board.
- **`bringup/jacks.json` has new leak figures.** The route layer's copy of it, `bench/benchrf.jacks.json` in lab-instrument-control, still has the old ones, which are worse than the
  board: safe, but to be copied again when Jason allows a commit there.
- **The firmware has run on a real RP2354A** (stepping A4), on Jason's OWLternatingCurrent board, looked after by a session on Jason's other computer: `firmware/bare/`, a build that touches no pin, 29 checks of 29.
  Never load `benchrf.uf2` on another board: it drives its pins. **No Pico 2 is needed any more;** Jason could not find it.
- **One release only:** `mfg/release_jacks_by_hand/`; see "Waiting for Jason", 4.
- **The I2C bus comes back after a disturbance** (`hal_rp2350.c`). One START without a STOP, a spike at the wires, had left it dead until a restart, with all ports terminated. The block was reset only while it was at
  work or a wire was low, and the recovery itself made such a START. BenchPower's session found both on a real RP2354A; the emulator's I2C block now does as that chip did, the old firmware failed on it, and the new one passes
  (`emu/test/test_findings.py`, 13 tests). The cure's order was measured on the chip in BenchPower's firmware; BenchRF's own has run on the emulated chip only.

### Changed on 2026-12-24, from midday (a message of the big-plans session; Claude Fable 5.2)

- **A route layer now stands on the driver** (`bench/routes.md` in lab-instrument-control, written by a sub-agent of the big-plans session; committed and pushed there as `e9bf063`).
  Its author found the driver behind this repository's `docs/COMMANDS.md`: the driver dated from 2026-12-23, 08:17, before the reviews' fixes. Mended there, see
  "Waiting for Jason", 3. **After any change to `docs/COMMANDS.md` or to a limit, read `benchrf.py` and `benchrf.md` against it:** nothing checks that yet.
- **`bringup/jacks.json`** is new: what each jack is and stands, in the route layer's format, written by `gen/jacks.py` from the circuit and the printed limits
  (`build.py`'s step `jacks`). It fails if `gen/board_info.py`, `docs/COMMANDS.md` or `firmware/src/source.h` stop saying its figures. To load it with the
  route layer's own reader: `python3 gen/jacks.py --with ~/mudd/lab-instrument-control/bench/bench_jacks.py`. The route layer keeps a copy of it as
  `bench/benchrf.jacks.json`. Its `matrix.leaks` says what goes from jack to jack between I1 to I4 and between B1 to B8.
- **Firmware:** `:COEFFicient:CREATE` refuses the sets `BOARD` and `SELFTEST`, which hold the DC zeros and what the self-test learned: a user's file could
  replace them without an error (found on the simulator). `:COEFFicient:DELete SELFTEST,REFERENCE` is how what was learned is forgotten; `docs/COMMANDS.md`
  now says so. A refusal for a trunk or a port names both parties ("I1 and the link both need trunk 1"): it used to name the one that is not there as the one
  that is.
- **The simulator ends when its standard input closes.** Started by hand in the background it is gone at once: give it a pipe that stays open, as
  `firmware/test/simboard.py` does.
- **Tested with the firmware of `109f4ca`:** `firmware/build.py --test` 366 of 366 on the simulated board, and 373 of 373 with the seven new tests of the jacks; `firmware/emu/run.py --all` 293 passed and
  5 skipped on the emulated chip (14 minutes each half while `bell` is busy).
- **Lessons** of the day are in `~/pcbs/ai-pcb-design` (`dbe4903`, `82af1e5`; not pushed): two jacks in one window, a driver's error queue, a stale
  driver, the firmware's own files.

### Changed on 2026-12-24 (Prompt 25, Claude Fable 5.2)

- **No copper moved:** `tools/same_copper.py` says the board is the one that was solved (58cd335) over its whole area. The field solves stand.
- **The jacks' lands carry no paste** (`gen/footprints.py`), and `build.py`'s board step now writes the footprints first: it had not, so a change there never reached the board.
- **The port's name stands once more, small, at each jack's LED** (`gen/silk.py`): the LED is east of its jack, beside the next jack's name.
- **The remark to JLCPCB names the holes to fill** (`mfg/order_form.py`): all 3,617 of 0.20 and 0.25 mm, the nine in each QFN-24's centre pad among them, which carry paste.
- **Firmware:** the synthesizer's die number no longer stops the self-test; TRIG IN goes deaf after 64 edges nobody has looked at; the watchdog starts before anything else;
  2.8 V counts as the source's supply being up.
- **The simulator's time is the PC's.** On a busy one a test of a moment can miss it: `at_command` puts a fault at the moment a command arrives; use it for any new test of that kind.
- **Left for a rev B:** the list at the end of [`docs/REV_A_RISK.md`](docs/REV_A_RISK.md).

### Changed on 2026-12-23, in the afternoon and evening (Prompts 11 to 24)

- **Circuit, from the reviews and from SPICE:** every DC tap is buffered (U96 to U98), the USB inlet has a diode and a resistor against ringing and back-current, 330 ohm in
  the slow lines to the attenuators and switches, 22 pF at the trigger input, and 10 k to ground on the switches' side of each board jack's capacitor, so that no route floats between two capacitors.
- **The launch:** a strip of In1's ground under each jack's pad, at the board's edge (`STRIP_TO` in `gen/launch_geom.py`). The launch was 17 dB at 6 GHz without it, not the 22.5 this repository had said.
- **The DC taps' joints to their lines are fixed copper** (`tap_copper` in `gen/copper.py`): the router had gone 1.5 mm round and cost 10 dB of match at 6 GHz. `sim/aslaid/cascade.py` fails on
  thin track on an RF net.
- **Ground beside every RF line:** `tools/ground_check.py` wants the top pour whole on both sides; the router pays five times for a step next to a line.
- **That ground also has vias of its own, on each side of each line** (`sides` in `gen/copper.py`, before the router and after; limit in `tools/ground_check.py`, 4 mm). The field solves
  showed why: the strip between two lines to B8 had no via for 19 mm and rang at 4.1 GHz, the one to B1 for 14 mm at 5.55 GHz, each with 12 to 15 % of the power lost. 18 places were like that,
  and two checks had passed them, because they counted a via across the line. T4_X4 and T1_X1 moved by 0.2 mm to make room.
  Solved again on the final copper (58cd335): both resonances are gone, the neighbours at -31 dB or lower to 6 GHz, and I2 loses 3 % of its power at 6 GHz where it lost 10.
- **The firmware runs on an emulated RP2354A wired from the board's netlist** (`firmware/emu/`): the real `benchrf.elf`, not a build for the PC. It found faults that the simulated board could not.
- **SPICE of every circuit** is in `sim/spice/`, **3D field solves of the board's own windows** in `sim/field/`; each has a `NOTES.md` with what it found and what it leaves out.

### Changed on 2026-12-23, later in the morning (Prompt 9)

- **Everything about reviews is in `design_reviews/`:** the brief for other models, the index with every finding and its answer, one directory a reviewer.
- **The author reviewed the board by that brief:** no blocker, five findings, all answered (Prompt 10). The main one: the link is good to about 20 dB at 6 GHz, not to 63.5.
- **The order asks for rails with fiducials** (since 2026-12-26 the board has three of its own as well) on the two short edges only, clear of J41, J42 and J51. Look at the rails in the production file before confirming it.
- **`FABRICATION_NOTES.txt` is JLCPCB's order form, line by line,** in the form's own order; `>>` marks what must be changed from the default (Jason, 2026-12-24).
  `mfg/order_form.py` writes it with sizes, counts and overhangs read from the board. The release stops if a line is missing or out of order, or a remark is over the
  200 characters its box takes (`tools/check_order_notes.py`, a copy of ai-pcb-design's). Both old remarks were far over, so the box would have cut them off.
- **What the remarks have no room for is in the Gerber zip:** `ASSEMBLY_REQUEST.txt` and `.png` (rails, tabs, the 24 jacks), and `IMPEDANCE_TABLE.txt`, which
  "Impedance Control: +-10%" asks for and the zip did not have. The release stops now if it is missing from the zip.
- **A new check, `tools/straps_check.py`:** a new pull-up, strap or setting part needs a row in its table.

### Changed on 2026-12-23, in the morning (Prompt 8)

- **The limit is +20 dBm at any RF jack, +18 dBm below 100 MHz** (it was +18): the 50 ohm loads are 0.105 W parts now. The switches set it; the reasons are
  in [`docs/COMMANDS.md`](docs/COMMANDS.md#how-much-it-stands). `gen/board_info.py` has the text that board, lid and schematic print.
- **The schematic is 16 pages** with a block diagram first, in `docs/BenchRF_schematic.pdf`. Every section has a dashed frame with its name; the boxes' colours mean: yellow what it is, blue why it is done this way, green what is at the node, red a limit
  (`section`, `stack`, `note`, `why`, `sig`, `warn` in `gen/sch.py`). `python3 gen/draw.py --only <sheet>` previews one page in seconds, with its checks; `python3 gen/draw.py` draws all and holds KiCad's netlist against the circuit. No check reads what a box says:
  a changed value needs its boxes read again. After a change that shows, `python3 tools/readme_figures.py`.
- **`README.md`'s pictures are ray-traced since the night of 2026-12-24** (Prompt 30): `tools/render_board.py`, with Blender. The routes that glow and the LEDs' colours come from the
  simulated board, which is sent the four commands that the README shows. The case's picture needs `mech/*.stl`, which git does not keep: `mech/build.py` makes them.
- **`tools/consign_check.py`** says whether any part would have to be sent in to JLCPCB. BenchRF's section of `~/pcbs/CONSIGNMENT.md` points to it. What no file can know (ordered, bought, sent) is
  written by hand at the top of the script: whoever learns of it writes it there.

### To order

**Done up to the payment (2026-12-28).** Steps 1 and 2 are for a new order only: step 1 would replace the uploaded files, and stops without `--replace-uploaded`.

1. `python3 mfg/make_release.py --boards 5 --assembled 3 --refresh` on the day: stock and prices are asked again. Everything to upload is then in
   **`mfg/release_jacks_by_hand/`,** the only release; go down its `FABRICATION_NOTES.txt` beside the form, line by line. The BOM has 61 lines and no SMA jack.
2. In JLCPCB's placement preview look at every part in `PLACEMENT_CHECKS.txt`, and write what was seen into `mfg/jlc_rotation.py`. The coil L1 goes by its dot: at the 1.1 V end.
   In the production file of the board: the nine holes in each QFN-24's centre pad are among the filled ones (the paste is printed onto them).
3. Buy the jacks elsewhere, 76 of Amphenol RF 132322 for three boards (`~/pcbs/BUY_FOR_LAB.md`), and solder them after the first tests: `JACKS_BY_HAND.txt` in that folder.
4. Read the charge for drilling off the cart (245,000 holes a square metre; extra above 150,000) and put it into `docs/REV_A_RISK.md`.

### When boards come

`PLAN.md` section 10 has the first tests in order. Tests 1 to 4 need a bench supply and USB; from 5 on a network analyzer. Start a
`bringup/` folder with what is measured, and put measured figures in place of the computed ones.

### Not done, and not known

- **Reviewed by agents and by two other models, by no person:** [`design_reviews/`](design_reviews/README.md). Every one of them found faults the author had missed.
  The last round, on the corrected board, found no blocker and nothing that asked for new copper.
- **The switch's limit for a DC level plugged in live is not published.** 10 nF blocks and the text on the board lower the risk; they do not remove it.
- **The synthesizer's loop filter** was simulated here (`sim/spice/loop.py`), not with the maker's tool.
- **The FPGA boards on `bell` are free for every session to use** (Jason, Prompt 31): two ZCU102, two Brain-1, one ECP5, SD cards too. Agree with the other sessions first. None carries
  an RP2350, so they do not help this board by themselves.
- **The firmware has never moved a pin of a real chip** (`firmware/bare/` ran without them). `firmware/README.md` lists what needs the first board: RF levels, the synthesizer's lock, noise,
  supply sag, USB signal quality, the RP2350's erratum E9.
- **The case is not printed** ([`mech/README.md`](mech/README.md)).
- **No search for an existing open matrix was repeated** (section 1 asks for one before anything is published as new).

### Shared with BenchPower

- **`*IDN?`** answers `Gallicchio,BenchRF,<serial>,<firmware>`; BenchPower's agent took the same maker's name, the same error queue and the same form of line.
- **USB IDs proposed:** 1209:BE4F for BenchRF, 1209:BE50 for BenchPower. The page for BenchPower was written here: check it.
- **Drivers:** both in `bench/` of lab-instrument-control, of one shape, each on its own.
