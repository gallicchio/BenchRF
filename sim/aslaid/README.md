# The routed board's own copper, solved and chained

**Nothing here is measured.** `cascade.py` is the gate before an order; it reads `hardware/BenchRF.kicad_pcb` and exits 1 on a finding.

    ~/.local/micromamba/envs/em/bin/python sim/aslaid/cascade.py             prints everything below; writes routes.json
    ~/.local/micromamba/envs/em/bin/python sim/aslaid/windows.py list        the windows of the board that openEMS solves, 2 to 5 minutes each
    ~/.local/micromamba/envs/em/bin/python sim/aslaid/jack_group.py show     the parts behind each jack, solved with and without an opening under them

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

## The parts behind each jack

The blocking capacitor, the 1 M tap and the ESD diode have pads wider than the line. An independent review solved them and found 10.4 dB at 6 GHz where
this page had an estimate worth 15. Their ground (In1) is now opened under them (`GROUP` in `gen/launch_geom.py`), with a patch of ground and no
tracks on In2 below. Return loss of the group alone, solved by `jack_group.py` with a plain line on both sides:

| Jack | No opening: 1, 3, 6 GHz | As the board has it |
|---|---|---|
| board ports, odd: capacitor, tap, diode | 24.4, 15.2, 10.4 dB | 41.7, 31.8, 25.3 dB |
| board ports, even: the same, the diode on the other side of the line | 25.0, 15.7, 10.9 dB | 50.7, 40.6, 32.7 dB |
| instruments: capacitor, tap | 29.3, 19.8, 14.0 dB | 51.9, 41.9, 32.1 dB |
| expansion and AUX: capacitor | 35.3, 25.7, 20.1 dB | 51.0, 42.5, 38.5 dB |
| the plain line itself, for the method's floor | 60.2, 50.7, 45.9 dB | |

The odd and even ports differ by about 0.03 in reflection, which is also what two meshes differ by; the cascade takes the worse. The diode is its typical 0.13 pF; with the largest, 0.2 pF, the cascade adds the rest. The capacitor is taken as a short. `jack_group.py keep` writes
`jack.json`, which `cascade.py` chains.

## What is estimated in it

- The switches' reflections: the data sheet's typical size, any phase. 400 draws a route; the middle and the 95th of 100 are given. That is a draw's odds, not a bound.
- The launch comes from `sim/field` by `launch_keep.py`, in 50 ohm. It was solved without loss, so 5.5 mm of the line's loss is charged for its copper.
- Isolation: every piece of coupling added in phase, less the loss on the way. The true figure should be better.
- The attenuator link, the meter's and the source's path are not chained here.
