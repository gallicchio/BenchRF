# Layout: review

Reviewer: Claude Fable 5.2, 2026-12-24. Part: the physical board as laid out (`hardware/BenchRF.kicad_pcb`
as committed at 08a68f8). Read-only: nothing in the repository was changed but this file.

**Verdict.** I found nothing in the copper, the planes, the placement or the fabrication limits that would stop
this board from being made or from working: no BLOCKER and no MAJOR. Five MINOR items are worth an hour before the
order (the RP2354A's core decoupling, what happens if the jacks end up fitted by hand, the port LEDs beside the
wrong label, 139 unbalanced 0402s, the synthesizer regulator's copper), and none of them needs a new route.

**How this was done.** A copy of the board in a scratch directory; KiCad 10.0.7 DRC on the copy; a dump of every
track, via, pad, zone fill and text through pcbnew; my own renders (46 PNGs, whole board per layer and zoomed
regions) which I looked at one by one; shapely scripts for every number below. "Measured" below means computed
from the board file's geometry. "Estimated" means arithmetic on top of that with a stated assumption. "By eye"
means judged from a render. Nothing here is a measurement of hardware.

Six of the pictures, those that findings 1 to 5 and the holes rest on, are kept in [`layout_img/`](layout_img/). The other 40
(named `img/...` below), the scripts and KiCad's plots were scratch files and are not kept (added by the main session when it
filed this report): every finding gives board-file coordinates so that it can be checked in KiCad directly.

Coordinates are board-file mm (board spans x 50 to 250, y 60 to 134).

---

## Findings, worst first

### 1. MINOR: the RP2354A's three core-supply (DVDD) capacitors are 8 to 13 mm of copper and two vias from their pins

- **What.** The 1.1 V rail reaches pins 6, 23 and 39 through a ring of pour on F.Cu under the package, between
  the pin row and the paddle (x 62.8 to 67.2, y 91.8 to 96.2, 0.31 mm wide, measured as area over length). Its
  three capacitors (C14 and C16, 100 nF; C15, 4.7 uF) are outside the package and are *not* joined to their
  pins on F.Cu: each has a via in its land, a 0.3 mm track on In2, and comes back up at one of two vias on the
  ring.
- **Where.** U1 at (65.0, 94.0). The capacitors' 1V1 lands: C14 (72.75, 97.17), C15 (68.60, 86.83), C16
  (60.38, 95.35). Ring vias (64.51, 96.15) and (67.15, 94.80). In2 tracks of net 1V1: 19.6 mm in all, 0.3 mm
  wide.
- **Evidence.** Measured along the tracks: pin 6 to C14 is 7.6 mm (1.3 mm stub, via, 6.3 mm on In2, via in
  land); pin 6 to C15 9.5 mm. Measured tracks plus the ring's centre line: pin 39 to C16 about 10 mm
  (C16's land is 1.1 mm from the pin, yet the copper goes round by the ring and the via at (64.51, 96.15));
  pin 23 to its nearest capacitor about 13 mm. Straight-line distances: pin 23 to C15 5.2 mm, pin 6 to C14
  4.9 mm. Images: [`layout_img/u1_pwr.png`](layout_img/u1_pwr.png) (1V1 cyan, 3V3_D yellow), [`layout_img/u1_in2.png`](layout_img/u1_in2.png).
  For comparison the regulator itself (L1, C12, C13, the ground vias, the In1 opening) matches Raspberry Pi's
  Figure 26/27 closely (see "checked" below); it is only the far-end decoupling that departs from their
  practice of a 100 nF at each DVDD pin.
- **Judgement.** About 8 to 13 nH between each pin and its capacitor (estimate, 1 nH/mm, vias included). The die's own
  capacitance carries the fast edges and boards with decoupling this far away do run, so I do not expect a
  failure. It is the one place where the controller's layout is weaker than the reference, and it is cheap to
  improve.
- **Fix.** Bring each capacitor's 1V1 pad to its pin on F.Cu, or put its In2 track straight to a via on the
  ring beside that pin: C16 to the ring's west side at about (62.95, 94.4) instead of the south via; a third
  ring via near pin 23 at about (65.0, 91.95) with C15's track to it. The IOVDD side (ring segments, three
  vias to the In3 plane, capacitors on the plane) is ordinary plane decoupling and can stay.

