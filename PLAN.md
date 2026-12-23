# BenchRF: plan

**Rev A. Handed over 2026-12-22 as a brief. Nothing is designed.** The agent that picks this up owns this file from here: read [`HANDOFF.md`](HANDOFF.md) first, then replace every *listing* and *est.* below with a data-sheet reading, a solved figure or a costed one before the block it belongs to is drawn.

How to read the numbers:

- *owner*: Jason's words, with the prompt in [`CLAUDE_CODE_CHAT.md`](CLAUDE_CODE_CHAT.md).
- *counted* or *checked*: counted or read in the named file of another board's repository on 2026-12-22.
- *survey*: read from the other boards' repositories that day by a sub-agent, and not re-checked line by line.
- *data sheet*: read that day in the maker's data sheet, which is in `datasheets/` ([`docs/DATASHEETS.md`](docs/DATASHEETS.md)).
- *listing*: JLCPCB's parts listing or a seller's page that day. **Not a data sheet.** The part is a candidate that is still *to read*.
- *search summary*: a search engine's summary of a page that was not opened. Weaker than a listing.
- *est.*: an estimate by the planning agent. Nothing has been solved or simulated.

Sources for each figure are in [`docs/EVIDENCE.md`](docs/EVIDENCE.md).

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

## 2. Decisions so far

| Decision | Source |
|---|---|
| Build it, and buy two LibreCALs as well | *owner*, after the comparison in Prologue B |
| "If the PCB is the same, go with whichever part is in stock for the RF switch" | *owner*, Prompt 1. That is the PE42482 (291 at JLCPCB); one footprint takes the PE42582 too (section 5) |
| How many boards in the first order is **not** decided: "I'll decide later to go with 2 or three BenchRF boards in the first order. That depends on how risky I think the design is" | *owner*, Prompt 1. Section 9 says what he needs to decide it |
| He likes "switching attenuation, switching short/open/load, possibly switching termination, switching dc block, measuring dc measuring power" | *owner*, Prologue B |
| No custom connector for control or debugging: published ones only | *owner*, Prologue B |
| A DC feed (bias tee) on two ports: not on rev A | the planning agent's recommendation; he did not object |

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

## 4. Baseline design

To be confirmed by field solves. Your own plan may change it; say why when it does.

```
 one route, instrument to board: three switches

 INSTRUMENT jack --||-- [T] trunk switch --- line --- [P] port switch --- [E] end switch --||-- BOARD-PORT jack
    (1 of 4)    block     1 to 8            (7 of      picks 1 of 4        JACK | SHORT |   DC block with
                           | throw 8         them)     trunks. Spare       OPEN | LOAD |    DC sense
                           v                           throws: SHORT       CHECK | THRU to
                      [X] extras switch                and OPEN, which     the partner port
                      port 8 | EXPAND A | EXPAND B |   the BOARD sees      (the ANALYZER
                      SHORT | OPEN | LOAD, which                            sees these)
                      the INSTRUMENT sees | 2 spare

 instruments 3 and 4 also pass a mode switch [M] between the jack and [T]:
     instrument jack | link to the other trunk through 0 to 63.5 dB | power detector | AUX jack | 50 ohm
```

