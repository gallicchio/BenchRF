# BenchRF

**An open RF switch matrix for the bench. Cable a board once, and let software make every RF connection after that:** four instruments to eight board
ports, 10 MHz to 6 GHz, with calibration standards at the far end of every route.

<a href="docs/images/render_hero.jpg"><img src="docs/images/render_hero.jpg" alt="BenchRF, a green board 200 mm long: eight gold SMA jacks for boards along the back edge, fourteen for instruments, expansion and AUX along the front, two trigger jacks and USB-C on the left"></a>

*Rendered, not photographed. The lights are those that the simulated board turns on after the four commands below.*

> **Rev A is designed and checked, and its order is not paid yet (2026-12-28). No board exists, and nothing here has been measured.** The pictures are renders of the
> real design files. Every figure below is computed or from a data sheet, and the firmware has run on a simulated board, on an emulated chip, and on a real RP2354A of another board with no pin connected.

## Why

Testing an RF board is mostly moving cables. Of 128 bring-up steps that we planned for nine small boards, 63 are nothing but a cable move, and 34 of those move a network
or spectrum analyzer ([counted](docs/EVIDENCE.md)). Each one needs a person, wears a connector, and spoils the calibration a little. A script, or a coding agent
that could work through the night, stops at the first of them.

With BenchRF the board under test is cabled once. A program then chooses which instrument sees which jack, checks for voltage before it connects, and puts a short, an open or a
load at the end of the same path when the analyzer needs correcting.

