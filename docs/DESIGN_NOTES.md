# Design notes: why it is as it is

Rev A, 2026-12-23. The figures are solved or computed here unless a source is given; **none is measured**. What the board is:
[`PLAN.md`](../PLAN.md).

## Stack-up and line

- **JLC06161H-7628, six layers:** top, parts and the RF lines that run up and down; In1 ground; In2 control lines; In3 the 3.3 V supplies
  and crossing control lines, and ground along the two edges with jacks, where a 3.3 V plane carried 6 GHz from one jack to the next (`sim/field/NOTES.md`, item 17); In4 ground; bottom, the RF lines that run across, and slow lines (control, LED, DC taps) away from them.
- **Why six:** two layers of RF that never share a ground plane, and two for 104 control lines, which must not cross under either.
- **The line is 0.32 mm with 0.25 mm gaps,** 50.6 ohm. A wider line over a deeper plane was solved first, because the brief thought loss
  the first problem (`sim/lines/line_study.py`). It saves little on this laminate, where the dielectric loses most, and its vias and
  neighbours cost more.
- **FR-4** is Jason's choice for rev A. At 6 GHz the line is 1.6 to 3.4 dB of a route's 6.3 to 10.1; the switches are most of the rest.
- **Vias stand in pads,** filled and capped, which JLCPCB does free on six layers.

## Where the RF parts stand

- **`gen/rfplan.py` is the plan by hand:** each part's place and each line, computed from pin coordinates. The router never touches RF.
- **The order of a switch's throws is free,** so it was chosen to undo crossings: each part's throws come off in the order their
  lines leave.
- **28 lines cross between trunk and port switches.** Up and down on the top, across on the bottom, one via at each turn
  (`gen/busplan.py`). Three switches in a row and one layer change is all a route on I2 or I3 has.
- **The tracks were ordered against crosstalk.** Two lines of different instruments and different ports can be on at once, and what
  leaks between them passes no switch. The first order had two such lines side by side for 35 mm; now it is 7.8 mm at most, with their
  vias counted. No length changed.
- **A ground via stands in every cell of the bus.** Solved with 3 vias between two lines and with 24: 7 dB less far-end coupling.
- **No place of the outer pours is farther than about 3 mm from a ground via** where there is room for one, 4.6 mm at the most (`loosen` in `gen/copper.py`, held by `tools/plotted.py`). The title block, kept free of vias for its print, had left 8.9 mm, a
  patch that rings near 6 GHz (computed for a disc).
- **The ground beside a line has vias of its own at most 8 mm apart, on each side.** Solved: a strip between two lines resonates at about 78 GHz divided by the mm between its vias
  (4.1 GHz with 19 mm, 5.55 with 14; `sim/field/NOTES.md`). Scaled from those two, 8 mm puts it near 10 GHz.
- **The jack:** end-launch, its pad over holes in all four inner planes, a 0.25 mm taper, and a strip of In1's ground 0.25 mm wide left across the hole at
  the board's edge: 28 dB return loss or better to 6 GHz (*solved*, `sim/field/NOTES.md`). The planes reach the jack's flange only through its legs, about
  0.35 nH; the strip's 0.1 pF answers it. Without it 17 dB. It helps up to about 9 GHz and does harm above (12 dB at 10 GHz
  against 14 without; a like strip on another board was nearly a short at 12): what a board under test sends above 9 GHz comes back from the jack. An earlier solve said 22.5 because its own line was 53 to 55 ohm (`sim/launch/README.md`).

## The blocks

- **Parked without firmware.** The PE42482 terminates all throws at one code only: V4 high and V1 to V3 low. Each switch has a pull-up and
  three pull-downs, 10 k; the registers' outputs are held off by a 4.7 k pull-up on their enable, since the controller's own pull-down at
  reset would leave too little margin against 10 k.
- **Shift registers, not I2C expanders:** all 26 switches move on one edge, and what is in the chain can be read back.
- **Off between two settings.** Every change goes by "all off" for about 0.1 ms, so that no two instruments ever meet through a port.
- **10 k to ground from each board jack's line, behind the blocking capacitor.** Without it a route's switches float to half or more of any DC that is
  switched on after the route was made, and stay there (simulated, [`sim/spice/NOTES.md`](../sim/spice/NOTES.md)). Its first pad stands on the line, with
  In1 open under it, and costs nothing (solved, [`sim/field/NOTES.md`](../sim/field/NOTES.md)); beside the capacitor it cost 5 dB of return loss at 6 GHz.
  The instruments' jacks have none: every connection of a board jack passes its own side. The firmware also watches the DC of what is connected.
- **The ESD diode is behind the blocking capacitor,** at 0 V. In front of it a jack with DC on it would sit nearer the diode's limit, and
  could not take 25 V. ESD103-B1-02EL works to +-15 V: +30 dBm is 10 V peak, so it costs no level. 0.13 pF.
- **10 nF blocks, not 100:** a DC level plugged in live charges the capacitor through the switch, whose ESD rating is about 0.1 uC. 10 nF at 5 V is half
  of that, at 25 V 2.5 times: hence "connect DC first". The price is 1.6 ohm at 10 MHz.
- **The limit on the board is +20 dBm (+18 dBm below 100 MHz),** not the +30 dBm that a route stands: every "all off" (a new route, a fault, a pulled USB
  cable) puts what arrives into a switch's own 50 ohm, rated 20 dBm from 100 MHz and 18.5 dBm at 10 MHz, absolute maximum 22 and 20.5. An
  independent review found it; the first text said +30.
