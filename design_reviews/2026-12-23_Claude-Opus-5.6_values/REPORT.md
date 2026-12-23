# BenchRF rev A: review of values, ratings, supplies, jack layout and firmware timing

Reviewer: Claude Opus 5.6, 2026-12-23. Not the author. No hardware exists; nothing here is measured.

**What was reviewed.** `hardware/BenchRF.kicad_pcb` as it stood at 04:38 (md5 775b671854bcb0daf4d5c78bc1ea211e) and `hardware/checks/netlist.net`
of 04:15. Commit 13288dc arrived during the review. Its board (md5 d6a54351aabbb0391b540dd3583dfb0a) has the same pads, tracks and netlist; 33 ground
vias went and 29 came, none near the B3 jack that was solved. The return path and ground hole checks were repeated on it with the same result. Data sheets are the PDFs in `datasheets/`; "p." is the
PDF's page. "Computed" is my own arithmetic from the netlist's values. "Solved" is an openEMS run on the board's own copper. "Estimate" has no
source on disk.

**Short answer.** No BLOCKER: no value or connection was found that stops the board from working. The main fault is the
printed limit. "+30 dBm, 25 V DC at any jack" is true for one case only, a steady route from jack to jack. Several legal commands, and every
automatic "all off", put that +30 dBm into parts rated for 1/16 W, +20 or +12 dBm. The text is on the silkscreen, so settle it before the order.

## Findings

