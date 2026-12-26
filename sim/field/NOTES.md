# What the field solves found

All computed (openEMS, PEC copper, dielectrics without loss; loss from the 2D solution). Nothing is measured. Items 1 to 3 are of commit 0f6db4b, items 4
and 5 of 1362a99, items 6 to 10 of abfc10d, the rest of **58cd335, the final board, which has the cures of items 1 to 7 in it.** |S11| is seen from the jack.

## Faults and costs, largest first

1. **The launch reflects about twice what sim/launch says: 17 dB of return loss at 6 GHz, not 22.5. A strip of In1 at the edge mends it.** The planes end 0.3 mm short of the
   board's edge and meet the jack's flange only through its legs: about 0.35 nH in series, right at the edge. The pad behind it is near enough (53.7 ohm in 2D, `pad2d.py`).
   A strip of In1 ground across the void, 0.30 to 0.55 mm from the edge, is the 0.1 pF that cancels it. |S11| of the bare launch, at the edge, in 50 ohm:

   | | 2 GHz | 3 GHz | 4 GHz | 5 GHz | 6 GHz | worst to 6 GHz |
   |---|---|---|---|---|---|---|
   | as laid | 0.032 | 0.056 | 0.085 | 0.116 | 0.147 | 16.7 dB |
   | as laid, finer mesh | 0.030 | 0.053 | 0.081 | 0.111 | 0.141 | 17.0 dB |
   | **In1 strip to 0.55 mm** | 0.019 | 0.027 | 0.032 | 0.030 | 0.022 | **29.9 dB** |
   | In1 strip to 0.55 mm, finer mesh | 0.024 | 0.033 | 0.038 | 0.038 | 0.034 | 28.3 dB |
   | In1 strip to 0.75 mm | 0.040 | 0.057 | 0.070 | 0.081 | 0.099 | 20.1 dB |
   | void 2.4 mm wide (3.0 as laid) | 0.019 | 0.040 | 0.066 | 0.094 | 0.122 | 18.3 dB |
   | void 2.0 mm wide | 0.047 | 0.075 | 0.105 | 0.136 | 0.166 | 15.6 dB |
   | voids in In1 and In2 only | 0.028 | 0.051 | 0.079 | 0.109 | 0.140 | 17.1 dB |
   | void in In1 only | 0.062 | 0.097 | 0.134 | 0.173 | 0.212 | 13.5 dB |
   | pad 1.8 mm wide (1.5 as laid) | 0.029 | 0.053 | 0.084 | 0.116 | 0.149 | 16.5 dB |

   On the real B3, from the jack to the E switch's pin with the capacitor, tap, diode and the 10 k of item 2, |S11| at the edge:

   | | 2 GHz | 3 GHz | 4 GHz | 5 GHz | 6 GHz | worst to 6 GHz | loss at 6 GHz |
   |---|---|---|---|---|---|---|---|
   | without the strip | 0.005 | 0.064 | 0.148 | 0.205 | 0.213 | 13.4 dB | 0.36 dB |
   | with it | 0.042 | 0.080 | 0.099 | 0.089 | 0.049 | 20.0 dB | 0.16 dB |

   Why sim/launch said 0.075 (its model run again: 0.079): on its mesh the 0.32 mm line comes out at 53 to 55 ohm, and that mismatch takes away part of the launch's. With such a
   line and its laminate this model gives 0.121 and the same shape over frequency, a dip near 3 GHz. Not the cause: mesh, laminate constants (0.144), the ground vias' width (0.149 in
   their own impedance, against 0.150), the coax port's plane. The rest, 0.121 against 0.079, is not explained.

