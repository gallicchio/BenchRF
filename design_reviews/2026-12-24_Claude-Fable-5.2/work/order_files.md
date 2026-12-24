# Order files: review

Reviewer: Claude Fable 5.2, 2026-12-24. Scope: what the factory builds from, in `mfg/release/` (written 2026-12-23
20:06 to 20:09, after the board file of 19:57; no later commit touches `gen/`, `hardware/` or `mfg/`).
Nothing here is measured. "Computed" means by my own scripts from the board file, the Gerbers and JLCPCB's drawings;
they did not use the repository's checkers.

## Verdict

I found no blocker and nothing major: every code is the part its footprint was drawn for, the land patterns agree with
the makers' drawings but for two harmless differences (findings 4 and 6), the BOM, the placement file, the Gerbers and
the drill files agree with the board, and every rotation is the one that lays JLCPCB's own drawing of that code pad for
pad on the footprint. Two cheap changes should go in before the order: say in the remark which holes are to be filled
and capped (the paste of all 28 pSemi QFNs is printed straight onto their paddle holes), and take the solder paste off
the jack lands.

## Findings

### 1. MINOR (the consequence would be major; the likelihood I could not establish). The paste of 28 QFNs is printed onto holes that only work if JLCPCB fills and caps them, and the order text does not say which holes those are

- **What.** In the pSemi QFN-24 footprint (26 x PE42482, 2 x PE43711) the nine paste windows of the paddle sit exactly
  on the nine paddle holes: both are at (0, +-0.9) x (0, +-0.9) mm. With filled and capped holes that is fine. With
  open 0.25 mm holes each barrel (0.079 mm3, computed) can swallow the whole solder of its window (0.68 x 0.68 x
  0.1 mm of paste, about 0.023 mm3 of metal, estimate), and every RF switch would sit on a starved ground paddle.
  A further 580 ordinary vias stand in solder lands (computed: 0402 capacitors 172, 0402 resistors 79, jacks 144,
  LEDs 67, resistor arrays 52, 74HC595 26, TLV9004 22, MAX2871 9, AD8317 5, test points 4).
- **Why it is not simply covered by "Epoxy Filled & Capped".** The 252 pSemi paddle holes and the 9 under U1 are pads
  of a footprint, so the drill file gives them their own tool, marked as component holes and not as vias:
  `mfg/release/gerbers/BenchRF-PTH.drl` lines 9 to 16: T1 0.200 and T2 0.250 `ViaDrill`, T3 0.250 and T4 0.600
  `ComponentDrill`. JLCPCB's help page on via covering says "original CAD files are preferred over Gerber files as this
  lets us know which holes are vias and which are solderable through-holes", and for Gerbers asks for the diameter in
  the order remark ("Specify diameter of plugging hole in order remarks"; "you can specify to fill all vias of a
  particular diameter"; https://jlcpcb.com/help/article/pcb-via-covering, read 2026-12-24 through a summarising
  reader, which relayed these sentences as quotations). The remarks in
  `FABRICATION_NOTES.txt` say nothing about it.
- **Evidence.** `gen/footprints.py` line 76 (paste pads on the via grid); board file, U11: pads "25" `thru_hole` 0.45/0.25
  at the same nine places as the nine `F.Paste` pads of 0.68 mm; `BenchRF-F_Paste.gbr`, U11 at (77.6, 22.6): nine
  flashes of 0.68 x 0.68. U1 is different and safe either way: Raspberry Pi's footprint covers its nine holes with
  mask on both sides and puts its paste windows between them.
- **Established / inferred.** Established: the geometry, the drill attributes, what JLCPCB's page asks for. Inferred:
  that an open hole would rob the joint. Not established: what JLCPCB's CAM does with T3 without a remark. Most likely
  it fills every 0.25 mm hole alike.
