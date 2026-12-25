# BenchRF rev A: review by eye, 2026-12-24 evening

Reviewer: Claude Opus 5.6, a sub-agent of the big-plans session. Read only: nothing in any repository was changed.
Reviewed: `hardware/BenchRF.kicad_pcb` (same bytes as `src/`), the 16 schematic pages, the order in `mfg/release_jacks_by_hand/` (commit 7418ecd), its Gerber zip.
Own pass first, the five earlier reviews afterwards. Nothing here is measured. Coordinates are the board file's (board = x 50..250, y 60..134 mm).

## Verdict

**No finding of rank A or B.** Three of rank C, two of rank D. None moves copper or changes an order file; all three C are lines of text in `JACKS_BY_HAND.txt`.
**I would order this board tonight,** from `mfg/release_jacks_by_hand/`, after the checks its own notes ask for (stock on the day, placement preview, production file).

## Findings

### C1. Nothing in the hand-soldering checks proves a jack's centre joint (certain that the list lacks it)
- **Where:** `JACKS_BY_HAND.txt`, "AFTER"; all 24 jacks.
- **What:** the list has an ohmmeter for *shorts*, a magnifier, `*TST?` with nothing plugged in, and "every empty jack reads about 1.25 V, OPEN". A jack whose pin
  is not soldered is also an empty jack: the 1.25 V comes from the tap on the board's side of the joint (R80x1/R81x1 on net BJx/IJx). I expect `*TST?` not to
  tell either (its jack steps end at an open; read in `gen/firmware_tables.py`, not simulated).
- **On the bench:** a pin that only touches its land works, then changes when a cable is turned. It would first show in PLAN test 5 (network analyzer), or later as a route that does not repeat.
- **Smallest cure:** one line: screw a short or a 50 ohm load on each of B1-B8 and I1-I4; `:MEASure:VOLTage?` must go from about 1.25 V to about 0 V, also while the
  plug is wiggled. The E and AUX jacks have no tap: ohmmeter from the centre contact to the near pad of the capacitor behind it (C1221 at J21, C1231 at J31, and so on).

### C2. The soldering note warns of the LED and not of the other small parts beside the lands (certain)
- **Where:** `JACKS_BY_HAND.txt`, steps 4 and 5. Distances from the board file, land edge to pad edge.
- **What:** behind every RF jack's centre land, on the same copper, stands the blocking capacitor (C1201 at J1: 0.69 mm), and at B1-B8 and I1-I4 also the DC tap's
  resistor (R8011 at J1: 0.65 mm). At J41 and J42 the protection diodes D41 (55.2, 78.3) and D42 (55.2, 92.2), 0.6 x 0.3 mm parts, stand 0.81 mm beyond the end of a ground
  leg's land, and R904 0.67 mm behind J42's centre land.
- **On the bench:** a broad tip at 350 to 380 C can melt those joints and push a part off. The 1.25 V reading does not see a lifted blocking capacitor.
- **Smallest cure:** one line: keep the tip on the outer 3 mm of each land, and look at the two parts behind the pin, and at D41/D42, afterwards.

### C3. "It slides on without force" is not promised by the drawing (to be checked with a jack in hand)
- **Where:** `JACKS_BY_HAND.txt`, "BEFORE THE FIRST ONE"; `datasheets/amphenol_132322_C42394535.pdf`.
- **What:** the slot is 1.73 mm, and the drawing's general tolerance for that size is +-0.20 mm, so 1.53 mm at worst. The stack-up is 1.5544 mm and the order allows 1.45 to 1.70.
  The jack is made for a 1.57 mm board, so a normal one fits. The tolerance of the board was raised before (Astra 15, answered "a jack is to be tried on a bare board"); the note for the hand work does not say so.
- **Smallest cure:** one line: try a jack on one of the two unassembled boards first, and solder the first one there as practice.

### D1. Three RF lines have foreign copper nearer than their 0.25 mm gap (certain; harmless)
T2_P8 to R611 pad 1, 0.17 mm at (146.2, 114.25); T3_P1 to R621 pad 1, 0.17 mm at (152.8, 114.25), and to C621, 0.18 mm; T2_X2's via to M1_V1's via, 0.165 mm at (140.2, 115.55).
Each is about half a millimetre long. Leave it.