2. **10 k to ground at a jack: where it stands decides what it costs.** (Planned for the next board; drawn into this one by `with_10k` in `windows.py`.) As the DC tap's
   mirror image beside the capacitor, with a 0.2 mm track, it is about 0.1 pF on the line. With its first pad on the line itself and In1 open under that, it costs nothing.
   Return loss at the jack:

   | | 3 GHz | 4 GHz | 5 GHz | 6 GHz |
   |---|---|---|---|---|
   | I2, jack to line: without | 28.8 | 22.7 | 18.1 | 14.6 dB |
   | I2: with it beside the capacitor | 19.4 | 14.9 | 11.8 | 9.8 dB |
   | B3, jack to the E switch's pin: without | 26.0 | 16.5 | 12.9 | 12.2 dB |
   | B3: with it on the line, 11.3 mm from the edge, after the slant | 25.7 | 16.8 | 13.6 | 13.3 dB |

   Place: pad 1 (0402) 2.9 mm from the jack's axis, the part pointing away from the port's switches; In1 open from 0.32 mm inside to 0.70 mm outside the line's middle,
   0.9 mm wide. Solved at B3 only. An 0201 at the same place gives 12.5 dB at 6 GHz: no better, so the 0402 is the choice.

3. **Side by side at a P switch** (col3, port 3): the throws T1_P3 and T2_P3 (RF2 and RF4, 4 mm of parallel lines 1.4 mm apart) couple -52 / -43 / -37 dB at 1 / 3 / 6 GHz;
   T3_P3 and T4_P3 -58 / -49 / -45 dB; the common line EP3 and the LOAD's pad next to it -48 / -39 / -33 dB. Pads into their lines reflect -24 to -32 dB at 6 GHz. The
   switch's own isolation, common to an off throw, by throw: 47 to 62 dB to 1 GHz, 41 to 56 to 2 GHz, 36 to 48 to 4 GHz, 32 to 41 to 6 GHz (data sheet, `switch.py`). So the
   lines beside each other couple about as much as the switch leaks, at every frequency; what that does to a route's isolation is for the chain.

4. **The DC tap must be joined straight across, 0.4 mm of track, not by a way round.** On the board of commit 1362a99 the router went from the side of the launch's pad to the
   tap's resistor, 1.5 mm of 0.15 mm track, at all twelve jacks with a tap. With the resistor's pad on its end that resonates a little above 8 GHz and spoils the band below.
   B3, jack to switch pin, the same window with only that track changed:

   | S11 at the edge | 2 GHz | 3 GHz | 4 GHz | 5 GHz | 6 GHz | 8 GHz | worst to 6 GHz | loss at 6 GHz |
   |---|---|---|---|---|---|---|---|---|
   | as laid on 1362a99 | 0.058 | 0.103 | 0.138 | 0.164 | 0.255 | 0.790 | 11.9 dB | 0.39 dB |
   | straight bridge | 0.033 | 0.061 | 0.075 | 0.068 | 0.056 | 0.442 | 22.5 dB | 0.16 dB |

   Solved at B3 only. The cure is fixed copper in the board of abfc10d.

5. **What is left at a board jack is not worth copper.** A circuit fitted to B3 with the bridge (rms 0.017, so a rough split): the capacitor's and the tap's pads are about
   0.13 pF too much, the line past the diode, over In1's opening, about 0.10 pF too little; they undo each other for the most part, and to trim one alone would make it worse. The
   bare launch's share is 0.02 to 0.03. The jack's own maker allows VSWR 1.3, 17.7 dB, and the switch behind it reflects more than the 22.5 dB (its data sheet: 12 to 26 dB at 6 GHz, by throw).