- **Fix.** Add to the board remark: "Every plated hole of 0.20 and 0.25 mm is a via, the nine in the centre pad of each
  QFN-24 included: epoxy fill and cap all 3483. Only the four 0.6 mm slots at J51 stay open." Ask for it to be
  confirmed with the production file. (In a later revision the paste windows could go between the holes, as Raspberry
  Pi's do.) Do not change the via covering to save the drilling charge: 841 holes stand in lands.

### 2. MINOR. Solder paste on all 120 jack lands, top and bottom, of a part that cannot be reflowed in place

- **What.** The end-launch jack clamps the edge, so it goes on after reflow by hand, by JLCPCB or by the owner. The
  paste file nevertheless opens all three top lands of each jack, and there is a bottom paste file holding nothing but
  the 48 bottom lands, in an order with a top stencil only.
- **Evidence.** `BenchRF-F_Paste.gbr`: 72 flashes on J*, 1.5 x 4.25 (24) and 1.5 x 3.95 (48), e.g. the three of J1, whose
  CPL place is (51.0, 74.0).
  `BenchRF-B_Paste.gbr`: 48 flashes of 1.5 x 3.95 and nothing else. `gen/footprints.py` line 101
  (`"%s.Cu" "%s.Paste" "%s.Mask"`).
- **Why it matters.** The top lands come out of reflow with a dome of solder (about 0.05 mm mean, more at the crown;
  estimate for a 0.1 mm stencil) in a slot of 1.73 mm that the notes already call tight for a board of up to 1.70 mm.
  The jack then has to be pushed over the domes or the lands wicked first. The bottom paste file does nothing but
  invite a question about a second stencil.
- **Fix.** Drop `F.Paste` and `B.Paste` from the jack's pads. Nothing else changes.

### 3. NOTE. L1 is the one part whose rotation follows a dot and not the pad numbers

- **What.** JLCPCB's drawing of C42411119 numbers its pads 1 left, 2 right, like the footprint, and draws the polarity
  dot on the right-hand pad, its pad 2. The placement file turns the part by 180 degrees from KiCad's angle (CPL 0,
  KiCad 180) so that JLCPCB's dot lands on the 1V1 pad, where Raspberry Pi's figure has it. By pad number it would be
  the other way round.
- **Evidence.** Hardware design with RP2350, Figure 4 (p. 6): dot on pad 1, +1V1. Board: L1 at (63.0, 101.2) rot 180,
  pad 1 = 1V1 at (63.7, 101.2), dot on `F.Fab` at local (-0.7, +0.55), so at the upper right on the board. JLCPCB's
  drawing (live copy fetched 2026-12-24, same as the cached one): dot upper right at 0 degrees.
  `BenchRF_cpl_jlcpcb_upload.csv` line 257: `L1,13.000mm,32.800mm,Top,0`.
- **Judgement.** Following the dot is the right reading, and I agree with the file. It still rests on JLCPCB's drawing
  being how the reel is loaded. If it is wrong the part is not harmed; Raspberry Pi reports poor regulation of the
  core supply.
- **Fix.** None to the files. In the preview, and on the first board under a loupe: the dot belongs on L1's 1V1 end,
  which is its right-hand end with the jacks J1 to J8 at the top, on the side toward those jacks (CPL 13.7, 33.35)
  and beside the silkscreen dot.

### 4. NOTE. U93 (TMP117): the centre pad is soldered, and TI asks that it not be

- **What.** The footprint `WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm` has a centre land on GND with two paste windows. TI's land
  pattern for this package, DRV0006B, has six lands and no centre land (tmp117.pdf, SNOSD82D, p. 41), and the text says:
  "The package thermal pad is not connected to the device ground and should be left unsoldered for best measurement
  accuracy. If the thermal pad is soldered, it must be left floating or grounded."
- **Effect.** Allowed (it is grounded), nothing breaks. The accuracy figures are given with the pad unsoldered.
- **Fix.** If the last tenth of a degree matters, take the paste off pad 7 of U93; otherwise leave it.

### 5. NOTE. The 24 centre lands reach the board's edge; JLCPCB's rule is 0.2 mm, and the sentence that says it is meant is not in a remark

- **Evidence.** `BenchRF-F_Cu.gbr`: 24 flashes of 1.5 x 4.25 end at the outline (computed: distance 0). Everything else
  on all six layers is 0.3 mm or more from the edge (48 ground lands a side at 0.30, pours at 0.3 or more). JLCPCB's
  capability page: copper 0.2 mm from a routed edge. `FABRICATION_NOTES.txt` has "Pads that meet the board's edge are
  meant to" as a line for the reader, not inside a "Remark to paste".
- **Effect.** JLCPCB may trim the 24 lands back by 0.2 mm or hold the order to ask. Either is harmless electrically
  (the pin is 3.81 mm long); a hold costs days.
- **Fix.** Put the sentence in the remark, and say that trimming to their rule is accepted.
- **Related, not established.** Amphenol's drawing of 132322 draws the lands starting a little in from the board's edge
  (in my 500 dpi render about 0.4 mm for the centre land and 0.7 mm for the ground lands) but does not dimension it. The
  footprint's 0 and 0.30 mm are a reasonable reading.