### D2. Chip names between two chips (certain; looks)
"E3" over "P3" at (129, 77.5 and 79.05) and "E5" over "P5" at (157, ...) stand between the two switches they name. Each is nearer to its own chip. Leave it.

## Looked at and found right

**Schematic, all 16 pages at 130 dpi, then the board's nets by script**
- PE42482, 26 times: every pin against Table 9 and Figure 23; the codes against Table 5 with LS = 0; the pull resistors give "all off, terminated".
- 74HC595, 13 times: Q0-Q3 and Q4-Q7 go to V1-V4 of the two switches named, chain SR_DAT, U71 to U83, read-back; OE, latch, clock and reset common.
- Pin tables read this evening and compared with the board's nets: RP2354A (Figure 2, all 60 pins), MAX2871, PE43711, AD8317, ADS7828 (two different addresses), TMP117, SN74LVC2G17, USBLC6,
  W25Q128, WS2812B-2020-V6, SiT1602, 74HC595, TLV9004 (14 pins), TPS7A20 (SOT-23-5).
- MAX2871: unused output B tied to its supply, as its p. 16 asks; NOISE_FILT, BIAS_FILT, REG 1 uF.
- DC: every RF jack has its series capacitor before the first switch; no DC on any switch or attenuator RF pin.
- Diodes D90, D100 (cathode bar at pad 1, towards the load); L1's dot at the 1.1 V end, as in Raspberry Pi's Figure 4 turned by 180 degrees.

**Marks, names, room**
- The silkscreen's pin-1 mark is at pin 1's corner on every IC (by script: nearest pad, and by eye on the assembly drawing and the render).
- All 24 names agree with the nets, top and bottom: B1-B8; E1B E1A E2B E2A AUX1 I1-I4 AUX2 E3A E3B E4A E4B; TRIG IN at y = 75, TRIG OUT at y = 89.
- Screws: nothing but ground within 3.3 mm of any hole's centre (nearest: DC_B7's via, 3.38 mm at H5). An M3 head fits, a 7 mm washer does not (known).
- Wrench: 14 mm pitch, head 18 mm wide at most (known, `mech/README.md`). Iron: 7.6 mm free between neighbouring flanges, with only the LED in it.

**Copper**
- **The ground strip under each launch is in the order's own Gerbers:** In1 has copper from 0.30 to 0.55 mm from the edge at all 22 RF jacks and is open from there to 4.25 mm;
  In2, In3, In4 open; bottom solid (point-in-polygon on the zip's files).
- Every RF line, sampled each 0.05 mm across +-0.35 mm: the reference plane is whole beneath, apart from the drawn openings at the jacks and at the bleed resistors, and small bites of neighbouring vias' openings at the side (12 lines).
- Lines 0.32 mm all along, no stubs, corners chamfered. 70 RF vias, each with at least 2 ground vias within about 1.1 mm.
- LED, sense and reference tracks that pass under the launches run behind In1 or outside the openings.
- Closest copper of two different routes: 0.68 mm at the switches' fan-outs, 0.42 and 0.56 mm at a via of SOURCE and SRC_A beside T4_X4. Shared logic vias near two routes: I estimate -78 dB or less.

**Hand soldering and order files**
- The lands fit the 132322's drawing (centre 1.50 x 4.25, ground 1.50 x 3.95 at +-2.77 mm). Mask is open on 24 centre, 48 top and 48 bottom ground lands, exactly their size. No paste on any.
- Lands run solid into the planes with three filled holes each. The note's broad tip, flux and 100 C from below are plausible, not proven.
- BOM and placement file: the same 468 parts, no SMA jack in either, every LCSC code as in the board's list. `hand_solder.csv` lists the 24.
- `ASSEMBLY_REQUEST` is in the zip; tab positions on the left edge stay clear of J41, J42 and J51. Both remarks fit in 200 characters. 3437 + 46 = 3483 holes.

## Known and settled, not counted
LED 0.4 mm from a ground land; no ESD diode on the south jacks; leak between neighbouring jacks (-47 dB at 6 GHz: `HANDOFF.md` leaves that to Jason before the order); 1.1 V capacitors far from their pins;
U4's copper; 0.10 mm of mask at D41/D42; RUN open; I2 and I3 open without firmware.

## Not looked at
Firmware, driver, route layer, the case's model, the field solves (not run again), stock and prices tonight, JLCPCB's preview. KiCad's rule check was not run again. No web search was used.