| # | Severity | Finding | Evidence | Consequence | Fix | Confidence |
|---|---|---|---|---|---|---|
| 1 | HIGH | The standards and parking loads burn at the printed +30 dBm. | LOAD, R100 and R25 are 0402 thin film, 1/16 W at 70 C (`rt0402_C852809.pdf` p. 5; short overload 6.25 times the power for 5 s, p. 8). R221 (`X2_LOAD`), R211, R431, R531, R512, R513 in the netlist. Computed, after the switches' loss at low frequency: `:ROUTe 2,LOAD` 0.69 W in R221 (11 times), `:ROUTe 1,LOAD` 0.56 W in R211 (9 times), `:PORT 3,LOAD` about 0.54 W in R531, `:BOARd 3 LOAD` about 0.68 W in R431, R100 about 0.63 W, R25 about 0.47 W. Idle I2 and I3 are parked on R221 and R231 (`firmware/src/setup.c` 143-149): 69 mW at the allowed +20 dBm, 1.1 times the rating; 0.69 W after `*RST` with +30 dBm still applied. | The resistor drifts or opens. A standard is then wrong without notice, or an instrument sees an open. | State +18 dBm into any standard and into idle I2/I3. Put it on the silkscreen and in README and COMMANDS. A larger resistor would cost match at 6 GHz. | High |
| 2 | HIGH | Every "all off" turns an allowed +30 dBm route into 1 W in a switch's internal 50 ohm. | PE42482 p. 10 figure 2: into a terminated port 20 dBm at most from 100 MHz, absolute 22 dBm. p. 8: hot switching 20 dBm at most. The firmware or the hardware goes to all off on: the meter's limit (`meter.c` 23-34), any chain error (`switches.c` 59-121), a watchdog reset (`main.c` 2, 17), `*RST`, `*TST?`, `:BOOTloader`, each list step, each new route, and USB being unplugged. | A USB cable pulled out with +30 dBm applied can destroy a switch. 26 are soldered in. The hot-switching limit is in PLAN.md 141 and EVIDENCE.md 48 but not on the board, in README or in COMMANDS. | Print +20 dBm for every RF jack. Allow +30 dBm only as a documented exception: jack to jack, above 100 MHz, RF off before any command and before USB is unplugged. | High |
| 3 | HIGH | `:METer:PORT n` with +30 dBm arriving destroys the meter's detector. | Computed: 26.3 dBm at the pad gives 14.5 dBm at U63. AD8317 absolute maximum is 12 dBm (Rev D p. 5). R631 takes 0.26 W, R632 0.125 W, R633 0.044 W, all 0402. The guard acts after about 1 ms (estimate), and then finding 2 applies. At +20 dBm it is safe: 4.7 dBm at the chip, 26 mW. | Dead meter, or a pad that has changed value. | Same text as finding 2. In firmware, refuse `:METer:PORT` unless the user states a level, or say in COMMANDS that +20 dBm is the limit there. | High |
| 4 | HIGH | 25 V DC plugged in live goes through the blocking capacitor into the switch. | 100 nF at 25 V holds 31 uJ and 2.5 uC. The step drives up to 0.5 A into 50 ohm with a 5 us time constant (computed). The switch pin's rating is 22 dBm into a termination, 4 V peak. ESD: HBM 1 kV (PE42482 p. 2), which is 0.1 uC. The board ports' ESD103 triggers at 21 V and holds about 20 V at 1 A (`esd103_C535146.pdf` table 3 and 5), too high to help. I, EXP and AUX jacks have no diode; EXP and AUX have no DC tap either. Shorting a charged jack does the same with the other sign. A slow supply (25 V in 1 ms) gives only 0.13 V and is harmless. | A dead switch port from connecting a biased cable. | Print "25 V DC, connect before powering". Better: 10 nF 50 V blocking capacitors, a tenth of the charge; the corner moves from 16 kHz to 160 kHz, still 1.6 ohm at 10 MHz. | Medium: the switch's true pulse limit is not given |
| 5 | MEDIUM | `:LINK` with +30 dBm exceeds the attenuator's continuous rating. | About 26 dBm reaches the first PE43711 (computed); 23 dBm CW at most, 31 dBm absolute peak (DOC-84940 p. 2, 3). | Shortened life or a shift in attenuation. | COMMANDS: +20 dBm for `:LINK`, which also covers finding 2. | High |
| 6 | MEDIUM | `:SOURce:PORT n` and `*TST?` do not look for RF coming in; only DC is checked. | `setup.c` 182-191 and 246 check DC. At the allowed +20 dBm on an idle port about 10.5 dBm arrives at the MAX2871's RFOUTA_P, 1.06 V peak; its pins are rated -0.3 V to VCC + 0.3 V (MAX2871 p. 2). At +30 dBm: 3.35 V peak, and R661 takes 0.15 W. | A board under test that transmits can damage the synthesizer. | Read the port with the meter first and refuse above about 0 dBm; say so in COMMANDS. | Medium |
| 7 | MEDIUM | The group at each jack (blocking capacitor, ESD diode, DC tap) is a worse mismatch than the author assumed. | Solved for B3 with a plain 0.32 mm line on both sides, capacitor taken as a short: return loss of the group alone 24.4, 15.2, 10.4 dB at 1, 3, 6 GHz with the diode at 0.13 pF; 9.1 dB at 6 GHz at its 0.2 pF maximum; 13.4 dB with no diode (the case of I, EXP and AUX). That is about 0.34 pF of excess capacitance, 0.23 pF of it from the pads. The author's cascade uses 0.05 pF for the pads (`sim/aslaid/README.md`), 0.18 pF in all, which would be 15 dB. The same model with no parts and a plain line gives better than 45 dB, so the method holds. | Return loss at a board jack at 6 GHz falls from the author's 11 dB (middle case) to about 8.5 dB (estimate, powers added); 0.3 dB more loss a jack. Correction by measurement still works. Below 3 GHz the effect is small. | Cut In1's ground out under the pads. Solved: a 1.5 x 1.6 mm opening under C1203 and the tap (x -21.45 to -19.95, y 4.90 to 6.50 at B3) gives 31.5, 22.2, 17.3 dB. Keep tracks off In2 there; In3's 3.3 V pour then carries the return current, so put a ground via and a 3V3_RF capacitor near. | Medium to high |
| 8 | MEDIUM | `*TST?` may report a good board as failed. | `selftest.c` 169 expects 5 - 6 = -1 dBm at the source's detector, within 6 dB. The MAX2871's levels are for a choke or differential use (p. 16, p. 5 note 4). With the 49.9 ohm pull-up (R657) one output gives 3 to 6 dB less: -4 to -7 dBm. The AD8317's intercept runs from 12 to 21 dBm (p. 3), another +3 to -6 dB. If this step fails, `measure()` never runs (`selftest.c` 190). `source.h` 13 and COMMANDS.md 123 carry the same error. | On the first day a working board looks broken, and no switch is tested. | Firmware only: expect -5 dBm and accept -18 to +5; go on to `measure()` whenever the detector hears a clear change between source on and off. | Medium |
| 9 | LOW | The limits are lower near 10 MHz. | PE42482 p. 10: 28 dBm through and 18.5 dBm into a terminated port at 10 MHz; the full figures only from 100 MHz. An OPEN or SHORT standard, or an unplugged jack, doubles the voltage: up to about 16 V peak at the ESD103, which works to 15 V. | Slight overload at the edge of the band. | Covered if the board says +18 dBm. | High |
| 10 | LOW | The detector table counts the chip's input loading twice. | `pad_db()` in `gen/firmware_tables.py` 146 gives 12.52 dB at 3.6 GHz and 13.51 at 5.8 GHz; the data sheet's intercepts already include the loading, and the pad is 11.87 dB as they count it. | Reads 0.65 dB high at 3.6 GHz, 1.6 dB high at 5.8 GHz. | Use 11.87 dB at every frequency. | Medium |
| 11 | LOW | "50 ohm with no power" is not in the data sheet. | README.md 15, COMMANDS.md 82. The PE42482's truth table needs VDD (p. 9); nothing is said of the unpowered state. | An unpowered board may not terminate. | Say "with no firmware". Measure the unpowered case on the first board. | High that it is unproven |
| 12 | LOW | TRIG OUT drives a 50 ohm input above its recommended current. | R904 is 49.9 ohm: about 28 to 33 mA; SN74LVC2G17 recommends 24 mA at 3 V, absolute 50 mA. The level is about 1.5 V. | Works; low level for a 50 ohm trigger input. | Document "high-impedance input". | High |
| 13 | LOW | The synthesizer's regulator runs warm. | U4 at 205 mA (MAX2871 200 mA maximum plus the oscillator's 4.5 mA) from 5.25 V: 0.40 W, 75 K rise at 187 C/W (TPS7A20 p. 6, JEDEC board): about 100 C at 25 C, 115 C at 40 C in the box. Typical current: 62 K. | Inside its limits, little margin in a closed box. | More copper on U4's ground pin; vents in the box. | High |
| 14 | LOW | VBUS holds more capacitance than USB allows at plug-in. | C21, C31, C41 1 uF, C906 4.7 uF: 7.7 uF, plus C1000 and 23 x 100 nF behind D100: 14.7 uF nominal. USB's 10 uF is from memory. The 4.7 uF parts are 10 V 0402 X5R and lose much of their value at 5 V (estimate: half), which brings it near 10 uF. | A strict hub might complain. | None needed. | Medium |

