# BenchRF rev A: the concept, the parts, and a second review from top to bottom

Claude Fable 5.2, 2026-12-24, for Jason, before the order. Board of commit 58cd335; what this round changed is in the board that follows it, whose copper is the same (`tools/same_copper.py`, the whole board). **Nothing here is measured: no BenchRF exists.**
Who reviewed and how: [`RUN.md`](RUN.md).

## 1. Verdict

**I found nothing that would stop a board from working, and I looked for it in six places:** the concept, the parts, the netlist against every
data sheet, the land patterns and the order's files, the firmware, and the copper.

- **The concept and the parts stand** (sections 2 and 3). Nothing to change before the order.
- **The netlist, the footprints and the firmware's tables agree with the data sheets,** by a second method that used none of the design's own tables (section 4).
- **Sixteen findings, none of them a blocker,** fifteen from three agents that had not seen the design and one from running the tests (section 5). Nine are mended in this
  round, none by moving copper: the remark that tells JLCPCB which holes to fill, no paste on the jacks' lands, each LED named on the silkscreen,
  three things in the firmware and one in its tests, and the words of the order. Seven are left, with the reason, two of them for a rev B.
- **What is left is not in the files** (section 6): whether JLCPCB fits the jacks, how it turns the parts, and what only a board can show.

**Order it, when the field solves that are still running are through and JLCPCB has answered about the jacks.** Three assembled of five, as before.

## 2. The concept

**It is sound, and I would not change it before the order.** What follows is what a second designer would ask, and the answer the files give.

| Question | Answer | Where |
|---|---|---|
| Is a matrix of solid-state switches the right tool, with 6 to 10 dB of loss at 6 GHz and 10 to 14 dB of match? | Yes, because the correction is made at the far end of each route (short, open, load, 100 and 25 ohm on the end switch, facing the analyzer), and CMOS switches repeat. Relays would lose less and cost several times as much (a judgement from what 6 GHz relays cost, not looked up for this report). The loss costs an analyzer twice the route's loss of its range and a spectrum analyzer the same in noise figure: say so to whoever plans a measurement near the floor | `PLAN.md` 6, `docs/REV_A_RISK.md` |
| Is 4 x 8 the right size? | It is the switch's throw count, and the count of jacks on the boards it will serve says 16 or 24 are needed for the largest: chaining answers that with one layout instead of three | `PLAN.md` 3 |
| Does anything depend on the firmware to be safe? | No. Resistors hold every switch at "all throws terminated"; the registers' outputs are off until filled; the source's regulator is held off. The one exception is known: I2 and I3 see an open with no firmware | netlist walk, section 4 |
| Can a wrong table be mended after the boards arrive? | Everything that selects a throw is firmware: 104 control lines, each its own register bit. The hardware fixes only the pull resistors and LS, and those are right by the data sheet's Table 5 | section 4 |
| What sets the isolation? | Neighbouring lines and vias for the worst pairs (47 dB at 6 GHz, solved), the switches' off throws for the rest. No shield cans: the field solves say the ground vias carry it. This is the figure I trust least before a measurement | `sim/field/NOTES.md` |
| Is FR-4 good enough? | For rev A, yes: the line is 0.027 dB/mm at 6 GHz (solved), 1.6 to 3.4 dB of a route's 6 to 10. The switches lose more. A low-loss top layer would gain 0.8 to 1.7 dB a route (estimated, not solved) and nothing on the match | `PLAN.md` 7 |
| The DC block that cannot be switched out | Forced by the switch (RF pins at 0 V). 10 nF: the low corner is near 160 kHz, under the switch's own 10 MHz | data sheet p. 19 |

**Limits that belong on the first page of the manual** (all are in `docs/COMMANDS.md` already):

1. **+20 dBm at any jack.** A transmitter or amplifier of 100 mW or more needs a pad before the board. The board cannot protect itself from this.
2. **DC connected before the board is switched on, or 5 V at most plugged in live.** The 10 nF charges through a switch.
3. **The board does not protect the instrument.** A route passes whatever comes: an SDR receiver behind a +20 dBm board output sees 10 to 14 dBm.
4. **No power, no promise:** the data sheet says nothing about a switch without its supply. RF off before the USB cable is pulled.

**Observations, none of them a reason to change rev A:**

