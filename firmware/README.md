# BenchRF's firmware

    python3 firmware/build.py --test

builds `build/benchrf.uf2` for the board and `build-host/benchrf-sim` for this computer, and runs every test (`BENCHRF_JOBS=2`: in two
processes). The commands are in [`docs/COMMANDS.md`](../docs/COMMANDS.md). The code is under the MIT licence (`LICENSE`).

| Where | What |
|---|---|
| `../gen/firmware_tables.py` | writes `src/board_pins.h`, `src/board_tables.h/.c` and `test/sim_tables.h` from the board's own tables; `build.py` runs it. **Never edit those four: no pin, throw or chain position is written anywhere else in C** |
| `src/hal.h` | all that the firmware asks of the hardware |
| `src/switches.c`, `setup.c` | the chain; what is connected to what, and which throws that takes |
| `src/synth.c` | the source. **The only place that writes the synthesizer's five lines**, which must be low without its supply |
| `src/adc.c`, `dczero.c`, `watch.c` | the RF side's supply, DC, temperature; the DC's zeros; the DC at whatever is connected |
| `src/detector.c`, `meter.c`, `source.c`, `atten.c` | power, the source as the user sees it, the link |
| `src/store.c`, `flashdev.c` | the calibration files |
| `src/selftest.c`, `judge.c` | the self-test: the measuring, and what the readings mean. Its plan is worked out by `gen/firmware_tables.py` |
| `src/commands.c`, `errors.c`, `util.c` | the command table, the error queue, numbers |
| `src/board.c`, `lists.c`, `panel.c` | start, loop, lists, LEDs and buttons |
| `src/hal_rp2350.c`, `main.c`, `usb_descriptors.c` | the board's own three files |
| `src/usb_ids.h`, `version.h` | 1209:0001, a test ID and not for a release; the version |

## The simulated board

    firmware/build-host/benchrf-sim          its first line names a pseudo-terminal: open it as the board's serial port

It models the parts at the controller's pins, edge by edge: every shift register bit, the switches' truth table with its undefined codes, the
attenuators, the synthesizer's registers and supply, the ADCs with their reference (off at power-up, on by PD1, slow to settle), the flash. The
wiring comes from the circuit's netlist and not from the firmware's tables. A rough RF path (loss, delay, one reflection at the end) gives the
detectors something to read. A jack that loses its cable drifts to its 1.25 V through 1.1 M, as on the board. It counts what a data sheet
forbids, and a line that is high into a part without its supply: `state` on its standard input shows the count, `help` the faults that can be
planted, there or by `--fault '...'`. Every test ends by asking for the count. `met` tells whom each jack was connected to at any moment, not
only at the end.

`test/test_safety.py` has a test for each finding of the design reviews (`../design_reviews/`) and of the SPICE runs that firmware can answer;
`test/test_drift.py`, for what the emulator found.

`model` and `lengths` make it a board that is not the computed one: another delay, loss and switch, and every line off by a random amount.
`test/test_judge.c` puts the self-test's arithmetic through some 4400 of those, with every fault of one switch or one standard, and holds the
tables' delay and loss of every step against the netlist. It also makes each reading wrong by itself: none may pass unseen.

`test/test_mutants.py` breaks the firmware in one place after another and checks that a test notices.

## What no test has run

Everything here needs the first board:

- **Every pin, and I2C:** pin set-up, levels, pull-ups, edges, the trigger's interrupt. No test in `test/` runs `hal_rp2350.c`; [`emu/`](emu/README.md) does, on an emulated chip.
  How the I2C block behaves when a START has no STOP was measured on a real chip in BenchPower's firmware (2026-12-25), and the way out of it is the same here.
- **What of the chip itself has run on real silicon** (2026-12-25, an RP2354A, stepping A4, on another board, no pin touched; [`bare/`](bare/README.md), 29 checks of 29): the start, USB
  with a real Linux host (256 kB at 811 kB/s, a question in 0.3 ms), the clocks, `hal_tick()` (206 ns), the flash's SPI block led back into itself (18.75 MHz), the LEDs' PIO program (a 0 is high
  253 to 320 ns, a 1 653 to 720, a bit 1270), a hang and a bus fault each ended by the watchdog after 2.0 to 2.2 s, and the third in a row in the bootloader. The self-test's arithmetic ran there too, against the board model.
- **Every real level:** the detectors' curve (`UNCAL`), the reflections the self-test expects. It fits the delay, the loss and the switch's delay
  to the board it is on, and allows for the switches' typical return loss and 2 dB less. Jacks and launches that reflect are not in the
  simulation. Run `*TST?` on a board that has been checked by hand, write down `:SELFtest:FIT?`, then `:SELFtest:LEARn`.
- **Times** are computed: a route 0.7 ms and 0.5 ms for its DC (on the emulated board), a self-test 3 s, and its arithmetic an estimated 0.5 s more.
- **The synthesizer:** its registers follow the data sheet and the simulator checks the fields; whether it locks is for the bench. The die number is
  read back and looked for at three alignments, because the data sheet's figure leaves one clock in doubt. So it stops nothing: if it does not
  read, `*TST?` says so in the error queue (-240) and goes on, as long as the source's detector hears the source.

## Good to know

- **Every way out of a fault is `switches_off()`:** it lets go of OE, which its resistor then pulls up, and needs neither the chain nor the
  supply. `*RST` and the bootloader begin or end with it.
- **3V3_RF is asked for before it is used** (`rf_rail()`: an ADC or the thermometer answers), and none of the lines to that side rests high.
- `hal_tick()`, half the shift clock, must not go under 100 ns: the lines have 330 ohm in series.
- A new way for the source to a jack goes through `setup_apply()` or `setup_source_ok()`, or nobody has listened there.
- `SR_RD` reads the shift registers and not their outputs or the switches: a dead output is found by the self-test only.
- **An empty jack takes its time:** 1.1 M and 10 nF, 11 ms time and again (`DC_JACK_US`). `watch.c` gives it a second, and `adc.c` waits for it after
  the supply has come. Each ADC has its own start: the thermometer answers at a lower supply than they do, and proves nothing about them.
- **A pin with a pull-down is read by `hal_get()` only,** which turns its input on for that moment: RP2350-E9.
- A jack with nothing on it reads +1.25 V. If a bleed resistor is added at the jacks, the generator follows, and `DC_OPEN_V` with it.
- Wait with `board_wait_us()`, not `hal_delay_us()`, for anything over a millisecond: the meter's power limit is looked at in there.
- No UF2 "absolute block": RP2350-E10 concerns partition tables, and this image has none.