- **One switch part, 26 times:** 4 trunk (T), 4 extras (X), 8 port (P), 8 end (E), 2 mode (M). One footprint, one part to characterize, one coupon.
- **22 SMA jacks:** 4 instrument, 8 expand, 8 board, 2 AUX.
- **A standard on a switch throw is seen only from that switch's common pin.** The first plan put the standards on the port switch, whose common pin faces the board, and claimed the analyzer could use them. It could not have. The end switch's common pin faces the analyzer. **Draw which way every standard faces, and trace one route pin by pin, before believing a calibration claim** (the rule is in `~/pcbs/ai-pcb-design/guide/rf/parts-filters-and-links.md`).
- **The end switch costs 1.1 to 1.4 dB at 6 GHz** on every route (*data sheet*, typical).
- **A board port that is not routed sees 50 ohm.** The switch is absorptive, and with V4 high every port is terminated (*data sheet*, truth table). PhMOD's h2 output must "never [be] open, never a tee" (*checked*: `~/pcbs/AMOD-and-RFMOD/BRINGUP.md`).
- **The parked state comes from resistors, not firmware:** V4 pulled high on every switch, so a board with no firmware terminates every port.
- **Chaining.** Throw 8 of each trunk switch leads to the extras switch, which reaches port 8, two expand jacks, and standards that the instrument sees. An expand jack goes by a coax jumper to the same instrument jack of the next board. A route on a chained board crosses five switches; port 8 of the first board crosses four.
- **Routes from instruments 3 and 4** cross four switches, because of the mode switch.
- **Each board has its own USB and controller.** The PC's software knows the chain; there is no bus between boards. A trigger in and a trigger out let boards step together.
- **An alternative to weigh:** two internal trunks in place of the mode switches (28 switches), which keeps instruments 3 and 4 at three switches a route.

### The features Jason listed

- **Switched attenuation.** Two step attenuators join trunks 3 and 4: any board port to any other through 0 to 63.5 dB in 0.25 dB steps (2 x PE43711, *listing*). The link's own loss at "0 dB" is large: eight switches and two attenuators, perhaps 15 dB at 6 GHz (*est.*). It serves a loopback through 40 dB, a receiver sensitivity sweep and an amplitude sweep.
- **Switched short, open, load.** Facing the analyzer on the end switch, for calibration. Facing the board on the port switch, for tests that ask what an output does into a short.
- **Switched termination.** 50 ohm, short or open at any board port, by command.
- **The DC block cannot be switched out.** The switch's RF pins must sit at 0 V DC (*data sheet*), so every jack has a fixed blocking capacitor. On the board's side of it:
  - **DC sense, always on:** a high-value tap to an ADC. The tool can say "port 5 has 3.3 V on it" and refuse a route to a generator. IQ-MOD's q8 ANT jack carries 3.3 V DC by design (*checked*: `~/pcbs/AMOD-and-RFMOD/bringup/REVB.md` row 3.3). The tap also bleeds static from a cable.
  - **The blocking capacitor's voltage rating is a limit of the jack.** CostasLink-FMC's antenna jacks can carry 10 to 15 V DC (*checked*: its `README.md`).
- **Measured power.** A log detector on the mode switch (candidate AD8317, *listing*: 1 MHz to 10 GHz, -50 to 0 dBm, so it sits behind a pad). The unit measures a port's level before it connects that port to an instrument. CostasLink's LNA "dies at +1 dBm" and its transmitter makes +15.2 dBm at 3 GHz (*checked*: `~/pcbs/CostasLink-PYNQ-Z2/BRINGUP.md`).

### Taken from LibreCAL and Opera Cake

Both were read on 2026-12-22; the comparison is in `docs/EVIDENCE.md`.

