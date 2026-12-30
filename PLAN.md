# BenchRF: plan

**Rev A, designed 2026-12-23; ordered from JLCPCB (submitted 2026-12-28, paid by 2026-12-29), nothing measured yet.** The brief of 2026-12-22 became this page: what it estimated is
now solved, counted or read, and where the design left the brief, section 14 says so. Why each thing is as it is:
[`docs/DESIGN_NOTES.md`](docs/DESIGN_NOTES.md). State of the work: [`HANDOFF.md`](HANDOFF.md).

How to read the numbers:

- *owner*: Jason's words, with the prompt in [`CLAUDE_CODE_CHAT.md`](CLAUDE_CODE_CHAT.md).
- *counted* or *checked*: counted or read in the named file of another board's repository on 2026-12-22.
- *survey*: read from the other boards' repositories that day by a sub-agent, and not re-checked line by line.
- *data sheet*: read in the maker's data sheet ([`docs/DATASHEETS.md`](docs/DATASHEETS.md)).
- *solved*: a field solver's figure for this stack-up. *computed*: put together from solved and data-sheet figures by a script here.
- *est.*: an estimate. *search summary*: a search engine's summary of a page that was not opened.

**No number here has been measured on this board.** Sources of the brief's figures: [`docs/EVIDENCE.md`](docs/EVIDENCE.md).

---

## 1. What it is

**An RF switch matrix that connects bench instruments to a board's RF jacks under software control, with calibration standards at the far end of every route.** A board is cabled once. After that the agent chooses every RF connection.

- **4 instrument ports to 8 board ports a board,** any to any, four routes at once.
- **Boards chain** to 16 or 24 board ports.
- **10 MHz to 6 GHz** with the fitted switch; the footprint also takes its 9 kHz twin.
- **Short, open, load and a check standard on every board port, facing the analyzer.**
- **A step-attenuator link** between any two board ports, a **power detector**, and **DC sense** on every port.
- **Every board port that is not routed sees 50 ohm.**

**The hand work it removes** (*counted* in `~/pcbs/AMOD-and-RFMOD/bringup/VISITS.md`, which lists 128 bring-up steps for nine boards, none done yet):

- 26 steps that move a network analyzer's port pair and 8 that cable a spectrum analyzer: 34 of the 63 steps that are nothing but a cable move.
- Fourteen of those 34 also say "first: a 50 ohm terminator on ...".
- On CostasLink-PYNQ-Z2 (*survey*): monitor pigtails moved between small jacks, a loopback cable with two 20 dB pads, and a one to two hour move to the analyzer room.

**It is one of two boards of a "self-driving bench".** The other is BenchPower, an isolated USB hub and power unit (`../BenchPower` when it is cloned beside this repository). They share a controller block and a command style (section 10).

---

## 2. Decisions

| Decision | Source |
|---|---|
| Build it, and buy two LibreCALs as well | *owner*, after the comparison in Prologue B |
| "If the PCB is the same, go with whichever part is in stock for the RF switch": the PE42482 | *owner*, Prompt 1; section 5 |
| All 22 RF jacks edge-launch at 14 mm: the 14 that are not board ports on the south edge, the 8 board ports on the north, USB and triggers on a short side | *owner*, Prompt 7 |
| An on-board source, off except in the self-test or by command | *owner*, Prompt 7 |
| FR-4 for rev A | *owner*, Prompt 7 |
| "Design the board for both M3 holes with standoffs and eventual placement in an enclosure" | *owner*, Prompt 7 |
| Calibration files on the unit, in a 16 MB flash | *owner*, Prompt 7 |
| ESD diodes on the board ports | *owner*, Prompt 7 |
| USB IDs from pid.codes, one for each bench board; the test ID until then | *owner*, Prompt 7; the request is in [`docs/usb/`](docs/usb/README.md) |
| No custom connector for control or debugging: published ones only | *owner*, Prologue B |
| No DC feed (bias tee) on rev A | recommended; he did not object |
| **5 boards, 3 of them assembled:** ordered 2026-12-28, paid by 2026-12-29 | *owner*, Prompt 44; [`docs/REV_A_RISK.md`](docs/REV_A_RISK.md) |

