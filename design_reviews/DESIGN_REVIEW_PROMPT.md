# Design review of BenchRF rev A: the brief for a reviewing model

**Only files count. Nothing you say in the chat will be read or kept: your review exists only if it is a file in your own directory.
Making that directory and writing into it is required. It is not a change to the project.**

Your report is `design_reviews/<your directory>/REPORT.md` (section 1 says how to name the directory).

- **Write the report's skeleton first:** the headings of section 9, a provisional verdict and an empty findings table.
- **Write each finding into it the moment it is verified,** before the next check. A run can end at any moment, and only what is in the file counts.

You review the whole board, top to bottom: the idea, the circuit, the layout, the simulations, the firmware, the case and the order. The board has
**not been ordered**, so anything can still change. Written 2026-12-23 for one model working as an agent with a shell and file access, on the machine
**bell**, in `~/pcbs/BenchRF`. Elsewhere, clone <https://github.com/gallicchio/BenchRF>, read section 2 as a list of what is needed, and get the
data sheets by `docs/DATASHEETS.md`.

---

## 1. Your directory, and the only place you write

1. **Name it** `design_reviews/<YYYY-MM-DD>_<Model-Version>/`, e.g. `2026-12-24_GPT-6.3-Astra`: today's date, then your model's name and version in
   letters, digits, dots, hyphens and underscores.
   - Use the name that the person who started you gave you. If nobody told you, write what you believe you are, and say in `RUN.md` that it is not
     confirmed: models have signed with another model's name before.
   - If it exists already, add `_r2`. Never write into a directory you did not make, unless it was made for you and named to you.
2. **Write `RUN.md` first:** your model and version and how you know them; the program that runs you and its settings; the start time; the commit you
   review (`git -C <your clone> log -1 --format='%h %ci %s'`).
3. **Every file you create or change is inside your directory.** Everything else is read-only: this project, the other boards in `~/pcbs`, the other
   reviewers' directories, your home directory's settings. In the main project run no `git` command that writes, and no script (even reading it with
   Python leaves `__pycache__`). Your scratch space is in your directory too, not `/tmp`.
4. **Run the project's scripts only in your own clone.** They write into the tree they run in. Set up once (tried on 2026-12-23):

   ```
   M=~/pcbs/BenchRF; D=$M/design_reviews/<your directory>
   git clone -q --no-hardlinks $M $D/project && cd $D/project
   mkdir -p build firmware/.deps $D/work/big/tmp $D/patches
   ln -s $M/datasheets datasheets                                    # read only: never write through a link
   ln -s $M/firmware/.deps/pico-sdk firmware/.deps/pico-sdk          # else the firmware's build fetches it from GitHub
   cp $M/build/placement.json build/                                 # the case's script reads it; gen/board.py makes it
   cp $M/tools/jlc_cache.json tools/; cp $M/mfg/jlc_footprint_cache.json mfg/          # JLCPCB's answers, for work without a network
   export TMPDIR=$D/work/big/tmp EM_SCRATCH=$D/work/big/tmp OMP_NUM_THREADS=6          # in every shell
   ```

   The clone is yours to change: try a value, move a part, break something to see whether a check notices. Say so in the report.
5. **The layout of your directory:**

   | Path | What goes there |
   |---|---|
   | `RUN.md`, `REPORT.md` | who, what and when; the review |
   | `work/` | your scripts, logs and small results, so that a reader can run them again |
   | `patches/` | each fix you propose, as a `git diff` made in your clone; never applied to the main tree |
   | `project/`, `work/big/` | your clone; anything over 300 kB. Git ignores both |

6. **Your directory will be published.** No data sheet text, page images or crops: cite the page and the table. Paths as `~/...`. Nobody's personal details.
7. **Stay independent.** Read nothing else in `design_reviews/` until your report is written: not the other reviews, and not its `README.md`, which
   says what they found.
8. **The author changes no board or circuit file while a round runs.** Review your clone's commit.

## 2. The machine and its tools

bell has 32 cores and 122 GB, shared with other people's long jobs. Its disk is 96 % full: keep your directory under 5 GB.

