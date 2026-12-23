# BenchRF

An RF switch matrix for an electronics bench: it connects instruments to a board's RF jacks under software control, with calibration
standards at the far end of every route. A board is cabled once; after that, software chooses every RF connection.

![BenchRF, drawn by KiCad](docs/images/board.png)

**Status: rev A is designed and checked, and has not been ordered (2026-12-23). No board exists: every figure below is computed or from a data
sheet, and the firmware has run on a simulated board only.**

- **4 instrument ports to 8 board ports,** any to any, four routes at once. Boards chain to 16 or 24 ports.
- **10 MHz to 6 GHz.** A route loses about 4 to 6 dB at 1 GHz and 6 to 9.6 dB at 6 GHz (computed); each is measured once and corrected.
- **Short, open, load, 100 ohm and 25 ohm on every board port,** facing the analyzer, so that a calibration can be refreshed with nobody in the room.
- **A link** between any two board ports through 0 to 63.5 dB, a **power meter**, a **source** for the self-test, **DC sense** on every port.
- **Every port that is not routed sees 50 ohm,** the board ports also with no firmware running.
- **It speaks like an instrument:** text commands over a USB serial port ([`docs/COMMANDS.md`](docs/COMMANDS.md)).
- **200 x 74 mm, six layers,** 22 SMA jacks, all parts fitted by JLCPCB. A printed case ([`mech/`](mech/README.md)).

**At any RF jack: +18 dBm and 25 V DC at most, the DC connected before it is switched on.** What more a steady route stands, and why no more:
[`docs/COMMANDS.md`](docs/COMMANDS.md#how-much-it-stands).

It is one of two boards of a "self-driving bench"; the other is [BenchPower](https://github.com/gallicchio/BenchPower), an isolated USB hub and
power unit.

## Where things are

| | |
|---|---|
| [`PLAN.md`](PLAN.md) | What it is, what it should do, what it costs, the first tests |
| [`docs/REV_A_RISK.md`](docs/REV_A_RISK.md) | What can go wrong with rev A, and how many to order |
| [`docs/DESIGN_NOTES.md`](docs/DESIGN_NOTES.md) | Why it is as it is |
| [`docs/REVIEWS.md`](docs/REVIEWS.md) | What the reviews found, and what was done |
| [`docs/PATHS.md`](docs/PATHS.md) | Every signal path, hop by hop, read off the board file |
| [`docs/PIN_AUDIT.md`](docs/PIN_AUDIT.md) | Every pin against its data sheet, by a second reader |
| [`hardware/`](hardware) | The KiCad 10 project. **Written by scripts in `gen/`: change those** |
| [`firmware/`](firmware/README.md) | The controller's firmware, and a simulated board to try it on |
| [`sim/`](sim/aslaid/README.md) | Field solves, and the routed board's loss, match and isolation |
| [`mfg/`](mfg) | Makes the order for JLCPCB |
| [`docs/DATASHEETS.md`](docs/DATASHEETS.md), [`docs/EVIDENCE.md`](docs/EVIDENCE.md) | What was read, and the sources of the first plan's figures |
| [`HANDOFF.md`](HANDOFF.md), [`AGENTS.md`](AGENTS.md), [`CLAUDE_CODE_CHAT.md`](CLAUDE_CODE_CHAT.md) | The state of the work, notes for coding agents, every prompt and response |

    python3 build.py            makes everything and checks it (build.py says what it needs)

## Licence

Open hardware and open source: CERN-OHL-P-2.0 for the hardware, MIT for the software. See [`LICENSE`](LICENSE).