### 6. NOTE. D41, D42 (DSN0603-2): the mask web between the two lands is 0.10 mm, JLCPCB's stated minimum for green

- **Evidence.** `BenchRF-F_Mask.gbr`, D41 at (5.2, 55.7): two openings of 0.38 x 0.30, 0.10 mm apart (computed). Every other
  web on the board is 0.14 mm or more (pSemi QFN 0.14, resistor array 0.15, RP2350 0.17). Nexperia's own footprint
  (PESD5V0R1BSF, Fig. 14) uses one opening round both lands, and lands of 0.14 x 0.24 where this board and JLCPCB's
  drawing have 0.20 x 0.28.
- **Effect.** At worst JLCPCB merges the two openings, which is what Nexperia draws. No action.
- **Already known:** `design_reviews/README.md`, LAY-04, left as it is.

### 7. NOTE. The jacks: handled consistently in the files, and still unconfirmed by JLCPCB

- `hand_solder.csv` holds its header only, by intent (`mfg/make_release.py` line 47: `HAND = {}`, "JLCPCB fits everything,
  the 24 edge jacks too"). The 24 jacks are one BOM row (C42394535) and 24 CPL rows. JLCPCB has no drawing of C42394535,
  so the preview shows nothing there, and it lists the part as plug-in.
- The notes already demand JLCPCB's answer in writing before the order. If the answer is no, deleting the J rows from BOM
  and CPL is the whole change; with finding 2 fixed the bare lands are then ready for an iron.
- **Already known:** `design_reviews/README.md`, Astra 33 and MFG-04, open. The thickness against the 1.73 mm slot is
  Astra 15.

### 8. NOTE. Small things, none of which stops a board

- J51: the board's edge is 0.21 mm inside the edge HRO draws (the edge is at footprint y = 2.45; HRO's 5.79 mm from the
  rear pegs gives 2.66). The socket stands out 0.21 mm further. Same footprint as on the owner's other boards.
- The zip holds two drill maps as Gerbers (`BenchRF-PTH-drl_map.gbr`, `BenchRF-NPTH-drl_map.gbr`). JLCPCB needs neither;
  if its viewer shows them as stray layers, leave them out. Not established that it does.
- 84 silkscreen strokes are 0.12 mm wide (KiCad's library outlines); JLCPCB's page gives 0.15 mm. Cosmetic.
- BOM row 4.7 uF: C12 and C13 are `C_0402_RPi_wide` on the board, the row's footprint column says
  `C_0402_1005Metric`. Same code C23733, same part; JLCPCB does not read that column.
- The two 1.2 mm slots of J51 are exactly twice their 0.6 mm width, JLCPCB's stated minimum ratio. (The slot's length
  against the maker's is already in `design_reviews/README.md`, Astra 43.)

Findings 1 to 5 are in none of the tables of `design_reviews/README.md`, which I read only after writing the above.

## Checked and found right

### Parts with more than two pads, and polarised two-pad parts

Method for the last column. From JLCPCB's own drawing of each code (`mfg/jlc_footprint_cache.json`; for the eight codes
marked + I fetched it again on 2026-12-24 and the pad tables were identical) I found the quarter turn that lays its
pads, by number, on the footprint's, and compared it with (CPL rotation minus KiCad rotation) for every instance. They
agree for every part; each type has a single difference across all its instances. "A" = maker's drawing, JLCPCB's drawing
and the CPL all agree, by my calculation; what is left is that JLCPCB loads the reel as it draws the part, which only
the preview and the first board can show. The notes say J51, J52, L1, U1 to U4 and U94 were already read in a preview.