| Tool | How to run it |
|---|---|
| KiCad 10.0.7, no window | `~/.local/kicad10/AppDir/AppRun kicad-cli ...`; its Python with `pcbnew`: `~/.local/kicad10/AppDir/AppRun python3.11 script.py`. `tools/kienv.py` finds both |
| The simulation Python, `EM` below | `~/.local/micromamba/envs/em/bin/python`: openEMS and CSXCAD, scikit-rf, NumPy, SciPy, shapely, matplotlib, Pillow |
| System Python 3.14 | `python3`: the generator and the gates |
| `arm-none-eabi-gcc`, `cmake`, `gcc`, `pytest` | the firmware, for the board and as a simulated board |
| `pdftotext`, `pdftoppm`, ImageMagick, OpenSCAD | reading data sheets, the schematic's PDF and renders; the case |

**Not installed:** SPICE, Qucs, commercial field solvers. **Install nothing.** Say what you could not check and with what tool you would.

| Command, in your clone | It writes | Time |
|---|---|---|
| `python3 gen/circuit.py` | `build/model.json`; prints the model's findings | 1 s |
| `python3 gen/draw.py` | `hardware/*.kicad_sch`, `hardware/checks/{erc.json,netlist.net}`, `docs/SCHEMATIC_CHECKS.md` | 10 s |
| `python3 build.py --only checks` (DRC and parity, the RF plan, every path, the pin audit, the as-laid cascade) | `hardware/checks/drc.json`, `docs/PATHS.md`, `sim/aslaid/routes.json` | 20 s |
| `python3 firmware/build.py --test` | `firmware/build*/`, the four generated C files | 90 s |
| `EM mech/build.py`, then `python3 tools/readme_figures.py` | `mech/*.scad, *.stl`; `docs/images/`, the schematic's PDF | 3 min, 30 s |
| `python3 mfg/make_release.py --boards 5 --assembled 3` | `mfg/release_jacks_by_hand/`: gerbers, BOM, placements, the checks, the cost. Not in git: make it to review it | 1 min |
| `python3 gen/board.py --planned`; without `--planned` | `hardware/BenchRF.kicad_pcb`: the fixed copper alone; routed from nothing | 1 min; 5 to 25 min |
| `EM sim/aslaid/windows.py`, `jack_group.py`, `sim/launch/endlaunch.py` | openEMS solves; scratch in `EM_SCRATCH` | 2 to 60 min each |

- Run long jobs as `nice -n 19 ionice -c 3 ...` on 6 cores at most, one at a time, and only when a finding depends on it. Keep their PIDs in
  `work/pids.txt` and stop only your own, by PID.
- **The network:** when `start_reviewer.sh` started you there is none, neither for the shell nor for a web tool. Work from `datasheets/`, which has a data
  sheet or drawing for every part that matters and Raspberry Pi's hardware guide; say in section 7 of the report what you would have looked up. With any other
  agent you may read public pages. **Send nothing of this project anywhere:** no uploads, no design pasted into a form.
- `datasheets/` (not in git) has the makers' PDFs; `docs/DATASHEETS.md` says what was read in each.

## 3. The board, and the claim to break

**BenchRF is an RF switch matrix for a lab bench:** 4 instrument ports to 8 board ports, any to any, four routes at once, 10 MHz to 6 GHz. A board under
test is cabled once, and software makes every RF connection after that. It exists to let an AI agent run a bench with nobody in the room.

- **200 x 74 mm, six layers** (JLC06161H-7628, FR-4), every part on top, assembled by JLCPCB. 22 RF jacks and 2 trigger jacks, all end-launch SMA.
- **26 PE42482 SP8T switches:** M (mode, instruments 1 and 4), T (trunk), X (extras: expansion jacks and standards), P (port), E (end).
- **Standards on throws:** short, open, 50, 100 and 25 ohm on every E switch, seen by the instrument; short, open and 50 ohm on every P, seen by the board.
- **A link** through two PE43711 attenuators; **a power meter** (AD8317); **a source** (MAX2871) with a second AD8317 for the self-test; **DC sense** on 12
  jacks (ADS7828); a temperature sensor.
- **An RP2354A** on USB-C drives it: 13 shift registers in one chain set the 104 switch lines, and are read back. An LED at every jack.
- **All of it is made by scripts** in `gen/`: read them as well as what they make. `AGENTS.md` has the table of what is made from what.

Read in this order: `README.md`, `docs/BenchRF_schematic.pdf` (page 1 is the block diagram), `PLAN.md`, `docs/DESIGN_NOTES.md`, `docs/COMMANDS.md`,
`docs/REV_A_RISK.md`. `CLAUDE_CODE_CHAT.md` has every request of the owner, Jason, and every answer: **read it only up to
Prompt 10.** From Prompt 11 on, and in `HANDOFF.md` and the commit messages after 2026-12-23 10:41, it tells what other reviewers of this round found.