- **The jack throw of every end switch, and the trunk throws of the port switches, are RF4 and RF5,** the throws with the most loss (1.4 dB typical at 4 to 6 GHz against 1.1 for RF1 and RF8, data sheet Table 3). The face-to-face placement forces it, and the cascade already counts it. A rev B could turn the end switches by a quarter and gain about 0.3 dB a route.
- **The 14 jacks on the south edge have no ESD diode** (Jason's choice was the 8 board ports) and their switch pins are rated 1 kV, human-body model. They are cabled once, to instruments. Touch the cable's shell to the jack first.
- **The expansion and AUX jacks have no DC tap and no bleed.** A DC level there is neither seen nor reported. They carry instrument signals only.

## 3. The parts

**Every part is the right kind for its place and is on JLCPCB's shelf today** (prices and stock from `tools/jlc_cache.json`, read 2026-12-23).

| Part | Why it fits | What to watch |
|---|---|---|
| **PE42482** switch, 26 | 10 MHz to 8 GHz, eight throws, every off throw terminated inside, 3.3 V logic, one code that terminates all. $4.95 | **276 on the shelf: 10 boards.** Check on the day. Its 9 kHz twin fits the same pads |
| **Amphenol 132322** end-launch jack, 24 | Amphenol's own land pattern, solved to 28 dB return loss | 338 on the shelf. **Soldered by hand at JLCPCB, which has no drawing of it:** section 6 |
| **PE43711** attenuator, 2 | 9 kHz to 6 GHz, 0.25 dB steps, serial, powers up at its largest setting | none |
| **AD8317** detector, 2 | 1 MHz to 10 GHz, 55 dB | $13 each: the dearest chip after the switches. Absolute power needs a correction a port |
| **MAX2871** synthesizer | 23.5 MHz to 6 GHz, enough for a self-test; its supply and its 25 MHz oscillator are off unless asked for | none |
| **RP2354A** controller | flash inside, so nothing else is needed to start; the block is copied from a board that runs | section 6, the core regulator's coil |
| **74HC595** registers, 13 | one bit a control line, read back | no hysteresis on the clock: answered by 330 ohm in series (`sim/spice/NOTES.md`) |
| **TPS7A20** regulators, 3 | separate 3.3 V for logic, switches and source | the input's ringing at plug-in is answered by 0.47 ohm and a diode |
| ADS7828, TLV9004, TMP117, W25Q128JV, ESD103, WS2812B-2020 | ordinary | none |

## 4. From top to bottom: what was checked, and how

**By me, from the board file and the data sheets, not from the design's own tables.** Every chip's pads and nets were dumped from
`hardware/BenchRF.kicad_pcb` (504 footprints) and each data sheet turned into text and read at the pin table.

| What | How | Result |
|---|---|---|
| **The switch, used 26 times** | Pin table (Table 9, p. 19) and the land pattern (Figure 24, p. 20) against the footprint's 24 pads and paddle: numbers, order round the package, pad size 0.30 x 0.60 at 0.50, 4.40 over all, paddle 2.75. The truth table (Table 5) against the firmware's codes and the pull resistors | agree. LS is grounded; V4 high with V1 to V3 low is the code that terminates all, and is what the resistors give |
| **All 26 switches' throws, without the design's names** | A walk of the netlist that names each switch by the jacks it reaches and each throw by what hangs on it, then compared with `firmware/src/board_tables.c` | all throws, the 13 registers' order and their 104 bits agree; 0 pull resistors wrong |
| **Every other chip's pins** | RP2354A, TPS7A20, SN74LVC2G17, PE43711, AD8317, MAX2871, ADS7828, TMP117, W25Q128JV, TLV9004, 74HC595, USB-C jack, USBLC6, the diodes, the LEDs, the crystal and the oscillator: each pad's net against its data sheet's pin table | agree |
| **The jacks in the order the silkscreen says** | positions of J1 to J32 against the names | north B1 to B8; south E1B E1A E2B E2A AUX1 I1 I2 I3 I4 AUX2 E3A E3B E4A E4B |
| **The DC taps** | from each ADC channel back through its buffer and 1.1 Mohm to a jack | U91 channels 0 to 7 are B1 to B8; U92 channels 0 to 3 are I1 to I4, then the two detectors, the source's supply and USB. Both ADCs' addresses differ |
| **Values** | the 12 dB pad, the splitter, the loop filter, the tap's divider and range, the LEDs' supply, the 5 V budget, the regulators' headroom at 4.5 V, a DC path for every RF net, the controller's pins at reset against the registers' enable | as the design says |
| **The controller's block against a board that runs** | `~/pcbs/GPiBridge` rev A (three boards run, `README.md` there): both boards' parts within 12 mm of the chip, turned into the chip's frame and matched by place | 25 parts stand at the same place with the same nets (four of them 0.4 mm aside): the coil (pad 1 to 1.1 V, pad 2 to VREG_LX, the same way round), the regulator's three 4.7 uF and its 33 ohm, the crystal with its capacitors and 1 k, the 27 ohm of USB, every supply pin's capacitor. One difference, for the better: at DVDD pin 23 this board has the second 4.7 uF that the chip's data sheet recommends (section 6.3.8), GPiBridge 100 nF. **GPiBridge was built with another coil,** an unpolarised TDK, because JLCPCB ran out: the Abracon coil's way round at JLCPCB has been seen in a preview and never on a board |
| **What a wrong edge on the registers' clock would do** | read in `sim/spice/NOTES.md`: solved on the routed board's branches with a fast driver | answered by 330 ohm in series; the firmware's half clock leaves 5 times the margin |

**By three agents of this model that had seen nothing of the design's history,** each told to read no earlier review until its own pass was written:
the order's files and every land pattern (`work/order_files.md`), the firmware against the data sheets (`work/firmware.md`), the layout region
by region from pictures (`work/layout.md`). Each of their findings was then checked by me against the data sheet or the board before it went
into section 5.

**Not checked by this round:** the case; the driver in `~/mudd/lab-instrument-control`; anything that needs a board.

## 5. Findings

**No blocker, and nothing that asks for new copper.** Each finding below was raised by one of the three agents or by me, and then checked by me in
the file or the data sheet it names. "Done" is in this round's commits.

### The order's files ([`work/order_files.md`](work/order_files.md))

Found right there, by its own scripts: BOM, placement file and board agree (492 parts, once each, 62 codes); every code is the part and
package its footprint was drawn for; every rotation is the one that lays JLCPCB's own drawing on the footprint by pad number; Gerbers
and drill agree with the board (3,496 holes, six layers in order, a closed outline); JLCPCB's limits are met.

| # | How bad | Finding | Checked | Answer |
|---|---|---|---|---|
| O1 | minor; major if it happened | **The solder paste of all 28 QFN-24s is printed onto the nine holes of their centre pads,** and the drill file calls those 252 holes component holes, not vias (`BenchRF-PTH.drl`, tool T3). They are right only if JLCPCB fills and caps them, and the order's remark did not say which holes to fill | The footprint (`gen/footprints.py`: paste windows and holes at the same nine places), the drill file's header. The holes are covered by mask underneath, so open ones would take some solder, not all | **Done:** the remark now says that every plated hole of 0.20 and 0.25 mm is a via, the centre pads' included, and to fill and cap all 3,483; and to look for them in the production file. The copper is not touched |
| O2 | minor | **Paste on all 120 jack lands,** for a part that is soldered by hand after the oven. A dome of solder on each top land in a slot of 1.73 mm, for a board of up to 1.70 | `gen/footprints.py`, the paste Gerbers (72 top, 48 bottom) | **Done:** no paste on the jacks' lands. Copper and mask as before |
| O3 | note | **The regulator coil L1 is the one part placed by a dot and not by pad numbers.** JLCPCB's drawing has the dot on its pad 2; the placement file turns the part so that the dot comes to the 1.1 V pad | Raspberry Pi's own figures ("Hardware design with RP2350", Figures 3 and 4): the dot is at pad 1, the 1.1 V end, on the chip's side. The file puts it there | Right as it is. **In the preview and on the first board: the dot at L1's 1.1 V end, by the silkscreen dot.** If it were wrong, the core supply regulates worse under load; nothing is harmed |
| O4 | note | The lands of the 24 jacks' centre pins reach the board's edge, where JLCPCB's rule is 0.2 mm; the sentence that says so was not in a remark | `FABRICATION_NOTES.txt` | **Done:** in the remark, with leave to cut them back by 0.2 mm |
| O5 | note | U93's centre pad is soldered; TI advises against it for accuracy | known (pin audit, 12) | Left: grounded is allowed, and a tenth of a degree does not matter here |
| O6 | note | 0.10 mm of mask between D41's and D42's lands; the USB socket stands 0.2 mm further out than its maker draws; two drill maps in the zip; 84 thin silkscreen strokes | known or cosmetic | Left |

### The firmware ([`work/firmware.md`](work/firmware.md))

Found right there: the image's start (the same bytes as GPiBridge's, which runs on the same chip), every pin at reset, the registers' chain
and its timing, the switch codes, the attenuators, the synthesizer's registers at 13 frequencies, both ADCs, the thermometer, the flash, the
LEDs' timing, the detectors' and the DC taps' scaling.

