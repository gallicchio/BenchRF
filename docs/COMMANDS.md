# BenchRF: the commands

Over USB, as a serial port (any baud rate). A line ends with a newline and is at most 511 characters. **Every example here is
run by a test** (`firmware/test/test_docs.py`): `→` is the reply, `✗` the error that is queued, `...` something that varies, `#` a remark.
Each section starts from `*RST`.

- **Only queries (`?`) answer.** A command that fails, and a query that fails, says nothing: ask `:SYSTem:ERRor?`. A command that fails
  changes nothing.
- Capitals are the short form: `:ROUT`, `:ROUTe` and `rout` are the same, `:ROU` is nothing. The first colon may be left out.
- Parameters are separated by commas, blanks or both. Units may be written: `2.4GHz`, `250ms`, `-10dBm`.
- Several commands in one line are separated by `;`, each written in full. Their answers come in one line, separated by `;`. What follows one
  that fails is not done.
- *Instruments* are `1` to `4` or `I1` to `I4`, *board ports* `1` to `8` or `B1` to `B8`.
- **The switches move together:** all that change go to "off, everything terminated" on one edge, and to their new throws on a second one, about
  0.1 ms later. The pattern is read back through the shift registers before and after each edge.

## How much it stands

| Where | At most | Because |
|---|---|---|
| **Any RF jack, whatever the board does** | **+20 dBm from 100 MHz, +18 dBm below** | a port that is off ends in 50 ohm inside its switch, which takes 20 dBm from 100 MHz and 18.5 dBm at 10 MHz; the switches may change over under 20 dBm (above 100 MHz; not specified below). The 50 ohm loads, 0.105 W, get about 70 mW of it at most |
| **DC on any RF jack** | **25 V, connected before it is switched on** | plugged in live, it charges the 10 nF at the jack through the switch. Up to 5 V may be plugged in live (estimate) |
| From one jack to another, on a route that stays | +30 dBm from 100 MHz, +28 dBm at 10 MHz, into a good match | the switches' data sheet. See below |
| A port that the source is connected to | about +5 dBm coming in | the source's chip |
| TRIG IN | 0 to 5 V | |

**Above that, switch the RF off before every command and before the USB cable is pulled.** Whatever goes wrong or changes, the board turns all
switches off, for a moment or for good: a new route, a step of a list, `*RST`, `*TST?`, the meter's limit, a watchdog reset, lost power. The signal
then ends in a switch's own 50 ohm, which 22 dBm destroys. `:METer`, `:MEASure:POWer?`, `:LINK` and every standard hold to +20 dBm.

TRIG OUT is a 3.3 V logic level behind 50 ohm, for a high-impedance input.

## Routes: which instrument is where

```
:ROUTe 1,B3                     # instrument 1 to board port 3; where it was before is left
:ROUTe? 1                       → B3
:ROUTe 2,B5,3,EXPA              # several at once: all of them or none
:ROUTe?                         → B3,B5,EXPA,NONE,NONE,NONE     # I1, I2, I3, I4, AUX1, AUX2
:ROUTe 4,B3                     ✗ -221     # one port, one instrument
:ROUTe:CLEar 3                  # one of them off
:ROUTe:CLEar                    # everything off: routes, link, meter, the source's port
```

Destinations: `B1` to `B8`; `EXPA`, `EXPB` (the instrument's own two expansion jacks, to the next board); `SHORT`, `OPEN`, `LOAD`, `R100` (on this
board, before the port switches); `NONE`.

**What an instrument sees when it is not connected:** 50 ohm. I1, I4, AUX and the expansion jacks get it from the switches themselves, also with no
firmware running. I2 and I3 get it from a resistor to which the firmware sends them, at power-up and whenever they are free: `:SYSTem:SWITches?` then
has `T2 X,X2 LOAD` for I2 and `T3 X,X3 LOAD` for I3 where it has `OFF` for the rest. Until the firmware runs, those two see an open.

The AUX jacks sit on the same switches as instruments 1 (AUX1) and 4 (AUX2) and can take their places:

```
:ROUTe AUX1,B2                  # what is plugged into AUX1 is at port 2; instrument 1 must be NONE
:ROUTe:CLEar
:ROUTe 2,AUX2                   # an instrument out through AUX2, by the THRU of the first free pair of ports
:ROUTe? 2                       → AUX2/B1
:ROUTe 2,AUX2/B7                # or by the pair of your choice; the board's jacks B7 and B8 stay terminated
```

