# BenchRF rev A: design review, Claude Opus 5.6

See [`RUN.md`](RUN.md) for the times, the commit and who the reviewer is. **The reviewer is the board's author:** this does not replace a reader from outside.
Nothing here is measured. "Computed" uses the repository's own solved figures unless it says otherwise.

## 1. Verdict

**No blocker found: the board can be ordered as it is.** One claim is wrong and needs its limit written down: the attenuator link is not good to 63.5 dB at 6 GHz.

1. The link leaks round its own attenuators. At 6 GHz a setting is within 1 dB only to about 21 dB for a middling pair of ports, 8 dB for the worst.
2. No check notices a pull-up, strap or setting resistor on the wrong net. All of them are right today (144 looked at), but "terminated with no firmware" rests on them.
3. There is no fiducial on the board, and the assembly remark allows an order without rails.

If a board were dead on arrival, the likeliest causes are ones no file can show: a jack or a paddle soldered badly by the assembler, a part turned in placement
(16 kinds not yet seen in JLCPCB's preview), or a fault in `hal_rp2350.c`, which no test runs.

## 2. Findings

| No. | Severity | Confidence | Where | Finding | Smallest fix |
|---|---|---|---|---|---|
| 1 | major (the claim, not the board) | likely (computed) | `README.md:20`, `docs/COMMANDS.md:101-112`, `PLAN.md:105` | the link's "0 to 63.5 dB" does not hold at 6 GHz, nor at 1 GHz for the worst ports | `patches/01_link_range.patch`: state the range |
| 2 | note | verified | `sim/aslaid/cascade.py`, `leaks()` | one of two ways through two open switches is counted: 46 dB, not 47, for the worst pair at 6 GHz | `patches/02_two_ways.patch`, then the figure in `README.md`, `PLAN.md`, `docs/REV_A_RISK.md` |
| 3 | minor | verified | `build.py`, the checks | resistors and capacitors on a wrong net pass the pin audit and mostly the path walk | `patches/03_straps_check.patch`: a check of 144 such places |
| 4 | minor | verified; its effect suspected | `hardware/BenchRF.kicad_pcb`, `mfg/make_release.py` | no fiducials, and the remark says "rails on the short edges only, or none" | take ", or none" out of the remark; three fiducials in the next revision |
| 5 | note | verified | `gen/circuit.py`, `dc_sense()` | the comment says +-26 V fits; the range is -25.0 to +27.5 V | correct the comment |

## 3. The findings in full

### 1. The link's range (major, as a claim)

The link joins trunk 1 to trunk 4 through two PE43711. The same two trunks also couple directly, past the attenuators. `work/iso.py` takes the
repository's coupling figures with finding 2 corrected. The link's path without attenuation is 12 to 14 dB at 1 GHz and 18 to 22 dB at 6 GHz (`docs/COMMANDS.md`); the middle is used.

| | Leak | Under 1 dB of error to a setting of | Under 3 dB |
|---|---|---|---|
| 1 GHz, worst pair (B4, B5) | 61.9 dB | 29.6 dB | 38.2 dB |
| 1 GHz, middle pair | 88.8 dB | 56.5 dB | 63.5 dB |
| 6 GHz, worst pair (B4, B5) | 47.7 dB | 8.4 dB | 17.0 dB |
| 6 GHz, middle pair | 60.3 dB | 21.0 dB | 29.6 dB |
| 6 GHz, best pair | 61.8 dB | 22.5 dB | 31.1 dB |

Every piece of coupling is added in phase, so the true leak should be smaller. Coupling between the lines at the attenuators themselves is not in it. Someone who
sets 50 dB at 6 GHz gets a wrong level and no warning. The hardware needs no change. On the first board, measure the link at 0, 20, 40 and 63.5 dB on a near and a far pair.

### 2. The second way through two open switches (note)

With Ia-Bj and Ic-Bl on, Ia's signal reaches the other route through Ta's off throw and then Pl's, and also through Pj's off throw and then Tc's. `cascade.py`
adds one (29 dB twice at 6 GHz, the least in DOC-75785-5, Table 3, pp. 4-5). With both: worst pair 59.3 dB at 1 GHz (was 59.5) and 45.9 dB at 6 GHz (was 46.8);
middle pair 88.3 dB (was 94.3) and 59.6 dB (was 65.6). No further pair falls under its target, and the gate still exits 0.

### 3. The checks do not see passives (minor)

`work/plant_net.py` puts 12 wrong connections, one at a time, into a copy of the schematic's netlist and reads each back to be sure it landed. The untouched netlist passes.

| Planted | Pin audit | Proposed check |
|---|---|---|
| LS of a switch to 3.3 V | catches | passes |
| VDD of a switch on the other 3.3 V rail (harmless) | passes | passes |
| the registers' OE pull-up to ground; a switch's V4 pull-up to ground; two ADC addresses; TADJ; CLPF; RSET; the crystal's resistor; the LEDs' diode; TUNE before the last pole | passes all 10 | catches all 10 |

`work/plant_walk.py` does the same to the board file for the path walk: it catches V4's pull-up, a load and a DC tap on a wrong net, and misses OE, TADJ, the ADC address, TUNE and a register's OE pin.
In the source (`work/plant.sh`), `gen/circuit.py` passed OE's pull-up to ground, TADJ to the supply and the second ADC at the first one's address.
The worst of these is OE: its pull-up on ground would let 13 registers drive 26 switches with random bits at every power-up, and every gate would pass.
The patch adds `tools/straps_check.py` to `build.py`'s checks. It applies to a fresh clone and passes there.

### 4. No fiducials (minor)

The board file has none, and no document says why. JLCPCB can put them on rails it adds, but the remark to paste allows "none". The finest parts are a 0.4 mm QFN and 26 QFNs at
0.5 mm. The author's GPiBridge has none either. Whether JLCPCB would refuse or manage was not checked.

### 5. The DC range (note)

The pin sits at (V/1M + 2.5/100k) / (1/1M + 2/100k) = 1.190 V + 0.0476 V a volt: 0 V at -25.0 V and 2.5 V at +27.5 V. The rated 25 V is inside it by nothing on the negative side.
A jack below -25 V reads -25 V, and is refused as live all the same.

## 4. The brief's questions, by number

- **A1.** No fault. `gen/circuit.py` gives 254 mA typical from USB; the firmware asks for 500. The LEDs run at 24/255 at most (`panel.c`). U4 at the synthesizer's 200 mA maximum: 0.39 W, 73 C of rise at 187 C/W (SBVS338, section 5.4). Inrush not simulated.
- **A2.** No fault. Values against Raspberry Pi's guide: coil 3.3 uH (its direction is the generator's note, pad 1 to 1.1 V, not compared again), 33 ohm and 4.7 uF on VREG_AVDD, 15 pF and 1 k at the crystal. An empty chip starts in its USB bootloader. The chip's pull-down fault (RP2350-E9) is handled in `hal_pin_off()`.
- **A3.** No fault. All 26 switches have V1 to V3 pulled down and V4 up (`work/states.py`). OE sits at 2.88 V in reset against about 2.33 V needed. With the logic supply off and the RF supply on, the controller's pins stand 3.63 V (data sheet, "Voltage at IO (FT)", IOVDD = 0 V).
- **A4.** Only in part. +20 dBm into a 49.9 ohm load is 0.100 W against its 0.105 W: inside, with no margin when hot. The detector sees about +8 dBm. 25 V plugged in live stays the known risk.
- **A5.** Not examined beyond the commands' refusals and their tests.
- **B1.** The method reads as sound; the standards' parasitics at 6 GHz were not solved.
- **B2.** Finding 2. Loss was not worked out by hand.
- **B3.** Finding 1. The meter's pad is 49.9 ohm and 11.6 dB from its resistors, as documented. The source's level was not derived.
- **B4.** Finding 5. The reference's load costs 0.44 % of gain (110 ohm output, eight dividers), already in `docs/PIN_AUDIT.md`.
- **B5.** 10 nF is 1.6 ohm at 10 MHz: small beside 50 ohm.
- **C1.** No fault: pins, RSET and the loop, derived again (section 6).
- **C2.** AD8317 and PE43711 against their data sheets: no fault. The others by placed pads and supplies only.
- **C3.** The LED line's four times (300/950 and 650/600 ns) are inside the data sheet's. The chain's clock edge was not simulated.
- **C4.** The DC divider and the meter's pad: done. The splitter: not done.
- **D1, D2.** `cascade.py`: at least 93 % of ground under every line; 70 RF vias with 2 to 5 ground vias each. Every switch's paddle has 9 plated holes. A second method for the impedance was not run.
- **D3, D4.** Looked at round the synthesizer and the controller, with distances by `work/near.py`: no fault. CP_OUT crosses under the synthesizer on layer 3, between grounds.
- **D5.** The rules (0.127 mm, 0.2 mm holes, 0.35 mm vias) were read, not compared with JLCPCB's page.
- **E1.** Built in the clone from saved prices: exit 0. Gerbers were not opened in a second viewer.
- **E2.** Not done: the jack's drawing is a picture and was not measured again.
- **E3.** Finding 4.
- **E4.** Not done.
- **E5.** The case builds with 0 faults (exit 0). Its closest place is 0.30 mm, between base and board. It has not been printed.
- **F1.** Read whole: no fault found. It has still never run.
- **F2.** The switches go to "all off" between settings, and a chain that does not read back ends with OE high (`switches.c`). Tests cover two instruments at one port, live DC, and a source that fails.
- **F3, F4.** Not examined again; 159 tests pass.
- **G1.** Order it after an outside review. What will be missed first is a link that is good at 6 GHz.
- **G2.** Findings 1, 2 and 5. The order script's default is 2 assembled boards; the recommendation is 3, so give it `--assembled 3`.
- **G3.** Finding 3.