---

## 3. Ports: why 4 and 8, and why boards chain

- **4 instrument ports** is the count of 50 ohm RF instrument connections at the bench: two analyzer ports, a spectrum analyzer or SDR receiver, a generator or SDR transmitter.
- **8 board ports is the throw count of the switch,** not a count of jacks. The first plan took it as the size without counting, and Jason asked what determined it.
- **The count** (*counted* by script in `~/pcbs/AMOD-and-RFMOD/BRINGUP.md`: the jacks that the "rf" and "sa" steps connect to an instrument):

  | Board | RF steps | Distinct jacks they use | Cablings with 8 ports | With 16 | With 24 |
  |---|---|---|---|---|---|
  | AMOD-N | 15 | 23 | 3 | 2 | 1 |
  | IQ-MOD | 10 | 16 | 2 | 1 | 1 |
  | RF-MOD | 9 | 16 | 2 | 1 | 1 |

- **So a board stays 4 x 8 and boards chain.** Each instrument port has two "expand" jacks. A single board of 4 x 16 or 4 x 24 would put the same number of switches in a route, with two or three times the crossing lines and a much harder first layout.
- **Later boards to serve** (*survey*): CostasLink-FMC (17 SMA) and both DroneChirp boards.

---

## 4. The design

```
 one route, instrument to board: three switches from I2 or I3, four from I1 or I4

 INSTRUMENT jack --||-- [M] mode --- [T] trunk switch --- line --- [P] port switch --- [E] end switch --||--+-- BOARD jack
    (1 of 4)           I1, I4 only    1 to 8            (7 of      picks 1 of 4        JACK | SHORT |      |   DC tap on the
                                      | one throw       them)      trunks. Spare       OPEN | LOAD |     ESD    jack itself
                                      v                            throws: LOAD,       R100 | R25 |     diode
                                 [X] extras switch                 SHORT, OPEN,        THRU to the
                                 port 1 (I1, I2) or                which the BOARD     partner port
                                 port 8 (I3, I4) | EXPAND A |      sees                (the INSTRUMENT
                                 EXPAND B | SHORT | OPEN |                             sees these)
                                 LOAD | R100, for the INSTRUMENT

 mode switch of I1:  I1 | AUX1 | the link | the power meter     mode switch of I4:  I4 | AUX2 | the link | the source
```

Which throw is what, for all 26 switches, read off the board: [`docs/PATHS.md`](docs/PATHS.md).

- **200 x 74 mm, six layers,** every part on top. 26 switches of one type; 22 RF jacks and 2 trigger jacks; 492 parts of 62 types.
- **Instruments 2 and 3 have the short routes** (three switches); I1 and I4 pass a mode switch as well. A two-port analyzer goes on I1 and I3 or on I2 and I4, not on two jacks side by side ([`docs/COMMANDS.md`](docs/COMMANDS.md), "What leaks").
- **A standard on a switch throw is seen only from that switch's common pin.** The end switches' common pins face the instrument; the port
  switches' face the board.
- **A board port that is not routed sees 50 ohm, with no firmware and no command:** resistors hold V4 high and V1 to V3 low on every
  switch, the one code that terminates all throws (*data sheet*), and the shift registers' outputs stay off until they are filled.
- **I2 and I3 enter at a common pin, which has no termination inside.** The firmware parks each on a load when idle. With no firmware an
  instrument there sees an open.
- **The link** joins two board ports through 0 to 63.5 dB in 0.25 dB steps (two PE43711), on the mode switches: it takes I1's and I4's places. The board's own leakage passes them by: at 6 GHz it is good to a setting of about 20 dB, and of 5 dB between two neighbouring ports ([`docs/COMMANDS.md`](docs/COMMANDS.md), computed).
- **Power:** an AD8317 behind a 12 dB pad on I1's mode switch: about -36 to +10 dBm at the jack.
- **The source:** a MAX2871, 23.5 MHz to 6 GHz, on I4's mode switch, with a second AD8317 that sees what comes back.
- **DC sense** on the 8 board ports and the 4 instruments, always on, +-25 V, through 1.1 Mohm and a buffer.
- **The DC block cannot be switched out:** the switches' RF pins must sit at 0 V (*data sheet*). 10 nF, 50 V, at every jack.
- **Chaining:** a route leaves by an expand jack, over a coax jumper, to the same instrument's jack on the next board. A chain of three
  gives 24 ports. Each board has its own USB; a trigger in and a trigger out step them together.
