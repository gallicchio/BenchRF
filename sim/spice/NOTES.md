# SPICE notes, in the order they were found

Of the frozen board and netlist of commit 0f6db4b. Computed, not measured. "est." marks a value without a source.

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