| # | How bad | Finding | Checked | Answer |
|---|---|---|---|---|
| F1 | major as a risk | **The self-test broke off if the synthesizer's die number did not read back,** the one read-back in which the data sheet leaves a clock in doubt. On the first board `*TST?` would then have measured nothing, though nothing was wrong | `firmware/src/selftest.c`, `source_there()`; `firmware/README.md` says the doubt itself | **Done:** it is reported and the test goes on; the detector hearing the source is the proof that counts |
| F2 | minor | **A fast signal at TRIG IN took every cycle of the processor:** an interrupt an edge, always on, and the watchdog started after it | `hal_rp2350.c`, `main.c` | **Done:** the watchdog starts first; after 64 edges that nobody has asked about the input is deaf until somebody asks |
| F3 | minor | 3.0 V as "the source's supply is up" is thin: the tap has no buffer, and the ADC's leakage (1 uA typical, no maximum) reads a good rail as 3.09 V | `synth.c`, ADS7828 p. 3 | **Done:** 2.8 V. Off, the regulator holds the rail at 0 |
| F4 | minor, of the tests | **Run all together on a busy PC, the 365 tests failed one or two at a time, another each time:** four tests of a moment (a supply that dips or rises, a register bit that breaks). The simulator's time is the PC's, and this PC had a load of 30 to 50 | Each passes alone. The worst-looking one, a route made right after a dip in the supply, was traced: the firmware's own look of once a second had come between the dip and the command, had seen the dip, said so and recovered, and the route was then made on a port read properly. Shown by putting a second between them on purpose. It fails as often with the firmware as it was before this round (1 run in 12) | **Done:** the simulator can put a fault at the moment a command arrives (`at_command`), and the two tests of a dip use it: 60 runs under the same load, none failed. The other two miss their moment on a busy PC and now try again; what they assert of the board is unchanged. Then two whole runs, 365 of 365. **A clock of the simulator's own would end this for good:** not done |


