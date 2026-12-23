# What the field solves found

All computed (openEMS, PEC copper, dielectrics without loss; loss from the 2D solution). Nothing is measured. Board: commit 0f6db4b, frozen, unless a line says
otherwise. |S11| is seen from the jack.

## Faults and costs, largest first

1. **10 k to ground beside the blocking capacitor (planned for the next board), as the tap's mirror image: about 0.1 pF on the line.** Instrument jack I2 with everything
   behind it up to the line:

   | | 2 GHz | 3 GHz | 4 GHz | 5 GHz | 6 GHz |
   |---|---|---|---|---|---|
   | without (return loss) | 35.8 | 28.8 | 22.7 | 18.1 | 14.6 dB |
   | with it, 0.2 mm track, pads at 0.75 and 1.77 mm | 26.6 | 19.4 | 14.9 | 11.8 | 9.8 dB |

   The resistor's first pad, its track and its ground pad 0.5 mm away are the capacitance, not the 10 k. Variants are being solved.

## The method

- A plain line of the board (0.32 mm, gap 0.25 mm): 49.8 ohm against 50.6 of the 2D solution, whatever the step, once copper edges stand a sixth of a step outside a
  mesh line. On a mesh line it was 47.1 (0.09 mm step) and 48.4 (0.045 mm).
- Relative permittivity of that line: 3.12 at 0.09 mm, 3.18 at 0.045 mm, 3.23 extrapolated; the 2D solution has 3.24 at 3 GHz. chain.py puts the difference back.
- Power that leaves a window by its ports: 0.998 to 1.002 of what goes in on a line, 0.97 to 1.00 at a jack (the rest is radiated).