6. **Two lines with a strip of top ground between them, X3_P8 and X4_P8 (routes I3-B8 and I4-B8), ring at 4.1 GHz; three ground vias in the strip end it.** On abfc10d the
   strip at x 52.5 has no ground via from y 28.9 to about 48: held at its ends, it is half a wave long at 4.1 GHz and a whole one at 8.2. Window `pairX4_P8`, X4_P8 driven:

   | | loss at 4.1 GHz | power that comes out at no port, 4.1 GHz | to X3_P8, 4.1 GHz (near, far end) |
   |---|---|---|---|
   | as laid | 0.62 dB, a dip 0.2 GHz wide | about 12 % | -22 / -23 dB |
   | 0.45 mm vias at (52.50, 35.05), (52.50, 39.35), (52.50, 43.35) | 0.01 dB | none | -53 / -37 dB |

   The first had not died out when the solve ended (its power balance is off by up to 2 % beside the dip), so its depth is a rough figure; with the laminate's loss the dip is
   wider and shallower. The three places are free of copper on abfc10d by a search of the board file; DRC was not run with them.

   The mirror strip, between X1_P1 and X2_P1 (routes I1-B1 and I2-B1), has 14 mm between two vias and rings at 5.55 GHz (`pairX1_P1`): 0.9 dB, about 15 % of the power, -18.5 dB
   into the neighbour. Both cases: a strip held at both ends rings at about 78 GHz / (mm between the vias). So 8 mm between vias, or an open end of 4 mm, is near 10 GHz (scaled
   from these two, not solved). `gen/copper.py` lays vias by that rule after abfc10d.

7. **I2 from jack to switch pin loses 10 % of its power at 6 GHz and 24 % at 7.1 GHz where B3 loses 3 % at 6 GHz.** The cause is the sliver of top ground on the west side of IP2,
   x about -8.7, y 57 to 62: with it taken out of the window the loss is 3 % at 6 GHz and 5 % at 7.1. That is no cure, the match goes from 22.1 to 19.0 dB. It costs about 0.3 dB
   at 6 GHz, so it stays as it is. Room for a via: only at the sliver's end, (-8.85, 57.0).

8. **Match from jack to switch pin on abfc10d, worst to 6 GHz: B3 22.2 dB, I2 22.1 dB.** Jack to line alone: I1 22.6, I2 20.0, I3 25.1 dB.

9. **Not a fault: the islands of In2 ground under I2's and I3's capacitors,** held by vias at one end only. I3's, 16 mm long with its vias 10 mm from the jack, was solved whole
   (`islandI3`): 1.7 % of the power lost at 6 GHz, no resonance below 8 GHz. A search for ground far from a via (by way along the copper) finds such places, but only a solve tells
   which of them matter: this one does not, those of items 6 and 7, on the line's own layer and beside it, do.

10. **The link's copper is clean** (window `link`, solved on 58cd335, the attenuators' pads driven, their insides not in it). A pad with its line reflects -29 dB at A1's input, -27
   between the two and -27 at A2's output at 3 GHz, -22 / -22 / -20 dB at 6 GHz; 0.08 dB lost at most. On abfc10d, whose link copper differs a little: past one attenuator over the
   board -65 dB, past both -84 dB at 6 GHz.

11. **The final board, commit 58cd335, has the cures of items 6 and 7, solved again:** ground vias along both sides of every RF line (`gen/copper.py`, sides()).

   | | abfc10d | 58cd335 |
   |---|---|---|
   | X4_P8 (I4-B8), loss at 4.1 GHz | 0.62 dB, 12 % lost | 0.07 dB, no resonance to 8 GHz |
   | X4_P8 to X3_P8, worst to 6 GHz | -22 dB at 4.1 GHz | -31 dB, at 6 GHz, no peak |
   | X1_P1 (I1-B1), loss at 5.5 to 5.6 GHz | 0.8 to 0.9 dB, 15 % lost | 0.06 dB, no resonance to 8 GHz |
   | X1_P1 to X2_P1, worst to 6 GHz | -18.5 dB at 5.5 GHz | -33 dB, at 6 GHz, no peak |
   | X1_P1's own match, worst to 6 GHz | 18.6 dB | 30.3 dB |
   | I2 jack to pin, power lost at 6.0 / 7.1 GHz | 10 / 24 % | 3.4 / 5.5 % |
   | I2 jack to pin, loss at 6 GHz | 0.47 dB | 0.18 dB |
   | I2 jack to pin, match, worst to 6 GHz | 22.1 dB | 20.9 dB |

   The windows' losses carry the ports' error (below): the two pairs lose 0.06 and 0.03 dB at 6 GHz by the mean of both directions. Copper and laminate loss are not in these.