- **From LibreCAL:** calibration data kept on the unit as Touchstone sets, a read-only factory set and named user sets; its command shapes (`:PORT 2 THROUGH 3`, `:TEMPerature:STABLE?`, `:COEFFicient:...`); temperature reported with every reading and a "stable" flag (a heater only if rev A's drift data ask for one); two buttons that step a port through its states by hand.
- **From Opera Cake:** an LED beside every jack, coloured by which instrument is connected; stored lists of routes stepped by a timer or a trigger; a pair of AUX jacks so that an outside filter, pad or amplifier can be put into a route; stacking, which here is chaining.
- **Where the calibration files live is yours to settle.** The controller's own flash is 2 MB and a set of Touchstone files for 32 routes may not fit as text (*est.*). A flash chip read and written through commands is the baseline; presenting it as a USB drive, as LibreCAL does, can come later in firmware.

---

## 5. The switch

Both data sheets were read (`datasheets/pe42482ds.pdf`, `datasheets/pe42582ds.pdf`).

- **Fit the PE42482** (10 MHz to 8 GHz): $5.45 with 291 in stock at JLCPCB, 284 of them free (*listing*). Twenty-six a board: check the free count before every order of more than a few boards.
- **The PE42582** (9 kHz to 8 GHz) matches it in every row compared: 0.7 dB loss at the bottom of the band, 1.1 dB at 6 GHz, the same isolation rows, 33 dBm, the same 24-lead 4 x 4 mm package.
- **One footprint takes either.** Pin 7 is ground on the PE42482. On the PE42582 it is an optional external negative supply, grounded in normal use. Put pin 7 on a link so that -3 V can be added.
- **The PE42582 costs more and is not on JLCPCB's shelf:** 1 at JLCPCB; about 2,900 each at DigiKey and Mouser at $17 to $19 in ones (*search summary*). That is $200 to $350 more a board.
- **Measure rev A from 9 kHz on the day it arrives.** LibreCAL is sold as 9 kHz to 6 GHz, yet its switch (PE426462, the six-throw sibling) is rated from 10 MHz (*data sheet*). So the family is in use below its rated edge at analyzer levels. A coupon and one route settle whether the PE42582 is ever needed.
- **What limits the low end with either part:** the blocking capacitors (1 uF puts a corner near 1.6 kHz, 100 nF near 16 kHz, *est.*); the detector (from 1 MHz, *listing*); and power, since below 1 MHz the PE42582 takes only about +12 to +16 dBm (*data sheet*, Figure 2).
- **Both parts have a spur near 5 MHz** from an internal charge pump, typically -162 dBm/Hz (*data sheet*). Only the PE42582 can remove it, with the external -3 V.

### Figures from the data sheet (PE42482, DOC-75785-5, 09/2026)

| | 10-100 MHz | 0.1-1 GHz | 1-2 GHz | 2-4 GHz | 4-6 GHz |
|---|---|---|---|---|---|
| Loss, typical, by throw (dB) | 0.7-0.9 | 0.8-1.1 | 0.9-1.2 | 0.9-1.3 | 1.1-1.4 |
| Loss, maximum (dB) | 0.9-1.1 | 1.0-1.3 | 1.2-1.6 | 1.5-1.9 | 1.9-2.3 |
| Isolation, common to an off throw, minimum (dB) | 61-81 | 45-57 | 39-50 | 34-45 | 29-38 |
| Return loss, active throw, typical (dB) | 24-25 | 23-24 | 17-24 | 15-21 | 12-26 |

- **Power:** 33 dBm through above 100 MHz, about 28 dBm at 10 MHz. **Into a terminated port: 20 dBm** (absolute maximum 22). Hot switching: 20 dBm above 100 MHz.
- **A board output that may be parked must stay under +20 dBm.** CostasLink-FMC's +20 dBm transmitter is on that limit and needs its pad.
- **RF pins at 0 V DC.** Control inputs to 3.6 V. Supply 2.3 to 5.5 V, 120 uA.
- **Switching** 227 ns; settled to 0.05 dB in 0.87 us typical, 1.4 us maximum.
- **Pins:** 1 LS, 2 RF2, 4 RF3, 6 RF4, 7 GND, 8 VDD, 9 to 12 V1 to V4, 13 RF5, 15 RF6, 17 RF7, 19 RF8, 20 NC, 22 RFC, 24 RF1. **Read them again from the data sheet into a checked part definition;** this line is a note, not a source.
- **Not yet read from the data sheet:** the ESD rating of the RF pins, the land pattern, and the recommended layout.

---

## 6. Calibration: what "calibrated paths" means

1. **Stored.** Each route is measured once as a two-port, cable ends included, and kept as a Touchstone file. The driver removes it from every measurement.
2. **Refresh, with no hands.** The end switch shows the analyzer a short, an open, a load and a check standard at the far end of the route. Once per cabling, a real calibration at the cable ends teaches the unit what its own standards look like from there. After that a refresh takes seconds. Keysight sells this method as CalPod: "refresh a network analyzer calibration ... without removing the DUT or re-connecting standards".
3. **A two-port refresh across partner ports.** End switches 1-2, 3-4, 5-6 and 7-8 are joined by a thru throw.
4. **Full.** A LibreCAL on the cable ends, when a measurement needs it. That is a visit, and it is also step 2's "once per cabling".

The standards that the instrument sees on the extras switch check the analyzer and its cable alone. They say which side drifted.

**What it will not do.** Carry DC or logic. Give metrology-grade return loss: 8 dB each way hides a reflection under 16 dB, which is why the standards sit at the far end. Reach above 6 GHz.

---

## 7. Targets

All *est.*, built from the data sheet and one line solved for another board.

| | Target | Built from |
|---|---|---|
| Loss of a route on one board | 4 dB at 1 GHz, 8 dB at 6 GHz | three switches (3.3 to 4.2 dB at 6 GHz); 80 to 120 mm of line at 0.034 dB/mm at 5.8 GHz (CostasLink-FMC's solved 0.30 mm line over 0.21 mm of 7628, from the guide's rf topic); blocks, launches and vias 0.8 dB |
| Loss on a chained board | add about 3 dB at 6 GHz | two more switches and a jumper |
| Isolation between routes | 60 dB at 1 GHz, 45 dB at 6 GHz | two off switches in series allow about 90 and 60 dB; the layout will set the floor |
| Return loss at a jack | 12 dB to 6 GHz | the switch's own 12 to 26 dB |
| Repeatability of a route | 0.05 dB and 0.5 degree at 6 GHz | a guess until measured |
| Largest level | +30 dBm through; +20 dBm into a parked port | the data sheet |

**Line loss is a third of the budget:** every 35 mm of line costs as much as a switch. The layout must be compact, and a wider line over a deeper reference plane should be solved first.

---

## 8. Risks, largest first

1. **Loss and isolation on FR-4 at 6 GHz, with about 32 lines crossing.** Guard: solve the line, the via and the launch on the chosen stack-up before placing anything; make the as-laid cascade a gate; coupons; footprints for shield frames.
2. **The jacks set the outline.** Jason prefers SMA jacks spaced for a torque wrench: 14 mm along an edge, 16 mm between vertical jacks. Twenty-two jacks at 14 mm is 308 mm of edge. Settle edge-launch against vertical jacks, and the outline, with the first floorplan: it decides the line lengths and the board's price.
3. **One part, 26 times.** A wrong pin or a wrong land pattern kills every route at once. The same fact means one audit covers them all: do it against the data sheet and against JLCPCB's own drawing of the part.
4. **The switches' control pins face into the board.** 104 control lines for 26 switches, from shift registers or expanders. The guide's two switch rules apply: a switch's control pins can face into its own bank, and a multi-throw pair's geometry should do the decoding.
5. **A DC or over-power event through a software mistake.** Guard: DC sense, the detector, firmware limits, and the jack table the PC software will hold.
6. **Another group's attempt missed.** A University of Texas student design, 4 x 2 on Rogers RO4003C, reported that "the insertion loss did not meet our design standards".

---

## 9. How many boards: what Jason needs from you

His words (Prompt 1): "If we're sure we'll get back a useful thing, even if it's not optimal, I'm happy to do 3 or even maybe 5 in revA. If I'm probably never going to use these once we are quickly forced to do a revB, I'd only go with 2."

**So design rev A to be useful when it misses,** and show him that it is:

- **Loss is corrected, not fatal.** Every route is measured and stored, so a route with 3 dB more loss than planned still gives right answers with less dynamic range. Say how much is left on each instrument.
- **A rev A board stays useful beside a rev B,** as an expansion board on the low-frequency or less critical ports, if the jacks, the chaining and the commands do not change. Fix those three early and say so.
- **It can test itself with nothing connected.** Every switch and every standard checked through internal paths against stored values. A board that passes is a board that can be used.
- **Coupons on break-off rails:** a thru line, a via transition, a launch pair, one switch alone, one complete route. They localize a fault, and they are the first measured data from this stack-up.
- **Nothing depends on a part that has not been read.**

**Before the order, write one page** (`docs/REV_A_RISK.md`): for each way rev A can fall short (loss, isolation, match, a dead route, the control chain, the detector, the low band edge), what the board is still good for, and the evidence: the as-laid cascade with its tolerances, the audits, the simulated bench. End with your recommendation of 2, 3 or 5 and the price of each. JLCPCB's rules for how many of an order it will assemble were not looked up: check them.

---

## 10. Commands, firmware and the simulated board

- **One controller, shared with BenchPower:** an RP2354A with USB-C, taken from `~/pcbs/GPiBridge`. BenchRF runs from the USB's 5 V; the switches draw 120 uA each (*data sheet*).
- **It speaks like an instrument:** text commands with `*IDN?` over a USB serial port, so `scpi_link.Link(serial=...)` in `~/mudd/lab-instrument-control` opens it like any other. LibreCAL's shapes where they fit.
- **Every setting is read back** and logged with each measurement.
- **Limits are enforced twice:** in the PC software from each board's jack table, and in firmware for the few that protect the unit itself (the detector's reading before a route closes; DC on a port).
- **The firmware is written and building before the order.**
- **A simulated board on a pseudo-terminal,** as `~/pcbs/GPiBridge/firmware/test/sim_board`, with planted faults: a switch that does not move, a standard that reads wrong, DC on a port.
- **The first table of tests is the characterization session** on the lab's 8720ES: every route, hundreds of cycles, several days and temperatures; the error left after a stored correction and after a refresh, against a direct connection. Write it before the layout.