**The claim to break.** Order 5 boards, 3 assembled, from `mfg/release_jacks_by_hand/`; the 24 SMA jacks are bought and soldered by hand. Then:

1. They power up from any USB port or charger, answer on USB, and harm nothing connected to them.
2. Every supply pin is inside its data sheet's range in every state, and every pair arrives the right way round.
3. Every route, standard, link, meter and source in `docs/PATHS.md` works, and with no firmware every board port sees 50 ohm.
4. As laid, a route loses 3.8 to 5.8 dB at 1 GHz, 4.9 to 7.4 at 3 GHz and 6.1 to 9.6 at 6 GHz with typical switches; two routes that are on together are
   59 dB apart at 1 GHz and 46 at 6 GHz in the worst pair; a board jack's return loss is 21, 14 and 15 dB in the middle case.
5. Any RF jack stands +20 dBm (+18 dBm below 100 MHz) and 25 V DC, connected before it is switched on, whatever the board does.
6. The standards at the far end let a network analyzer's calibration be refreshed with nobody in the room.
7. JLCPCB can build and assemble it from the files as they are, for about $1,484.
8. Nothing blocks the order.

## 4. What every reviewer must do

LLM reviews have missed these before, on boards that were then dead, though each was plain in the netlist and the data sheets. Do them **from the data
sheets themselves** and put the tables in the report. "The pin audit passes" is not an answer: that script's table was typed by a model too.

1. **Every power pin of every IC, by voltage:** pin number, the data sheet's name for it, the range it needs with page and table, the rail on it
   (`hardware/checks/netlist.net`), the rail's own range, the verdict. Every VDD, VCC, reference, regulator input and output, and pin fed by an internal regulator.
2. **Every pair and every ordered set, end to end:** USB D+ and D- from the jack through the ESD array to the chip; the crystal; the synthesizer's
   differential output; the shift registers' chain, clock, latch and enable; V1 to V4 of one switch of each kind (M, T, X, P, E) against the truth table.
3. **Every connector and every IC's pad 1, from the placed pads,** against the maker's drawing with its viewpoint stated: USB-C, the end-launch SMA on all
   three edges, the debug header; the 24-pad switch, whose footprint is on the board 26 times.
4. **Every state the board can enter by itself:** no power with a signal on a jack; power and no firmware; reset; the firmware's boot loader; a hung program;
   USB unplugged while +20 dBm or DC is on a jack. For each: what every RF pin, control line and supply does.

## 5. What has been checked, by which script, and what each one skips

| What | Script | It cannot see |
|---|---|---|
| design rules, unconnected items, parity with the schematic | `tools/pcb_check.py` | a rule that is too weak: read `hardware/BenchRF.kicad_dru` and the `.kicad_pro` |
| the schematic against the model, pin by pin; ERC | `gen/draw.py` | a fault in the model itself |
| levels, supplies and loads in three states | `gen/circuit.py`, `gen/model.py` | limits typed wrongly in `gen/lib.py` |
| supply pins, pairs, rails joined, diodes | `tools/pin_audit/` | pads: it reads the netlist |
| where 144 pulls, straps and setting parts go | `tools/straps_check.py` | their values; any part not in its table |
| every path and control line, and the firmware's tables, on the board file | `tools/path_walk.py` | values and levels |
| two RF lines too near each other | `tools/rfplan_check.py` | everything but the plan's lines |
| loss, match, isolation, ground under and beside the lines | `sim/aslaid/cascade.py` | the link's, meter's and source's paths; resonances of the planes |
| land patterns, codes, stock, rotations | `mfg/make_release.py` | the 24 SMA jacks, which JLCPCB has no drawing of |
| the firmware on a simulated board, 159 tests | `firmware/build.py --test` | the RP2354A's own hardware layer, and all timing |
| parts, jacks and screws against the case | `mech/build.py` | heights typed from data sheets |

**Only read, estimated or not checked at all:** the synthesizer's loop filter (calculated by hand); any temperature; the end-launch jack's drawing against its
model; the switch's common pin with all throws off; a DC level plugged in live; ESD and cable discharge at the jacks; EMI; how long a switch lives
under hot switching; the USB port's inrush.

## 6. Known or decided: do not spend time finding these again

