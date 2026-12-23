# BenchRF

An RF switch matrix for an electronics bench: it connects instruments to a board's RF
jacks under software control, with calibration standards at the far end of every route.
A board is cabled once; after that, software chooses every RF connection.

**Status: rev A, planning. Nothing is designed yet (2026-12-22).**

What it is meant to be:

- **4 instrument ports to 8 board ports** a board, any to any, four routes at once.
  Boards chain to 16 or 24 ports.
- **10 MHz to 6 GHz** (a second fit of the same board reaches down to 9 kHz).
- **Short, open, load and a check standard on every board port,** facing the analyzer, so a
  calibration can be refreshed with nobody in the room.
- **A step-attenuator link** between any two board ports, a **power detector**, and
  **DC sense** on every port.
- **Every port that is not routed sees 50 ohm.**
- **It speaks like an instrument:** text commands over a USB serial port.

It is one of two boards of a "self-driving bench"; the other is BenchPower, an isolated
USB hub and power unit.

| File | What it is |
|---|---|
| [`PLAN.md`](PLAN.md) | The plan: ports, the baseline design, the switch, calibration, targets, risks, cost, open questions |
| [`HANDOFF.md`](HANDOFF.md) | Where the work stands and what comes next |
| [`AGENTS.md`](AGENTS.md) | Notes for coding agents |
| [`CLAUDE_CODE_CHAT.md`](CLAUDE_CODE_CHAT.md) | Every prompt and response of the design conversation |
| [`docs/EVIDENCE.md`](docs/EVIDENCE.md) | The sources behind the plan's numbers, and the comparison with LibreCAL and Opera Cake |
| [`docs/DATASHEETS.md`](docs/DATASHEETS.md) | The data sheets, where to get them and what was read in each |

## Licence

Open hardware and open source: CERN-OHL-P-2.0 for the hardware, MIT for the software.
See [`LICENSE`](LICENSE).
