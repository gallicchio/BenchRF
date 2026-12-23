# BenchRF's firmware

    python3 firmware/build.py --test

builds `build/benchrf.uf2` for the board and `build-host/benchrf-sim` for this computer, and runs every test. The commands are in
[`docs/COMMANDS.md`](../docs/COMMANDS.md). The code is under the MIT licence (`LICENSE`).

| Where | What |
|---|---|
| `../gen/firmware_tables.py` | writes `src/board_pins.h`, `src/board_tables.h/.c` and `test/sim_tables.h` from the board's own tables; `build.py` runs it. **Never edit those four: no pin, throw or chain position is written anywhere else in C** |
| `src/hal.h` | all that the firmware asks of the hardware |
| `src/switches.c`, `setup.c` | the chain; what is connected to what, and which throws that takes |
| `src/synth.c` | the source. **The only place that writes the synthesizer's five lines**, which must be low without its supply |
| `src/adc.c`, `dczero.c`, `detector.c`, `meter.c`, `source.c`, `atten.c` | DC, power, temperature, the link |
| `src/store.c`, `flashdev.c` | the calibration files |
| `src/selftest.c`, `judge.c` | the self-test: the measuring, and what the readings mean. Its plan is worked out by `gen/firmware_tables.py` |
| `src/commands.c`, `errors.c`, `util.c` | the command table, the error queue, numbers |
| `src/board.c`, `lists.c`, `panel.c` | start, loop, lists, LEDs and buttons |
| `src/hal_rp2350.c`, `main.c`, `usb_descriptors.c` | the board's own three files |
| `src/usb_ids.h`, `version.h` | 1209:0001, a test ID and not for a release; the version |

## The simulated board

    firmware/build-host/benchrf-sim          its first line names a pseudo-terminal: open it as the board's serial port

It models the parts at the controller's pins, edge by edge: every shift register bit, the switches' truth table with its undefined codes, the
attenuators, the synthesizer's registers and supply, the ADCs with their reference (off at power-up, on by PD1, slow to settle), the flash. The wiring
comes from the circuit's netlist and not from the firmware's tables. A rough RF path (loss, delay, one reflection at the end)
gives the detectors something to read. It counts what a data sheet forbids: `state` on its standard input shows the count, `help` the faults
that can be planted, there or by `--fault '...'`. Every test ends by asking for the count.

`model` and `lengths` make it a board that is not the computed one: another delay, loss and switch, and every line off by a random amount. `test/test_judge.c`
puts the self-test's arithmetic through some 3500 of those, with every fault of one switch or one standard, and holds the tables' delay and loss of every
step against the netlist.

`test/test_mutants.py` breaks the firmware in one place after another and checks that a test notices.

## What no test has run

Everything here needs the first board:

- **`hal_rp2350.c`, `main.c`, `usb_descriptors.c`:** pin set-up, I2C, SPI, the LEDs' PIO program and its times, the trigger's interrupt, USB, the watchdog
  and the three-hangs-to-bootloader rule. They compile without warnings; that is all.
- **Every real level:** the detectors' curve (`UNCAL`), the reflections the self-test expects. It fits the
  delay, the loss and the switch's delay to the board it is on, and allows for the switches' typical return loss and 2 dB less. Jacks and launches that
  reflect are not in the simulation. Run `*TST?` on a board
  that has been checked by hand, write down `:SELFtest:FIT?`, then `:SELFtest:LEARn`.
- **Times** are computed: a route 0.2 ms and 0.5 ms for its DC, a self-test 3 s, and its arithmetic an estimated 0.5 s more.
- **The synthesizer:** its registers follow the data sheet and the simulator checks the fields; whether it locks is for the bench. The die number is
  read back and looked for at three alignments, because the data sheet's figure leaves one clock in doubt.

## Good to know

- `SR_RD` reads the shift registers and not their outputs or the switches: a dead output is found by the self-test only.
- A jack with nothing on it reads +1.25 V. If a bleed resistor is added at the jacks, the generator follows, and `DC_OPEN_V` with it.
- Wait with `board_wait_us()`, not `hal_delay_us()`, for anything over a millisecond: the meter's power limit is looked at in there.
- No UF2 "absolute block": RP2350-E10 concerns partition tables, and this image has none.