| Ref (n) | Code | Maker's part, package (JLCPCB's record) | Land pattern | Pin 1 and numbering | CPL - KiCad; fit; status |
|---|---|---|---|---|---|
| U11.. (26) | C5121458 + | PE42482A-X, QFN-24 4x4 | ok: viewed DOC-75785-5 Fig. 24: 24 x 0.60 x 0.30, pitch 0.50, 4.40 over rows, paddle 2.75; footprint identical | ok: Fig. 23, pin 1 top left, counter-clockwise; nets of all 26 read (GND pins, VDD 8, V1-V4 9-12) | 0; 0.013 mm; A. Tape (Fig. 26) also has pin 1 top left |
| U61, U62 (2) | C470929 + | PE43711B-Z, QFN-24 4x4 | ok: viewed DOC-84940 Fig. 36, same land | ok: Fig. 35; nets read (2, 3 = 3V3, 5 RF1, 14 RF2, 16-18 serial) | 270; 0.098; A |
| U1 (1) | C41378174 + | RP2354A, QFN-60 7x7 | Raspberry Pi's own footprint; agrees with JLCPCB's land (61 pads) within 0.126; data sheet drawing not re-measured | by JLCPCB's drawing; previewed before | 0; 0.126; A |
| U71.. (13) | C730243 + | 74HC595BQ,115, DHVQFN-16 2.5x3.5 | ok: viewed SOT763-1: 1 and 16 on one short end, 8 and 9 on the other | ok; nets of U71 read (8 GND, 16 and 10 3V3, 11-14 control) | 270; 0.029; A |
| U65 (1) | C7458627 + | MAX2871ETJ+T, TQFN-32 5x5 | ok: viewed 21-0140, T3255+5: e 0.5, D2/E2 3.10 | ok: all 32 nets against p. 11 | 0; 0.062; A |
| U63, U64 (2) | C578693 + | AD8317ACPZ-R7, LFCSP-8 2x3 | ok: viewed CP-8-23; paddle land 0.61 x 2.2 for a paddle of 0.45 x 1.74 (0.60 x 1.89 at most), 0.2 mm clear of the pin lands | ok: 1-4 down the left, 5-8 up the right; nets read | 270; 0.038; A |
| U93 (1) | C699536 | TMP117AIDRVR, WSON-6 2x2 | six lands within 0.09 mm of TI's DRV0006B (viewed, p. 41: 0.45 x 0.30 at +-0.975; here 0.375 x 0.40 at +-0.887); centre land: finding 4 | ok: Table 5-1; ADD0 on SDA | 0; 0.141; A |
| U91, U92 (2) | C701650 | ADS7828EB/2K5, TSSOP-16 | KiCad's standard; agrees with JLCPCB's land within 0.003; drawing not viewed | ok: pin table, 16 nets | 270; 0.003; A |
| U96-98 (3) | C2058050 | TLV9004IPWR, TSSOP-14 | KiCad's standard; within 0.063; drawing not viewed | ok: 4 V+, 11 GND, four followers | 270; 0.063; A |
| U94 (1) | C97521 | W25Q128JVSIQ, SOIC-8 208 mil | KiCad's 5.3 mm SOIC (lands +-3.59, 1.63 long); within 0.057; drawing not viewed | ok: 8 nets | 270; 0.057; A, previewed before |
| U2-U4 (3) | C2862740 | TPS7A2033PDBVR, SOT-23-5 | KiCad's standard; within 0.045 | ok: 1 IN, 2 GND, 3 EN, 5 OUT | 180; 0.045; A, previewed before |
| U5 (1) | C10429 | SN74LVC2G17DBVR, SOT-23-6 | KiCad's standard; within 0.011 | ok: 2 GND, 5 VCC | 270; 0.011; A |
| D51 (1) | C7519 | USBLC6-2SC6, SOT-23-6 | same | ok: 2 GND, 5 VBUS, 1/6 and 3/4 the pair | 270; 0.011; A |
| D101-123 (23) | C52917434 + | WS2812B-2020-V6, 2020 4 pads | ok: viewed p. 2: 0.7 x 0.7 lands | ok: the footprint is the data sheet's top view turned half a turn, same handedness (DI, GND, DO, VDD clockwise); nets of D101 read | 0; 0.050; A |
| Y2 (1) | C70743 | SIT1602AI-22-33E-25.000000D, 3.2x2.5 | ok: viewed pp. 8-10: 2.2 x 1.9 between lands | ok: 1 OE (to 3V3), 2 GND, 3 OUT, 4 VDD | 0; 0.000; A |
| Y1 (1) | C20625731 | ABM8-272-T3, 3.2x2.5 4 pads | KiCad's standard; within 0.001 | 1 and 3 crystal, 2 and 4 GND: the same after half a turn | 0; unpolarised |
| RN.. (26) | C25725 | 4D02WGJ0103TCE, 4 x 0402 convex, 10 k 5 % | KiCad's standard; JLCPCB's pads within 0.073 by position | JLCPCB numbers this one clockwise; each resistor lies across the body, so it does not matter | 90; unpolarised |
| L1 (1) | C42411119 + | AOTA-B201610S3R3-101-T, 0806 | Raspberry Pi's footprint | dot on 1V1 as in RPi's Fig. 4 | 180, by the dot: finding 3 |
| D90 (1) | C64885 | B5819W, SOD-123 | KiCad's standard; within 0.042 | pad 1 cathode on 5V_REG, anode VBUS; JLCPCB's pad 1 is the barred end | 0; A |
| D100 (1) | C95872 | M7, SMA | KiCad's standard; lands 0.2 mm nearer the middle than JLCPCB's | pad 1 cathode on VLED, anode VBUS; same | 0; A |
| D1-D8 (8) | C535146 | ESD103-B1-02EL, TSLP-2-20 | ok: viewed Infineon Fig. 14: copper 0.6 x 0.35, stencil 0.45 x 0.28; footprint the same | bidirectional | 0; unpolarised |
| D41, D42 (2) | C461221 | PESD5V0R1BSF, DSN0603-2 | KiCad's standard = JLCPCB's land (0.20 x 0.28); larger than Nexperia's Fig. 14: finding 6 | bidirectional | 0; unpolarised |
| J51 (1) | C165948 | TYPE-C-31-M-12 | KiCad's standard; within 0.001 once JLCPCB's datum, 1.572 mm from the footprint's, is allowed for (CPL 4.022 against 2.450: right) | 16 pads, shell slots 0.6 x 1.2 and 0.6 x 1.7 | 0; A, built before |
| J52 (1) | C160389 | BM03B-SRSS-TB, JST SH 3 pins | KiCad's standard; within 0.063 | 1 SWCLK, 2 GND, 3 SWDIO | 180; A, previewed before |
| SW1-3 (3) | C720477 | TS-1088-AR02016 | KiCad's standard; within 0.041 | the same after half a turn | 0; unpolarised |
| J1.. (24) | C42394535 | Amphenol 132322, end launch | ok against Amphenol's drawing (viewed at 500 dpi): three lands 1.50 wide at 2.77, two below 5.54 apart, slot 1.73 | body outward on every edge: J1-J8 top, 14 bottom, J41 and J42 left | no JLCPCB drawing; fitted by hand; the edge fixes its direction |

