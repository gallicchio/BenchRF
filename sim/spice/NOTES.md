# SPICE notes, in the order they were found

Of the frozen board and netlist of commit 0f6db4b, unless a section says otherwise. Computed, not measured. "est." marks a value without a source.

## a. DC taps (`dctap.py`)

**1.1 M / 100 k / 100 k and a buffer is right. Three details decide whether it works:**

1. **Nothing between the buffer and the ADC but 0 to 100 ohm, and no capacitor at the ADC pin.** The ADC's 25 pF is then steady within 1.1 us. With
   100 ohm and 1 nF there, a 1 MHz op amp overshoots 40 % and every sample is 0.05 V off at the jack; with 1 nF alone 56 %.
2. **The two 100 k: 0.1 %.** With 1 % an empty jack reads 1.25 V +-0.33 V, outside the 0.95 to 1.55 V window before it is zeroed, and the zeroing (0.30 V)
   refuses it. With 0.1 %: +-0.07 V. The 1.1 M can stay 1 %: it only scales.
3. **C8xx1: 10 nF in place of 100 nF.** After 3.3 V is connected, the reading counts as empty or harmless for 0.68 ms with 100 nF, 0.07 ms with 10 nF; a -5 V
   level 1.4 ms against 0.16. The firmware's four readings take 0.5 ms.

| Everything at its limit | open | 0 V | 3.3 V | +25 V | -25 V |
|---|---|---|---|---|---|
| as built, ADC leakage +-1 uA (typical; no maximum given) | +-1.32 V | +-1.27 | +-1.29 | +-1.48 | clips |
| 1.1 M, buffer of 1 nA and 2 mV, all 1 % | +-0.33 | +-0.33 | +-0.35 | +-0.56 | -0.78 +0.36 |
| the same, the two 100 k 0.1 % | +-0.07 | +-0.08 | +-0.10 | +-0.32 | -0.54 +0.11 |

- **As built there is a second error that the zeroing cannot remove:** the ADC's own 25 pF draws charge at every conversion. If it starts from 0 V each
  time (est., the worst), an empty jack reads 0.01 V low the first time, 0.03 V the fourth and 0.22 V the 64th. Zeroing averages 64 readings, a check 4.
  The buffer removes it.
- **The reference's 110 ohm** droops 11 mV with eight empty jacks and 21 mV with all at -25 V. The ADC measures against the same pin, so half stays half;
  a jack's reading grows by up to 0.8 % (0.2 V at 25 V).
- **25 V, any supply state:** at most 19 uA a jack go into the protection diodes, of the ADC as built or of the buffer. On: 0.10 to 2.28 V at the tap, in range.
  Reference off, or board unplugged, and -25 V: the tap sits at -0.58 V, a diode conducts. As built that is the ADC (no rating given); an op amp usually
  allows 10 mA: **take one whose data sheet says so.** +25 V into an unplugged board lifts its 3.3 V rail to 0.1 V.
- Needed of the op amp: bias under 1 nA at 85 C, offset under 2 mV, inputs and output to both rails at 3.3 V, 1 MHz.

## b. The LEDs' supply and plug-in (`power.py leds inrush`)

- **The bleed resistor works: 2k2 keeps VLED at 5.11 V or less** from 5.5 V, with a diode ten times leakier than usual at 85 C; 4k7 gives 5.16, 10 k 5.20. Without one:
  5.50 V, over the LEDs' 5.3. At VBUS 4.5 V and all light the firmware allows (78 mA): 3.58 V, less 0.09 V along the track; limit 3.3.
- **FAULT: plugging in rings VBUS above the regulators' 6.5 V absolute maximum.** Ceramic capacitors behind a cable: 6.4 V from 5.25 V, 6.7 to 7.0 V from 5.5 V, and
  VLED 5.4 to 6.0 V. **Fix: 0.47 ohm (0805) in the 5 V behind J51, before everything:** 5.35 V at most, VLED 4.6; it costs 0.14 V at 0.3 A. (Cable: 0.08 to
  0.25 ohm, 0.3 to 1.2 uH, est.)
- **USB's 10 uF is passed:** 17 uF as marked (90 uC in the first 50 us; 50 allowed), about 11 uF with what the capacitors have at 5 V. C906 at 1 uF: 13.5 marked.
  Usual in practice, and not a danger to the board; to meet it, C906 1 uF and C1000 1 uF.

## e. The regulators when VBUS goes (`power.py collapse`)

| VBUS | OUT above IN | flows back, each |
|---|---|---|
| unplugged | 0.01 V: OUT follows IN down through the channel | 0 to 12 mA |
| the host's switch turns it off, 100 ohm to ground | 0.55 V (limit 0.3), for tens of ms at microamps | 10 to 20 mA at first (TI: 15) |
| pulled to 0 in 10 ms / in 1 ms | 0.6 / 0.7 V | 60 to 130 / 530 to 610 mA |
| shorted by the cable / at the jack | 1.2 / 2.2 V | 4 to 6 / 11 A for microseconds |