- **An LED at every jack,** coloured by the instrument that is connected; two buttons that step a port through its states by hand.
- **From LibreCAL:** Touchstone sets on the unit, a read-only factory set, its command shapes. **From Opera Cake:** the LEDs, stored lists
  stepped by a timer or a trigger, the AUX jacks, stacking.

**Limits at any RF jack:** +20 dBm (+18 dBm below 100 MHz) with the board powered, from and into about 50 ohm, and 25 V DC connected before it is switched on. Every "all off" puts what arrives into a
switch's own 50 ohm, which is rated for that. +30 dBm only along a route that stays (`docs/COMMANDS.md`, "How much it stands").

---

## 5. The switch

Both data sheets were read (`datasheets/pe42482ds.pdf`, `datasheets/pe42582ds.pdf`).

- **The PE42482 is fitted** (10 MHz to 8 GHz): $4.95 at JLCPCB in this quantity, 281 free on 2026-12-23. Twenty-six a board: check before every order.
- **The PE42582** (9 kHz to 8 GHz) matches it in every row compared: 0.7 dB loss at the bottom of the band, 1.1 dB at 6 GHz, the same isolation rows, 33 dBm, the same 24-lead 4 x 4 mm package.
- **One footprint takes either.** Pin 7 is ground on the PE42482. On the PE42582 it is an optional external negative supply, grounded in normal use, as it is here.
- **The PE42582 costs more and is not on JLCPCB's shelf:** 1 at JLCPCB; about 2,900 each at DigiKey and Mouser at $17 to $19 in ones (*search summary*). That is $200 to $350 more a board.
- **Measure rev A from 9 kHz on the day it arrives.** LibreCAL is sold as 9 kHz to 6 GHz, yet its switch (PE426462, the six-throw sibling) is rated from 10 MHz (*data sheet*). So the family is in use below its rated edge at analyzer levels. A coupon and one route settle whether the PE42582 is ever needed.
- **What limits the low end with either part:** the 10 nF blocking capacitors (a corner near 160 kHz, *est.*); the detector (from 1 MHz, *data sheet*); and power, since below 1 MHz the PE42582 takes only about +12 to +16 dBm (*data sheet*, Figure 2).
- **Both parts have a spur near 5 MHz** from an internal charge pump, typically -162 dBm/Hz (*data sheet*). Only the PE42582 can remove it, with the external -3 V.

### Figures from the data sheet (PE42482, DOC-75785-5, 09/2026)

| | 10-100 MHz | 0.1-1 GHz | 1-2 GHz | 2-4 GHz | 4-6 GHz |
|---|---|---|---|---|---|
| Loss, typical, by throw (dB) | 0.7-0.9 | 0.8-1.1 | 0.9-1.2 | 0.9-1.3 | 1.1-1.4 |
| Loss, maximum (dB) | 0.9-1.1 | 1.0-1.3 | 1.2-1.6 | 1.5-1.9 | 1.9-2.3 |
| Isolation, common to an off throw, minimum (dB) | 61-81 | 45-57 | 39-50 | 34-45 | 29-38 |
| Return loss, active throw, typical (dB) | 24-25 | 23-24 | 17-24 | 15-21 | 12-26 |

- **Power:** 33 dBm through above 100 MHz, about 28 dBm at 10 MHz. **Into a terminated port: 20 dBm** (absolute maximum 22). Hot switching: 20 dBm above 100 MHz.
- **A board output must stay at +20 dBm or less.** CostasLink-FMC's +20 dBm transmitter is right at that: put a pad on it.
- **RF pins at 0 V DC.** Control inputs to 3.6 V. Supply 2.3 to 5.5 V, 120 uA.
- **Switching** 227 ns; settled to 0.05 dB in 0.87 us typical, 1.4 us maximum.
- **Pins and land pattern:** `gen/lib.py` and `gen/footprints.py`, compared with the data sheet by a second reader ([`docs/PIN_AUDIT.md`](docs/PIN_AUDIT.md)).
- **Not read:** the ESD rating of the RF pins, and the layout advice beyond the land pattern.

