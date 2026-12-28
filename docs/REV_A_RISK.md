# Rev A: what can go wrong, what the board is still good for, and how many to order

For Jason, before the order. 2026-12-23. **Nothing here is measured: no BenchRF exists.** "Computed" is from the routed board's own
copper with solved lines, launch and via, and the data sheet's switch figures; "judgement" is the design agent's.

## Recommendation: 3 assembled, of 5 boards made

| Assembled | Landed, US$ (est.) | A board | What it gives |
|---|---|---|---|
| 2 | 1,155 | 577 | one to characterize, one to use; chained, 16 ports |
| **3** | **1,508** | **503** | **24 ports: AMOD-N in one cabling instead of three. Or 16 and a spare** |
| 5 | 2,086 | 417 | two benches |

- **Why not 2:** your test was "sure we'll get back a useful thing, even if it's not optimal". The likely ways to miss leave a useful board
  (the table below), and the third costs about $350.
- **Why not 5:** the faults that would make boards useless are shared by all of them. Two other models have reviewed it and found faults that are
  now corrected, and a newer one of the author's maker has reviewed the corrected board and found no blocker; no person has.
  About one chance in eight that something needs a wire or a new board before it works at all (judgement).
- **With the jacks soldered by hand,** as Jason has decided (2026-12-25), 3 assembled come to about $1,396, or $465 a board, and 72 jacks bought elsewhere: JLCPCB's price of 2026-12-28, $926.07, with $10.59 for baking and depaneling after its review, and BenchRF's share by price of what the batch of eight boards pays for shipping, duty, fee and sales tax ($460 of $1,751). Submitted, not paid yet.
- **One charge may still come at JLCPCB's review:** it adds one above 150,000 holes a square metre, and this board has 245,000 (3,630 holes). The quote page shows no line for it.
- **JLCPCB makes at least 5 boards and assembles at least 2.** The others come bare.
- **The jack is sold out at JLCPCB** (asked 2026-12-24, 16:48): 1 left of C42394535 and none of it free, where 3 boards take 72. The evening before there were 337.
  Every other part is there: the scarcest are the PE42482 with 172 free (3 boards take 78; 253 thirty hours before) and the ESD103 with 74 (24), asked 2026-12-28, 00:16.

## If it falls short

| What misses | How likely (judgement) | What the board is still good for | Evidence |
|---|---|---|---|
| **More loss than computed** | likely, by 1 to 3 dB at 6 GHz | Everything: each route is measured once and corrected. An analyzer loses twice the route's loss from its range when it measures through two routes: with 10 dB each, 80 dB are left of 100 | Computed 4 to 6 dB at 1 GHz, 6.3 to 10.1 at 6 GHz; the longest route with the data sheet's worst switches 7 and 15 |
| **Poor match at 6 GHz** | certain in part | Below 3 GHz as intended. Above, the correction does its work only if the switches repeat, which they should | Computed at a board jack: 21, 14, 15 dB at 1, 3, 6 GHz in the middle case; 15, 9, 9 dB or better in 95 of 100 random draws. The switches' own reflections make it |
| **Isolation** | possible at 6 GHz | Two routes leak into each other at -47 dB at the worst; two jacks side by side at -50 dB (board ports) and -56 dB (instruments) whatever is routed, two apart at -64 dB or less; and round the link's attenuators: at 6 GHz a link is good to a setting of about 20 dB, of 5 dB between two neighbouring ports. Measure a small signal with the neighbour off, and choose jacks that are not side by side | Computed, with the jacks' own coupling at its most: 2 of 336 pairs under 60 dB at 1 GHz (the worst 58.7), none under 45 dB at 6 GHz (the worst 46.8); the coupling of lines, of vias and of two jacks side by side is solved (`sim/field/NOTES.md`, 17) |
| **A dead route or standard** (an open joint on one of 26 QFNs) | likely on one board of several | 7 other ports. The self-test names the switch | `*TST?` checks 180 of 208 throws with nothing connected; tried on the simulated board and on the emulated chip with 42 faults planted in its netlist, all noticed |
| **The control chain** | unlikely | Nothing: every port stays at 50 ohm. One chain of 13 registers is one point of failure | 104 of 104 lines agree with the firmware's tables on the routed board (`docs/PATHS.md`). A break shows where: the chain is read back |
| **The detector** is off by some dB | certain until corrected | Everything but absolute power. It is there to stop accidents and for the self-test | 3 to 4 dB of error expected; one correction a port fixes most of it |
| **The band's low end** | unknown below 10 MHz | 10 MHz up | The switch is rated from 10 MHz; the 10 nF blocks put the corner at 160 kHz. The PE42582 fits the same pads |
| **The self-test source** | unlikely | Everything but the self-test's RF part | The loop was simulated over 300 boards with every tolerance: 41 degrees of phase margin at the least (`sim/spice/NOTES.md`). Two of the tolerances are estimates |
| **An instrument that needs a load** on I2 or I3 with no firmware running | certain, by design | Those two see an open until the firmware parks them | Found by the pin audit; the firmware does it at power-up |

**A rev A board stays useful beside a rev B:** the jacks, the chaining and the commands are meant not to change. It can be the expansion
board for the lower frequencies.

