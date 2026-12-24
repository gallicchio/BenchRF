# Firmware against the data sheets: review

Reviewer: Claude Fable 5.2, 2026-12-24. Read-only pass over `firmware/src/` (hardware-facing files in full), `firmware/boards/benchrf.h`,
`firmware/CMakeLists.txt`, `firmware/build.py`, the built image `firmware/build/benchrf.{bin,uf2}`, `gen/pins.py`, `gen/circuit.py`, the board's
netlist, the pico-sdk 2.1.1 sources in `firmware/.deps/`, and the makers' data sheets in `datasheets/`. Nothing was built, run on hardware or
measured. "Computed" below means computed by me from the data sheet's numbers; trace lengths were summed from the board file's segments.

## Verdict

Yes: I expect this firmware to bring up a correctly built board. The start-up path (image, UF2, clocks, watchdog, bootloader rule) is the same as
on the sibling board GPiBridge, which runs on the same chip and SDK, and every bit-banged protocol (shift registers, switches' codes, attenuators,
synthesizer, ADCs, thermometer, flash, LEDs) agrees with its data sheet and with the netlist, pin by pin.

No BLOCKER was found. What is left is one place where an unproven read-back gates the whole self-test, and two thin margins.

## Findings, worst first

### 1. MAJOR (a risk, not an established fault): the self-test breaks off if the MAX2871's die number does not read back

