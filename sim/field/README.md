# Every RF connection of the board, solved in 3D

openEMS on windows of the board file, joined into the whole matrix. One level finer than [`../aslaid`](../aslaid/README.md), which solved one via, one pair of
lines and the parts behind a jack, and guessed the phases between them. What it found is in [`NOTES.md`](NOTES.md). **All of it is computed; nothing is measured.**

    PY=~/.local/micromamba/envs/em/bin/python
    $PY sim/field/windows.py [NAME ...]        the windows: ports, cells, hash, which are solved
    setsid nohup $PY sim/field/run.py serve &  solves what build/field/todo.txt names, in that order (run.py says more)
    $PY sim/field/proof.py                     the method against known answers
    $PY sim/field/switch.py                    the PE42482 as a circuit, fitted to its data sheet
    $PY sim/field/chain.py                     all windows, switches and lines joined: the 32 routes, the links, two routes at once: routes.json

`EM_BOARD=` names the board file: always a frozen copy. A result's file name holds a hash of its window's copper, parts and mesh, so a changed board solves again
only the windows that changed. Raw results stay in `build/field/` (git ignores it).

## What a window is

| Window | Holds | Ports |
|---|---|---|
| `jackB1`..`8`, `jackS11`.. | jack in 3D (coax, flange, legs, pin), launch, blocking capacitor, DC tap, ESD diode, the line's bends | coax, line |
| `col1`..`8` | a board port's E and P switches, their standards, the line between them, the ends of its lines | every RF pad, every line |
| `T1M1`, `T2`, `T3`, `T4M4` | the trunks' switches, at the outer two the M switch with them | the same |
| `X1`..`X4`, `X3S` | the expansion switches; at X3 the source's star and the reflectometer's detector | the same |
| `via1_NET`, `via2_NET` | a via of the bus with its ground vias and its neighbours | lines |
| `meter`, `link`, `vco` | the meter's pad to the AD8317, both attenuators, the synthesizer's outputs | pads, lines |

A chip is a port of 50 ohm from each pad's inner end to the paddle. Two windows that share a line meet at one plane in the middle of a straight piece of it. What
lies between two windows is plain line: length by the 2D solution of [`../lines`](../lines).

## The method's error

See [`NOTES.md`](NOTES.md), "The method".
