# Pin audit, rev A, 2026-12-23

An independent check of every chip's pins against its data sheet, before the order. The schematic is the one in git at
`92dcf99`; the placed pads are those of `hardware/BenchRF.kicad_pcb` in that commit. The board was being laid out again
during the audit, so the layout findings (4, 5, 11) are about the committed board only.

**No blocker and nothing high.** The table-driven audit ends in:

```
RESULT: PASS (as built: 0 power, 0 pairs, 0 cover, 0 joins, 0 diodes failures; 0 DNP variant(s) add failures)
```

"p." is the page of the PDF in `datasheets/`. "MEMORY" marks what no document on disk supports.

## Findings

| # | Severity | Finding | Evidence | On a built board | What to do |
|---|---|---|---|---|---|
| 1 | MEDIUM | **Instrument ports 2 and 3 have no termination when nothing is routed to them,** with or without firmware. Board ports, expand jacks, AUX and instruments 1 and 4 do. | I2 and I3 go through a capacitor straight to a common pin: `IP2` = U12 pin 22 (RFC), `IP3` = U13 pin 22. `pe42482ds.pdf` p. 1, Figure 1: the 50 ohm is drawn on the throws, none on RFC; p. 3 and p. 6 speak of terminated ports as RFx only. I1 and I4 enter at a throw (U31 pin 13, U34 pin 6). `setup_compile` in `firmware/src/setup.c` leaves T2 and T3 off when idle. *Fairly sure:* note 2 on p. 9 says "all ports are terminated", which could be read to include RFC. | A generator on I2 or I3 sees a full reflection until it is routed. | Firmware: park T2 on throw 8 with X2 on throw 1 (49.9 ohm, `X2_LOAD`), and T3 on throw 1 with X3 on throw 1. For the state with no firmware: change the pulls of U12 (V1 = V2 = V3 = 1, V4 = 0) and U13, U22, U23 (all 0). Or say in the manual that it is so. To settle: measure RFC in the off state on a coupon. |
| 2 | LOW | The LEDs' supply maximum is 5.3 V and they sit on VBUS. | D101 to D123 pin 4 on `VBUS`; `ws2812b-2020-v6_C52917434.pdf` p. 3, "VDD +3.3 to +5.3 V". USB 2.0's 5.25 V passes; USB-C lets a source give 5.5 V (both MEMORY). | A high USB-C charger is 0.2 V above the rating. | Accept, or a small series diode or resistor in the LEDs' supply, which also helps finding 3. |
| 3 | LOW | The first LED's data input is not guaranteed at 3.3 V logic. | D101 pin 3 from U1 pin 29. It needs 0.55 VDD (p. 3) = 2.89 V at 5.25 V. `rp2350-datasheet.pdf` p. 1337 guarantees 2.62 V, at the rated load; the input draws 1 uA, so the pin will be near 3.25 V. | It should work, with about 0.3 V to spare. | None needed. |
| 4 | LOW | Four of the synthesizer's ground pins reach ground only through the paddle. | U65 pins 18, 21, 27, 31. `max2871.pdf` p. 12: "Connect to main board ground plane, not directly to the paddle". On F.Cu their copper joins the paddle; without it the nearest ground via is 5 to 9 mm away. Pins 8, 9 and 11 have one within 3 mm. | It works; perhaps more spurs or phase noise in the self-test source. | A via at the outer end of each of the four pads. |
| 5 | LOW | U91's 100 nF is far from its supply pin. | U91 pin 16 to C911: 7.8 mm; C911 sits by pin 1. `ads7828_C701650.pdf` p. 15: "as close to the device as possible". U92's is at 1.0 mm. | More noise in the board ports' DC readings, if any. | Move C911 to the pin 16 end. |
| 6 | LOW | The synthesizer's regulator runs warm. | U4 (SOT-23-5): (5.25 - 3.3) V x 0.2 A (`max2871.pdf` p. 2: the maximum, with both outputs at full power; this board uses one) = 0.39 W; 187 C/W (`tps7a20_C2862740.pdf` p. 6) gives at most 73 C of rise. Limit: 125 C at the junction. | Fine on a bench at 25 C; not above about 50 C ambient. The self-test runs it for a short time. | Copper on its pins. |
| 7 | LOW | The margin that keeps the shift registers off at reset is about 0.2 V. | `SR_OE_N`: R701 10 k up against U1 pin 28's pull-down, 36 k at least (`rp2350-datasheet.pdf` p. 1338) = 2.54 V. The 74HC595 needs about 2.33 V at 3.25 V (`74hc595bq_C730243.pdf` p. 7, a straight line between its 2.0 V and 4.5 V rows). | It passes at the worst case. | R701 = 4.7 k gives 2.88 V. |
| 8 | LOW | The data sheet on disk for Y2 is for another revision of the part. | The order code is SIT1602**A**I-22-33E-25.000000D; `sit1602.pdf` is the SiT1602**B**. Pins and options (3.3 V, OE on pin 1) are right for B. *Uncertain* for A. | Probably nothing. | Get the SiT1602A sheet, or order the B. |
| 9 | INFO | AD8317 TADJ is 510 ohm at every frequency. | R634, R644. `ad8317.pdf` p. 12, Table 4: 500 ohm at 5.3 and 5.8 GHz, 8 k at 1.8 to 3.6 GHz, 18 k at 0.9 GHz and below. | Below 5 GHz the reading drifts more with temperature. | A choice; note it in the calibration. |
| 10 | INFO | The ADCs' reference is loaded by the bias resistors. | `REF_91`: eight pairs of 100 k + 100 k = 25 k on a 110 ohm output (`ads7828_C701650.pdf` p. 3): -0.44 %. `REF_92`: -0.22 %. | Inside the reference's own 1 %. Bias and scale move together. | None. |
| 11 | INFO | The USB-C shell stands 1.2 mm past the board's edge; the maker's drawing has 0.46 mm. | J51: the pegs are 5.05 mm from the edge, the drawing's "PCB EDGE" 5.79 mm. | Nothing electrical; it matters to a front panel. | Check it against the case. |
| 12 | INFO | The TMP117's thermal pad is soldered. | U93 pin 7 on `GND`: allowed. `tmp117.pdf` p. 36 advises against soldering it, for accuracy. | A small offset from stress. | None. |
| 13 | INFO | The debug port has no series resistors, and U1's RUN is open. | J52 pins 1 and 3 go straight to U1. Raspberry Pi's debug specification, p. 2, recommends 100 ohm, "not strictly required". RUN has a pull-up inside (`rp2350-datasheet.pdf` p. 1335). | No reset by wire; power has to be cycled. | None, or a test pad on RUN. |