### The layout ([`work/layout.md`](work/layout.md))

Found right there, from its own dump of every track, via, pad and fill, 46 pictures looked at one by one, and KiCad's rule check on a copy
(0 violations): the 5 V path, the three regulators' capacitors, the supply islands, the controller's regulator against Raspberry Pi's
figures, the crystal, USB, all 28 QFN-24s' centre pads, the registers, the synthesizer, the detectors, both ground planes (one piece
each, no opening under an RF line but the drawn ones), no clock or data line within 0.6 mm of an RF line, the holes, the board's limits
against JLCPCB's.

| # | How bad | Finding | Checked | Answer |
|---|---|---|---|---|
| L1 | minor | **The controller's 1.1 V pins 6, 23 and 39 reach their capacitors by a via, a track on the third layer and a ring under the chip: 8, 13 to 15 and 9 to 10 mm.** The regulator itself is as Raspberry Pi draws it | The tracks of both boards, in the chip's frame. On GPiBridge, which runs, the same three are 8, 9 and 2 mm: pin 6 is the same, pin 23 about 5 mm longer here, and pin 39 has lost its short track on the top, because the pins beside it (the two buttons) are in use here and leave that way | **Left, and for rev B.** The pin by the regulator has its 4.7 uF at 2 mm; the chip's own capacitance carries the fast edges; nobody expects a failure. Mending it moves copper beside the chip and means a new route of a board that is solved and checked: more risk than it removes. In rev B: the capacitor beside pin 39 on the 1.1 V, the one above it on 3.3 V, which is a plane |
| L2 | minor | Paste on the jacks' lands (as O2). **And each long-edge jack's LED is 0.4 mm from the land of one ground leg,** a place for a solder bridge to the LEDs' 5 V or their data line when the jack is soldered by hand | The board: e.g. J1's leg ends at x = 104.52, D101's lands begin at 104.93 | Paste: **done** (O2). The LED: **left**; moving 22 LEDs is a new route. The remark to JLCPCB now says to keep solder off it. A bridge shows at once: no light from there on, or no power |
| L3 | minor | **Every port's LED stands beside the next port's name:** "B1, jack, LED, B2, jack, LED". On a bare board a light is read with the name nearest to it, which is the wrong one. The lid has the names over the jacks | The picture of the board (`docs/images/board_top.png`) | **Done,** silkscreen only: the port's name once more, 1 mm high, at each of the 22 LEDs |
| L4 | minor | **139 small parts have one land in the ground pour, with a via in it, and the other on a thin track,** the geometry in which one end lifts in the oven. Among them the standards and loads | Deliberate: a standard's ground must be short. JLCPCB solders such lands every day | **Left.** The first test on a board now starts with a look at the standards' and loads' resistors (`PLAN.md` 10). A lifted one shows as a standard that reads open |
| L5 | minor | The source's regulator U4 has one ground via and a thin spoke: 95 to 110 C at the junction, estimated, with the source on for good in a closed case | Known as a temperature (the values review, 13), new as copper. 125 C is the limit | **Left, and for rev B** (copper at its pins): a new route again. The source is for the self-test and for seconds |
| L6 | notes | 5 V reaches U4 along 158 mm of 0.4 mm track (0.45 ohm, computed); each regulator reaches its output capacitor through the plane; three small islands of the switches' 3.3 V; 33 texts of 0.8 or 0.9 mm; no orientation mark at the LEDs; clock lines nearer the supply plane than ground; a via 3.4 mm from the centre of hole H5; two thru lines 0.6 mm from a buffer's pins | Each has its number in the agent's report, and none is said to do harm | **Left.** No washer under the screws: `mech/README.md` |