12. **At T2 (58cd335, all nine pins driven) the copper is clean.** A pad with its line reflects -23 dB (T2_P8) to -32 dB (T2_P6) at 6 GHz; loss 0.05 dB at most, on T2_X2, the
   others 0.02 or less. Neighbours at 1 / 3 / 6 GHz: IP2 to T2_P8 -49 / -40 / -34 dB, the closest pair; T2_P7 to T2_P6 -48 / -39 / -37; other throws side by side -51 / -42 / -39.
   The switch's own isolation is 32 to 41 dB at 6 GHz, so IP2 to P8 leaks about as much over the board as through the chip.

13. **The columns, P and E switches with their standards** (58cd335): column 1, at the end, and column 3 agree within 0.03 in every reflection to 6 GHz and within 1.5 dB in every
   coupling, so the other six are taken from column 3. Pads with their lines reflect -24 to -31 dB at 6 GHz. EP3, the short line between the two switches, -24 dB; to the LOADs' pads
   beside it -33 dB (P) and -35 dB (E), to R100's pad -49 dB.

   What the standards reflect at the E switch's pad, copper, resistor's body and vias as laid, the switch's own way not in it:

   | | at 1 GHz | at 3 GHz | at 6 GHz | impedance at 6 GHz |
   |---|---|---|---|---|
   | LOAD (49.9 ohm) | 0.004 | 0.010 | 0.011 (-39 dB) | 50.2 + 1.1j |
   | R100 | 0.333 at -11 deg | 0.331 at -34 | 0.330 at -71 | 50 - 35j |
   | R25 | 0.336 at 166 | 0.343 at 139 | 0.357 at 100 | 35 + 28j |
   | SHORT (the pad's own way to ground) | 1.00 at 179 | 1.00 at 176 | 1.00 at 172 | 3.6j, 0.10 nH |
   | OPEN (a bare pad) | 1.00 at -4 | 1.00 at -11 | 1.00 at -23 | -250j, 0.11 pF |

   So R100 and R25 are not resistors at 6 GHz but known, smooth reflections of a third: their figures belong in the calibration's definitions. LOAD is good as it stands.

14. **X3 and the source's splitter are clean** (58cd335, `X3S`): pads -23 to -30 dB at 6 GHz; X3_LOAD beside the common -33 dB; T3_X3 to T4_X4 -35 to -38 dB; the detector's tap takes
   -21 dB from the source's line, flat from 1 to 6 GHz.

15. **X1's standards and its common** (58cd335). LOAD -31 dB at 6 GHz, R100 and SHORT as at the E switch. T1_X1 at the common reflects -24 dB at 3 GHz and -16.7 dB at 6: its via
   to the bottom is right behind the pad. It is the largest reflection of the copper in any route (I1-B1, and by symmetry I4-B8), and still less than the switches'.

16. **Detector and synthesizer** (58cd335). `meter`: M1's pads reflect -29 dB or less at 6 GHz but METER, -14 dB, whose line ends in the detector's divider; the divider passes -15 dB
   to the AD8317, flat to 0.6 dB from 1 to 6 GHz. (IP1's figure there is worthless, the window's edge cuts its line lengthwise; the chain does not use it.) `vco`: the pin sees its
   49.9 ohm pull-up and the line, 25 ohm, and with them about 1.2 nH of thin track: 40 + 44j at 6 GHz. If the pin drives a current, the level on the line rises by 3 dB from 1 to
   6 GHz. Solved first without In3, where the pull-ups' supply is joined, it looked like a mismatch of -7 dB; that was the window's fault.

17. **Two jacks side by side leak into each other, whatever is routed** (`two_jacks.py`: two jacks 14 mm apart with their launches, capacitors, taps and lines in one window, the maker's
   body drawn twice; one driven at its coax). The windows of the chain hold one jack each, so this was in no figure before. What comes out, against what goes in, **on the board as it is
   since 2026-12-25, with In3 as ground along the two edges:**

   | | 1 GHz | 3 GHz | 6 GHz | 6 GHz before, on 58cd335 |
   |---|---|---|---|---|
   | I1 driven: out of I2's coax; along I2's line, into the board | -71; -72 dB | -62; -62 dB | **-56; -54 dB** | -47; -45 dB |
   | B3 driven: out of B4's coax; along B4's line | -72; -69 | -62; -61 | -50; -62 | -49; -62 |
   | two apart, 28 mm, the jack between them in the window: I1 driven, out of I3's coax; along its line | -85; -85 | -78; -74 | -64; -67 | -55; -58 |
   | B3 driven, out of B5's coax; along its line | -85; -85 | -74; -76 | -68; -61 | -67; -62 |

   Figures lower than -85 dB are written as -85: the solver is no better than that. **Read all of them as good to about 2 dB** (the runs stop at 14 000 steps, with about 35 dB of the
   energy gone). Three apart (42 mm) is not solved and is taken for nothing in the chain's bound.

   **Which way it goes** (what-ifs between I1 and I2 on 58cd335, mean power from 5.5 to 6 GHz, coax to coax; `--wall`, `--in3`, `--vias`, `--without`):

   | | 1 GHz | 3 GHz | 6 GHz |
   |---|---|---|---|
   | as it was | -70 dB | -60 dB | -47.5 dB |
   | twelve ground vias between the two | -71 | -61 | -47 |
   | a strip of metal on I2's leg, 3.5 mm high, 4 or 8 mm long | -72, -74 | -62, -64 | -47.6, -48.1 |
   | a hat over I2's pin and capacitor, on both its legs | -75 | -65 | -48.0 |
   | copper tape on a rib of the case, touching nothing | -71 | -61 | -48.0 |
   | all the air above the board blocked half way (not to be built) | -80 | -69 | -48.8 |
   | all the air round the board blocked: only the board is left | -86 | -72 | -49.4 |
   | the board cut through as well | nothing | nothing | nothing |
   | **In3 as ground, 6.5 mm in from the edge** | -71 | -62 | **-56.6** |
   | the same and four more vias at the openings' inner ends | -72 | -62 | -56.7 |
   | the same and the strip on the leg, 8 mm | -75 | -67 | **-61.9** |

   - **Below about 3 GHz it goes through the air, at 6 GHz it went through the board.** Under a jack's pad every inner layer is open, and In3 was the 3.3 V plane, which ran from one opening to the
     next. Ground vias tie In2 to In4 and pass In3 in a hole, so a fence of them does nothing to a wave between In3 and its neighbours. This note said on 2026-12-24 "no copper cures it, a wall
     would": both halves were wrong at 6 GHz. The fence was the wrong copper, and nobody had solved a wall.
   - **So In3 is ground along both edges** (`gen/copper.py`, `EDGE_GROUND`: 6.5 mm on the south, 4.7 on the north, where C911 has its 3.3 V via). No track, via or part moved for it. The jack's own
     launch keeps its loss (0.10 dB at 6 GHz) and its reflection (-25 dB) as they were.
   - **Between two board ports it changes nothing:** -50 dB at 6 GHz. There the board alone lets -61 dB through, and the rest is air. SDA on In3 and REF_91 on B.Cu run behind both launches;
     without both it would be 1 to 2 dB less, which is the solver's error, so they stay.
   - **A wall is worth something now, and rev A takes one as it is.** The strip on the leg (0.3 mm sheet, 3.5 mm high, 8 mm long, soldered to the leg and the flange, 0.25 mm clear of the
     board past the leg) takes 4 to 6 dB off between instruments from 1 to 6 GHz; between board ports 6 dB at 3 GHz and 4 at 6 GHz, the hat 6 and 6. Each of the 22 jacks has room for the
     strip on its left leg, seen from above: the nearest part is 0.28 mm away. The jack's match moves by less than 1 dB. Solved, not tried.
   - **A link between two neighbouring ports** has its attenuators passed by at the jacks: see the table below.
   - The launches themselves are as the single jacks had them: I1 reflects -30, -27, -25 dB at 1, 3, 6 GHz, B3 -32, -33, -21 dB; B3 loses 3 % of the power at 6 GHz
     and reflects -14 dB at 7 GHz, above the band.

18. **The second level changed nothing that limits the board by more than the solver's own error** (58cd335; solved now, each as it is laid: the other six columns, T3, X2 and X4,
   the 17 jacks that had been taken from one of their kind, 35 vias, and at last T1 with M1 and T4 with M4). With these 63 windows in place of mirror images and
   likenesses, a route's loss moves by -0.17 to +0.22 dB at 6 GHz and by 0.06 dB at most at 1 GHz; the worst return loss of any route from 11.3 to 10.8 dB at a board jack
   and from 10.0 to 10.1 dB at an instrument's; the worst pair of routes from 47.4 to 47.8 dB at 6 GHz; the worst links by 1.2 dB at most. **No window asks for copper.**
   `build/field/routes_before_all.json` is the first level's result, for anyone who wants to compare.
   - **What did move,** deep down: the links between B3 and B4 and between B5 and B6, before the jacks' own leak, are good to 40 to 46 dB at 6 GHz where the first
     level had 35 to 36. (An earlier state of this item said that the links had not moved at all; that was wrong.) With the jacks' leak at its most those pairs are good to 11 dB, so it makes no difference in use.
   - **T1M1 and T4M4 are clean:** their pads reflect -22 dB or less at 6 GHz, but for T1_X1 (-19.6; item 15 has its other end), LINK1 (-17.4) and LINK4 (-18.1).
     Two throws side by side couple at -39 dB at most. Each is reciprocal to 0.007 and gives out no more than 1.004 of the power that goes in. T4M4 differs from
     T1M1's mirror image by 0.033 at most (the source's pin aside, which stands where T1M1 has the meter's): mirror images were good stand-ins.

