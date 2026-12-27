# BenchRF against the shared guide's gates

[ai-pcb-design](https://github.com/gallicchio/ai-pcb-design) keeps a list of what every board is held against (`guide/verification/gates.md`), gathered from the faults of the boards before this one.
This page goes through it one by one: which script asks it here, or why it does not apply. First walked on 2026-12-26, after eight reviews. **It and the lessons of the sister boards brought up seven faults that
none of those reviews had led to mending** ([the report](../design_reviews/2026-12-26_Claude-Opus-5.6/REPORT.md)); the rows in bold are the gates that were not asked here before that day. Everything is computed or read from files: no board exists.

"Plotted" is `tools/plotted.py`: it reads the order's own Gerber and drill files, joins the copper through the plated holes and holds every pad against `gen/circuit.py`, with neither KiCad nor the board
file in between. The release runs it and stops at a fault. `--planted` puts 23 faults into the data and must find each.

## The checks no board ships without

| Asks | Here |
|---|---|
| Every power pin by voltage | `gen/circuit.py` in three states of the board, with the ranges of `gen/lib.py` from the data sheets; `tools/pin_audit/`, a second table typed from the data sheets by another reader |
| Each pair's polarity, connector to chip | One pair, USB: `tools/pin_audit/BenchRF.py`; traced by hand in [PIN_AUDIT.md](PIN_AUDIT.md) |
| Standard connectors against the standard | USB-C by JLCPCB's drawing of the ordered part (`mfg/footprint_check.py`) and by its pin names; the debug plug as Raspberry Pi has it |
| Every footprint against its part | `tools/check_lands.py` in the release: JLCPCB's drawings, and `gen/lands.json` for what JLCPCB does not place; the edge jacks once more by `tools/jack_lands.py`, face by face. **By area, on the plotted pads: `tools/pad_overlap.py`** (the RACON session's idea): the check by centres passes a pad that is turned on the spot. All 61 codes fit; 78 planted faults, 78 found |
| Parts not fitted, both ways | The 24 jacks only, which Jason solders. What the board does without them: `mfg/order_form.py`, JACKS_BY_HAND |

## The numbered gates

| Gate | Asks | Here |
|---|---|---|
| 1, 4 | ERC; no overlaps on the sheets | `gen/draw.py`, `tools/sch_text_check.py` |
| 2, 3 | Pins against the figure; every path walked | `tools/pin_audit/`, `tools/path_walk.py` ([PATHS.md](PATHS.md)), `tools/straps_check.py` |
| 5 | DRC as strict as the house, with parity | `tools/pcb_check.py`, on the file that is shipped |
| 6 | Pads where KiCad puts them, a 3D model each | `mfg/footprint_check.py`; the ray-traced pictures looked at |
| 7, 10, 18 | Silkscreen; revision and date | `gen/silk.py` stops at a label it cannot place; each of the 68 printed names at a jack stands nearest its own (measured 2026-12-26); `gen/board_info.py` is the one source of name, revision and date |
| 8, 9, 12, 17 | Codes, stock, placements, the hand's list, the release read | `mfg/make_release.py`, `tools/check_order_notes.py`. **The parts' moisture level (`MOIST` in `mfg/order_form.py`) decides "Bake Components": the notes said No with lights of level 5a** |
| 11, 16 | Rails against their current; copper balance | The drop computed on the plotted copper on 2026-12-26 (`work/drop.py` in that review): 54 mV at the most, 126 mA in the fullest via, 0.81 A/mm in the densest copper. **Balance: plotted, F_Cu 82 % (80 84 80 83); In1_Cu 94 % (94 94 94 94); In2_Cu 83 % (78 83 84 86); In3_Cu 85 % (84 87 84 86); In4_Cu 94 % (94 95 94 94); B_Cu 89 % (89 90 89 89)** |
| 13, 14 | No one-pin nets; the design's sums against the netlist | `gen/circuit.py`; `sim/spice/extract.py` reads its values from the circuit |
| **15** | Fiducials, layer markers, paste | **There were no fiducials. Plotted, "marks": three, as footprints: drawn circles got J4's net name in the Gerber file. 2,456 paste openings, each on a pad that takes a part.** No layer markers: with two inner layers exchanged every net would still be whole, and the jacks would match worse. The files' names and the job file give the order |
| 19 | Clock lengths against the last revision | The first revision |
| **20** | Every net class binds the nets it was written for | **Plotted: 114 patterns, none binds nothing** |
| 21 | Vias in every exposed pad | Counted on 2026-12-26 (`work/ep.py`): switches and attenuators 9, controller 9, synthesizer 9, detectors 2 and 3, registers 2 |
| 22, 34 | Launches; the plotted copper against what was solved | `tools/jack_lands.py`, `tools/ground_check.py`, plotted (nets, gaps); `tools/same_copper.py` against the board that was solved |
| 23 | Every PDF fills its page | `gen/draw.py`'s pages looked at |
| 24 | Detours of RF nets | Measured on 2026-12-26 (`work/detour.py`): none of 106 is over 1.5 times its tree and 10 mm |
| 25, 31 | Every RF path simulated as laid out; the isolation budget | `sim/aslaid/cascade.py`, in every build |
| 26, 27 | Matching and shunt parts at their pads, each with its ground via | `tools/ground_check.py` (3); there is no matching network on this board |
| 28 | Bias chokes and ferrites | None |
| 29 | Supply islands | Three 3.3 V supplies, the source's own switched off when idle; In3 is ground along both jack edges |
| **30** | Stitching of the pours | Beside lines `tools/ground_check.py`, 4 mm along the copper on each side, from field solves. **Everywhere: plotted, "loose": F_Cu anywhere 4.5 mm at (175.80, 65.40); F_Cu by a line 2.8 mm at (21.00, 6.20); B_Cu anywhere 4.5 mm at (175.80, 65.40); B_Cu by a line 2.3 mm at (147.40, 20.60). It was 8.9 mm under the title block.** Looser than the guide's 1.8 mm within 10 mm of a line: to reach 2.0 mm takes 900 more vias on a board that already pays for its holes, and what the solves showed to matter, the strips between lines, is held to 4 mm |
| 32 | Every RF line segment on the filled board | `tools/ground_check.py`, `sim/aslaid/cascade.py` |
| 33 | Ground under accurate analog lines | The DC taps have none to speak of: 1.1 Mohm into buffers, 12 bits, slow |
| **35** | Every neck opened and the nets joined again | `tools/etch_check.py` on the board file at 0.04 mm; **plotted, "necks", at 0.05** |
| Solder mask | Strips and copper beside openings | `tools/mask_dams.py` in the release, and plotted, "mask" |

## Beyond the list, asked since 2026-12-26

| Asks | Why |
|---|---|
| **0.5 mm from an M3 hole's wall to any copper, on every layer** (plotted, "holes") | A 3.3 V plane stood at 0.2 mm at all seven holes, ground above and below it, and a steel screw goes in |
| **No copper but ground bare under the USB socket's shell** (plotted, "shell") | 5 V and a USB line run there under mask alone. Now under silkscreen ink too |

What no gate can settle: nothing is measured, and no person has reviewed the board.