### 2. MINOR, conditional: if JLCPCB will not fit the jacks, two things in the layout make hand-fitting harder

The fabrication notes still carry "BEFORE ORDERING, in writing from JLCPCB" on whether they fit C42394535, and
`hand_solder.csv` is empty, so the hand route is the fallback. If it comes to that:

- **2a. Paste is printed on every jack land.** Measured in the release gerbers: `BenchRF-F_Paste.gbr` has 22
  flashes of 1.5 x 4.25 mm (centre lands) and 44 of 1.5 x 3.95 mm (legs) for the long edges, plus J41/J42;
  `BenchRF-B_Paste.gbr` has 48. With no jack placed, the top lands come back with reflowed solder on them.
  Estimated: a 0.12 mm stencil leaves about 0.06 mm of solder, domed to perhaps 0.1 mm at the middle of a
  1.5 mm land. The notes allow a finished edge of 1.45 to 1.70 mm against a 1.73 mm slot, so a board at the
  thick end would no longer slide into the jack without wicking 72 lands first.
  **Fix:** if the answer from JLCPCB is no, take the jack lands out of F.Paste for that order (or tell them
  not to print those apertures).
- **2b. Each port's LED is 0.415 mm from that jack's ground-leg land.** Measured, copper to copper, the same
  at all 22 long-edge jacks: e.g. J1's east leg ends at x = 104.52 and D101's lands 3 (LED_IN) and 4 (VLED,
  5 V) start at x = 104.93, at y = 61.95 and 63.05. A large iron on a leg that is tied solid to the pour with
  three vias is working less than half a millimetre from a plastic 2 x 2 mm LED and from the 5 V and data
  lands; a bridge there grounds VLED or kills the whole LED chain at its first LED. Under reflow at JLCPCB the
  mask dam of 0.4 mm is ample and this is not a problem. Image: [`layout_img/launch_in1.png`](layout_img/launch_in1.png) (J1's legs, D101's lands
  at the right edge), `img/col1_f.png`.
  **Fix (only worth it if hand-fitting is likely):** move the LEDs 1 mm further from the jacks in
  `gen/place.py`; there is free pour to the east of each.

### 3. MINOR, usability: every port LED sits beside the *next* port's label

- **What.** Each jack has its label on its west side and its LED on its east side. Between two jacks the
  silkscreen therefore reads "LED, label, jack", and the LED belongs to the jack on the other side of it.