KiCad's netlist export prints "schematic has annotation errors". There are none in fact: 470 references, all different, and
the rule check finds 0.

## What was done about them

By the design's author, the same night; the audit's table was run again on the changed netlist.

| # | answer |
|---|---|
| 1 | The firmware parks an idle I2 or I3 on its 49.9 ohm load (`setup_compile`), tested. With no firmware the two stay as found: an instrument left connected sees an open. The common pin's behaviour with all throws off is on the list to measure. |
| 2, 3 | D100, a silicon diode, now feeds the LEDs (`VLED`, 3.4 to 5.2 V): under their limit at a USB-C source's 5.5 V, and the first LED asks for 2.86 V at most. |
| 4 | Pins 21, 27 and 31 have ground vias of their own; there is no room for one at pin 18. |
| 5 | C911 stands beside pin 16, 2.3 mm from it. |
| 6 | Nothing: one of the two outputs is off here, and the supply is on during the self-test and as a source only. |
| 7 | R701 is 4.7 k: 2.88 V against the 2.33 V needed. |
| 8 | Closed: the SiT1602A sheet (`sit1602a_C70743.pdf`) has the same pins, and its order code reads as wanted. |
| 9 to 13 | Nothing on rev A. U1's RUN: unplug and plug in again. The case leaves room for the USB jack as it stands. |

USBLC6-2SC6 (D51) is specified to 5.25 V working, and a 5.5 V source is over that by a little; its breakdown starts at 6 V.

## What was checked

**By the table** (`tools/pin_audit/BenchRF.py`): 525 supply, ground and strap pins on 78 parts, each against its data
sheet's range; 194 signal lines by function and pin number; 3 differential pairs; rails joined through small resistors or
coils; diodes. Its 69 quotations were looked up again by a script. Nine faults put into a copy of the netlist on purpose
(D+ and D- exchanged, V1 and V3, VDD and GND, a wrong name in a symbol, and others) were each caught.

**Each part's pinout, transcribed before the author's files were read:**

