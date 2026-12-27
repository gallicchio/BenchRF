# BenchRF rev A: a review from the concept to the pads and the screws

Claude Opus 5.6, 2026-12-26, for Jason, before the order. **Nothing here is measured: no BenchRF exists.** Who reviewed and how: [`RUN.md`](RUN.md).

## 1. Verdict

**Order it, from the files made after this review, not from the ones before.** No fault was found that would have kept a board from working. Seven were found that could have cost parts or
boards in making or in use. All are mended: four on the board, which was placed and routed again by its generator, three in the order's papers.

| # | What | What it could have done | Mended |
|---|---|---|---|
| 1 | **The order said "Bake Components: No", and the 23 lights (WS2812B-2020-V6) are moisture level 5a** (data sheet, 2.2: 24 hours out of the bag) | Lights that crack in the oven and fail, some of them later. Found by BenchPower's session, checked here | The row says Yes, about $8. The form reads it from the parts' moisture levels and the release stops if it does not follow |
| 2 | **3.3 V 0.2 mm from the wall of all seven M3 holes,** with ground on the layers above and below | A steel thread that bites into the wall shorts a supply. Seen because BenchPower had it | 0.5 mm round each hole on every layer |
| 3 | **Nobody was asked to solder the four shell legs of the USB socket.** Their plated slots carry no paste | The socket holds by sixteen small pads until the first pull at the cable | In the assembly remark, in ASSEMBLY_REQUEST.txt, and a look at them before the first cable in JACKS_BY_HAND.txt |
| 4 | **5 V and a USB line ran bare under the USB socket's grounded steel shell,** under mask alone | One scratch shorts the board's supply | Silkscreen ink over them, a second layer. No copper moved |
| 5 | **No fiducials** | JLCPCB aligns the 26 QFNs on its rails' marks alone, 200 mm apart. A review had named it on 2026-12-23 and was answered with the rails | Three 1 mm marks on the top |
| 6 | **Ground pour up to 8.9 mm from its nearest via,** under the title block, because print keeps vias out | A patch of that size rings near 6 GHz (computed for a disc), inside the band | 134 more ground vias. The farthest place is now 4.5 mm |
| 7 | **A cable tightened with one wrench bends the board** by about 1000 microstrain beside the jack (estimate) | Cracked blocking capacitors, which stand less than 1 mm behind each jack | "Two wrenches" in JACKS_BY_HAND.txt and `mech/README.md` |

**Why eight reviews passed them:** none is a fault of the circuit. Each is in the shared guide or in a sister board's lessons, and nobody had walked the guide's list line by line for this board.
That page exists now: [`docs/GATES.md`](../../docs/GATES.md).

## 2. The concept and the parts

**Both stand; nothing to change.** Read again from `PLAN.md` and `docs/DESIGN_NOTES.md`, and against the review of 2026-12-24, whose reasons still hold.

- Four instruments to eight ports, chained for more, is the switch's own size and fits the counted jacks of the boards it will serve.
- Every port is terminated with no firmware, and the standards stand at the far end of each route, so the switches' poor match at 6 GHz is corrected where it matters.
- **What stays true and unproven:** 6.3 to 10.1 dB of loss and 46 dB between the worst two routes at 6 GHz are computed. The limit of +20 dBm at any jack is the switches' own.
- **Stock** (asked 2026-12-26, 17:57): enough of every part for 3 boards. The scarcest are the ESD diode ESD103-B1-02EL, 74 free where 24 are needed and falling since the 24th (a substitute is named in the order's notes), and the PE42482 switch, 253 free where 78 are needed.

## 3. The circuit

All of `gen/circuit.py`'s checks pass, and the pins, straps, diodes, pairs and paths by the tables that were typed apart from it. New in this review:

- **Each rail's drop on the plotted copper** (computed, 0.1 mm grid, the parts' largest currents): USB_5V 0.6 mV, VBUS 3.4, 5V_REG 54 at the source's regulator, 3V3_S 1.1, 3V3_D 0.3. The fullest via carries 126 mA, the densest copper
  0.81 A/mm. 3V3_RF was not solved: 49 mA on an inner plane, about 1 mV by estimate.
- **The controller's inputs** are switched on by the pin set-up and read with the workaround for the chip's erratum E9; the I2C bus has its recovery.

## 4. The copper and the pads

**The order's own files are the circuit.** `tools/plotted.py` (BenchPower's tool, with this board's exceptions) read the Gerber and drill files with neither KiCad nor the board file: 2250 pads of 500 parts, 410 nets, 3621 plated holes, no open, no short; the same with all copper
0.05 mm smaller. It carries 23 planted faults and finds each. The release now runs it.

| Measured on the plotted files | Here | Limit |
|---|---|---|
| Shorts and opens | none: 2,250 pads, 410 nets | none |
| Gap between two nets | 0.127 mm | 0.09 mm |
| Copper ring round a plated hole | 0.074 mm, the 46 small vias | 0.05 mm, 0.075 preferred |
| Copper to the board's edge | 0.298 mm (the jacks' own pads reach it on purpose) | 0.2 mm |
| Copper to the M3 holes | 0.5 mm, every layer | the guide's 0.5 mm |
| Copper to the USB socket's two peg holes | 0.200 mm | 0.2 mm |
| Mask between two openings | 0.100 mm, at D41 and D42 | 0.10 mm |
| Mask opening to other copper | 0.104 mm, at D41 | 0.09 mm |
| Copper of the six layers | 82, 94, 83, 85, 94, 89 % | even: quarters of a layer within 10 points |
| Ground pour from its nearest via | 4.5 mm anywhere, 2.8 mm by an RF line | the guide: 1.8 mm by a line; why not here is in the gate page |
| JLCPCB's lands over ours, by area | all 61 codes fit | |

The limits are JLCPCB's, from its capability page as read on 2026-12-24, where no other source is named.

- **RF lines:** none of 106 nets makes a detour (over 1.5 times its shortest tree and 10 mm). Width 0.32 mm and gap 0.25 mm as solved.
- **What changed from the board that was solved:** Ground and supply pours, and 134 more vias. No track, pad or part moved (`tools/same_copper.py`). On the top and on the ground layer under it, no difference is nearer than 1.9 mm to an RF line; on the two bottom layers none is nearer than 5.4 mm. 32 of the solved windows hold some of the changed ground, so three were solved again on the new board: the jacks B6 and E1B and a pair of vias. No S-parameter differs by more than 0.0043 up to 6 GHz, no reflection by more than 0.0012 (`work/resolve.py`; computed). The other 29 were not solved again.
- **Looked at by eye,** the top and the bottom in eight tiles each: all sixteen on the plots, those of the top on the final files. Nothing found that a check had not.

## 5. Mechanics

- **Seven screws,** at most 110 mm apart. A plug pushed with 10 N midway bends the board by about 0.5 mm and 400 microstrain (estimate): no foot needed.
- **H5** has a DC tap's via 3.4 mm from its middle, under mask: a 5.5 mm screw head clears it, a washer does not. The case's page says so.
- **The jacks** fit their outline drawing face by face; the slot against the board's thickness is known only when the first one goes on.
- **The case** is checked again against the new board: 0 faults, the closest place 0.30 mm between base and board.

## 6. What this review cannot settle

- How JLCPCB turns the parts: look at its placement preview, part by part, by `PLACEMENT_CHECKS.txt`.
- The charge for drilling, 3,630 holes. It shows in the cart only.
- Everything that only a board can show, and no person has reviewed it.
- **Left for a rev B,** as before: the list at the end of [`docs/REV_A_RISK.md`](../../docs/REV_A_RISK.md).