- **Where / evidence.** Measured: J1 at x = 101, body 97.8 to 104.2. D101 (B1's LED) at x 105.2 to 107.2.
  Text "B2" spans x 108.2 to 111.6. J2's body starts at 111.8. So D101 is 1.0 mm from J1's body and 1.0 mm
  from the text "B2", and 10 mm from the text "B1". The same on both long edges, 22 LEDs (on the south edge
  the pattern is mirrored for a reader facing that edge but the association is the same). Images:
  [`layout_img/silk_nw.png`](layout_img/silk_nw.png), `img/silk_ne.png`, `img/silk_sw.png`, `img/silk_se.png`. By eye, with the board bare on a
  bench, I read the lit LED as belonging to the label next to it, which is the wrong port.
- **Fix.** Silkscreen only (`gen/silk.py`), no part moves: put each label on the east side of its jack, next
  to its own LED (so the group "jack, LED, label" belongs together), or draw a short silk bracket from each
  LED to its jack. I did not check whether the lid's engraving already resolves this for a cased board.

### 4. MINOR: 139 of the 0402s have one land flooded into ground with a via in it and the other on a thin track

- **What.** Measured (`py/tomb.py`): for each two-land chip part, the fraction of a 0.35 mm ring round each
  land that is same-net copper. 123 0402s (59 capacitors, 64 resistors) have one land more than 70 % surrounded
  by pour *and* a filled via in that land, with the other land under 35 %; 16 more have the flood without the
  via. 486 of the 674 0402 lands are set to solid zone connection in the footprint. Worst cases: the loads and
  standards (R511..R581, R212/R222, R311, R659), the 100 nF decouplers (C5x1, C621), C657.
- **Why it matters.** This is the classic tombstone and skew geometry: the grounded land, with its via into
  two planes, lags the other land through reflow. It is deliberate here (the standards' ground inductance) and
  JLCPCB reflows such boards every day, so I expect a few skewed or lifted parts across five boards at worst,
  not a dead board. On the calibration standards a lifted end is an open circuit that looks like a bad
  standard.
- **Fix.** None needed in copper. Add to the bring-up list: inspect every R5xx, R2xx, R3xx and R659 under a
  microscope before first power, and note in the order remark that X-ray/AOI should cover 0402 end lift.

### 5. MINOR: the synthesizer's regulator U4 has almost no copper to cool it

- **What.** U4 (TPS7A20, SOT-23-5) at (228.0, 92.0) carries the MAX2871. Its ground pin 2 (226.86, 92.00) has
  a 0.2 mm track 0.6 mm long to one via at (225.9, 91.9) and one spoke into a strip of pour about 0.45 mm wide
  that runs under the body between the two pad columns (by eye from [`layout_img/u4_f.png`](layout_img/u4_f.png)). IN is one 0.4 mm track,
  OUT one 0.25 mm track 0.6 mm long to one via.
- **Evidence / estimate.** Texas Instruments give 166 to 201 K/W junction to ambient for this package on a
  JEDEC board with real copper. With this little copper I would assume 220 to 280 K/W, so 0.25 W is a rise of
  55 to 70 K: about 95 to 110 degC junction inside a closed printed case next to a MAX2871 that is itself
  dissipating. That is inside the 125 degC limit, with less margin than it needs to have. Estimated, not
  measured.
- **Fix.** In `gen/copper.py`: tie U4 pin 2 solidly into the F.Cu pour on its west side and add three or four
  ground vias beside it; widen the OUT copper and join it to C42's land on F.Cu (see 7). The same change on U2
  and U3 costs nothing, though they run cooler.

### 6. NOTE: 5 V reaches U4 along one 0.40 mm track 158 mm long on In2

Measured: net 5V_REG, In2, 0.40 mm, 158 mm, one via at each end ((80.1, 113.1) and (223.9, 91.8)). Estimated
at 0.5 oz inner copper: about 0.45 ohm, so 70 to 90 mV at 150 to 200 mA; U4 still sees about 4.3 V against
3.3 V out. It works. It is also a single via and a single thin track carrying the whole synthesizer; a second
via at each end is free.

### 7. NOTE: all three regulators reach their output capacitor only through the plane

Measured: U2.5, U3.5, U4.5 each go by 0.25 mm track to one via into In3; C22, C32, C42 each have their own
via; there is no F.Cu copper from OUT to the capacitor although they are 1.1 to 2.1 mm apart (e.g. U4.5 at
(229.14, 91.05), via (230.1, 91.3); C42's 3V3_S land at (230.9, 92.2), via (231.4, 92.9)). Estimated added
loop: two vias of 0.8 mm, about 1.5 nH, which the TPS7A20 tolerates. One via carries each whole rail. Joining
OUT to the capacitor on F.Cu is the usual practice and a millimetre of copper. Image: [`layout_img/u4_f.png`](layout_img/u4_f.png),
`img/ldo_f.png`.

### 8. NOTE: three small islands of 3V3_RF on In3 hang on one thin connection each

Measured (`py/zones33.py`): 1.7 mm2 at (147.4..147.9, 77.6..80.9) feeding U74.16 and RN44; 4.4 mm2 at
(139.5..142.3, 115.7..120.0) feeding U82.10 and C921; 7.8 mm2 at (128..135, 108.4..115.4) feeding U11.8,
U82.16, C111, C112 through 12.9 mm of 0.2 mm track and one via to the main plane. Loads are microamps to a
few milliamps and DRC shows them connected. Necks under 0.3 mm in the main 3V3_RF pour near (127..133,
114..118.6). No action needed; worth knowing when a switch near there misbehaves.

### 9. NOTE: 33 silkscreen texts are below JLCPCB's stated 1.0 mm height

Measured: 30 texts 0.8 mm high and 3 at 0.9 mm, stroke 0.15 mm (JLCPCB publish 1.0 mm height and 0.15 mm
stroke as minimum). They are the block names ("RP2354A", "calibration flash", "MAX2871"), the SWD pin names
(75..77, 80..88), the test-point names ("5V", "GND", "3V3_D", "3V3_RF", "3V3_S"), "STATUS" and the title
lines. In practice 0.8 mm with a 0.15 mm stroke prints legibly on their process; the test-point and SWD names
are the ones that must be read, and raising those five plus three to 1.0 mm is free. Every jack label is 1.2
or 1.5 mm.

### 10. NOTE: the 23 addressable LEDs carry no orientation mark on the silkscreen

Measured: footprint `LED_WS2812B-2020_PLCC4_2.0x2.0mm` has no F.Silkscreen item (the diodes, regulators and
ICs all have one). Orientation therefore rests on the placement file and the preview check alone, and nobody
can verify it on a delivered board without the drawing. A corner tick in the footprint would fix it.

### 11. NOTE: control lines on In2 are nearer to the supply plane than to ground, and the shift-register clock crosses the supply split

Stack-up: In2 to In3 is 0.20 mm of prepreg, In2 to In1 is 0.40 mm of core, so In2's nearer plane is In3
(3.3 V islands). SR_CLK and SR_LATCH on In2 cross the gap between the 3V3_D island (x 51 to 76.6) and the
3V3_RF plane near x = 77. In1 above is solid there and both lines have series resistors at the source, so the
edges are slow and I expect no trouble. Measured for false-clock risk (`py/xtalk.py`): SR_CLK's longest
same-layer neighbour within 0.25 mm is SCL for 12.1 mm, its longest broadside overlap on the facing layer is
X3_V3 (static) for 10.2 mm; estimated coupling under 0.5 pF against a line of about 100 pF, tens of
millivolts.

### 12. NOTE: no metal washer under the screw at H5

Measured: at H5 (164, 71) the nearest copper that is not ground pour is a via of DC_B7 3.38 mm from the
hole's centre and a track of DC_B7 at 3.53 mm, both under mask. A 5.5 mm cap head (radius 2.75) clears them
by 0.6 mm; a 7 mm washer would sit on them. H6 and H7 have 4.59 mm. Image: [`layout_img/holes.png`](layout_img/holes.png).

### 13. NOTE: B.Cu is not "RF lines only"

Measured: 557 control-track segments on B.Cu (including 54 mm of SR_CLK). None runs beside an RF line (see
"checked"), so this is a wording matter in the plan and the stack-up description, not a fault.

### 14. NOTE: two THRU lines pass 0.59 mm from the DC-sense buffers' pins with no top ground between

Measured: THRU12 at y = 75.2 passes the lower pin row of U96 (TLV9004, pins 1 to 7 at y = 73.66, x 106.05 to
109.95) at 0.59 mm, and THRU34 does the same at U97 (x 134.05 to 137.95); no F.Cu pour lies between pad and
line. Estimated coupling to the IN+ pins about 1 fF against 5 pF or more at the pin: 75 dB down, harmless for
both isolation and op-amp rectification. Listed because it is the closest any RF line comes to an analogue
pin. Image: `img/col1_f.png`, `img/adcb_f.png`.

---

## Checked and found right

- **KiCad DRC** on the copy, all severities, all track errors: 0 violations, 0 unconnected. (Courtyard overlap
  is set to "ignore" in the project; I checked that separately, below.)
- **USB inlet and 5 V path.** USB_5V 0.40 mm, 7.7 mm, J51 to R908; VBUS 0.40 mm, 26.9 mm, to C906, D90, D100,
  D51, TP1; VLED 0.40 mm. Widths are ample for 0.4 A. D51 sits in line on D+/D-; 5.1 k on each CC within
  3 mm. `img/usb_f.png`, `img/pwr_f.png`.
- **Regulator capacitors.** Input capacitors 1.7 to 2.2 mm from each IN pin on F.Cu.
- **In3 supply islands.** 3V3_D (x 51 to 76.6) and 3V3_S (x 207.8 to 247, y 84.5 to 106.8) are each one
  polygon with no neck under 1 mm; 3V3_RF main polygon 10 245 mm2 with 140 vias. `img/all_In3.Cu.png`,
  `img/syn_in3.png`.
- **RP2354A core regulator** against Raspberry Pi's Figures 25 to 27: C12 between VIN and PGND with LX under
  it, C13, two 0.6/0.25 ground vias at (61.9, 98.9) and (61.9, 99.5), two 1V1 vias at (64.5, 99.2/99.8), L1's
  land 1 on 1V1 with the dot at (64.4, 100.5), FB taken from C13, R11/C11 filter with its own ground via, and
  the In1 opening under LX and L1 (x 61.8 to 64.9, y 97.2 to 102.3). `img/vreg_f.png`, `img/vreg_in1.png`.
- **RP2354A paddle.** 3.4 x 3.4 mm, nine 0.6/0.25 vias; mask opening and windowed paste are present as
  footprint graphics (a pad-only scan misses them). Pin lands 0.70 x 0.23 on 0.4 mm pitch leave a 0.17 mm mask
  web (JLCPCB: 0.10).
- **Crystal.** XIN 3.2 mm, XOUT 4.9 mm through R12, load capacitors adjacent. `img/west_f.png`.
- **USB data.** D+ 4.1 mm and D- 3.9 mm to the 27 ohm resistors; then 11.3 mm and 12.5 mm (three vias) to the
  socket. Full speed only: fine.
- **RF switches and attenuators (28 QFN-24).** Paddle 2.75 x 2.75 with nine 0.45/0.25 vias, paste 9 x 0.68 mm
  squares (55 %), ground pins joined inward to the paddle and solid to the pour; 100 pF at 0.98 mm and 100 nF
  at 1.57 mm from VDD (3.42 mm at U52/54/56/58). `img/sw_e1_f.png`, `img/trunk_w.png`, `img/trunk_e.png`,
  `img/xw_f.png`.
- **Shift registers (13 DHVQFN-16).** Two paddle vias each, paste 65 %, every pin fanned to its own via,
  decoupling 1.2 to 3.9 mm away through the plane. `img/sr_f.png`.
- **MAX2871.** Nine paddle vias, paste 4 x 1.25 mm squares (65 %); a capacitor with a via in its land at every
  supply pin, 0.9 to 1.5 mm; reference 6 mm from Y2 to REFIN; loop filter parts at the CP and TUNE pins; In3
  under it is one solid 3V3_S island; the lines on In2 under it are static while it runs. `img/syn_f.png`,
  `img/syn_in2.png`, `img/syn_in3.png`.
- **Detectors U63, U64.** Pad resistors and the coupling capacitor in line into INHI, INLO's capacitor on its
  own via, 100 pF 1.08 mm from VPOS. `img/det1_f.png`, `img/det2_f.png`.
- **Ground planes.** In1 and In4 are each one polygon with no neck under 1 mm and no isolated piece. The only
  openings under RF copper are the drawn ones (launches, capacitor and diode lands, via transitions). Antipad
  rows up to 3.2 x 1.1 mm under the shift registers' via rows (e.g. (120.4..123.6, 82.9..83.9)); no RF line
  crosses one. `img/all_In1.Cu.png`, `img/all_In4.Cu.png`.
- **Control lines against RF.** No clock, latch or data line runs within 0.6 mm of an RF line on the same
  layer; the only neighbours are static (M1_V1 0.246 mm for 0.7 mm at (140.1, 115.4); T2_V4 0.415 mm at
  (145, 118.9)). Where In1 is opened under a launch or a pad, the SDA and LED tracks that pass below on In3
  are covered by In2 ground fill: 0.001 mm2 of In3 track sees RF copper with nothing between
  (`py/under3.py`). Tracks on the layer directly under RF copper where its plane is open: 0.03 mm2 at most
  (`py/under4.py`). All 70 RF vias have a 0.200 mm plane pull-back on every inner layer.
  `img/launch_in3.png`, `img/launch_in2.png`.
- **One board-port column, jack to switches.** Centre land to the edge, three ground vias in each leg,
  blocking capacitor in line, sense tap at the capacitor, protection diode on the line with its ground via
  beside it. `img/col1_f.png`, `img/col1_f2.png`, [`layout_img/launch_in1.png`](layout_img/launch_in1.png), `img/launch_b.png`.
- **Mounting holes.** Seven 3.2 mm NPTH; pour pulled back 0.2 mm from the hole; nearest part body 4.3 mm from
  a centre (C561 at H5), clear of a 6.4 mm head and a 7 mm post. [`layout_img/holes.png`](layout_img/holes.png).
- **Part spacing.** About 90 courtyard overlaps exist (LED against its capacitor, resistor arrays against
  decouplers), but body-to-body gaps on F.Fab are 0.375 mm or more everywhere and the smallest land-to-land
  gap between different parts is 0.17 mm, between lands of the same net (R632/R633, C1201/R8011).
- **West edge.** J41 at y = 75, J42 at y = 89, USB at y = 104, H3 at y = 118.5: a 12 mm USB plug body and an
  SMA nut clear each other by about 4 mm (estimate from the footprints). `img/west_f.png`.
- **Buttons, status LED, test points.** SW1/SW2 at (74, 65), (84, 65) and D123 at (93.5, 65) are labelled and
  clear of J1; TP1 to TP5 are 1.0 mm pads 3 mm or more apart with names beside them. `img/nw_f.png`.
- **Fabrication limits against JLCPCB's published table.** 3496 holes; vias 0.45/0.25 (3168), 0.35/0.20 (46),
  0.60/0.25 (8); smallest hole-to-hole 0.274 mm (0.2 allowed); smallest different-net copper gap 0.131 mm
  (0.09); tracks 0.15 to 0.6 mm; pours 0.30 mm from the edge; USB shield slots 0.6 x 1.2 and 0.6 x 1.7 mm
  (length at least twice the width); outline closed, 2 mm corners. Jack centre lands meet the edge on purpose
  and the notes say so.
- **Silkscreen.** KiCad's silk-over-pad and silk-overlap checks pass; jack labels 1.2 and 1.5 mm; pin-1 marks
  on every IC, diode and connector footprint (LEDs excepted, finding 10). `pdf/silk.pdf`, `pdf/bsilk.pdf`.

## Could not check

- **Anything on real hardware.** Reflow behaviour (finding 4), temperatures (finding 5) and the jack fit are
  estimates.
- **The jack's and the USB socket's fit to their footprints, and the case.** Left to the reviewers of the
  order files and to `mech/`; I checked only clearances on the board.
- **RF performance.** By instruction: impedance, loss and coupling of the lines are not in this review.
- **Schematic parity.** The DRC ran on a copy of the board alone, so the parity test did not run; the
  project's own `build.py --only checks` covers it and I did not run that.
- **JLCPCB's actual stencil thickness, their panel and rails, and their own DFM result.** The notes ask them
  for fiducials on the rails; the board has none of its own.
- **Whether the lid's engraving settles finding 3.**

## Against the earlier reviews

Added after everything above was written, from the tables in `design_reviews/README.md` only (I did not read
the other reports).

- **Finding 1:** new as a copper matter. Related: Astra 16 ("the far DVDD pin lacks its bulk capacitor") made
  C15 4.7 uF; the path from the pins to the capacitors was not raised.
- **Finding 2:** the open question itself is known (Astra 33, Kimi MFG-04, and Astra 15 for the thickness).
  The two layout consequences, paste on the jack lands and the LED 0.415 mm from the leg, are new.
- **Finding 5:** known and accepted as "the source's regulator runs near 100 C at full current" (values
  review 13, left as is). New here: the reason is partly the copper, and the copper is cheap to change.
- **Findings 3, 4, 6 to 14:** not in the tables.
- Already known and not repeated above: no fiducials on the board (the author's own review, 4); the charge
  pump's line through In2 (Kimi LAY-03); the USB shell's 1.2 mm front slot (Astra 43); the 0.100 mm mask web
  between D41's and D42's lands (Kimi LAY-04), which my land-gap scan did not look for because it compared
  different parts only.
