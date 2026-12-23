# Circuit simulations of the board as it is wired and laid

ngspice, through KiCad's libngspice. The decks are made from KiCad's netlist and the board file: parts, values, connections, and each net's
track lengths, layers and widths. A part without a model stops the run. **Nothing here is measured.** What was found: [NOTES.md](NOTES.md).

    SPICE_NETLIST=... SPICE_BOARD=... ~/.local/micromamba/envs/em/bin/python sim/spice/<script>.py     the files default to hardware/

| | |
|---|---|
| `extract.py`, `lines.py`, `lines.json` | the copper of the board file; inductance and capacitance a mm of each layer and width, by `sim/em_lib`'s solver |
| `deck.py`, `parts_ic.py`, `ngspice_lib.py` | decks from the files; models of the parts, each value with its source or "est." |
| `dctap.py` | the DC taps: accuracy, 25 V, supplies off, settling |
| `power.py` | plug-in, unplugging, the regulators, the LEDs' rail |
| `chain.py` | the shift registers' and attenuators' lines as laid: edges, skew, crosstalk, a dead rail |
| `i2c.py` | the I2C lines as laid, by pull-up |
| `hotplug.py` | DC plugged into a jack live, or switched on later |
| `loop.py` | the synthesizer's loop: margins, settling, tolerance |
| `inout.py` | triggers with a metre of cable, the flash, the detectors into the ADC, the crystal |
| `rfchain.py` | the 32 routes and the standards with every part's spread, against `sim/aslaid/cascade.py` |

A deck checks itself where it can: `Deck.level()` stops a run whose copper does not stand at one voltage at DC. It found two mistakes in the decks.