## The whole matrix (58cd335, the jacks' own coupling from the board of 2026-12-25; `chain.py`, `routes.json`)

The two boards differ in In3 along the edges alone (item 17), which the routes do not feel: a jack's launch is the same to 0.02 dB. So the windows were not solved again.

| | 1 GHz | 3 GHz | 6 GHz |
|---|---|---|---|
| loss of the 32 routes, typical switches | 3.5 to 5.6 dB | 4.4 to 7.3 dB | 6.3 to 10.1 dB |
| the same, sim/aslaid's middle | 3.7 to 5.7 | 4.9 to 7.4 | 6.3 to 9.7 |
| this less sim/aslaid, a route: mean (range) | -0.18 (-0.50 to +0.02) | -0.37 (-0.67 to -0.10) | -0.11 (-0.41 to +0.41) |
| loss with the data sheet's largest for every switch | 4.5 to 7.2 | 6.0 to 9.9 | 8.5 to 13.8 |
| two routes on together, worst of 336 pairs | 59.5 dB | | 47.8 dB |
| the same with the jacks' own coupling (item 17), an upper bound | 58.7 dB | | 46.8 dB |
| the same, sim/aslaid, which has no jack beside another | 59.2 dB | | 45.9 dB |
| two routes on together, the middle pair; with the jacks | 100; 73 dB | | 75; 60 dB |
| a link's loss at 0 dB set, 43 pairs of ports | 10.9 to 11.8 | 13.1 to 15.4 | 17.8 to 20.6 dB |
| a link is good to a setting of (under 1 dB of error by leaks), worst pair: B8-B3, at 6 GHz B5-B4 | 33 dB | 23 dB | 14 dB |
| the same between two neighbouring ports, with the jacks (upper bound of the leak), B5-B4; the best of them | 29; 38 dB | 21; 27 dB | 7; 11 dB |
| the same between two ports two apart, with the jacks, B5-B3; the best of them | 40; 50 dB | 30; 40 dB | 20; 24 dB |
| the same, a middling pair | 70 dB | 51 dB | 41 dB |