- **Jason chose:** FR-4; all jacks SMA end-launch, 14 mm apart; ESD diodes on the board ports only; the source; one board type that chains; LEDs at every jack.
- **An idle I2 or I3 sees an open when no firmware runs.** The firmware parks them on a load.
- **An empty jack reads +1.25 V,** so a true bias of 0.95 to 1.55 V looks like nothing.
- **25 V plugged in live is a risk that remains.** The board says to connect first and switch on after.
- **The self-test reaches 180 of 208 throws,** not the attenuators, and a slightly wrong standard passes unless a good board was learned.
- **The match above 3 GHz is the switches' own,** and one pair of routes is a hair under 60 dB at 1 GHz.
- **The link is good to about 20 dB at 6 GHz,** not to 63.5: the board leaks round its attenuators (`docs/COMMANDS.md`, computed).
- **No fiducials on the board:** the order asks JLCPCB to put them on rails along the two short edges.
- **TADJ is 510 ohm** at every frequency; ground pin 18 of the synthesizer reaches ground through its paddle only.
- **About 200,000 holes a square metre,** for which JLCPCB adds a charge that is not in the cost.
- **The USB ID is a test ID** until pid.codes answers (`docs/usb/`). The case has not been printed.

You may still challenge any of these, with a number that shows that its cost is higher than the project thinks, or with a cheap fix.

## 7. What to attack: answer each by its number

In the order of what a mistake would cost. The most valuable finding is one that would leave the boards dead, damage an instrument or a board under test, or
make the measurements wrong without anyone noticing. If you can run sub-agents, the groups split cleanly.

**A. Would it be dead, or do harm?**
- **A1. Power.** 5 V from USB to three TPS7A2033s, the LEDs' diode and the core regulator. Start-up order, inrush, dropout from a weak port, current in the
  worst state (all LEDs, the source, the detectors), each regulator's heat. (`gen/circuit.py`, the power sheet)
- **A2. The controller.** The RP2354A's minimal circuit against Raspberry Pi's hardware guide: core regulator, coil and its direction, crystal and its load, BOOT, USB,
  the flash inside the chip and the one beside it, unused pins. Can the first program be loaded into an empty chip with what is on the board?
- **A3. The parked state.** Do four 10 k resistors and the registers' tri-state hold every switch in "all off, terminated" from the first millisecond of power
  to the firmware's first write, and when it hangs? What if the RF supply is there and the logic supply is not, or the other way round?
- **A4. The limits.** +20 dBm, +18 dBm and 25 V DC: walk each through every part a signal can meet, in every state, with the data sheets' maximum at temperature:
  switch, 0402 loads and standards, ESD diode, detector, attenuator, blocking capacitor. What does a mismatched load (a short at the board) do to them?
- **A5. What it can do to others.** The source into a jack; DC between two jacks; two instruments meeting; what the LEDs, clocks and charge pumps put on an RF
  line; a ground loop between USB and the bench.

**B. Does it do what it is for?**
- **B1. The standards.** Which way each faces, and what the parasitics of an 0402 on a switch throw do at 6 GHz. Is a "load" of 49.9 ohm behind a switch good enough
  to calibrate with? Is the refresh in PLAN.md section 6 sound mathematics, given the switches' repeatability and terminations that change with state?
- **B2. The loss, match and isolation.** Work out one route by hand from the data sheet and the geometry, and compare with `cascade.py`. Which assumption could be wrong by
  a decibel, or by 10 dB of isolation? Is the switches' own isolation counted?
- **B3. The meter, the link and the source,** which are not chained in any script. Work out what each delivers: level at the detector, range, accuracy;
  the link's leakage at 63.5 dB; the source's level and its harmonics.
- **B4. The DC sense.** Range, error, the empty-jack test, what 1 Mohm does to a board's bias, a jack at -25 or +25 V with the board unpowered.
- **B5. The low end.** 10 MHz with 10 nF; is anything else in the way?

**C. The circuit against the data sheets,** beyond section 4
- **C1. The MAX2871:** supplies, reference, RSET, loop filter (derive the bandwidth and phase margin again), outputs, lock detect, the lines into it while unpowered.
- **C2. The AD8317s, PE43711s, ADS7828s, TMP117, W25Q128, SN74LVC2G17, 74HC595s, WS2812Bs:** each against its own typical circuit and limits.
- **C3. Levels and edges:** 3.3 V logic on three supplies; the chain's clock through 13 registers; I2C's pull-ups and capacitance; the LED data line at 5 V less a diode.
- **C4. Every equation's inputs:** the dividers, the pads, the splitter, time constants. Assert them against the netlist.

