# firmware/bare: the program on any RP2350A board, touching no pin

BenchRF's firmware drives pins that mean something else on another board. `benchrf-bare.uf2` is the same program (`main.c`, the whole core, USB, the watchdog, the
way into the bootloader) with the simulator's board model in the chip's RAM where BenchRF's parts would be. It shows on real silicon what only an emulator has run.

    python3 firmware/build.py --bare                   makes firmware/build-bare/benchrf-bare.uf2
    python3 firmware/bare/run_bare.py --emulated       a rehearsal on firmware/emu: a minute
    picotool load -v -x benchrf-bare.uf2               onto the chip, in BOOTSEL; it overwrites the first 188 kB of the flash: save what is there first
    python3 run_bare.py --out result.json              the test on the real chip: pyserial, some two minutes; it ends in BOOTSEL

- **No pin:** no code in it writes a pad, a pin's function, an output level or an output enable, so all 30 stay as a reset leaves them. `emu/test/test_bare.py` counts such writes on the
  emulated chip (none, and no output ever on), and the running program says it of itself (`!PINS`).
- **No OTP, no flash:** it writes neither. Calibration files go into the model's flash, in RAM.
- **It goes back to BOOTSEL** ten minutes after it started, after three hangs in a row, or on `:BOOTloader`. Only a crash before `main()` would need the board's own button.
- **USB:** 1209:0001, product "BenchRF bare test", the chip's own number as its serial number.
- **Results:** 2026-12-25, an RP2354A of stepping A4 (boot ROM a8bfe860) on another board, run by the agent that looks after it: 29 of 29. The first run had 28: the LED measurement began three bits late,
  because code from a real flash is slower than the emulator's; with `emu_stall` at 8 the emulator showed the same. The self-test takes 66 s there, nearly all of it the model's.
- **What it cannot show:** I2C, and anything about a pin: levels, pull-ups, edges. The model costs time, so the longest gaps and the stack are more than the board's own.