### Two-pad parts: value, package and code, every type

All 36 codes read against JLCPCB's record of 2026-12-23 (`tools/jlc_cache.json`); none differs in value, tolerance,
voltage or package from the BOM row: C1525 100 nF 16 V X7R, C15195 10 nF 50 V, C1546 100 pF C0G, C52923 1 uF 25 V,
C19702 10 uF 10 V 0603, C23733 4.7 uF 10 V X5R, C880605 47 nF, C14442 1 nF, C1548 15 pF, C12220 150 pF, C1555 22 pF,
C190579 330 pF, C93654 6.8 nF; resistors C2073524 49.9 R 0.1 %, C852472 100 k 0.1 %, C844260 100 R 0.1 %, C25744 10 k,
C11702 1 k, C133039 1.1 M, C25104 330 R, C2079459 24.9 R, C25105 33 R, C25741 100 k, C2076780 16.5 R, C25879 2.2 k,
C25905 5.1 k, C25100 27 R, C25123 510 R, C49655028 93.1 R, C52037 82.5 R, C25076 100 R, C25897 49.9 k, C25900 4.7 k,
C2909387 820 R, C4109 2 k, C382278 0.47 R 0805. Two of them (C2079459, C49655028) have no JLCPCB drawing; both are
plain 0402 resistors.

### BOM, placement file and board

| Check | Result |
|---|---|
| Footprints on the board | 504; 492 fitted, all on the top; 12 not fitted and in neither file: H1-H7 (holes), TP1-TP5 (test pads) |
| BOM | 62 rows, 62 codes, 492 references, none twice; every reference carries the code the board file gives it |
| CPL | 492 rows, each reference once, none missing, none extra, all "Top" |
| Position | CPL = (board x - 50, 134 - board y) for 491 parts; J51 shifted by JLCPCB's datum; same origin as Gerbers and drill |
| Rotation | one correction per part type over all instances (table above) |
| Stock on 2026-12-23 | thinnest: PE42482A-X 276 for 78, ESD103 136 for 24 |

### Fabrication data (all computed from `mfg/release/gerbers/`; the zip holds the same 18 files byte for byte)