**DC:** no instrument, link or source is connected to a port with more than the limit on it (0.5 V, either sign) unless the command ends in
`FORCE`. A jack with nothing on it floats to +1.25 V through the board's own resistors, so **anything from 0.95 to 1.55 V is taken for an empty jack**
and let through. That does the switches no harm, because every jack has a 50 V blocking capacitor: but do not read `OPEN` as "nothing is there".

```
:LIMit:DC 1.2                   # volts, 0 to 25
:LIMit:DC?                      → 1.200
:MEASure:VOLTage? B4            → 1...,OPEN     # an empty jack; or for example 3.312,DC. Also I1 to I4
:ROUTe 1,B4,FORCE               # whatever is there
```

**Zero the DC readings once on every new board.** The resistors' 1 % moves a jack's reading by up to 0.26 V, which is half the limit. With **nothing
plugged in at any jack**, what each should read is known:

```
:MEASure:VOLTage:ZERO           # reads all twelve and keeps what they are off by, in the flash: for good, not until *RST
:MEASure:VOLTage:ZERO?          → 0.052,...     # what is taken off now, in volts: B1 to B8, I1 to I4. All 0.000: never zeroed
:MEASure:VOLTage:ZERO:CLEar
```

It refuses (101), and keeps what it had, if any jack reads more than 0.30 V from 1.25 V. A bias of 1 to 1.5 V on a jack would pass for its zero.

## Standards: what a port shows

```
:PORT 3 SHORT                   # what the instrument at port 3 sees: JACK, SHORT, OPEN, LOAD, R100, R25, THRU
:PORT? 3                        → SHORT
:PORT 3 JACK                    # back to the board. FORCE if there is DC
:PORT 5 THRU                    # joins ports 5 and 6 (1-2, 3-4, 5-6, 7-8) on the board's side; sets both
:PORT? 6                        → THRU
:PORTS?                         → 8
:BOARd 2 OPEN                   # what the board at port 2 sees while no instrument is there: TERM, SHORT, OPEN, LOAD
:BOARd? 2                       → OPEN
:ROUTe 1,B2                     ✗ -221
```

`TERM` is the switch's own 50 ohm and what every port shows with no firmware running (without power: the data sheet does not say). `LOAD` is a resistor of its own. While an instrument
sees a standard, the board's jack is terminated.

## The link: two board ports through 0 to 63.5 dB

```
:LINK 2,7,20                    # ports 2 and 7, 20 dB, in steps of 0.25. Takes the places of instruments 1 and 4
:LINK?                          → B2,B7,20.00
:LINK:ATTenuation 3.5
:LINK:ATTenuation?              → 3.50
:LINK:CLEar                     # and the attenuators back to 63.5
:LINK?                          → NONE
```

The figure is what the attenuators are set to. The path itself adds 12 to 14 dB at 1 GHz and 18 to 22 dB at 6 GHz (computed). The attenuators cannot be read back.

**How far it can be trusted.** Some of the signal goes round the attenuators, from one half of the link to the other. For less than 1 dB of error (computed, not measured):

| | a middling pair of ports | the worst pair, B4 and B5 |
|---|---|---|
| 1 GHz | to a setting of 56 dB | 29 dB |
| 6 GHz | 21 dB | 8 dB |

## Power and the meter

```
:MEASure:POWer? 3,2.4GHz        → ...,UNDER     # dBm at the jack of port 3: goes there, reads, puts everything back
:METer:PORT 3                   # stays there. Takes instrument 1's place
:METer:PORT?                    → B3
:METer:POWer? 900MHz            → ...,UNDER
:METer:FREQuency 900MHz         # for readings without one, and for the limit. UNKNOWN: the limit then holds at any frequency
:METer:FREQuency?               → 900000000
:METer:POWer?                   → ...,UNDER
:METer:CORRection 3,-1.5        # dB added to what is read at port 3, -30 to 30
:METer:CORRection? 3            → -1.50
:LIMit:POWer 0                  # dBm at the meter: above it, it is disconnected at once, with error 102. -30 to 5.5
:LIMit:POWer?                   → 0.00
```

After the comma: `UNCAL` in range, by the AD8317's data sheet (typical slope and intercept) and by the computed losses of the pad (11.9 dB)
and of the path: expect 3 to 4 dB of error; `CORR` the same with your correction; `UNDER`, `OVER` outside what the
detector tells within 1 dB. At the jack the range is about -36 to +10 dBm at 1 GHz.

## The self-test source