---

## 6. Calibration: what "calibrated paths" means

1. **Stored.** Each route is measured once as a two-port, cable ends included, and kept as a Touchstone file. The driver removes it from every measurement.
2. **Refresh, with no hands.** The end switch shows the analyzer a short, an open, a load and a check standard at the far end of the route. Once per cabling, a real calibration at the cable ends teaches the unit what its own standards look like from there. After that a refresh takes seconds. Keysight sells this method as CalPod: "refresh a network analyzer calibration ... without removing the DUT or re-connecting standards".
3. **A two-port refresh across partner ports.** End switches 1-2, 3-4, 5-6 and 7-8 are joined by a thru throw.
4. **Full.** A LibreCAL on the cable ends, when a measurement needs it. That is a visit, and it is also step 2's "once per cabling".

The standards that the instrument sees on the extras switch check the analyzer, its cable and the first two or three switches, without the lines to the ports. They say which side drifted.

**What it will not do.** Carry DC or logic. Give metrology-grade return loss: 8 dB each way hides a reflection under 16 dB, which is why the standards sit at the far end. Reach above 6 GHz.

---

## 7. What it should do

*Computed* on the routed board by `sim/aslaid/cascade.py`: every line's length, ground and neighbours from the copper; line, launch and via
*solved*; the switches from their data sheet, their reflections with unknown phase.