It is one of two boards of a bench that runs itself. The other is [BenchPower](https://github.com/gallicchio/BenchPower), an isolated USB hub and power unit.

## How it works

Four commands make four routes, and all four carry signals at once:

```
:ROUTe 1,B3             # instrument 1 to board port 3
:ROUTe 2,B6
:ROUTe 3,B1
:ROUTe 4,B8
```

<a href="docs/images/render_routes.jpg"><img src="docs/images/render_routes.jpg" alt="The board from above in a dark room. Four traces glow, each from an instrument's jack at the bottom, through three to five switch chips, to a board port at the top: red from I1 to B3, green from I2 to B6, blue from I3 to B1, amber from I4 to B8. The lights beside those eight jacks have the same colours"></a>

*What those four lines do. The glowing copper is the board's own, between the switches that the simulated board closes; the dim stretches run on the underside. The lights beside
the jacks have the colours that the firmware gives them.*

- **26 switch chips** (pSemi PE42482, one input to eight) make every path. All that change open together, and then close together.
- **Every port that is not routed sees 50 ohm.** The board ports do so even with no firmware running: resistors on the switches' control pins see to it.
- **It looks before it connects.** A port with a voltage on it is refused, and the error says how much: `port 2 is at 3.30 V; FORCE connects anyway`.
- **It speaks like an instrument:** text commands over a USB serial port. [All of them](docs/COMMANDS.md), with examples that run as tests.

## What it has

- **Any of 4 instruments to any of 8 board ports.** Boards chain to 16 or 24 ports.
- **A short, an open, and 50, 100 and 25 ohm at the end of every route,** facing the instrument, and a thru between ports 1 and 2, 3 and 4, and so on. A network analyzer's calibration can
  be refreshed with nobody in the room. They are near enough to ideal up to about 1 GHz; above that, measure them once and use what was measured.
- **A link** from one board port to another through 0 to 63.5 dB. The board's own leakage limits it: at 6 GHz it is good to a setting of about 20 dB, and of 5 dB between neighbours.
- **A power meter** that any port can be switched to, and **a signal source** for the self-test.
- **A self-test** (`*TST?`) that sends the source through the switches and checks 180 of their 208 positions by what comes back, with nothing connected.
- **Trigger in and out,** for an instrument that steps the routes by itself.
- **A light at every RF jack,** in the colour of the instrument that is connected.

| <a href="docs/images/render_jacks.jpg"><img src="docs/images/render_jacks.jpg" alt="Close-up of the board's middle: the switch chips, and a row of SMA jacks in front"></a> | <a href="docs/images/render_bottom.jpg"><img src="docs/images/render_bottom.jpg" alt="The underside: ground, the crossing lines in the middle, and the names of all jacks once more"></a> |
|---|---|
| **The middle.** Instruments come in at the front; board ports are at the back. Two rows of eight switches serve the ports: one picks the instrument, the other passes it on to the jack or ends it in a standard | **The underside.** No parts. The long lines in the middle are the crossings of the matrix, and each jack's name is printed here too |

## The numbers

| | computed | measured |
|---|---|---|
| Loss of a route at 1, 3 and 6 GHz | 3.5 to 5.7, 4.4 to 7.4 and 6.3 to 10.1 dB | |
| Isolation between two routes, the worst pair | 58.7 dB at 1 GHz, 46.8 dB at 6 GHz, with the leak between jacks at its most | |
| From one instrument's jack into the next, whatever is routed | 71 dB down at 1 GHz, 62 at 3 GHz, 56 at 6 GHz; into the next but one 85, 78 and 64 | |
| From one board port into the next | 72, 62 and 50 dB down; into the next but one 85, 74 and 68 | |
| Return loss at a board jack, middle case at 1, 3 and 6 GHz | 21, 14 and 15 dB | |
| **At most, at any RF jack** | **+20 dBm (+18 dBm below 100 MHz); 25 V DC, connected before it is switched on**, with the board powered and sources of about 50 ohm ([why](docs/COMMANDS.md#how-much-it-stands)) | |
| Size | 200 x 74 mm, six layers, 22 RF jacks and 2 for the trigger, all SMA | |
| Cost | about $465 a board for 3 assembled by JLCPCB: its quote of 2026-12-28 with shipping, duty and sales tax. Without the 24 jacks, which are soldered by hand, and without a charge for the many holes, which may still come | |

Where they come from: [the solved copper](sim/field/NOTES.md), [the routed board](sim/aslaid/README.md), [what can go wrong](docs/REV_A_RISK.md).

## The whole board

<a href="docs/images/render_top.jpg"><img src="docs/images/render_top.jpg" alt="The top of the board, straight from above: B1 to B8 along the upper edge, E1B to E4B, AUX1, AUX2 and I1 to I4 along the lower one, TRIG IN, TRIG OUT and USB on the left"></a>

Every jack has its name beside it, and the limits are printed at the upper right.

## Schematic

<a href="docs/BenchRF_schematic.pdf"><img src="docs/images/schematic.png" alt="Page 1 of the schematic, a block diagram: four instruments, each in its colour, through their mode, trunk and extras switches to the eight board ports"></a>

**[The whole schematic, a PDF of 16 pages](docs/BenchRF_schematic.pdf).** Page 1, above, is the block diagram: each instrument has a colour and a line of its own to every
board port, and every box is a page. The pages say beside each circuit what it is (yellow), why it is done this way (blue), what is at a node (green) and what the limit is (red). Below, one board port: P1 picks the instrument, and E1 passes it on to the jack or ends it in a standard.

<a href="docs/BenchRF_schematic.pdf"><img src="docs/images/schematic_port.png" alt="The circuit of board port 1: port switch P1 and end switch E1 face to face, the standards on their throws, and the jack with its ESD diode, blocking capacitor and DC tap"></a>

## The case

<a href="mech/README.md"><img src="docs/images/render_case.jpg" alt="The 3D-printed case, open: the board lies in the dark lower half with its jacks standing out through the walls, and the blue lid with engraved names floats above it"></a>

Two 3D-printed halves that part at the jacks' axis, with three small plungers for the buttons. The board also stands on its own on M3 standoffs. Not printed yet.

## Where things are

| | |
|---|---|
| [`PLAN.md`](PLAN.md) | What it is, what it should do, what it costs, the first tests |
| [`docs/COMMANDS.md`](docs/COMMANDS.md) | Every command, and how much the board stands |
| [`docs/DESIGN_NOTES.md`](docs/DESIGN_NOTES.md), [`docs/REV_A_RISK.md`](docs/REV_A_RISK.md) | Why it is as it is; what can go wrong with rev A, and how many to order |
| [`design_reviews/`](design_reviews/README.md) | The brief for reviewers, their reports, and what was done about them |
| [`docs/PATHS.md`](docs/PATHS.md), [`docs/PIN_AUDIT.md`](docs/PIN_AUDIT.md) | Every signal path, read off the board file; every pin against its data sheet |
| [`hardware/`](hardware) | The KiCad 10 project. **Written by the scripts in `gen/`: change those** |
| [`firmware/`](firmware/README.md) | The controller's firmware, and a simulated board to try it on |
| [`bringup/`](bringup) | `jack_test.py`: is every jack's centre pin soldered? `jacks.json`: what each jack is and stands, for programs that connect instruments |
| [`sim/`](sim/aslaid/README.md) | Field solves, and the routed board's loss, match and isolation |
| [`mech/`](mech/README.md), [`mfg/`](mfg) | The case; the order for JLCPCB |
| [`docs/DATASHEETS.md`](docs/DATASHEETS.md), [`docs/EVIDENCE.md`](docs/EVIDENCE.md) | What was read, and the sources of the first plan's figures |
| [`HANDOFF.md`](HANDOFF.md), [`AGENTS.md`](AGENTS.md) | The state of the work, and notes for coding agents |

    python3 build.py                  makes everything and checks it (build.py says what it needs)
    python3 firmware/build.py --test  the firmware on the simulated board; needs no hardware

## Licence and credit

CERN-OHL-P-2.0 for the hardware, MIT for the software: [`LICENSE`](LICENSE).

Designed by Jason Gallicchio and Claude (Anthropic). Every prompt and response is in [`CLAUDE_CODE_CHAT.md`](CLAUDE_CODE_CHAT.md).
Questions, ideas or collaboration: Jason Gallicchio, jason@hmc.edu