Not counted as findings: the I2C rise time is right with little margin (below), and an empty jack needs about 0.2 s to settle at 1.25 V after a cable is pulled.

## Checked and right

**Synthesizer.** Loop filter as in the netlist (C661 330 pF, R654 820 + C662 6.8 nF, R655 2 k, C663 150 pF; RSET 5.1 k, CP code 3 in `synth.c`, 1.28 mA; 25 MHz
at the phase detector; 100 MHz/V, MAX2871 p. 3):

| N (VCO) | Bandwidth | Phase margin |
|---|---|---|
| 120 (3 GHz; also 23.4 MHz by the divider 128) | 123 kHz | 48.8 deg |
| 160 | 97 kHz | 51.1 deg |
| 200 | 80 kHz | 51.6 deg |
| 240 (6 GHz) | 68 kHz | 51.3 deg |

Over VCO gain 60 to 150 MHz/V, current +-20 % and part tolerances: 40 to 185 kHz and 40 to 53 deg. Stable everywhere. Every register field in
`plan()` agrees with the data sheet's tables, p. 18-24. VAS needs 200 us; the firmware waits 300 us and then polls lock. SPI half-clock 150 ns (25 ns
needed). Power-up writes twice, 20 ms apart, R5 first, as p. 13 asks. Splitter 3 x 16.5 ohm: 49.75 ohm in, 6.0 dB. Output resistors are 2.4 mm from
the pins, blocking capacitors 1.8 mm, a supply capacitor 1.4 mm from the resistors.