```
:SOURce:FREQuency 2.45GHz       # 23.4375 MHz to 6 GHz
:SOURce:FREQuency?              → 2450000000    # what it really gives, to the nearest 6.25 kHz or better
:SOURce:POWer 2                 # the chip's setting: -4, -1, 2 or 5 dBm by its data sheet. About 10 dB less at the switches
:SOURce:POWer?                  → 2
:SOURce:STATe ON
:SOURce:STATe?                  → ON
:SOURce:LOCKed?                 → TRUE
:SOURce:PORT 6                  # to a board port. Takes instrument 4's place. Refused with DC there (101), or RF (104). FORCE
:SOURce:PORT?                   → B6
:SOURce:REFLectometer?          → ...,UNCAL     # dBm at its detector: the source plus what comes back, so the ripple tells
:SOURce:STATe OFF
```

It is off after power-up, after `*RST` and after every self-test.

**A board that transmits can destroy the source's chip.** Before the source goes to a jack, the meter listens there and refuses it from about +5 dBm. It
cannot while instrument 1 or AUX1 is routed, because it needs their place: then nothing is checked. The self-test listens at every board port and
passes over one that transmits; it cannot listen at the instruments' jacks, so **switch the instruments' outputs off before `*TST?`**.

## Lists

```
:LIST:ADD 1,B1,2,B2             # a step: these routes and no others; standards as they are now
:LIST:ADD 1,B2,2,B1
:LIST:ADD                       # a step: everything as it is now, link and meter too
:LIST:COUNt?                    → 3             # 100 at the most
:LIST:STEP? 2                   → B2,B1,NONE,NONE,NONE,NONE     # and then what else it has: ,LINK B2 B3 12.50,PORT B7 SHORT
:LIST:SOURce COMMand            # TIMER, COMMAND, or TRIGGER: a rising edge at TRIG IN
:LIST:SOURce?                   → COMMAND
:LIST:INTerval 250ms            # for TIMER: 10 ms to 1 h
:LIST:INTerval?                 → 0.25
:LIST:REPeat 2                  # passes; 0: for ever
:LIST:REPeat?                   → 2
:LIST:STARt                     # step 1 is set at once. FORCE: whatever DC is there
:LIST:STATe?                    → RUN,1,1,0     # IDLE, RUN or DONE; step; pass; triggers that came too soon
:LIST:NEXT                      # a step on, whatever the source is
*TRG                            # the same
:ROUTe 1,B5                     ✗ -221          # nothing else is connected while it runs
:LIST:STATe?                    → RUN,3,1,0
:LIST:STOP                      # stays where it is
:LIST:CLEar
```

After each step, when the switches have settled, TRIG OUT gives a pulse of 10 us. A step takes about 0.3 ms, and 0.5 ms more for each port that an
instrument comes to (computed). A port with DC stops the list.

## Temperature, LEDs, buttons

```
:TEMPerature?                   → 23.500        # degrees C
:TEMPerature:STABLE?            → FALSE         # TRUE: within 0.2 degrees for the last 60 s
:LED DIM                        # ON, OFF, DIM
:LED?                           → DIM
:LED:BLANk ON                   # dark while anything is connected
:LED:BLANk?                     → ON
```

Colours: I1 red, I2 green, I3 blue, I4 amber, at the instrument and at its port. By the USB connector: green, amber if an error is waiting, red if the
switches do not answer. Buttons: PORT steps the port (it blinks white), STATE steps what is there: nothing, I1, I2, I3, I4. A button
never forces.

## Calibration files

In the board's own flash (16 MB), each with a set, a name and a checksum. A file appears when `FINish` has checked it; until then, and
if the power goes, the old one stays. LibreCAL's commands, where they fit.

```
:COEFFicient:CREATE BENCH,B3_OPEN               # set, name: A-Z a-z 0-9 _ . -, 24 at the most
:COEFFicient:ADD_COMMENT VNA of 2026-12-23; 23.5 degC   # the rest of the line, before the first point
:COEFFicient:ADD 0.01,0.998,-0.012              # GHz, then real and imaginary: S11, or S11, S21, S12, S22
:COEFFicient:ADD 0.02,0.997,-0.025
:COEFFicient:FINish
:COEFFicient:LIST?                              → BENCH
:COEFFicient:LIST? BENCH                        → B3_OPEN
:COEFFicient:NUMber? BENCH,B3_OPEN              → 2
:COEFFicient:GET? BENCH,B3_OPEN,0               → 0.01,0.998,-0.012     # counted from 0
:COEFFicient:TOUCHstone? BENCH,B3_OPEN          → #283! VNA of ...      # the whole file: "#", digits, length, then the text
:COEFFicient:DELete BENCH,B3_OPEN
:COEFFicient:CREATE BENCH,B4_OPEN
:COEFFicient:ABORt                              # gives up the one that is being written
:COEFFicient:FREE?                              → 16776960      # bytes; the longest file that fits
:COEFFicient:CREATE FACTORY,B1_OPEN             ✗ -258          # read-only
:FACTory:ENABLEWRITE I_AM_SURE                  # until the next start
```