- **What.** `source_there()` in `firmware/src/selftest.c:208-209` returns an error when `synth_die() != 7`. Then `swept` stays false
  (`selftest.c:237`): `*TST?` measures no switch path at all, and `:SELFtest:LEARn` stores nothing (`selftest.c:266`). The check that follows
  it (`selftest.c:213`: the source's detector must hear 10 dB more than with the source off) already proves that the source is there and
  locked, so the die number adds nothing that the self-test needs.
- **Why it may fail on a real part.** It is the only protocol in the firmware whose timing the data sheet itself leaves open, as
  `firmware/README.md:55-56` says. MAX2871 data sheet p. 13 ("Read Sequence") and Figure 2 (p. 14): 32 clocks with the address 110, LE high,
  one clock, and "the MSB of register 0x06 appears after the rising edge of the next clock". `synth_die()` (`synth.c:179-207`) does this and
  looks at three alignments (`synth.c:203-205`), which is right by the figure: its second sample is clock 34, alignment `k = 1`.
  Established: the code follows the figure. Not established: that the real part does. Besides the alignment, the MUX pin is a weak output
  (VOH is specified at 0.3 mA, p. 4) through R677, 1 k, into 154 mm of trace (some 23 pF, est.): the bit is valid an estimated 60 to 90 ns
  after the clock edge (tDOT 10 ns, p. 5, plus about 2.3 k x 23 pF), and it is sampled some 215 ns after it (`hal_tick()` 160 ns, then 8
  cycles in `hal_get()`, `hal_rp2350.c:79`). That margin is an estimate on a pin whose drive is not characterised.
- **Consequence if it fails.** The board, the routes and `:SOURce` all work; the self-test, which is the tool for the first board, does not,
  until the firmware is changed and loaded again.
- **Fix.** In `source_there()` make the die number a warning (an entry in the error queue) and go on to the detector check. Optionally clock
  the read-back at 1 us per half period: nothing is lost, it is 68 edges.

### 2. MINOR: a fast signal at TRIG IN stops the firmware, and at start-up there is no watchdog yet

- **What.** `hal_init()` enables the rising-edge interrupt of TRIG IN for good (`firmware/src/hal_rp2350.c:291`); the handler only counts
  (`hal_rp2350.c:203-208`). It is on whether or not a triggered list runs. `main.c:25-26` calls `hal_init()` before `hal_watch()`.
- **Evidence.** An edge costs the SDK's GPIO dispatcher and the exception's entry and exit, about 1 us at 150 MHz (est., not measured). A
  signal above roughly 1 MHz at the jack (a 10 MHz reference in the wrong socket: R901 1 k and C907 22 pF pass it, 7 MHz corner) leaves the
  main loop no time. With the watchdog running that is a reset every 2 s and, after three, the USB bootloader (`main.c:17-21`), which a
  user reads as a dead board until the power is cycled. If the signal is there at power-on, the firmware hangs inside or just after
  `hal_init()`, before the watchdog is started: no USB at all for as long as the signal stays.
- **Not a first-board blocker:** the jack has a 10 k pull-down (R902) and a Schmitt buffer, so an empty jack makes no edges.
- **Fix.** Swap the two lines in `main.c` (watchdog first), and enable the interrupt only while a list with `:LIST:SOURce TRIGger` runs
  (`lists.c`), or switch it off in the handler after N edges without the main loop having looked.

### 3. MINOR: 3.0 V is a thin threshold for "the synthesizer's supply is up"

- **What.** `synth_on()` refuses to start unless V_SYN reads 3.0 V or more (`firmware/src/synth.c:12`, `synth.c:124-130`: "its supply does
  not come up").
- **Evidence.** V_SYN is 3V3_S through 100 k / 100 k and 100 nF, straight into ADS7828 channel 6 with no buffer (`gen/circuit.py:159-162`;
  netlist R941, R942, C941, U92 pin 7). Worst case by the data sheets: regulator -1.5 % (TPS7A20 section 5.5, p. 6), divider -1 % (1 % parts), the ADC's
  reference +1 % (ADS7828 p. 3, 2.475 to 2.525 V): 3.19 V is read. The ADC's input leakage is "±1 µA" typical, with no maximum (ADS7828 p. 3);
  across the divider's 50 k that is another 0.10 V at the rail's figure: 3.09 V. At 1.9 µA the check fails on a good rail. The design notes
  allow for this leakage at the jacks' taps, which got a buffer for it (`docs/DESIGN_NOTES.md:60`), and `sim/spice/NOTES.md:140` allows 1 %
  here, but not the leakage. Real parts at room temperature leak far less than the typical figure of the table, so I expect this to pass;
  it is a margin, not a fault.
- **Fix.** `RAIL_UP_V 2.8f`. The check only has to tell a rail from no rail (the regulator has an active discharge: 0 V when off), and the
  MAX2871 works from 3.0 V (p. 2).

### 4. NOTE: margins that hold, written down so that nobody has to compute them again

- **FL_CS_N during reset and the boot ROM:** 10 k up (R943) against the pad's pull-down, 36 k at the least (RP2350 data sheet Table 1683,
  p. 1336-1337): 2.58 V, against VIH 0.7 x VCC = 2.31 V of the W25Q128JV. 0.27 V of margin; the flash's other pins are not driven then, so even
  a low would start nothing.
- **SR_OE_N during reset and after `switches_off()`:** 4.7 k up (R701) against 36 k + 330 ohm: 2.92 V at the registers, against about 2.3 V
  (74HC595, Table 6, interpolated to 3.3 V). Holds.
- **LEDs:** a 0's low time is 19 steps = 966 ns against 1000 ns at the most (WS2812B-2020 V6, p. 5); the assertion in
  `hal_rp2350.c:166` counts the fractional divider's extra clock, and it holds (967 ns). A 1's low time is 12 steps = 607 to 613 ns against
  580 ns at the least: 27 ns. The other two have 70 ns or more.
- **`hal_get()` on pins with a pull-down** (`hal_rp2350.c:74-83`) turns the pad's input on and reads 8 cycles (53 ns) later. The data sheet
  gives no turn-on time for the input buffer; two cycles are the synchroniser's. Every bit of the chain's read-back goes through this. I
  expect it to hold, and the emulator cannot tell. The workaround is for stepping A2 only (E9, appendix D.5.1, "Affects RP2350 A2"); A4 is
  the production version (data sheet Table 7, p. 21), so if the chain's read-back ever misbehaves, leaving the input on is allowed.
- **`store_mount()` scans the flash without polling** USB or the watchdog: about 35 ms at 18.75 MHz (computed), and before `tusb_init()`.
  Harmless.

## Checked and found right

1. **Start-up on the real chip.** `firmware/build/benchrf.bin`: vector table at 0x10000000 (SP 0x20082000), IMAGE_DEF block at 0x138 with
   item `42 01 21 10` (executable, Arm, secure, RP2350), block loop closed through the end block at 0x235f4, no signature: RP2350 data sheet
   section 5.9 (p. 328 ff.). UF2: 567 blocks, 256 bytes each, family 0xe48bff59 = `rp2350_arm_s` (p. 367). The same structure, byte for
   byte in the IMAGE_DEF, as the picotool-made image of `~/pcbs/GPiBridge`, which is built and working, and whose bring-up measured the
   three-hangs rule (its `BRINGUP.md:135`), on an RP2354A with the same board-header settings (12 MHz, start-up multiplier 64, W25Q080 boot2, divider 2, 2 MB).
   E10 (appendix D.2.1) concerns partition tables on A2: none here. E9: worked around, and mended since A3. Reset state of every GPIO
   against the netlist (pads wake with pull-down, input off; pull-down 36 to 113 k: Table 1683, p. 1336-1337): OE high, both attenuator
   latches low (10 k),
   SYN_PWR_EN low (100 k), every synthesizer line low, FL_CS_N high, SDA/SCL at 3.1 V, TRIG_OUT low. All 28 GPIOs of `board_pins.h` are on
   the QFN-60 pads that the netlist's U1 has them on; GPIO 12/13 are I2C0 and 20-23 SPI0 (function table, section 9.4, p. 540).
2. **Shift-register chain.** Netlist walked from SR_DAT by DS/Q7S: U71..U83 in the order of `chain_switch[]`, Q0-Q3 = first switch's V1-V4,
   Q4-Q7 = second's, on all 13 (script, 0 mismatches); MR and VCC on 3V3_RF. `switch_code[]` against PE42482 Table 5 (p. 9), LS low: all
   nine states. All 26 resistor arrays hold V4 high and V1-V3 low: "all off" with no firmware. All 208 throws of `throw_use[]` against the
   netlist: 0 wrong. 74HC595 (Nexperia, Table 7, p. 9-11): clock high 160 ns (needs 95 ns at 2 V, 19 ns at 4.5 V), data stable 160 ns
   either side of the rising edge, latch at least 320 ns after the last shift clock, read-back sampled before the next rising edge, at
   least 320 ns after the last (clock to Q7S: 200 ns at 2 V, 40 ns at 4.5 V at the most). OE is released, not driven, in every fault path, and goes low only after the off pattern is latched and read back.
3. **PE43711.** LSB first, 8 bits, D7 = 0, word = 4 x dB (Table 5 and Figure 3, p. 8-9); clock high/low 30 ns, LE set-up 10 ns, LE pulse
   30 ns (Table 7, p. 10): 160 ns given. 31.75 dB at power-up (p. 9). P/S high, parallel pins grounded, own LE each (netlist U61, U62).
4. **MAX2871.** All six registers decoded field by field from the firmware's own `plan()` at 13 frequencies from 23.4375 MHz to 6 GHz
   against Tables 3-8 (p. 18-24): VCO always 3.0 to 6.0 GHz, N 120 to 240, integer mode exactly when FRAC = 0 (with LDF and CPL to match),
   R = 1, band-select 500 (50 kHz), FB = 1, MUX and LD = digital lock detect, reserved bits of register 4 = 011, output B off, MTLD on.
   Start-up as on p. 13: register 5, 20 ms, 4..0, 20 ms, 5..0, outputs off, RFOUT_EN low until lock. Serial timing (p. 5: 25 ns clock
   halves, 20 ns LE set-up) met by 160 ns. Oscillator start 5 ms (SiT1602 p. 2) inside the 41 ms before the last write. Loop: 132 kHz at
   N = 120 and 66 kHz at N = 240 with 52 to 54 degrees (computed by me; the comment in `synth.c:14-15` has 123 and 69). Every line is low
   while 3V3_S is off (`line()`, `synth.c:23-26`), and they fall before the regulator is switched off.
5. **ADS7828 and TMP117.** Command byte 1 C2 C1 C0 1 1 x x with the data sheet's non-sequential channel code (Table II, p. 11), internal
   reference and converter left on (PD = 11, Table I); two bytes, MSB first, top nibble 0 (Figure 3, p. 12). Reference settles in 1.24 ms
   with 1 µF (p. 8, typical curve); 5.8 ms waited. Addresses: U91 0x48, U92 0x49 (A0 high), TMP117 0x4A (ADD0 on SDA, p. 21). All 16
   channels of `adc_channels[]` against the netlist's pins. TMP117: register 0, 7.8125 m°C, 0x8000 before the first conversion (p. 12, 25).
   400 kHz; bus recovery never drives a line high and clocks only while SDA is held.
6. **W25Q128JV.** JEDEC ID EF 40 18, read 03h (up to 50 MHz; 18.75 MHz used), page program 3 ms at the most, sector erase 400 ms at the
   most (p. 66): 10 ms and 1 s allowed. /WP and /HOLD on 3V3_D, /CS a plain GPIO with 10 k up. Mode 0.
7. **WS2812B-2020 V6.** 305/966 ns for a 0 and 661/610 ns for a 1, 1.271 us a bit, GRB with the highest bit first, 20 ms between frames
   against 280 us (p. 5). The four PIO instructions encode as intended and jumps are relocated by `pio_add_program`. VIH 0.55 x VDD (p. 3):
   2.5 V at the LEDs' 4.4 V (5 V less the M7's drop, est.), driven with 3.3 V. Pins 1 DO, 2 GND, 3 DI, 4 VDD as the netlist has them.