**Detectors.** Pad 82.5 / 93.1 / 33 ohm with the chip: 48.6 to 49.8 ohm in (37 to 52 dB return loss), 11.87 dB, and 26 ohm seen by the input as in the
data sheet's own circuit. The netlist has this pad and not a 52.3 ohm resistor; it does the same job. 47 nF, CLPF 1 nF and TADJ 510 ohm are the data
sheet's values. Output 0.35 to 1.7 V, inside the ADC's 2.5 V. Filter 1 k and 10 nF: 10 us, the firmware waits 200 us. Layout: pad, capacitor and pin
in one line within 6 mm of the meter's track; supply capacitor 1.1 to 1.3 mm from pin 7; ground under all of it.

**DC sense.** 1 M with 100 k to 2.5 V and 100 k to ground: 0.476 of 2.5 V when open (1.25 V at the jack), 0.0476 of the jack's voltage; +25 V gives
2.4 V, inside the range. 47.6 k and 100 nF: 4.8 ms; the firmware waits 45 ms, which also covers the reference's 1.24 ms turn-on (ADS7828 typical
curve). The 1 M takes 0.6 mW at 25 V.

**Capacitor ratings** (voltage codes from the Samsung catalogue on disk):

| Part | Where | Rating | Worst voltage |
|---|---|---|---|
| C307331 100 nF 50 V X7R | 24 blocking capacitors | 50 V | 25 V DC + 10 V peak |
| C1525 100 nF | 3.3 V, 5 V, sense nodes | 16 V | 5.5 V |
| C52923 1 uF | VBUS, references | 25 V | 5.5 V |
| C23733 4.7 uF | VBUS, LEDs, core | 10 V | 5.5 V |
| C19702 10 uF 0603 | 3.3 V rails | 10 V | 3.3 V |

Each regulator's 1 uF minimum at the output (TPS7A20 p. 6) is met with a large margin even after derating.

**Blocking capacitors to 6 GHz.** Estimate, no S-parameters on disk: with 0.5 to 0.7 nH the series resonance is near 20 MHz. Above it the part is a
short piece of line, and its length was in the solved model. Equivalent series resistance of 0.1 to 0.3 ohm (estimate) gives 0.01 to 0.03 dB, and 2 to 6 mW
at +30 dBm. The loss there is mismatch, finding 7, not heat.

**Supply.** 3V3_RF about 70 mA (26 switches at 0.2 mA, two detectors at 30 mA, registers, ADCs). 3V3_S up to 205 mA. LEDs: the firmware never goes above
24 of 255 (`panel.c` 66), 78 mA at most; at full white they would draw 828 mA (12 mA a colour, WS2812B p. 1), which the firmware cannot ask for.
Controller about 60 mA (estimate). Total about 415 mA: under the 500 mA the descriptor states (`usb_descriptors.c` 17). U3 0.15 W. CC resistors 5.1 k on
each of CC1 and CC2.

**Controller parts.** Crystal ABM8-272-T3 needs 10 pF; two 15 pF and 3 pF of stray give 10.5 pF, with the 1 k series resistor, all as in Raspberry Pi's
guide (p. 13). Core regulator: 3.3 uH AOTA-B201610, 4.7 uF in and out, 33 ohm and 4.7 uF on AVDD, as in the guide.

**I2C.** 4.7 k, 400 kHz, 191 mm of SDA with 4 devices: about 60 pF (estimate: 0.12 pF/mm, 10 pF a pin), 240 ns rise; 300 ns is the limit. The
controller's own pull-up helps a little. If the bus gives errors, run it at 100 kHz: a firmware change.

**Shift registers.** `SR_OE_N` has 4.7 k to 3V3_RF: 2.9 V against the controller's pull-down; 2.33 V is needed. The clock runs 307 mm to 13 chips behind
33 ohm with 150 ns half-periods. The chain is read back after each write, so a wrong bit is found.