| | Wanted (the brief) | Computed |
|---|---|---|
| Loss of a route, typical switches | 4 dB at 1 GHz, 8 dB at 6 GHz | 3.5 to 5.7 dB at 1 GHz, 4.4 to 7.4 at 3 GHz, 6.3 to 10.1 at 6 GHz (the range of two solves, `sim/aslaid` and the finer `sim/field`, which differ by 0.7 dB at most for any route) |
| The longest route with the data sheet's largest losses | | 7.0, 11.2 and 15.0 dB at 1, 3 and 6 GHz: 95 of 100 random draws of the switches' phases lose less. Not a bound |
| Isolation between routes that are on together | 60 dB at 1 GHz, 45 dB at 6 GHz | 59 dB at 1 GHz for the worst of 336 pairs (the only one under 60), 88 for the middle one; 46 dB at 6 GHz for the worst, 60 for the middle one. **With what goes from a jack into the one beside it** ([`sim/field/NOTES.md`](sim/field/NOTES.md), item 17), at the most: 58.7 dB at 1 GHz (two pairs under 60) and 46.8 dB at 6 GHz for the worst pair, 73 and 60 dB for the middle one |
| Return loss at a board jack | 12 dB to 6 GHz | 21, 14 and 15 dB at 1, 3 and 6 GHz in the middle case; 15, 9 and 9 or better in 95 of 100 random draws |
| Loss on a chained board | add about 3 dB at 6 GHz | add the way to the expansion jack: 4.8 to 5.2 dB from I2 or I3, 6.6 to 7.0 dB from I1 or I4 (`gen/rfplan.py`), and the cable |
| Repeatability of a route | 0.05 dB and 0.5 degree at 6 GHz | a guess until measured |
| Largest level | +30 dBm through; +20 dBm into a parked port | +20 dBm at any jack, +18 dBm below 100 MHz (a switch's own 50 ohm); +30 dBm along a route that stays |

- **The line:** 0.32 mm with 0.25 mm gaps over 0.21 mm of 7628 (JLC06161H-7628): 50.6 ohm, 0.0055, 0.0143 and 0.0266 dB/mm at 1, 3 and
  6 GHz (*solved*). Lines run up and down on the top and across on the bottom, each with its own ground plane.
- **The switches set the match and most of the loss,** the coupling of neighbouring lines and vias the isolation of the worst pairs, and their open throws that of the middling ones.
  Above about 3 GHz the jacks set it for every pair that has two of them side by side: at 6 GHz -56 dB from one instrument's jack into the next and
  -50 dB from one board port into the next (*solved*). In3 is ground along both jack edges, because its 3.3 V plane carried -47 dB between two instruments; a fence of vias changed nothing.
- **The end-launch jack:** 28 dB return loss or better to 6 GHz (*solved* on two meshes, `sim/field/NOTES.md`), with a strip of In1's ground 0.25 mm wide under the pad at the
  board's edge; 17 dB without it.

---

## 8. Risks

[`docs/REV_A_RISK.md`](docs/REV_A_RISK.md): what can miss, what the board is still good for then, what would make it dead on arrival, and
what is still to check before the order.

---

## 9. How many boards

Jason, Prompt 1: "If we're sure we'll get back a useful thing, even if it's not optimal, I'm happy to do 3 or even maybe 5 in revA. If I'm
probably never going to use these once we are quickly forced to do a revB, I'd only go with 2."

**3 assembled is the recommendation,** about US$1,508 landed; 2 are about 1,155, 5 about 2,086 (*est.*, with the jacks fitted). As ordered, 3 with the jacks left off: about 1,396 by JLCPCB's quote. The reasons are in
[`docs/REV_A_RISK.md`](docs/REV_A_RISK.md).

---

## 10. Commands, firmware and the simulated board

- **The controller** is an RP2354A with USB-C, after GPiBridge's. The board runs from the USB's 5 V.
- **Text commands** over a USB serial port, `*IDN?` first: [`docs/COMMANDS.md`](docs/COMMANDS.md), whose examples are run as tests. The maker's
  name in `*IDN?`, the error queue and the line's form are the same on BenchPower.
- **The switches' setting is read back** through the shift registers before and after every change, and all of them move together.
- **The firmware guards the unit:** no route to a port with DC on it unless forced; the meter disconnects itself above its limit.
- **The self-test** (`*TST?`) uses the source and its detector to check 180 of 208 throws with nothing connected.
- **The simulated board** (`firmware/test`) is wired from the netlist, not from the firmware's tables; every test passes on it. **The firmware
  has never run on this board;** on a real RP2354A of another board it started, spoke over USB and came back from hangs, with no pin touched ([`firmware/bare/`](firmware/bare/README.md)).

**The first tests on a real board, in order** (the characterization session on the lab's 8720ES is steps 5 to 9):

| # | Test | Passes when |
|---|---|---|
| 1 | Under a magnifier, before power: the standards' and loads' resistors (49.9, 100 and 24.9 ohm, each with one land in the ground pour: an end may have lifted in the oven); the dot of L1 at its 1.1 V end; each jack's five joints and the LED beside one of its legs. Then the resistance from each supply's test point to ground | all flat and whole; none under 100 ohm |
| 2 | 5 V from a current-limited supply: TP2 and TP3, then TP4 | 3.3 V within 2 % at TP2 and TP3; **TP4 stays at 0** until `:SOURce:STATe ON` (its regulator is held off) |
| 3 | Load the firmware by USB (no device appears, but J52 answers: the crystal Y1, [`docs/REV_A_RISK.md`](docs/REV_A_RISK.md)); `*IDN?`; `:SYSTem:SWITches?` | answers; every switch OFF but T2 and T3 at X, X2 and X3 at LOAD: the parked I2 and I3 |
| 4 | Jacks empty: `:MEASure:VOLTage:ZERO`, then `*TST?`. Then `python3 bringup/jack_test.py` with a short in hand, and an ohmmeter where it says | 0 failures; every centre pin holds while its plug is pushed: `*TST?` does not see these joints |
| 5 | Every route's two-port, 10 MHz to 6 GHz: I2 and I3 first | loss within 2 dB of section 7 |
| 6 | One route from 9 kHz | says if the PE42582 is ever needed |
| 7 | Isolation: I3 to B7 with I4 to B1 on, and five other pairs | 60 dB at 1 GHz, 45 dB at 6 GHz |
| 8 | A route opened and closed 300 times | the spread is the repeatability |
| 9 | Each standard through each route, against a LibreCAL at the cable's end; again after a day and 10 degrees | the error left after a stored correction, and after a refresh |
| 10 | The common pin's match with all throws off | settles what an idle I2 or I3 sees with no firmware |
| 11 | The meter at each port against a power meter, 5 levels, 5 frequencies | one correction a port brings it within 1 dB |
| 12 | The board's own signals: a spectrum analyzer on I2, routed to a board port with a 50 ohm load on its jack; 9 kHz to 6 GHz, with the LEDs on and off, the source off | every line it finds is listed with its level (the switches' pumps near 5 MHz, the controller's 12 MHz and its regulator, USB): what the board adds to an analyzer's floor |

---

## 11. Parts

The list with codes, stock and prices is made with the order, which leaves the jacks to be soldered by hand: `BenchRF_bom.csv` and `cost_estimate.csv` in
`mfg/release_jacks_by_hand/`. What cost most on 2026-12-23, for
2 boards:

| Part | A board | US$ each | US$ a board | Free at JLCPCB |
|---|---|---|---|---|
| PE42482A-X, switch | 26 | 4.95 | 129 | 281 |
| Amphenol 132322, end-launch SMA | 24 | 3.20 | 77 | **none** (2026-12-24, 16:48; 337 the day before) |
| AD8317, detector | 2 | 13.28 | 27 | deep |
| ADS7828, ADC | 2 | 4.97 | 10 | deep |
| MAX2871, synthesizer | 1 | 8.66 | 9 | deep |
| PE43711, attenuator | 2 | 4.09 | 8 | deep |
| ESD103-B1-02EL, diode | 8 | 0.29 | 2 | 128 |
| all 62 types | 492 | | about 279 | |

---

## 12. Cost

- **A board, landed, about US$577, 503 or 417** when 2, 3 or 5 of the 5 are assembled, with the jacks fitted (*est.*). **As ordered, 3 with the jacks left off: about US$465 each** by JLCPCB's quote, sales tax included: [`docs/REV_A_RISK.md`](docs/REV_A_RISK.md).
- **Cables:** 16 phase-stable SMA, about $400 (*est.*).
- **Why build:** a Mini-Circuits USB one-to-eight switch is $1,668 and a 4 x 8 takes twelve; Keysight's CalPod is roughly $12,000 a module at one
  distributor (*search summary*, and the planning agent's currency conversion from memory).

---

## 13. Questions for Jason

1. **How many boards?** Answered by the order: 5, of which 3 assembled.
2. **The USB ID request:** is `gallicchio` the organisation's name? He sends it ([`docs/usb/`](docs/usb/README.md)).
3. **The name.** BenchRF is a working name. Check trademarks before a product name is used.

---

## 14. Where the design left the brief

| The brief said | It is now | Why |
|---|---|---|
| V4 high terminates every port | V4 high **and** V1 to V3 low | the data sheet's truth table defines no other code with V4 high |
| Instruments 3 and 4 have the mode switches | 1 and 4 | the board is its own mirror image, and the two in the middle get the short routes |
| Port 8 goes through the extras switch for all four | port 1 for I1 and I2, port 8 for I3 and I4 | evens out the line lengths |
| A self-test with nothing connected | a synthesizer and a second detector were added | there was a detector and nothing for it to detect |
| Line loss 0.034 dB/mm near 6 GHz | 0.0266 | solved for this stack-up |
| About 200 x 105 mm | 200 x 74 mm | shorter lines |
| Parts $220 a board, SMA jacks $26 | $279, jacks $77 | today's prices |
| A check standard | two: 100 and 25 ohm | a throw was free, and 25 ohm reads on the other side of 50 |
| Return loss 12 dB to 6 GHz | 14 dB or better in the middle case, 9 dB or better in 95 of 100 random draws | three or four switches' own reflections add |
| Parked ports see 50 ohm | about 15 to 18 dB return loss (typical) | the switch's own termination |
| Shield frames, coupons on break-off rails | dropped; coupons can be a board of their own | solved isolation is carried by ground vias; rails cannot stand where jacks are |
| The switches' leakage limits isolation | for the worst pairs neighbouring lines and vias do; at 6 GHz, for jacks side by side, what goes from jack to jack | solved |