8. **AD8317.** The table's slope (-22 mV/dB) and intercepts (15, 14, 14, 11, 16, 21 dBm at 0.9 to 8 GHz) are those of Rev. D, Table 1
   (p. 3); less volts is more power, and `too_much()` trips on volts below the limit. The pad is 12 dB.
9. **DC sense.** 1.1 M / 100 k to ground / 100 k to the reference: a = 11/23, b = 1/23 as in `board_tables.c:108-119`; -27.5 to +30.0 V; an
   empty jack reads 1.25 V. V_USB 49.9/149.9 = 0.33289 and V_SYN 0.5 as in the table. The reference's own 110 ohm under this load is
   accounted for (`sim/spice/NOTES.md:25`).
10. **`hal_rp2350.c`, `main.c`, `usb_descriptors.c`.** The descriptors mirror the SDK's own (CDC on interfaces 0/1, reset interface 2, BOS and
    MS OS 2.0 from `reset_interface.c`), lengths asserted at build time. `tud_task()` before `tusb_init()` returns at once. A stack overflow
    stops in MSPLIM, not in silence; the emulator, which checks the same limit, never met it. The hang counter is cleared by any reboot that
    is not a time-out (`watchdog_enable_caused_reboot()`), so loading a UF2 clears it.

## Could not check

