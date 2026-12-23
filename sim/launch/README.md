# The end-launch SMA on this board's stack

Amphenol RF 132322 on JLC06161H-7628, solved in openEMS with `endlaunch.py` (the connector's coax, flange, pin and legs; the
maker's land; the taper to the 0.32 mm line). 2026-12-23. Not measured.

| inner planes voided under the pad | taper | worst return loss, 1 to 6 GHz | at 6 GHz | at 7 GHz |
|---|---|---|---|---|
| **In1, In2, In3, In4 (built)** | **0.25 mm** | **22.5 dB** | 22.5 dB | 19.2 dB |
| In1, In2, In3 | 0.25 mm | 22.3 dB | 22.3 dB | 19.2 dB |
| In1, In2, In3, In4 | 0.6 mm | 17.5 dB | 17.5 dB | 14.9 dB |

The wanted figure is 20 dB. The taper stands beyond the voids, over the first plane, and is a capacitance: 0.35 mm more of it
costs 5 dB at 6 GHz. The voids are 3.0 x 4.25 mm.

**What the solve assumes and the board must therefore have** (`gen/copper.py`, `launches`): the top pour 1.27 mm from the
centre pad on each side, down to 0.25 mm along the taper; ground pour on the bottom under the pad, unbroken; three ground vias
down each ground pad. Passivity of the solve at 5.8 GHz: 0.986 (the rest is loss and what the run's end at -40 dB leaves).

    ~/.local/micromamba/envs/em/bin/python sim/launch/endlaunch.py --voids In1,In2,In3,In4 --taper 0.25 --threads 5
