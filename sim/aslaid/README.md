# The routed board's own copper, solved and chained

**Nothing here is measured.** `cascade.py` is the gate before an order; it reads `hardware/BenchRF.kicad_pcb` and exits 1 on a finding.

    ~/.local/micromamba/envs/em/bin/python sim/aslaid/cascade.py             prints everything below; writes routes.json
    ~/.local/micromamba/envs/em/bin/python sim/aslaid/windows.py list        the windows of the board that openEMS solves, 2 to 5 minutes each

## What the solved windows say

| Window | At 1 GHz | At 6 GHz | Used for |
|---|---|---|---|
| `via`: one signal via with its ground vias, as laid | S11 -39.9 dB | -24.5 dB | every route: `via.json`, by `windows.py keep` |
| `via_pair`: two signal vias of different nets, 1.3 mm apart | | they couple at -34.5 to -37.7 dB | isolation: 0.0145 a pair |
| `side`: two lines side by side on the bottom, 1.3 mm apart, with the bus's ground vias between | | far end 0.00144 a mm: -26 dB over 35 mm; near end at most -46 dB | isolation, a mm |
| the same with 3 ground vias in place of 24 | | far end -19 dB over 35 mm | shows what the vias are worth: 7 dB |

`via_pair` and `side` were solved on the board of commit 92dcf99, before its tracks were ordered again; they are used as figures a via and a mm.
In `side` the solver's absorbing walls keep the pair coupled, so the near end reads the pair's coupling at every frequency: the far end's own part
is taken in quadrature (`far()` in `windows.py`).

## What is estimated in it

- The group at each jack: 0.05 pF for the capacitor's and the tap's pads, the ESD diode's 0.13 pF as a lumped part. Not solved.
- The switches' reflections: the data sheet's typical size, any phase. 400 draws a route; the middle and the worst twentieth are given.
- Isolation: every piece of coupling added in phase, less the loss on the way. The true figure should be better.
- The attenuator link, the meter's and the source's path are not chained here.