---

## 11. Candidate parts other than the switch

All *listing* (JLCPCB, 2026-12-22). None is read.

| Use | Part | Code | Stock | $ at 10 | Listed as |
|---|---|---|---|---|---|
| Step attenuator, two in series | PE43711B-Z | C470929 | 1,058 | 3.55 | 0 to 31.75 dB in 0.25 dB; 9 kHz to 6 GHz |
| Step attenuator, alternative | HMC624ALP4ETR | C662314 | 199 | 10.69 | 100 MHz to 6 GHz, 31.5 dB |
| Log detector | AD8317ACPZ-R7 | C578693 | 2,465 | 11.55 | 1 MHz to 10 GHz, -50 to 0 dBm |
| Controller | RP2354A | C41378174 | 3,920 | 1.22 | |
| Temperature sensor | TMP117AIDRVR | C699536 | 6,008 | 1.33 | |
| Shift register | 74HC595D | C5947 | 467,806 | 0.10 | Basic part |
| I2C expander | PCA9555PW | C128392 | 62,044 | 0.96 | |
| ADC for DC sense | ADS131M08IPBSR | C2862610 | 7,295 | 3.78 | 8 channels, 24 bits |

No stocked row was found for the AD8318, LTC5596 or ADL5902 detectors. The SMA jack, the blocking capacitors, the standards' resistors and the flash chip are still to choose; the load's accuracy to 6 GHz deserves its own study.