## The self-test

```
*TST?                           → 0             # failures; takes a few seconds. Disconnects everything, and puts it back
:SELFtest:SUMMary?              → PASS,180,0,0,0,28     # throws: passed, failed, suspect, untested, out of reach
:SELFtest:FAILures?             → NONE          # or for example E3 SHORT,T2 STILL,P8 STILL?,E8 STILL?
:SELFtest:UNTESTED?             → NONE
:SELFtest:RESult? E3            → LOAD PASS,THRU PASS,SHORT PASS,OPEN2 PASS,JACK PASS,OPEN PASS,R25 PASS,R100 PASS
:SELFtest:UNREACHable?          → X1 LOAD,...
:SELFtest:FIT?                  → 1.0...,1.0...,0.04...,99,99   # this board against the layout: see below
:SELFtest:LEARn                 # run it, and keep these readings to compare later ones with: on a board known to be good
:SELFtest:REFerence?            → LEARNED       # COMPUTED: compared with what the layout ought to give, which is coarser
```

**Unplug the board ports first.** The source goes out of the jacks one after another at about -6 dBm. A jack that is not at "open" DC is
passed over (`UNTESTED`), but one that is AC-coupled looks empty.

`STILL`: the switch does not move. `?`: it is this one or another with a `?`, which no reading can tell apart. A `LOAD` that passes is neither open
nor shorted; it reads the same as a switch that is off. 28 of the 208 throws are out of the source's reach: M4 except SOURCE, and X1, X2 and X3
except their ways to a port. The attenuators cannot be tested either: the link takes the switches that the source and the meter are on.

**`:SELFtest:FIT?`** is what the reflections say of the board as a whole: the lines' delay and the loss over what was computed from the layout, ns through
one switch, and how many reflections agree with these three, out of how many. The delay is good to about 0.03 if the lines are as long as drawn; 3.15 times its
square is the laminate's effective permittivity. The loss has the detector's slope in it. `*TST?` judges by these numbers unless readings were
learned, and so passes a good board whose delay is within 10 % and whose loss is within 30 % of the computed ones (simulated).

**A computed comparison finds what is absent, shorted, open or turned over, not what is a little off:** a `SHORT` of 12 ohm passes, a `LOAD` of 100 ohm
too, and one of 200 may. After `:SELFtest:LEARn` they do not. If a new board fails with several `LOAD`, `R25` or `R100` at once, look at the switches' own match first:
the comparison stands about 2 dB less return loss than the data sheet's typical 15 dB. A switch that is stuck at the only throw the source gets to (X1, X2, X3: the way to a port; M4: `SOURCE`) does not show.

## The system

```
*IDN?                           → Gallicchio,BenchRF,...,...
*OPC?                           → 1
*LST?                           → *IDN?,*RST,...        # every command
:FIRMWARE?                      → 0.1.0
:SYSTem:SWITches?               → P1 OFF,E1 OFF,...,T2 X,X2 LOAD,T3 X,X3 LOAD,...     # all 26, read back now through the shift registers
:SYSTem:VOLTage?                → 5.02,...              # USB, the source's supply
:SYSTem:ERRor?                  → 0,"No error"
:NONSENSE                       ✗ -113
:SYSTem:ERRor:COUNt?            → 0                     # 16 are kept
*CLS                            # empties the queue
*RST                            # nothing connected, source off, every setting as at power-up. Files stay
:BOOTloader                     # to the USB drive that takes a .uf2. Everything is disconnected first
```

| Error | Means |
|---|---|
| -102, -104, -108, -109, -113 | cannot be read; not a number; too many; too few parameters; no such command |
| -221 | needs a switch that something else is using |
| -222, -224 | out of range; not one of the choices |
| -223, -363 | too long: a list, a comment; a line |
| -230 | no self-test yet |
| -240 | hardware: the shift registers, an ADC, the source. After a chain error everything may be terminated: ask `:ROUTe?` |
| -250, -254, -256, -257, -258 | flash: failed or a wrong checksum; full; no such file; a bad name; read-only |
| -330 | the self-test failed, so its readings were not kept |
| -350 | more than 16 errors: the later ones are lost |
| 101 | DC on the port |
| 102 | the meter was disconnected: too much power |
| 103 | the list stopped, for the reason given just before |
| 104 | RF comes in at a port that the source was to be connected to |