**Boot and faults.** Outputs of the registers stay off until loaded. The synthesizer's supply is off by R907 until asked for. In reset, in the bootloader and
after a watchdog reset (2 s; three in a row go to the bootloader) every control line falls to its resistor: all ports terminated, nothing transmits,
nothing connects. I2 and I3 see an open then, as the pin audit says. Attenuators start at 31.75 dB (PE43711 p. 9). Switches settle in 1.4 us at most;
the firmware waits 5 us, and about 0.1 ms passes in "all off" between two routes.

**Return path.** 2,508 mm of RF line on F.Cu and B.Cu was laid against In1 and In4. Both planes hold only ground. Apart from the RF vias' own openings
there are 13 places where a neighbour's via opening reaches into the strip 0.4 mm either side of a line, each under 0.06 mm2, none under the line itself.
Every RF via has at least 2 ground vias within 1.0 mm, 65 of 70 have 3 or more.

**Switch ground pads.** 9 holes of 0.25 mm on a 0.9 mm grid in each 2.75 mm pad, and paste in 9 windows. pSemi gives no number in words; its evaluation
board (p. 17, figure 21) shows a dense grid of the same kind. A switch passing +30 dBm turns about 0.2 W into heat (0.7 to 1.1 dB of loss), 13 K at 63 C/W (p. 8): 9 are enough.

**Standards as placed** (estimates from the geometry). SHORT is the switch's pin on the ground pour, 0.9 to 1.06 mm from the nearest hole: about
0.3 to 0.4 nH, 11 to 15 ohm at 6 GHz. LOAD, R100 and R25 sit 0.8 to 1.0 mm from the pin with a ground via in the resistor's pad: about 0.7 nH in all.
OPEN is a bare pad of about 0.05 pF. These are fine as standards whose values are measured once; they are not ideal ones, and the firmware should not
assume they are.

## The most likely causes of a dead or useless board

1. **Someone puts +30 dBm or live 25 V into it, because the board says it may.** For: findings 1 to 4. Against: nothing in the hardware prevents it.
   This is the most likely way to lose a working board.
2. **Open or bridged joints on the 26 QFN switches.** The same land pattern 26 times. For: 9 filled holes stand in each ground pad, and if "epoxy filled
   and capped" is not chosen in the order, solder drains into them. Against: the land is pSemi's (p. 20), JLCPCB's drawing fits it to 0.01 mm. One bad joint
   loses one port, not the board.
3. **The control chain.** One clock, one latch, one data path through 13 chips: one bad joint stops every switch. Against: the netlist's chain is
   complete and in order, and the read-back tells where it breaks. A repair by hand is possible.
4. **The controller does not start** (core regulator, crystal, USB). Against: every value is the guide's, and the block is copied from a board that
   works. An empty RP2354A starts in its USB bootloader, so first programming needs no probe.
5. **The self-test calls a good board bad** (finding 8). Not dead, but the first day could be lost on it. Fix before the first board arrives.

The 3.3 V supplies and the edge jacks are less likely: pins and values check, and both can be repaired.

## Not checked

- The switch's real damage level for a microsecond pulse (finding 4): no data sheet figure.
- The capacitors' loss of value with DC: no curves on disk for these part numbers; "half" is an estimate.
- Working voltage of the 0402WGF 1 M resistors: no data sheet on disk. 25 V is low for the size.
- RP2354A supply current: not taken from its data sheet; 60 mA is an estimate.
- The solve in finding 7 covers the B3 jack only, with a straight line in place of the launch and the bend, and In3 as solid ground in the cut-out cases. The other
  jacks have the same parts and pads by the generator; I did not compare each.
- Whether the capacitor's body raises the pads' capacitance: it is in the model as a plain block with metal ends.
- The switches' isolation, the couplings and the cascade itself: the author's, not repeated.
- Pin numbers: covered by `docs/PIN_AUDIT.md`, not repeated.

Working files: `build/review_values/` (`calc.py` loop and pads, `jack_em.py` and `jack_void.py` field solves, `ret.py` return path, `gndv.py` ground holes).