- **The 50 ohm loads are 0.105 W** (Vishay TNPW0402 e3, 0.1 %, "power" mode at 70 C). At +20 dBm the hottest load is one behind two switches (P's, seen
  from its own jack; X2's and X3's, seen from I2 and I3): 1.6 dB of typical loss leaves about 70 mW, over the 1/16 W of the first choice, which held the
  board to +18 dBm. The 100 ohm is the same Vishay part and the 25 ohm a 0.1 W, 1 % Panasonic one: they reflect a ninth, and the hottest,
  X2's and X3's 100 ohm, gets about 62 mW.
  **Stronger loads still would gain nothing:** the switches are next, at the same +20 dBm. More needs a pad at the jack: 10 dB outside for +30 dBm.
- **The DC tap is 1.1 Mohm on the jack itself** and a divider to half the ADC's reference: -27.5 to +30 V fits the ADC, and an empty jack floats to
  +1.25 V, which is how the board knows it is empty. The price: a true bias between 1.11 and 1.39 V looks like nothing.
- **A buffer stands between tap and ADC** (TLV9004). The first design had none: the ADC's inputs leak 1 uA (typical, no limit given), a volt at the
  jack, and its sampling charge moved an empty jack's reading by 0.2 V. With 25 V on a jack and the board unplugged, the buffer's clamps take the 23 uA
  and are rated for 10 mA; the ADC's have no rating. The divider's two 100 k are 0.1 %: with 1 % ones an empty jack could read 0.33 V off. Found by both
  outside reviewers; the values are from `sim/spice/dctap.py`.
- **330 ohm in every control line from the controller to the RF side's 3.3 V,** and in the one that comes back. The two supplies are separate
  regulators: either can be missing or shorted, and without the resistors a pin then carries 50 to 94 mA. They also stop the attenuators' lines from
  overshooting to 4.4 V (3.6 allowed) and the clock from stepping back at the registers' threshold (`sim/spice/chain.py`). The firmware's half clock
  must stay over 100 ns.
- **Three 3.3 V supplies:** logic, RF, and the source's own, which is off except when it is used.
- **The LEDs run from 5 V through a silicon diode** (M7). USB-C allows 5.5 V and they are rated to 5.3 V. A Schottky drops almost nothing at
  the microamps of dark LEDs, so it does not protect them. 2.2 k across the supply keeps 2 mA in the diode when they are dark: 5.11 V at most (`sim/spice/power.py`).
- **0.47 ohm in the 5 V behind the USB jack.** A plug pushed in rings the ceramic capacitors through the cable: 7.0 V computed at the regulators, which
  take 6.5. With the resistor 5.3 V. It costs 0.14 V at 0.3 A. The capacitors on 5 V add up to 9.8 uF at plug-in; USB allows 10.
- **A Schottky before the three regulators.** A port that is switched off or shorted pulls 5 V down faster than 3.3 V falls, which would then run
  backwards through the regulators: up to 12 A for microseconds, computed. With the diode 16 mA at the most, harmless (simulated).
- **The ground under the controller's switching node is cut out of the second layer** as Raspberry Pi's figure 27 has it, and the synthesizer's ground pins
  reach the plane by their own vias, not across to its paddle (its data sheet's pin table). Pin 18 is the exception: there is no room for its via.
- **R655 stays at the synthesizer's TUNE pin,** though that makes the charge pump's line 15 mm long and takes it through the third layer (Kimi, LAY-03). The filter's
  last resistor keeps the sensitive node short; the pump's line has the filter's big capacitors on it.
- **The detector sits behind a 12 to 13.5 dB pad** and has its data sheet's 52.3 ohm, half of it made by the pad.
- **100 and 25 ohm** as check standards: both 9.5 dB return loss, on opposite sides of 50. If both read right after a correction, the correction is right.
  "Right" at 6 GHz is 50 - 35j and 35 + 28j ohm (solved): the table in `docs/COMMANDS.md`, "Standards".

## The self-test

- The source goes out by I4's mode switch; its detector sees the source and what comes back. The ripple against frequency tells how far
  away the reflection is, how large and of which sign, so a short, an open and a load are told apart at each switch.
- It reaches 180 of the 208 throws. It cannot reach the attenuators, because the link takes the switches the source and meter are on.
- **A slightly wrong standard passes** (a 12 ohm short) unless a good board's readings were learned first (`:SELFtest:LEARn`).

## Made by scripts

- One source of truth each: `gen/rfplan.py` for the RF, `gen/pins.py` for the controller and the chain, `gen/circuit.py` for parts and nets. The
  schematic, the board, the firmware's tables, the case and the order are made from them.
- **What is checked independently of them:** KiCad's netlist against the circuit; `tools/path_walk.py`, which reads only the board file and types the
  switch's pins again; the pin audit's table, from the data sheets by another reader; `tools/straps_check.py`, where pulls, straps and setting parts go; `sim/aslaid/cascade.py`, which measures the copper.
- **Routing repeats itself:** nets that failed go to the front of `gen/route_first.json`, and it routes again, five times at most.

## For rev B, if there is one

- Terminate I2 and I3 without firmware: other pull resistors on T2, T3, X2 and X3 (finding 1 of [`PIN_AUDIT.md`](PIN_AUDIT.md)).
- A ground via at the synthesizer's pin 18; there was no room.
- The controller's capacitors closer to pins 6, 11, 20 and 23: they stand 4.5 to 5.2 mm away, copied from GPiBridge's first board, which works. GPiBridge's rev B has them at 0.7 to 0.8 mm; Raspberry Pi asks for one close to each pin.
- The printed name M1 nearer to its own chip: it stands 1.8 mm from T1's and 2.0 mm from M1's.
- Fewer holes a square metre, if the charge for them turns out to be large: the bus could do with every second via between lines that are
  never on together.
- 8 kohm at the detectors' TADJ if they are mostly used at 1.8 to 3.6 GHz.