- **Plain unplugging is safe.** A host that switches the port off is at the limit, a short is far over it.
- **One Schottky diode (SS14's class) from VBUS to the three regulators' inputs, with C21, C31 and C41 behind it, ends all of it:** 0.01 V in every case, and IN stays
  above 4.0 V at VBUS 4.5. Leave D100 on VBUS itself. The Schottky alone does not stop the ringing at plug-in: it needs the 0.47 ohm of b.

## c. The controller's lines into parts on 3V3_RF (`chain.py`)

**330 ohm at the controller in each of SR_CLK, SR_LATCH, SR_OE_N, SR_DAT, RF_CLK, RF_DAT, ATT1_LE and ATT2_LE, and 330 ohm at U83 in SR_RD.** One value; R702 and
R703 change from 33. As laid (297, 328 and 319 mm with 13 loads; RF_* and ATT*_LE about 100 mm). The controller's pad is not specified as a source, so three
were run: 25 ohm and 1 ns ("fast"), 45 ohm and 2.5 ns ("usual"), 110 ohm and 5 ns ("slow"), all est.

| Series R, fast driver | SR_CLK steps back near the threshold | SR_LATCH | SR_OE_N |
|---|---|---|---|
| 0 (as SR_OE_N is) | 0.40 V | 0.34 | 0.32 |
| 33 (as clock and latch are) | **0.21 V for 2.8 ns, 4 of 26 edges** | 0.07 | 0.17 |
| 68 / 100 | 0.16 / 0.21 | 0.40 / 0.26 | 0.21 / 0.09 |
| 220 | 0.08 | 0.04 | 0.02 |
| **330** | **0.00** | **0.03** | **0.01** |

- **A clock edge that steps back can clock a register twice.** The 74HC595 has no hysteresis in its data sheet. With the usual driver 33 ohm is clean, so this
  may never show; with a fast one it would, now and then. Matching the line (33 to 100 ohm) does not cure it: the branches reflect. 330 ohm makes the
  line's 90 pF the slow part, so it does not depend on how the new board is routed.
- **What 330 ohm costs:** clock edges arrive after 20 to 30 ns and pass the undefined band in 26 to 37 ns (183 allowed). The firmware's half clock is 150 ns: enough.
  The next register is clocked at most 0.3 ns later, 5 ns if two thresholds differ by 0.2 V; the data it takes change 19 ns after the clock (typical). SR_OE_N's
  low rises to 0.28 V against R701 (0.99 allowed). **Do not shorten the half clock under 100 ns.**
- **FAULT: RF_CLK, RF_DAT and the two LE lines have nothing in series and overshoot by 1.1 V with the fast driver: 4.4 V at the PE43711, 3.6 V absolute maximum.**
  With the usual driver 0.1 V. 33 ohm or more ends it.
- **3V3_RF shorted while the controller drives high:** SR_DAT 50 mA into one pin (20 allowed), SR_OE_N 94 mA from one controller pin, clock and latch 43. With 330 ohm
  7 mA each. 3V3_RF merely off: 1 to 2 mA a line, and the lines hold it up at 2.6 V (2.4 with 330 ohm): **the switches are then half alive.** The firmware should drive
  these lines low if 3V3_RF is missing. SR_RD with 3V3_D missing: about 30 mA into the controller, 7 with 330 ohm (by hand).
- Lines side by side: at most 0.13 V (SYN_CLK to SYN_LE, 58 mm at 0.15 mm), SR_CLK to SR_LATCH 0.11 V: harmless.

## d. I2C at 400 kHz (`i2c.py`)

**2k2.** SDA (198 mm, 28 pF, five pins) rises in 202 ns with 4k7 and usual pins (5 pF, est.), in **360 ns with 10 pF pins: over the 300 allowed.** With 2k2: 95 and 153 ns. Low level at
most 0.18 V (0.4 allowed), 1.5 mA. SCL: 286 ns with 4k7 at worst, 125 with 2k2. 3k3 passes too (239 ns) with less to spare.

## a, b and e again, with the parts as they are drawn now

Netlist made from `gen/circuit.py` as it was at 13:47 on 2026-12-23 (R908, D90, R1000, U96 to U98, new C906, C1000, taps). **Everything passes.** `dctap.py netlist`, `power.py`.

| | now | limit | before |
|---|---|---|---|
| Plug-in ringing: regulators' input / VBUS / VLED, 5.5 V | 4.98 / 5.33 / 4.56 V | 6.5 / - / 5.3 | 7.0 / 7.0 / 6.0 |
| Plug-in charge, first 50 us, capacitors as marked | 51 uC = 9.8 uF | 10 uF | 17 uF |
| OUT above IN, any collapse or short, back current | 0.01 V, 16 mA through the channel, not the diode | 0.3 V, 15 mA (TI's rule for the diode) | 2.2 V, 12 A |
| VLED in the dark from 5.5 V | 5.11 V | 5.3 | 5.50 |
| Regulators' input at 4.4 V on the connector, 299 mA, worst diode | 3.89 V | 3.50 | |
| VLED then, all light, before its track's 0.09 V | 3.45 V | 3.3 | |
| Empty jack | +-0.07 V | +-0.30 | +-1.32 |
| ADC's sampling charge at an empty jack | none left after 0.8 us | 2.5 us | 0.22 V of drift |
| After 3.3 V is connected, seen after | 0.08 ms | | 0.68 ms |
| +-25 V, 3.3 V on, off or falling in 10 ms: into the op amp's diodes | 16 uA a jack | 10 mA | 19 uA into the ADC |

- **TLV9004** (its data sheet): 2 mV at most from -40 to 125 C, 5 pA, 1 MHz, 1.2 k open loop. The model overshoots as its figure 7-24: 25 % at 200 pF (20 there), 11 at 100, 0 at 40.
  The ADC's 25 pF and 10 pF of track (est.) are harmless. **Keep a test probe or anything over 100 pF off the ADC_x nets.**
- The least margin is VLED at a weak port with all light on: 0.06 V after the track. The LEDs only dim or miss a colour there; the firmware's limit of 78 mA must stay.