**One thing went wrong in the round itself.** The agent that reviewed the layout stopped a script of its own with a pattern in place of a
process number (`pkill -f`), at 04:37. The pattern also matched field solves that were running: one of this board's, one of another
board's session, and one in a third board's review. Each lost that one run and nothing else; both sessions were told the same hour, and
all three runs are being made again.

## 6. What is left that could stop a board from working on the first try

**None of it is in the design files any more, as far as five reviews and this one can see. It is in what JLCPCB does with them, and in what only a
board can show.** In the order in which I would worry:

| | What | Why it is still open | What stands against it |
|---|---|---|---|
| 1 | **The 24 edge jacks.** JLCPCB has no drawing of the part and has not said that it fits it | Only JLCPCB can say. Ask before paying | If it declines: take the jacks out of the two files and solder them here, 72 jacks, an evening. The lands are bare now, and the jack goes on one way only |
| 2 | **A part turned by JLCPCB,** above all one of the 26 switches | Every rotation is proven against JLCPCB's own drawing of the part, by two scripts written apart. Nobody can prove how a reel is loaded | **The placement preview, part by part** (`mfg/release/PLACEMENT_CHECKS.txt`): the switches' dot at the silkscreen's dot, the LEDs, the registers, the coil L1 by its dot |
| 3 | **The holes in the switches' centre pads left open,** so that the paste runs into them | The remark now asks for them by diameter; JLCPCB's production file shows what will be done | Look at the production file before approving it. Even open, they are covered underneath and take part of the solder |
| 4 | **A board thicker than 1.70 mm,** which the jack's 1.73 mm slot does not take | JLCPCB's own tolerance allows 1.76 | The remark; the usual board of this stack-up is near 1.6 |
| 5 | **Stock:** 269 switches for the 78 of three boards, 119 protection diodes for 24 (2026-12-23) | It moves by the day | `make_release.py --refresh` on the day |
| 6 | **One joint in 2,618 a board:** an open pin on a QFN, a lifted end on a standard | Any assembled board | `*TST?` names the switch and the throw; a look before power (test 1) |
| 7 | **What only a board can show:** the synthesizer's lock; the firmware on the real chip (its start is byte for byte GPiBridge's, which runs); isolation near 6 GHz; what the switches do without power | No simulation here reaches it | None of these makes a board useless: `docs/REV_A_RISK.md` says what each leaves |

**My judgement of the odds** (a judgement, not a calculation): that at least one of three boards routes all 32 routes and answers over USB on the day it
arrives, with no more work than the jacks: about nine in ten. That all of them need a wire or a new part first: about one in twelve, nearly all of it
rows 1 to 3. That the design itself is wrong in a way that a new board must mend: a few in a hundred. The earlier figure in `docs/REV_A_RISK.md`,
one in eight, was made before this round and the field solves; I see no reason to move it far.

**Before paying, in this order:**

1. Wait for the field solves that are still running (`sim/field/NOTES.md`): the first pass found nothing to change, and the rest solves every window
   as it is laid instead of by its mirror image.
2. JLCPCB's answer about the jacks, in writing.
3. `python3 mfg/make_release.py --boards 5 --assembled 3 --refresh`; paste both remarks from `FABRICATION_NOTES.txt`.
4. The production file: the centre pads' holes filled, rails and tabs clear of the jacks.
5. The placement preview, with `PLACEMENT_CHECKS.txt` beside it. The drilling charge, off the cart.

**Worth doing meanwhile, and not needed for the order:** a Raspberry Pi Pico 2 plugged into bell would let this firmware start on the real chip
before the boards come (it finds no board and says so; USB, the watchdog and the flash's file system would be proven).

## 7. For a rev B, if there is one

The list is at the end of [`docs/REV_A_RISK.md`](../../docs/REV_A_RISK.md): the controller's 1.1 V capacitors, copper at the source's
regulator, the LEDs' side, the end switches turned by a quarter, a limiter before the source's chip. None of it is needed for rev A to work.