The figures are of the second level (item 18). **With the jacks:** what goes from a jack to the one beside it is added to the chain's own leak, amplitude to
amplitude, as if both were always in phase, for jacks side by side and two apart. That is the most it can be; the truth for a pair lies between the two rows.

- Return loss of a route, worst from 0.3 to 6 GHz: 10.8 to 12.9 dB at the board's jack, 10.1 to 13.1 dB at the instrument's, at 0.7 to 2.1 GHz for all but six ends of routes,
  which have it at 5 to 6 GHz. That is the switches: without any copper it is 11.5 to 14.6 dB (first level).
- Group delay 0.71 to 1.16 ns by route; within a route it moves by 78 ps at most from 0.3 to 6 GHz.
- The worst pairs: I2-B6 with I4-B4 47.8 dB, then 50.3 dB; one of 336 is under the wanted 60 dB at 1 GHz (59.5), none under 45 dB at 6 GHz. **With the jacks' own coupling as
  its upper bound** two are under 60 dB at 1 GHz (58.7, 59.0) and none under 45 dB at 6 GHz, the worst 46.8 (I2-B6 with I4-B4), then 47.6. With the 3.3 V plane under
  the jacks it was 45.0. The middle pair falls from 75 to 60 dB at 6 GHz, because most pairs have two jacks side by side or two apart.
