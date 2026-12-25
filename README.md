# BenchRF

**An open RF switch matrix for the bench: cable a board once, and let software make every RF connection after that.**
Four instruments to eight board ports, 10 MHz to 6 GHz, with calibration standards at the far end of every route.

<a href="docs/images/board_iso.png"><img src="docs/images/board_iso.png" alt="3D render of BenchRF: eight SMA jacks for boards along the back edge, fourteen for instruments, expansion and AUX along the front, trigger jacks and USB-C on the left"></a>

| top: every jack labelled, its limits printed on the board | bottom |
|---|---|
| <a href="docs/images/board_top.png"><img src="docs/images/board_top.png" alt="Render of the top"></a> | <a href="docs/images/board_bottom.png"><img src="docs/images/board_bottom.png" alt="Render of the bottom"></a> |

**Rev A is designed and checked, and has not been ordered (2026-12-23).** The pictures are KiCad's; no board exists. Every figure
below is computed or from a data sheet, and the firmware has run on a simulated board and on an emulated chip only. Click a picture for its full size.

## What it does

- **Any of 4 instruments to any of 8 board ports,** four routes at once. Boards chain to 16 or 24 ports.
- **Short, open, 50, 100 and 25 ohm at the end of every route,** facing the instrument, and a thru between neighbouring ports: a network
  analyzer's calibration can be refreshed with nobody in the room. They are near enough to ideal up to about 1 GHz; above that, measure them once and use what was measured.
- **A link** from one board port to another through 0 to 63.5 dB (at 6 GHz good to a setting of about 20 dB, and of 5 dB between two neighbouring ports: past that the board's own leakage shows), a **power meter,** and a **built-in source** for the self-test.
- **It looks before it connects:** the DC on every port is measured, and a route to a live one is refused.
- **Every port that is not routed sees 50 ohm,** the board ports also with no firmware running.
- **It speaks like an instrument:** text commands over a USB serial port ([`docs/COMMANDS.md`](docs/COMMANDS.md)).

| | computed | measured |
|---|---|---|
| Loss of a route at 1, 3 and 6 GHz | 3.5 to 5.7, 4.4 to 7.4 and 6.3 to 10.1 dB | |
| Isolation between two routes, the worst pair | 58.7 dB at 1 GHz, 45.0 dB at 6 GHz, with the leak between jacks at its most | |
| From one jack into the jack beside it, whatever is routed | 70 dB down at 1 GHz, 60 at 3 GHz, 47 at 6 GHz; into the next but one 81, 72 and 55 | |
| Return loss at a board jack, middle case at 1, 3 and 6 GHz | 21, 14 and 15 dB | |
| **At most, at any RF jack** | **+20 dBm (+18 dBm below 100 MHz); 25 V DC, connected before it is switched on**, with the board powered and sources of about 50 ohm ([why](docs/COMMANDS.md#how-much-it-stands)) | |
| Size | 200 x 74 mm, six layers, 22 RF jacks and 2 for the trigger, all SMA | |
| Cost | about $503 a board for 3 assembled by JLCPCB, landed (estimate) | |

## Schematic

<a href="docs/BenchRF_schematic.pdf"><img src="docs/images/schematic.png" alt="Page 1 of the schematic, a block diagram: four instruments, each in its colour, through their mode, trunk and extras switches to the eight board ports"></a>

**[The whole schematic, a PDF of 16 pages](docs/BenchRF_schematic.pdf).** Page 1, above, is the block diagram: each instrument has a colour and a
line of its own to every board port, and every box is a page. Below, one board port. P1 picks the instrument; E1 passes it on to the jack or ends
it in a standard.

<a href="docs/BenchRF_schematic.pdf"><img src="docs/images/schematic_port.png" alt="The circuit of board port 1: port switch P1 and end switch E1 face to face, the standards on their throws, and the jack with its ESD diode, blocking capacitor and DC tap"></a>

## The case

<a href="mech/README.md"><img src="docs/images/case.png" alt="The two printed halves of the case, open, with the board as a plain slab in the lower one" width="60%"></a>

Two 3D-printed halves that part at the jacks' axis; the board also stands on its own on M3 standoffs. Not printed yet.

## Where things are

| | |
|---|---|
| [`PLAN.md`](PLAN.md) | What it is, what it should do, what it costs, the first tests |
| [`docs/DESIGN_NOTES.md`](docs/DESIGN_NOTES.md) | Why it is as it is |
| [`docs/REV_A_RISK.md`](docs/REV_A_RISK.md) | What can go wrong with rev A, and how many to order |
| [`design_reviews/`](design_reviews/README.md) | The brief for reviewers, their reports, and what was done about them |
| [`docs/PATHS.md`](docs/PATHS.md), [`docs/PIN_AUDIT.md`](docs/PIN_AUDIT.md) | Every signal path, read off the board file; every pin against its data sheet |
| [`hardware/`](hardware) | The KiCad 10 project. **Written by the scripts in `gen/`: change those** |
| [`firmware/`](firmware/README.md) | The controller's firmware, and a simulated board to try it on |
| [`bringup/jacks.json`](bringup/jacks.json) | What each jack is and the most it stands, with a source for every figure: for programs that connect instruments through the board. Written by `gen/jacks.py` |
| [`bringup/jack_test.py`](bringup/jack_test.py) | Is every jack's centre pin soldered? A guided check with a short in your hand; the self-test does not see it |
| [`sim/`](sim/aslaid/README.md) | Field solves, and the routed board's loss, match and isolation |
| [`mech/`](mech/README.md), [`mfg/`](mfg) | The case; the order for JLCPCB |
| [`docs/DATASHEETS.md`](docs/DATASHEETS.md), [`docs/EVIDENCE.md`](docs/EVIDENCE.md) | What was read, and the sources of the first plan's figures |
| [`HANDOFF.md`](HANDOFF.md), [`AGENTS.md`](AGENTS.md) | The state of the work, and notes for coding agents |

    python3 build.py            makes everything and checks it (build.py says what it needs)

It is one of two boards of a "self-driving bench"; the other is [BenchPower](https://github.com/gallicchio/BenchPower), an isolated USB hub and
power unit.

## Licence and credit

CERN-OHL-P-2.0 for the hardware, MIT for the software: [`LICENSE`](LICENSE).

Designed by Jason Gallicchio and Claude (Anthropic). Every prompt and response is in [`CLAUDE_CODE_CHAT.md`](CLAUDE_CODE_CHAT.md).
Questions, ideas or collaboration: Jason Gallicchio, jason@hmc.edu