## If the boards came back dead, what would it be?

In order, with what stands against each:

1. **A land pattern or a turned part,** repeated 26 times for the switch. Pins were transcribed from the data sheets by a second agent
   and compared; pads and nets of all 2,494 pads were compared; JLCPCB's own drawing of each part was laid on the board's pads, and fits
   to 0.1 mm for the chips. Not checked by anyone: JLCPCB's placement preview. **Look at it before paying.**
2. **The 24 edge jacks,** which Jason solders by hand (`JACKS_BY_HAND.txt` in the order's folder). The order asks JLCPCB to leave their pads bare. `bringup/jack_test.py` finds a centre pin
   that is not soldered. They are easy to repair.
3. **The controller does not start:** the core regulator's coil or the crystal. The coil is copied from GPiBridge's built board. **The crystal Y1 is not Raspberry Pi's** (Starwave X322541201210A since 2026-12-28:
   JLCPCB had none of the ABM8-272-T3 free). At their data sheets' worst both ask the chip for the same transconductance to start (0.14 and 0.15 mA/V, computed, `sim/spice/inout.py crystal`; nobody publishes
   what the chip has). It runs about 60 ppm fast, which nothing here minds, and may be driven with up to twice the 100 uW that its sheet calls typical: ageing, not failure (judgement). Raspberry Pi advises
   against any crystal but theirs. **How it would show:** the chip answers on the debug connector J52, which needs no crystal, but no USB device appears, with BOOT held or not.
   Then put an ABM8-272-T3 on the same pads.
4. **USB:** D+ and D- were traced from the jack to the chip in the audit.
5. **The 3.3 V supplies:** three small regulators of one type, each with its own test point.

## Still open before the order

- [x] Look at every part in JLCPCB's placement preview (2026-12-28: every kind of part stands right; `mfg/jlc_rotation.py`).
- [x] The jack's group of capacitor, ESD diode and tap: solved, and the ground opened under it (`sim/aslaid/README.md`).
- [x] A review of values, ratings and RF layout by a second agent of the same model, which had not seen the author's reasons
  (`design_reviews/2026-12-23_Claude-Opus-5.6_values/`): nothing that stops the board, 4 high findings, all acted on; [`design_reviews/`](../design_reviews/README.md).
- [x] Reviews by two different models, GPT-6.3 Astra (53 findings) and Kimi K3.1 Pro (19), of commits be219a8 and 0ae5c01 (the same board): every finding is answered in
  [`design_reviews/`](../design_reviews/README.md). Neither has seen the corrected board.
- [x] The concept, the parts and the corrected board from top to bottom, by Claude Fable 5.2 (2026-12-24, `design_reviews/2026-12-24_Claude-Fable-5.2/`): no blocker; 16
  findings, 9 mended with no copper moved. Its judgement: about nine in ten that at least one of three boards works on the day it comes, with no more work than the jacks.
- [x] The guide's list of gates one by one, on the files that are uploaded (2026-12-26, [`GATES.md`](GATES.md), `design_reviews/2026-12-26_Claude-Opus-5.6/`): seven findings, all mended, the board routed again.
- [ ] **The lights are baked:** "Bake Components: Yes" in the order (WS2812B-2020-V6, moisture level 5a).
- [ ] **In JLCPCB's production file: the nine holes in each QFN-24's centre pad among the filled ones** (252; the remark asks for them). The paste is printed onto them.
- [ ] A review by a person. None has been done.
- [x] Where the 24 jacks a board come from, and who solders them: Jason buys them and solders them (2026-12-25). JLCPCB, where they are sold out, leaves them off.
- [ ] Buy the jacks: 76 of Amphenol RF 132322 for three boards, in one order of 102 with those of the other boards, $7.58 each at Digi-Key (2026-12-26; `~/pcbs/BUY_FOR_LAB.md`). They may come after the boards.

## For a rev B, if there is one

Found by the reviews and left, because each needs copper moved on a board that is routed, solved and checked:

- **The controller's 1.1 V capacitors nearer their pins:** the one beside pin 39 on the 1.1 V, the one above it on 3.3 V, which is a plane (review of 2026-12-24, L1).
- **Copper at the source's regulator U4,** and a wider 5 V feed to it (L5).
- **Each port's LED on the side of its own name,** further from the jack's leg, with a mark for its first pin (L2, L3).
- **The end switches turned by a quarter,** so that the jack is not on the throw with the most loss: about 0.3 dB a route (the same review, section 2).
- **A limiter before the source's chip** (GPT-6.3 Astra, 10), and a clock of its own for the firmware's simulator (F4).
- **A grounded wall between jacks that stand side by side, or more than 14 mm between them:** between two board ports they couple through the air, -50 dB at 6 GHz
  (computed, `sim/field/NOTES.md`, 17). Rev A takes a wall as it is: a strip of 0.3 mm sheet, 3.5 mm high and 8 mm long, soldered to a jack's left leg and flange, 4 to 6 dB better
  (computed, not tried). Between instruments the board itself carried it, until In3 became ground along the edge on 2026-12-25. More distance is no choice: the
  spacing is one of the things a rev B was not to change.