## 5. The four audits

| Audit | How | Result |
|---|---|---|
| Every power pin by voltage | the repository's pin audit, 525 rows; U11, U61, U63, U65 by eye from the placed pads | 0 faults |
| Every pair and ordered set | path walk against the firmware's tables; USB, I2C and the LED chain in the netlist | 0 faults |
| Pad 1 of every connector and chip | `work/pads.py`, one of each kind; pins compared with data sheets for the four RF chips | 0 faults; JLCPCB's preview still has to be looked at |
| Every state by itself | `work/states.py`: blank, in reset, bootloader, firmware running | terminated in each |

## 6. Checked and right

- U11 (PE42482) as placed: all 24 pins and the pad against Table 9 and Figure 23 (DOC-75785-5, p. 19); land pattern against Figure 24 (p. 20). LS (pin 1) is on ground.
- U61 (PE43711) as placed: against Table 9; the unused parallel bits are on ground, as its note 1 asks.
- U65 (MAX2871) as placed: all 32 pins and the pad against its pin description (19-7106 rev 4, pp. 11-12).
- Synthesizer loop, derived again by `work/loop.py` from RSET, charge-pump code 3 and 100 MHz/V: 123 kHz and 48.8 degrees at N = 120, 69 kHz and 51.3 degrees at N = 240. The firmware's comment says the same. From 60 to 150 MHz/V the margin stays above 42 degrees.
- CLPF of the AD8317 goes to ground through 1 nF: its data sheet asks for a ground-referenced capacitor (rev D, p. 12).
- `build.py --only checks`: exit 0. Firmware: 159 passed. The order package: exit 0, 0 DRC errors.

## 7. Could not check

- Anything measured. Whether JLCPCB takes the board without fiducials or rails. The jack against its drawing. The questions marked "not" in section 4.
- `design_reviews/README.md` lists the earlier reviews' findings. It was read after findings 1 to 3 were written and before the rest; no finding here comes from it.

## 8. Publishing concerns

None found in what this review adds: no data-sheet pages, no paths of one machine.

## 9. Commands, scripts, patches

All run in `project/`. `work/`: `loop.py`, `iso.py` (field-solver Python); `pads.py`, `near.py` (KiCad's Python); `nets.py`, `states.py`, `plant.sh`, `plant_net.py`, `plant_walk.py` (Python 3).
`patches/`: `01_link_range`, `02_two_ways`, `03_straps_check`; the three apply together to 27efc6b.