| Part | Data sheet, pages | Pin 1 corner and pad order against |
|---|---|---|
| PE42482, 26 | `pe42482ds.pdf` p. 2, 3, 9, 19, 20. Also the 2017 sheet that LCSC gives for the order code PE42482A-X: the same pins and truth table | figure, p. 19 and 20 |
| PE43711, 2 | `pe43711.pdf` p. 2, 3, 8, 9, 24 | figure, p. 24 |
| AD8317, 2 | `ad8317.pdf` p. 4 to 6, 12, 19 | outline, p. 19 |
| MAX2871 | `max2871.pdf` p. 2 to 4, 11, 12, 16; `max2871_outline_21-0140.pdf` p. 1 to 3 | figures; the 3.1 mm pad is right for T3255+5 |
| RP2354A | `rp2350-datasheet.pdf` p. 16, 1331 to 1340 (`RP2354A.pdf` is the same file) | figure, p. 1331 |
| 74HC595BQ, 13 | `74hc595bq_C730243.pdf` p. 4, 5, 7, 17 | figures, p. 4 and 17 |
| ADS7828, 2 | `ads7828_C701650.pdf` p. 2, 3, 11 | outline, p. 20 |
| TMP117 | `tmp117.pdf` p. 4, 5, 21, 40, 41 | land pattern, p. 41 |
| W25Q128JV | `W25Q128JVSIQ_C97521.pdf` p. 6, sections 9.1, 9.2, 9.4 | outline, p. 68 |
| TPS7A2033, 3 | `tps7a20_C2862740.pdf` p. 4 to 7 | outline, p. 62 |
| SN74LVC2G17 | `sn74lvc2g17_C10429.pdf` p. 3 to 5 | outline, p. 36 |
| SiT1602 | `sit1602.pdf` p. 1, 2, 11, 13 | figure, p. 2 and 11 |
| WS2812B-2020, 23 | `ws2812b-2020-v6_C52917434.pdf` p. 2, 3 | figure, p. 2 |
| USBLC6-2SC6 | `usblc6.pdf` p. 1, 12 | figure, p. 1 |
| ESD103-B1, 8 | `esd103_C535146.pdf` p. 3, 5, 11 | no direction |
| resistor arrays | `rarray4x10k_C25725.pdf` p. 4 | pads 1-8, 2-7, 3-6, 4-5 |

**Read or run by script, all right:**

- *Pads and nets:* 2494 placed pads carry the netlist's nets, no difference. Every exposed pad is on GND.
- *No firmware:* on all 26 switches LS is on GND, V4 is pulled to 3V3_RF and V1, V2, V3 to GND: the "all off, terminated"
  code (p. 9). All eight board ports enter at a throw of a switch in that state. The registers' outputs are off (finding 7).
- *The chain:* U71 to U83 in order, DS to Q7S, read back on GPIO4. MR high, OE low to enable, latch on the rising edge. The
  register outputs, `chain_switch`, `switch_code` and `throw_use` in `firmware/src/board_tables.c` agree with the netlist for
  every switch and throw.
- *Straps:* attenuators serial, their parallel pins on GND, latch lines pulled down. Synthesizer CE and RFOUT_EN pulled down,
  its regulator off until GPIO19 goes high. I2C addresses 0x48, 0x49 and 0x4A. Flash /WP and /HOLD high.
- *Supplies:* each supply pin has its capacitor. Apart from U91 (finding 5) the farthest are U1's pins 6, 11, 20 and 23, at
  4.5 to 5.2 mm.
- *RF pins at 0 V DC:* every jack and the synthesizer's output are blocked by a capacitor, 50 V (100 nF at the audit, 10 nF since).
- *LEDs:* DO to DI from D101 to D123; D101 to D122 each sit 5.2 mm from the jack that `led_order` in the firmware names.
- *Diodes:* all are bidirectional or arrays. The trigger jacks' PESD5V0R1BSF is for 5 V signals at most.

## Check 3: connectors against their drawings

| Connector | Drawing | Result |
|---|---|---|
| J51, USB-C | Korean Hroparts TYPE-C-31-M-12 (fetched) | Pad order and the A and B rows agree. The opening faces off the left edge. D+ (A6, B6) to U1 pin 52, D- (A7, B7) to pin 51, through D51 and 27 ohm. CC1 and CC2 each have their own 5.1 k to GND. |
| J52, debug | JST SH sheet (fetched); Raspberry Pi RP-003139-SP p. 1 and 4 (in another repository's `datasheets/`) | Pin 1 clock, 2 GND, 3 data; pin 1 is at the end the specification's BM03B footprint shows. |
| 24 SMA | `amphenol_132322_C42394535.pdf` | Pads and pitch agree. All 24 face off their edge: 8 up, 14 down, 2 left. |

## Not checked

- **Sheets missing from `datasheets/`:** the USB-C jack, PESD5V0R1BSF, the JST header, the 12 MHz crystal (ABM8-272-T3), the
  inductor (AOTA-B201610S3R3-101-T) and the buttons (TS-1088). They were read from copies fetched by LCSC number or lying in
  another repository. `docs/DATASHEETS.md` should list them.
- USB's voltage limits: no specification on disk.
- The SiT1602A (finding 8), and the common pin of a PE42482 in its off state (finding 1).
- Values of the loop filter, the pads and splitters; voltage ratings of the capacitors other than the jacks'; the RF layout.
- The board being laid out now. Run the audit again on its netlist, and look at findings 4 and 5 on the new board.
- Nothing was measured.

## Where things are

`tools/pin_audit/`: the engine, the table and the command. The one-time scripts for the placed pads, the switches, the LEDs
and the capacitors are in `build/pin_audit/`, which is not in git.