| Item | Result |
|---|---|
| Layer set | 13 Gerbers: six copper marked L1 Top, L2-L5 Inr, L6 Bot in their X2 headers; two masks, two pastes, two legends, profile; PTH and NPTH drill; job file |
| Inner layers | In1 and In4: one GND plane each, no tracks. In2: GND fill and control tracks. In3: 3V3 pours and tracks. As `gen/stack.py` and the job file (6 layers, 1.6 mm, ENIG, JLC06161H-7628 thicknesses) |
| In step with the board | every pad and via of the board file has its flash on F.Cu and B.Cu; all 3496 holes match by place, size and plating |
| Outline | four lines and four arcs of radius 2, closed, 200 x 74 |
| Drill | PTH 0.20 x 46, 0.25 x 3437, 0.6 x 4 slots (G85); NPTH 0.65 x 2, 3.2 x 7: the notes' figures |
| Paste | every land of every fitted part has paste; none on TP1-TP5 or the holes; none on no land. On the jacks: finding 2 |
| Paddle paste | pSemi QFN 55 % in nine windows; 74HC595 62 %; AD8317 63 %; MAX2871 63 %; TMP117 62 %; RP2350 38 % (Raspberry Pi's pattern) |
| Mask | an opening on every land, both sides; none anywhere else; no via is opened (all 3222 covered both sides unless in a land; the paddle holes are covered on the bottom) |
| Silkscreen | cut back from every mask opening (plotted with the mask subtracted); all inside the outline |
| Copper to the edge | 0.3 mm or more on all six layers, except the 24 centre lands (finding 5) |
| Vias in lands | 580 vias and 261 paddle holes: finding 1 |

### `FABRICATION_NOTES.txt` against JLCPCB's capability page

Read 2026-12-24 at https://jlcpcb.com/capabilities/pcb-capabilities through a summarising reader: the limits below are
its paraphrase, to be read once more on the page before paying.

| Item | Board (computed from the files) | JLCPCB, multilayer | |
|---|---|---|---|
| Smallest hole | 0.20 mm | 0.15 | ok |
| Via land | 0.35 on 0.20 (46), 0.45 on 0.25 (3168), 0.6 on 0.25 (8) | hole + 0.1, 0.15 preferred; ring 0.05 min, 0.075 preferred for filled vias | ok, the 46 at the preferred ring |
| Track | 0.15 mm narrowest on every layer | 0.09 | ok |
| Space | rule 0.127; not re-measured by me | 0.09 | by the board's own DRC |
| Hole to hole, wall to wall | 0.274 smallest; 30 pairs under 0.30 | 0.2 between vias | ok |
| Copper to routed edge | 0.30; 0 at 24 lands | 0.2 | finding 5 |
| Mask web | 0.10 at D41, D42; else 0.14 or more | 0.10 green | finding 6 |
| Plated slot | 0.6 wide, 1.2 and 1.7 long | 0.35 to 0.5 wide by source; length twice the width | ok, at the ratio |
| NPTH | 0.65 and 3.2 | 0.50 | ok |
| Component hole ring | J51's shell 0.20 | 0.15, 0.20 recommended | ok |
| Filled and capped | holes 0.20 and 0.25 | up to 0.5 | ok |
| Thickness | 1.6; remark asks 1.45 to 1.70 | +-10 % | JLCPCB's agreement to the remark not known |

## Could not check

- **How JLCPCB loads each reel.** Every rotation is proven against JLCPCB's drawing, not against a placed part. Worth a
  look in the preview and on the first board, in order of cost if wrong: the 26 PE42482 and 2 PE43711 (dot at the silk
  dot), the 23 LEDs, the 13 74HC595, U65, U63 and U64, U1, L1.
- **Whether JLCPCB fits the jacks,** solders their bottom legs under a top-side order, and holds 1.45 to 1.70 mm. The
  notes already list these as open.
- **What JLCPCB's CAM does with the paddle holes** without a remark (finding 1).
- **JLCPCB's limits verbatim.** I have them as a paraphrase; the slot minimum came out differently in two sources.
- **Land drawings I did not view** and took from the agreement of KiCad's standard footprint with JLCPCB's land for
  that code: TSSOP-14 and -16, SOT-23-5 and -6, SOIC-8, SOD-123, SMA (M7), JST SH, TS-1088, the crystal, the resistor
  array, the RP2350's QFN-60.
- **Copper spacing in the Gerbers,** the impedance of the 0.32 mm line on this stack-up, courtyards and part heights:
  not in this part of the review.
- **The drilling surcharge** and the cost estimate.