- Of the links B8-B3 is as bad as B5-B4 at 3 GHz. **Between two neighbouring ports at 6 GHz a link is good to 7 to 11 dB, not 14,** between ports two apart to 20 to 24 dB:
  `docs/COMMANDS.md` said 8 dB for the worst pair and now says 5 for neighbours.
- **What limits the board, in this order:** the five switches in a route (with the lines' loss 5.9 to 9.2 dB of the 6.3 to 10.1 at 6 GHz); then reflections of the copper, 0.3 dB on average and 0.7 at most;
  then the leak between lines side by side, which sets the worst pairs. No copper is left that is worth a change.

What the chain is made of: solved on 58cd335 are all eight columns, T1 to T4, M1 and M4 with T1 and T4, X1 to X4 with the source's splitter, the link, the meter, all 22 jacks and
36 vias. Still taken from another: 19 vias that stand alone (from one of their kind). They are listed under `stand_ins` in `routes.json`. Two lines side by side between windows couple by a first-order rule from sim/aslaid. The switches are a circuit fitted to
the data sheet's tables. Estimates: 1.3 + 0.5 f / 6 GHz dB for each attenuator. Left out: the capacitors' and jacks' own loss, about 0.24 dB a route at 6 GHz (est.).

## Not solved

The triggers' jacks; two jacks three or more apart; any pairs but I1 with I2 and I3 and B3 with B4 and B5 (the others are taken to be like them); the AUX and
expansion jacks beside each other and beside I1 and I4; the ground cavity of the whole board (only the pieces inside the windows);
19 vias that stand alone; the source's line after X3; the switches with measured
S-parameters: pSemi has a file for the PE42482 behind its terms, which only Jason can accept.

## The method

- A plain line of the board (0.32 mm, gap 0.25 mm): 49.8 ohm against 50.6 of the 2D solution, whatever the step, once copper edges stand a sixth of a step outside a
  mesh line. On a mesh line it was 47.1 (0.09 mm step) and 48.4 (0.045 mm).
- Relative permittivity of that line: 3.12 at 0.09 mm, 3.18 at 0.045 mm, 3.23 extrapolated; the 2D solution has 3.24 at 3 GHz. chain.py puts the difference back.
- The launch, |S11| at 6 GHz: 0.147 with the usual step (0.09 and 0.15 mm), 0.141 with 0.07 and 0.10; with the strip 0.022 and 0.034. So a jack's |S11| is good to about
  0.01. Side walls 8 mm out in place of 5 change nothing in the third decimal, to 8 GHz (two runs: v / i at the jack differs by 0.02 %).
- The coax comes out at 48.3 ohm on this mesh. S11 "at the edge" is stepped back along that coax to the board's edge and then put against 50 ohm.
- **The chain against one piece.** T2_P4, 29.6 mm with two vias 1.4 mm apart, from T2's pin to P4's: windows, one via solved elsewhere and plain line give S21 within 0.11 dB and
  2 degrees of the same line solved whole (`wholeT2_P4`, of abfc10d) to 6 GHz; |S11| peaks at 0.137 against 0.161, at the same frequency, with 0.033 rms between them.
- A cut must not lie in an opening of In1: with the columns' lower edge at y 11.66, in the opening under the 10 k (to y 11.75), the window's outer end was a line of 70 ohm and
  BP3's pad seemed to reflect -15 dB at 1 GHz. At y 11.84 it is -39 dB.
- A port's level is good to about 0.07 dB at 6 GHz: X4_P8 gives -0.13 dB one way and +0.01 dB the other, and a passive line has the same both ways. Loss below 0.1 dB is not
  to be read from one direction.
- Power that leaves a window by its ports: 0.998 to 1.002 of what goes in on a line, 0.97 to 1.00 at a jack (the rest is radiated).

## The windows' boxes

`windows.rects()` has them all; these are the ones solved or in the queue. A window that holds only F.Cu and In1 stops at In1 as a floor: what is below it does not matter to it.
`run.py` finds a window's old result by a hash of all the copper in it, so any change in the box, on those layers, asks for a new solve.

| window | x0, y0, x1, y1 (mm) | layers |
|---|---|---|
| pairX4_P8 | 49.7, 28.6, 55.3, 48.4 | all six |
| pairX1_P1 | -55.3, 28.6, -49.7, 48.4 | all six |
| boardB3 | -26.6, 0, -17, 14.65 | all six |
| boardI2 | -12.2, 52.2, -2.6, 74 | all six |
| link | -7.7, 54.8, 7.7, 61.6 | all six |
| vco | 61.5, 37, 71.5, 50.6 | F.Cu In1.Cu |
| meter | -37.5, 54.3, -19.6, 61.4 | F.Cu In1.Cu |
| X3S | 28.5, 47.2, 45.2, 60 | all six |
| X2 | -45.2, 49.2, -33.1, 60 | all six |
| col1 | -54.6, 11.66, -43.4, 26 | F.Cu In1.Cu |
| col3 | -26.6, 11.66, -15.4, 26 | F.Cu In1.Cu |
| col8 | 43.4, 11.66, 54.6, 26 | F.Cu In1.Cu |
| T1M1 | -29.7, 47.3, -14.4, 62.3 | all six |
| T2 | -14.9, 47.3, -0.45, 57.4 | all six |
| X1 | -59.5, 46.2, -44.6, 60.1 | all six |
| jackB3 | -26, 0, -16, 12.6 | all six |
| jackS11 | -26, 61.2, -16, 74 | all six |
| jackS12 | -12, 63.3, -2, 74 | all six |
| jackS21 | -82, 63.3, -72, 74 | all six |
| jackS31 | -40, 63.3, -30, 74 | all six |
| via1_T1_P7 | -19.1, 44.2, -14.5, 48.5 | all six |
| via2_T1_P7 | 28.5, 44.2, 33.1, 48.5 | all six |
| wholeT2_P4 | -13.4, 22.2, -7.6, 51.2 | all six |
