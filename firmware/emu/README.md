# firmware/emu: the compiled program on an emulated board

`benchrf.elf`, the same bytes that go into the RP2354A, runs here on a model of the chip whose pins are wired by **KiCad's netlist**
(`hardware/checks/netlist.net`) to models of the board's parts at their pins. The simulator in `firmware/test/` replaces everything under
`hal.h` and takes its wiring from `gen/`, so it cannot see a swapped pin, a missing pull-up, a wrong start of the chip or a pulse that is too
short. This one can. All of it is computed: nothing here has been measured on a board.

    python3 firmware/emu/emu.py '*IDN?' ':ROUTe? 1'     one board, some questions, and what the emulator found
    python3 firmware/emu/run.py                         the regression: two processes at nice 19
    python3 firmware/emu/run.py --all                   also the long self-tests of firmware/test

It needs gcc, `arm-none-eabi-addr2line` and `-nm`, pytest, and a built `firmware/build/benchrf.elf` (`python3 firmware/build.py`).
`BENCHRF_ELF` names another program, `BENCHRF_TESTS` another `firmware/test` to go with it.

## What is where

| File | |
|---|---|
| `cpu.c`, `copro.h` | the Cortex-M33: Thumb-2, FPU, exceptions, secure and non-secure side, MPU, SAU; the RP2350's coprocessors (GPIO, double, RCP) |
| `chip.c`, `bootdev.h` | clocks, PLLs, resets, timers, watchdog, NVIC, pads and pin functions, SIO, PIO, SPI, I2C; for the boot ROM: OTP, the flash in the package, SHA-256, TRNG |
| `usb.c` | the USB device controller, and a host that enumerates it as Linux and Windows do |
| `board.c` | nets as circuits: every driver is a voltage behind a resistance, with the resistors and capacitors of the netlist |
| `parts.c`, `rf.c` | the parts, by their data sheets' pin numbers; RF levels from `firmware/test/sim_rf.c`, with the switches' states taken from their pins |
| `netlist.py` | reads the netlist, knows parts by their value, plants faults |
| `emu.py`, `emuboard.py` | the emulator for Python; the same with the interface of `firmware/test/simboard.py` |
| `test/test_life.py` | from an empty chip to a program, USB, hangs, lists, timing at the corners |
| `test/test_planted.py` | 41 faults in the netlist, one at a time: each has to be noticed |
| `test/test_findings.py` | what is wrong in the firmware and not yet changed: expected failures |
| `test/test_as_simulated*.py` | the tests of `firmware/test` on this board, less those listed there with the reason |
| `test/fuzz.py` | the processor against Unicorn, by random instructions |

## Why not an emulator that exists

- **Unicorn 2.1.4** has a Cortex-M33, but no exceptions as the NVIC makes them, no coprocessors (the SDK's `gpio_put` is one), and it does not
  say when an instruction happens. Where the edges of a pin lie is what this is for. It serves as the **independent judge** of `cpu.c` instead:
  `test/fuzz.py` runs random instructions on both and compares every register and flag. No difference in 2 runs of 40 s; some encodings that
  the architecture leaves reserved are refused only by Unicorn.
- **picoem** (Rust, MIT/Apache) knows the RP2350, but its SPI, I2C and timers are stubs.

Time counts in twelfths of a nanosecond. An instruction takes the fewest clocks that it can; `emu_stall` adds some to each one from the flash, for the
slow end. The true number lies between: the cache is not modelled.

## The boot ROM

Raspberry Pi's own, from [pico-bootrom-rp2350](https://github.com/raspberrypi/pico-bootrom-rp2350) (BSD-3-Clause), 32 KB, not kept in this
repository. Put the combined image of the chip's ROM at `firmware/.deps/bootrom.bin`. It is needed twice: the program calls functions in it, and with
`Emu(boot_rom=True)` the chip starts in it. An empty chip then gets as far as a real one: the drive "RP2350 Boot", which takes the
.uf2, writes the flash and starts the program. Without `boot_rom` the emulator starts at the program's vectors.

## What it finds

`findings()` lists, each with how often and when first: an input that nothing drives, or that rests between the levels; two drivers on one net;
a part driven while it has no supply; a code that a switch's data sheet does not define; an ADC read before its reference has settled; and every set-up,
hold, width, rate and order of supplies that a data sheet asks for and does not get. A part or a pin without a model is a finding as well, and so is a
connection of an RF switch that differs from the firmware's tables. An access to a register without a model is in `unmodelled()`.

## Assumptions

- A pin has 5 pF and a track 1.2 pF/cm (estimates). Capacitors from 9 nF are integrated every 100 us, smaller ones are part of an edge.
- Supplies are ideal but for the regulators' start and end (TPS7A20: 750 us, then 200 us up). No current is added up, and nothing sags.
- I2C: what the data sheet leaves open about switching the controller off in the middle of a transfer is assumed: a clock held low stays low, a
  STOP that has begun is finished.
- After an address that nobody answers, the SDK can take the pins in the middle of the STOP: an SCL pulse of 0.3 us follows. The tests with a dead I2C
  part do not count it.
- `KNOWN` in `emuboard.py` are two inputs that hang for a moment on every board and harm nothing: the first LED's data for 1.4 ms at plug-in,
  and SYN_MUX while the synthesizer leaves it open.

## What is not modelled

DMA (the program does not use it); the second core and the RISC-V ones; the instruction cache and the flash's wait times; the RP2350's own ADC, PWM and UART; erratum RP2350-E9 (the leakage of a pad with a
pull-down); analogue noise; currents, heat, ground bounce, crosstalk and reflections on lines (`sim/spice/` has some of these); USB's electrical
eye and hubs; the synthesizer's loop beyond a time to lock; ESD parts; RF beyond `sim_rf.c`.