- Whether the MAX2871 locks, how long it takes, and whether its lock detect stays high in fractional mode (`wait_lock()` wants 21 looks
  10 us apart; `synth_guard()` switches the source off after 80 us low). Data sheet figures say yes; only a part can.
- The register-6 read-back on a real part (finding 1).
- The I2C block after a time-out on silicon (`hal_i2c()`, `hal_rp2350.c:130-144`): the emulator found one fault here already; a real bus
  with a part missing is the test.
- USB against a real host, and Windows binding WinUSB by the MS OS 2.0 descriptor (GPiBridge has this descriptor off).
- The turn-on time of a pad's input buffer (finding 4).
- Whether the RP2354A parts that arrive are A4. If one is A2 the firmware still runs: E9 is worked around, and the image carries the A2
  support that the SDK asks for.
- The ADS7828's real leakage (finding 3), and anything else that is a level or a time on the board: nothing is measured.

## Already known?

Compared with the tables of `design_reviews/README.md`, read only after everything above was written:

- Finding 1 (the die number gates the self-test): **new.** No row has it. Astra 45 is the nearest (a sweep that breaks off is a failure
  and nothing is learned): that rule is what turns an unreadable die number into a self-test that measures nothing.
- Finding 2 (a fast signal at TRIG IN): **new.** Astra 08 and row 12 of the last table are about the trigger jacks' levels, not their rate.
- Finding 3 (3.0 V threshold on an unbuffered tap): **new as a finding.** Astra 04 and DC-01 are the same leakage of the same ADC at the
  jacks' taps, which got a buffer; the two supply taps did not, and did not need one for accuracy. Only the threshold was left tight.
- The notes under 4: not in the tables; `sim/spice/NOTES.md` has the chain's timing and the reference's loading.