---

## 12. Cost

All *est.*, from the prices above and assumed fees; replace it with a costed parts list.

- **Parts a board:** about $220 (26 switches $142, 22 SMA jacks $26, detector $12, attenuators $7, controller, ADC, sensors and the rest $35).
- **Assembled:** about $1,000 for two, $1,300 for three, perhaps $1,900 for five.
- **Cables:** 16 phase-stable SMA, about $400.
- **Why build:** a Mini-Circuits USB one-to-eight switch is $1,668 and a 4 x 8 takes twelve; Keysight's CalPod is roughly $12,000 a module at one distributor (*search summary*, and the planning agent's currency conversion from memory).

---

## 13. Questions for Jason

Ask these with the first version of your plan, each with a recommendation. The planning agent's are given.

1. **Edge-launch or vertical SMA, and how large may the board be?** *Recommend: decide from the first floorplan and the solved launch, and show him both.*
2. **Where do calibration files live: on the unit, or on the PC keyed by the unit's serial number?** *Recommend: on the unit, in a flash chip, through commands.*
3. **A DC feed on two ports?** *Recommend: not on rev A.*
4. **USB identity.** GPiBridge's IDs are its own; this board needs its own. Ask once for both bench boards.
5. **The name.** BenchRF is a working name. Check trademarks before a product name is used.
6. **How many boards:** section 9, before the order.