**D. The layout** (`hardware/BenchRF.kicad_pcb`, `gen/copper.py`, `gen/rfplan.py`)
- **D1. The RF lines:** the 50.6 ohm by a second method; the ground under and beside each; every layer change's return path; stubs; the gap of ground under the jacks' parts.
- **D2. Grounding** of the 26 switches' paddles, of every shunt part, along the edges. Islands of copper that touch ground once.
- **D3. Bypassing and supplies:** each capacitor's way to its pin and its ground; the 3.3 V planes' neck-downs; control lines that cross an RF line's ground.
- **D4. The synthesizer's corner and the core regulator:** loops, neighbours, the loop filter's nets.
- **D5. DRC rules** against JLCPCB's six-layer limits: the smallest via, ring, gap, dam; filled vias in pads; copper at the edge under the jacks.

**E. Building it**
- **E1. The order package,** made in your clone: gerbers against the board, drill files, BOM codes against value, package, rating and tolerance, placements and rotations, the notes.
- **E2. The end-launch jacks:** the pads against the maker's drawing, the board's thickness against the slot, how JLCPCB would solder 24 of them on three edges, a wrench between
  jacks at 14 mm.
- **E3. Assembly:** fiducials, tooling, paste on the paddles, parts near the edge, a panel or none.
- **E4. The silkscreen:** can a person use this board without the manual? Is anything on it wrong?
- **E5. The case:** air, access to every jack and button, screws, the USB plug.

**F. The firmware and the driver**
- **F1. The hardware layer** (`firmware/src/hal_rp2350.c`), which no test reaches: pins, PIO, clocks, USB, the watchdog, flash writes while running.
- **F2. Safety:** can any sequence of commands join two instruments, leave the source on, or route to a live port without FORCE? What happens on a fault half-way through a change?
- **F3. The self-test's reasoning** (`gen/firmware_tables.py`, `judge.c`): could it pass a board with a dead route, or fail a good one?
- **F4. The commands** as a user meets them: `docs/COMMANDS.md`. What would trip up a student, or an agent that reads only that page?

**G. The whole**
- **G1. Is it the right board?** What would you leave out, or add, before spending $1,484? What will the owner wish for after a week?
- **G2. The documents:** does any number in `README.md`, `PLAN.md` or on the board disagree with another, or with its source?
- **G3. Blind gates:** plant a fault of each kind in your clone (exchange two control lines, turn a diode, cut a ground via, change a load's value) and see which check notices.

## 8. Rules of the group, as checks

From <https://github.com/gallicchio/ai-pcb-design>, the lessons of earlier boards. Say where this board breaks one.

1. Every equation's inputs come from the data sheet's row at the working frequency, guaranteed limits rather than typical ones.
2. Rate the part that JLCPCB stocks, from its own data sheet.
3. No input floats: logic, ADC channels, spare amplifiers.
4. A printed limit holds in every state the board can enter by itself.
5. At every jack: a shorted cable, a cable charged to some volts, a clip in the wrong place.
6. Back-powering: no pin is driven above a supply that is off.
7. RF: a ground via at every shunt part's ground pad; ground under every RF line on every layer it sees; no supply under an RF line.
8. A figure in a document or a review comes from a script or a page, never from memory.
9. A claim of "checked" names the script and its output.

## 9. The report, in this order

1. **The verdict, in at most ten lines:** order as it is, order after the listed fixes, or do not order. The three findings that matter most. The likeliest causes
   of a dead board, and what would catch each.
2. **The findings table,** worst first: id, severity, confidence, question number, title, fix.
3. **Each finding in full:**
   - severity: **blocker** (does not work, cannot be built, damages something), **major** (misses a claim of section 3 or stresses a part), **minor** (margin, quality), **note**;
   - the place: file and line, reference and pin, coordinates;
   - the evidence: the data sheet's page and table, or your number and how you got it;
   - the smallest fix, in the generator, a value or the order;
   - confidence: verified (you reproduced it), likely, suspected. **Do not raise a severity to be heard:** a false blocker costs more than a missed note.
4. **Section 7 answered by number,** A1 to G3. "Not checked", with the reason, is an answer.
5. **Section 4's four tables.**
6. **What you checked and found right.**
7. **What you could not check,** and with what tool or measurement it could be.
8. **Publishing concerns,** and claims in the README that their evidence does not carry.
9. **Commands, scripts and patches,** in order, so that a reader can repeat the review.

When it is complete, add the time you finished to `RUN.md`, and stop. Do not tidy up anything outside your directory.
