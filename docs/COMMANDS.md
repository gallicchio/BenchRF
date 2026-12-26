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

## What it takes from USB

About 250 mA (computed). **Use a port that gives 500 mA.** The board draws it from the moment it is plugged in, before the computer has agreed to it, and
also while the computer sleeps: the switches keep their places.

## How much it stands

| Where | At most | Because |
|---|---|---|
| **Any RF jack, while the board has power** | **+20 dBm from 100 MHz, +18 dBm below, from a 50 ohm source** | a port that is off ends in 50 ohm inside its switch, which takes 20 dBm from 100 MHz and 18.5 dBm at 10 MHz; above 100 MHz the switches may change over under 20 dBm. Every standard holds it too: of 100 mW the 50 ohm loads and the 100 ohm (0.105 W) and 25 ohm (0.1 W) get 100 and 89 mW at the most, less the loss on the way |
| **DC on any RF jack** | **25 V, connected before it is switched on** | plugged in live, it charges the 10 nF at the jack through the switch. **Up to 5 V may be plugged in live, 12 V may not:** the switch then gets 4 to 8 V for well under a microsecond, or 12 to 21 V (computed, `sim/spice/NOTES.md`; its limit is 12.6 V) |
| From one jack to another, on a route that stays | +30 dBm from 100 MHz, +28 dBm at 10 MHz, into a good match | the switches' data sheet. See below |
| A port that the source is connected to | about +5 dBm coming in | the source's chip |
| TRIG IN | 0 to 5 V | |
| **TRIG OUT** | **nothing: it is an output** | 3.3 V logic behind 50 ohm: 3.3 V into a high impedance, about 1.4 V into 50 ohm. Another output on it, 5 V or a short can destroy its driver |

**What nobody has given a number for.** The switches' data sheet rates them with their supply on and into 50 ohm. It says nothing about these, and
nothing here has been measured yet, so **have the RF off for them**, or at 0 dBm at the most (an estimate):

- **no power at the board:** the USB cable pulled, or a computer that switches it off. The switches are then neither on nor terminated;
- **switching at 100 MHz and below:** every command that changes a route, every step of a list;
- **a bad match:** an open or a short, on the board or at the end of a cable, doubles the voltage or the current that the figures above allow for.

**Above +20 dBm, switch the RF off before every command and before the USB cable is pulled.** Whatever goes wrong or changes, the board turns all
switches off, for a moment or for good: a new route, a step of a list, `*RST`, `*TST?`, the meter's limit, a watchdog reset. The signal
then ends in a switch's own 50 ohm, which 22 dBm destroys. `:METer`, `:MEASure:POWer?`, `:LINK` and every standard hold to +20 dBm.

## Routes: which instrument is where

```
:ROUTe 1,B3                     # instrument 1 to board port 3; where it was before is left
:ROUTe? 1                       → B3
:ROUTe 2,B5,3,EXPA              # several at once: all of them or none
:ROUTe?                         → B3,B5,EXPA,NONE,NONE,NONE     # I1, I2, I3, I4, AUX1, AUX2
:ROUTe 4,B3                     ✗ -221     # one port, one instrument
:ROUTe:CLEar 3                  # one of them off
:ROUTe:CLEar                    # all routes, the link, the meter and the source's port. Not the source, and not the standards
```

Destinations: `B1` to `B8`; `EXPA`, `EXPB` (the instrument's own two expansion jacks, to the next board); `SHORT`, `OPEN`, `LOAD`, `R100` (on this
board, before the port switches); `NONE`.

**What an instrument sees when it is not connected:** 50 ohm. I1, I4, AUX and the expansion jacks get it from the switches themselves, also with no
firmware running. I2 and I3 get it from a resistor to which the firmware sends them, at power-up and whenever they are free: `:SYSTem:SWITches?` then
has `T2 X,X2 LOAD` for I2 and `T3 X,X3 LOAD` for I3 where it has `OFF` for the rest. Until the firmware runs, those two see an open.

**What each command leaves.** Only `*RST` leaves nothing: it is the one to park the board with. Six times `NONE` from `:ROUTe?` does not say that the
source is off, or that no board port is at a short.

| | routes, link, meter | the source | its port | standards (`:PORT`, `:BOARd`) | limits, lists |
|---|---|---|---|---|---|
| `:ROUTe:CLEar` | off | **stays on** | off | **stay** | stay |
| `:SOURce:STATe OFF` | stay | off | **stays connected** | stay | stay |
| `:SOURce:PORT NONE` | stay | **stays on** | off | stay | stay |
| `*TST?` | come back, if they are still allowed | off | comes back, the same | come back | stay |
| `*RST`, `:BOOTloader` | off | off | off | off | as at power-up |

A port with the source's chip on it is no place for a transmitter, also while the source is off: `:SOURce:PORT NONE` takes it away.

**What leaks** (computed, not measured). Two things let a signal out of its route:

- **From one route into another, inside the board:** what goes in at one instrument comes out at the other one's board port 60 dB down at 1 GHz and 48 dB
  down at 6 GHz for the worst pair of routes, 100 and 75 dB down for a middling one.
- **From one jack into the jack beside it, 14 mm away, whatever is routed:** between two instruments' jacks -71 dB at 1 GHz, -62 dB at 3 GHz and -56 dB at
  6 GHz; between two board ports -72, -62 and -50 dB. Most of it goes through the air above the board. With one jack between
  them, 28 mm, it is -85, -78 and -64 dB between two instruments' jacks and -85, -74 and -68 dB between two board ports (-85 is where the computation ends; it may be
  less). Further apart is not computed. A strip of metal soldered to a jack's leg would take another 4 to 6 dB off (`sim/field/NOTES.md`, item 17).

Both together, at their most: 59 dB at 1 GHz and 47 dB at 6 GHz for the worst pair of routes, 73 and 60 dB for a middling one.

**So an analyzer's two ports belong on I1 and I3, on I2 and I4, or on I1 and I4,** not side by side: on two neighbouring jacks, what leaks from one of its
ports into the other is as large as what comes through a device that loses about 60 dB at 1 GHz, and about 40 dB at 6 GHz (the two routes lose the rest); with
a jack between them, one that loses about 75 and 48 dB. And of a board under test, an output and a sensitive input belong on ports that are not neighbours.

The AUX jacks sit on the same switches as instruments 1 (AUX1) and 4 (AUX2) and can take their places:

```
:ROUTe AUX1,B2                  # what is plugged into AUX1 is at port 2; instrument 1 must be NONE
:ROUTe:CLEar
:ROUTe 2,AUX2                   # an instrument out through AUX2, by the THRU of the first free pair of ports
:ROUTe? 2                       → AUX2/B1
:ROUTe 2,AUX2/B7                # or by the pair of your choice; the board's jacks B7 and B8 stay terminated
```

**DC:** no instrument, link or source is connected to a port with more than the limit on it (0.5 V, either sign) unless the command ends in
`FORCE`. A jack with nothing on it floats to +1.25 V through the board's own resistors, so **anything from 1.11 to 1.39 V is taken for an empty jack**
and let through. That does the switches no harm, because every jack has a 50 V blocking capacitor: but do not read `OPEN` as "nothing is there".

```
:LIMit:DC 1.2                   # volts, 0 to 25
:LIMit:DC?                      → 1.200
:MEASure:VOLTage? B4            → 1...,OPEN     # an empty jack; or for example 3.312,DC, or 29.8,OVER. Also I1 to I4
:ROUTe 1,B4,FORCE               # whatever is there
```

It reads from -27.5 to +30 V. `OVER`: within 1 % of an end, where the converter says the same for anything beyond; such a port counts as one with
DC, whatever the limit. The reading follows a cable with 0.5 ms. **A jack that is left empty needs longer:** its 1.1 M charges its 10 nF, so it
comes to its +1.25 V with 11 ms time and again, and reads right after about 50 ms (computed). Until then it reads what it had, and a port that is
connected in that time may be refused for DC that is not there. A thing with a capacitor at its input makes it as much slower as its capacitor is
larger. After power-on, and after the board's 3.3 V for the switches has failed, the first DC reading waits up to 80 ms for this by itself.

**Then it is watched,** at both ends of the connection: the port's jack and the instrument's. If it moves by more than the limit from what it was when
the connection was made, the connection is taken off, within about 15 ms, with error 101; a running list stops (103). Not so what was connected with
`FORCE`. An instrument's own DC is never refused, only its change.

An empty jack counts as 0 V here, so that a cable may be plugged in and out. On its way to its 1.25 V it looks like a supply that comes up, and the
board cannot tell the two apart. So **a level between the one at the start and 1.39 V has one second** to become an empty jack's, or to go back:

- A supply that comes up and stops there, at 1.0 V for example, is noticed after a second, not after 15 ms. One that goes past 1.39 V, or below the
  start by more than the limit, is noticed at once.
- What goes to and fro in there, faster than once a second, is not noticed.
- To wait is safe for the switches: up to 5 V that comes to a connected jack does them no harm (computed: `sim/spice/NOTES.md`),
  and the jacks' capacitors keep it from whoever is at the other end.
- A thing with more than about 0.3 uF at its input (an estimate) takes longer than a second, and is disconnected. Connect it before the route is
  made, or use `FORCE`, or a limit above 1.4 V.

The meter is not watched, nor are the AUX and the expansion jacks. It is no fuse: what a step does to the switches is done in a microsecond.

**Zero the DC readings once on every new board.** The resistors' 0.1 % and the offsets behind them move a jack's reading by up to 0.10 V (computed), a
fifth of the limit. With **nothing plugged in at any jack**, what each should read is known:

```
:MEASure:VOLTage:ZERO           # reads all twelve and keeps what they are off by, in the flash: for good, not until *RST
:MEASure:VOLTage:ZERO?          → 0.014,...     # what is taken off now, in volts: B1 to B8, I1 to I4. All 0.000: never zeroed
:MEASure:VOLTage:ZERO:CLEar
```

It refuses (101), and keeps what it had, if any jack reads more than 0.14 V from 1.25 V. A bias of 1.15 to 1.35 V on a jack would pass for its zero.

## Standards: what a port shows

```
:PORT 3 SHORT                   # what the instrument at port 3 sees: JACK, SHORT, OPEN, LOAD, R100, R25, THRU
:PORT? 3                        → SHORT
:PORT 3 JACK                    # back to the board. FORCE if there is DC
:PORT 5 THRU                    # joins what is at ports 5 and 6 (1-2, 3-4, 5-6, 7-8); both jacks are disconnected. Sets both
:PORT? 6                        → THRU
:PORTS?                         → 8
:BOARd 2 OPEN                   # what the board at port 2 sees while no instrument is there: TERM, SHORT, OPEN, LOAD
:BOARd? 2                       → OPEN
:ROUTe 1,B2                     ✗ -221
```

**`THRU` joins the two instruments, not the two jacks.** What is routed to port 5 then meets what is routed to port 6, inside the board, and the
jacks B5 and B6 end in 50 ohm. So switch off whatever transmits before a `THRU`: nothing checks two instruments against each other.

`TERM` is the switch's own 50 ohm and what every port shows with no firmware running (without power: the data sheet does not say). `LOAD` is a
resistor of its own. While an instrument sees a standard, the board's jack is terminated.

**`R100` and `R25` are not 100 and 25 ohm at 6 GHz.** They stay smooth reflections of about a third, but their phase turns, by the resistor's body and
its way to ground. Use these figures (or your own measurement) as their definitions, not plain resistors. Computed by a 3D field solve of the copper at
the end switch's pin, the switch and the route not in it (`sim/field/NOTES.md`); not measured:

| reflection at the switch's pin | 1 GHz | 3 GHz | 6 GHz | at 6 GHz that is |
|---|---|---|---|---|
| `LOAD` | 0.004 | 0.010 | 0.011 | 50.2 + 1.1j ohm |
| `R100` | 0.333, -11 deg | 0.331, -34 deg | 0.330, -71 deg | 50 - 35j ohm |
| `R25` | 0.336, 166 deg | 0.343, 139 deg | 0.357, 100 deg | 35 + 28j ohm |
| `SHORT` | 1.00, 179 deg | 1.00, 176 deg | 1.00, 172 deg | 0.10 nH |
| `OPEN` | 1.00, -4 deg | 1.00, -11 deg | 1.00, -23 deg | 0.11 pF |

## The link: two board ports through 0 to 63.5 dB

```
:LINK 2,7,20                    # ports 2 and 7, 20 dB, in steps of 0.25. Takes the places of instruments 1 and 4
:LINK?                          → B2,B7,20.00
:LINK:ATTenuation 3.5
:LINK:ATTenuation?              → 3.50
:LINK:CLEar                     # and the attenuators back to 63.5
:LINK?                          → NONE
```

The figure is what the attenuators are set to. The path itself adds 11 to 14 dB at 1 GHz and 20 to 24 dB at 6 GHz, the most from port 1 to port 8
(computed from typical losses, without mismatch). The attenuators cannot be read back.

**How far it can be trusted.** Two errors add up. The first is the attenuators' own, both together, by their data sheet, at 25 degrees C and into
50 ohm:

| | steps that are specified | at most, of a setting of A dB |
|---|---|---|
| to 2.2 GHz | 0.25 dB | 0.3 dB + 1.5 % of A |
| to 3 GHz | 0.25 dB | 0.3 dB + 2.5 % of A |
| to 4 GHz | 0.25 dB | 0.5 dB + 3.5 % of A |
| to 5 GHz | 0.5 dB | 0.5 dB + 3.5 % of A |
| to 6 GHz | **1 dB, up to 62 dB** | 0.5 dB + 6 % of A |

The second is what goes round the attenuators, from one half of the link to the other. For less than 1 dB of error from that alone (computed, not
measured):

| | a middling pair of ports | two neighbouring ports; B4 and B5 are the worst |
|---|---|---|
| 1 GHz | to a setting of 56 dB | 29 dB |
| 6 GHz | 21 dB | 5 dB |

**For a link at 6 GHz take two ports that are not neighbours.** Two jacks side by side have a way of their own from one to the other, through the air:
-72 dB at 1 GHz and -50 dB at 6 GHz (see "What leaks", under the routes), which passes the attenuators by.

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

Power is read at a port's `JACK` and nowhere else (-221), because the losses are those of the way to the jack; and from 10 MHz to 6 GHz (-222).

```
:PORT 4 SHORT
:MEASure:POWer? 4,1GHz          ✗ -221
:MEASure:POWer? 3,7GHz          ✗ -222
```

## The self-test source

```
:SOURce:FREQuency 2.45GHz       # 23.4375 MHz to 6 GHz
:SOURce:FREQuency?              → 2450000000    # what it is programmed to: the nearest it has, 6.25 kHz apart or less
:SOURce:POWer 2                 # the chip's setting: -4, -1, 2 or 5 dBm by its data sheet. About 10 dB less at the switches
:SOURce:POWer?                  → 2
:SOURce:PORT 6                  # to a board port. Takes instrument 4's place. Refused with DC there (101), or RF (104). FORCE
:SOURce:PORT?                   → B6
:SOURce:STATe ON                # looks and listens at its port once more, each time that it goes on. ON,FORCE
:SOURce:STATe?                  → ON
:SOURce:LOCKed?                 → TRUE
:SOURce:REFLectometer?          → ...,UNCAL     # dBm at its detector: the source plus what comes back, so the ripple tells
:SOURce:STATe OFF
:SOURce:PORT NONE
:ROUTe 1,B2
:SOURce:PORT 6                  ✗ 104           # instrument 1 is where the meter would have to be: nobody can listen
:SOURce:PORT 6,FORCE            # on your word that nothing transmits there
```

It is off after power-up, after `*RST` and after every self-test. Its frequency is as good as its oscillator, 25 ppm: up to 61 kHz off at 2.45
GHz and 150 kHz at 6 GHz. Its output is off while a new frequency or level settles (about 0.6 ms), and nothing comes out until its loop has been
locked for 0.2 ms. If it loses its lock it goes off, with error -240.

**A board that transmits can destroy the source's chip.** So before the source goes to a jack, and whenever it is switched on with one, the meter
listens there and refuses it from about +5 dBm (104). What it cannot hear it refuses as well:

- while instrument 1 or AUX1 is routed, because the meter needs their place;
- when the source's port is at `THRU` and an instrument is at the other port of the pair.

`FORCE` connects it unheard. The meter listens for a moment, not for good: what begins to transmit later is not noticed, and with the source off its
chip is still connected. While the meter listens, what is in its way is disconnected for about a millisecond; nothing new is connected for that.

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

After each step, when the switches have settled, TRIG OUT gives a pulse of 10 us. **A trigger that comes before that pulse is over is too soon:** it
makes no step, and `:LIST:STATe?` counts it. So wait for the pulse's end, or leave more time than the longest step takes, and look at the count at
the end. A step takes about 0.7 ms, and 0.5 ms more for each port that an instrument comes to (on the emulated board, not measured). A port with DC
stops the list (101, then 103), and so does the source's where there is RF or nobody can listen (104, then 103): all stays as the step before had
it.

**TRIG IN is for edges now and then, not for a signal.** After 64 edges that came faster than the board looks (a 10 MHz reference in the wrong
socket), it counts no more until it has looked again: the board goes on answering, a list that runs by triggers steps as fast as it can, and
the count of triggers that came too soon is then at least what it says.

## Temperature, LEDs, buttons

```
:TEMPerature?                   → 23.500        # degrees C
:TEMPerature:STABLE?            → FALSE         # TRUE: within 0.2 degrees for the last 60 s
:LED DIM                        # ON, OFF, DIM
:LED?                           → DIM
:LED:BLANk ON                   # dark while anything is connected
:LED:BLANk?                     → ON
```

Colours: I1 red, I2 green, I3 blue, I4 amber, at the instrument and at its port. The one marked STATUS, beside B1 at the end of the row: green,
amber if an error is waiting, red if the switches do not answer. Buttons: PORT steps the port (it blinks white), STATE steps what is there:
nothing, I1, I2, I3, I4. A button never forces.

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
:COEFFicient:CREATE BOARD,B1_OPEN               ✗ -258          # BOARD and SELFTEST are the board's own sets
```

**Two sets are the board's own,** in the same flash: `BOARD` with `DCZERO` (what `:MEASure:VOLTage:ZERO` keeps) and `SELFTEST` with
`REFERENCE` (what `:SELFtest:LEARn` keeps). They are listed once they exist, they are no coefficients (-256 from `NUMber?`, `GET?` and
`TOUCHstone?`), and no file is written into these two sets by the commands here (-258), in capitals or not. `DELete` works on them:
it is the same as `:MEASure:VOLTage:ZERO:CLEar`, and it is how what the self-test has learned is forgotten. 512 files fit at the most.

## The self-test

```
*TST?                           → 0             # failures; takes a few seconds. Disconnects everything meanwhile
:SELFtest:SUMMary?              → PASS,180,0,0,0,28     # throws: passed, failed, suspect, untested, out of reach
:SELFtest:FAILures?             → NONE          # or for example E3 SHORT,T2 STILL,P8 STILL?,E8 STILL?,STEP 64
:SELFtest:UNTESTED?             → NONE
:SELFtest:RESult? E3            → LOAD PASS,THRU PASS,SHORT PASS,OPEN2 PASS,JACK PASS,OPEN PASS,R25 PASS,R100 PASS
:SELFtest:UNREACHable?          → X1 LOAD,...
:SELFtest:FIT?                  → 1.0...,1.0...,0.04...,99,99   # this board against the layout: see below
:SELFtest:LEARn                 # run it, and keep these readings to compare later ones with: on a board known to be good
:SELFtest:REFerence?            → LEARNED       # COMPUTED: compared with what the layout ought to give, which is coarser
:COEFFicient:DELete SELFTEST,REFERENCE          # forgets what was learned
:SELFtest:REFerence?            → COMPUTED
```

**Unplug every RF cable first,** at the board ports, the instruments, AUX and the expansion jacks. The source goes out of the jacks one after
another at about -6 dBm, and what comes in goes to its chip. The board looks before it connects: a jack whose DC is not that of an empty one, or
where it hears RF, is passed over with everything that is tested by it (`UNTESTED`). That is a net for a mistake and no more, because it does not
know enough:

- the AUX and the expansion jacks are not looked at at all, and I1 only for DC;
- a jack behind a capacitor looks empty, and RF is listened for once, before the first step.

**Afterwards** what was connected comes back only if it would be allowed now: if a port has DC or RF now, also one that you had connected with
`FORCE`, it stays off, with everything else, and the queue has the reason (101, 104) and then 105. The source is off in any case.

`STILL`: the switch does not move. `?`: it is this one or another with a `?`, which no reading can tell apart. `STEP 64`: this reading (row 64 of
`st_steps` in `firmware/src/board_tables.c`) is wrong, and other readings show every switch on its way to be good: run it again, and look for a
bad joint or a source of interference. It counts as a failure and makes the summary `FAIL` with all throws passed. So does a test that broke off,
and the queue says why. A `LOAD` that passes is neither open nor shorted; it reads the same as a switch that is off. 28 of the 208 throws are out
of the source's reach: M4 except SOURCE, and X1, X2 and X3 except their ways to a port. The attenuators cannot be tested either: the link takes
the switches that the source and the meter are on.

**`:SELFtest:FIT?`** is what the reflections say of the board as a whole: the lines' delay and the loss over what was computed from the layout,
ns through one switch, and how many reflections agree with these three, out of how many. The delay is good to about 0.03 if the lines are as long
as drawn; 3.15 times its square is the laminate's effective permittivity. The loss has the detector's slope in it. `*TST?` judges by these
numbers unless readings were learned, and so passes a good board whose delay is within 10 % and whose loss is within 30 % of the computed ones
(simulated).

**A computed comparison finds what is absent, shorted, open or turned over, not what is a little off:** a `SHORT` of 12 ohm passes, a `LOAD` of
100 ohm too, and one of 200 may; and so may a standard whose throw never closes, half of the time an `R25` or `R100` and nearly always a `LOAD`,
because an open switch is 50 ohm itself. (A `SHORT`, an `OPEN` or a jack never does.) After `:SELFtest:LEARn` the first three fail; of the throws
that never close, 4 % at an `R25` or `R100` and 38 % at a `LOAD` still pass (all simulated). `:SELFtest:LEARn` keeps nothing (-330) from a test
that failed (`FORCE` does), nor, `FORCE` or not, from one that broke off, passed over a jack or has a `STEP`. If a new board fails with several
`LOAD`, `R25` or `R100` at once, look at the switches' own match first: the comparison stands about 2 dB less return loss than the data sheet's
typical 15 dB. A switch that is stuck at the only throw the source gets to (X1, X2, X3: the way to a port; M4: `SOURCE`) does not show.

**It does not see the jacks' own joints.** With the centre pins of all 22 RF jacks off their pads, or their blocking capacitors gone, `*TST?` still
passes against the computed readings (simulated, on 40 boards that differ as real ones may): at 150 to 1200 MHz the line only looks a little shorter.
And an open pin reads 1.25 V, `OPEN`, like an empty jack, because the DC tap is on the board's side of the joint. `python3 bringup/jack_test.py`
finds the pins of B1 to B8 and I1 to I4 with a short in your hand, and says where to put an ohmmeter for the others. After `:SELFtest:LEARn` a capacitor
that comes off B3 or I2 does show; a pin does on 10 (B3) and 32 (I2) of the 40 boards, one at an expansion jack or AUX2 on none.

## The system

```
*IDN?                           → Gallicchio,BenchRF,...,...
*OPC?                           → 1
*LST?                           → *IDN?,*RST,...        # every command
:FIRMWARE?                      → 0.1.0
:SYSTem:SWITches?               → P1 OFF,E1 OFF,...,T2 X,X2 LOAD,T3 X,X3 LOAD,...     # what the shift registers hold for all 26, read back now
:SYSTem:VOLTage?                → 5.02,...              # USB, the source's supply
:SYSTem:ERRor?                  → 0,"No error"
:NONSENSE                       ✗ -113
:SYSTem:ERRor:COUNt?            → 0                     # 16 are kept
*CLS                            # empties the queue
*RST                            # nothing connected, source off, every setting as at power-up. Files stay
:BOOTloader                     # to the USB drive that takes a .uf2. Everything is disconnected first
```

`:SYSTem:SWITches?` shows that the registers and the lines to them work, not that a switch has moved: that is for `*TST?`. The USB voltage is
taken behind the board's own 0.47 ohm and is up to 0.16 V under the connector's.

**When the board's 3.3 V for the switches fails,** the firmware sees that its ADCs and thermometer are silent. It looks before each command that
switches and once a second. It then holds the lines to that side low, so that no part there is fed through an input, and reports -240; the next
command that connects something tries again. Once a second, with every change, and before it gives a DC level, a supply or the power at a connected
meter, it also reads the shift registers back: a gap in that supply leaves anything in them, and is found so. Then there is -240 and no reading,
because the ADCs have lost their reference as well. A supply that is only low, 2.4 to 3 V, it cannot tell: nothing on the board measures it.

| Error | Means |
|---|---|
| -102, -104, -108, -109, -113 | cannot be read; not a number; too many; too few parameters; no such command |
| -221 | needs a switch that something else is using; or power at a port that is not at its `JACK` |
| -222, -224 | out of range; not one of the choices |
| -223, -363 | too long: a list, a comment; a line |
| -230 | no self-test yet |
| -240 | hardware: the shift registers, their supply, an ADC, the source. After an error of the first two everything may be terminated: ask `:ROUTe?` |
| -250, -254, -256, -257, -258 | flash: failed or a wrong checksum; full; no such file; a bad name; read-only |
| -330 | the self-test's readings were not kept: it failed, broke off, or left something out |
| -350 | more than 16 errors: the later ones are lost |
| -365 | the computer took nothing for 2 s in the middle of a reply: the rest of it is lost, and the next reply starts on a new line |
| 101 | DC on the port; or it has moved since the port was connected, which is therefore disconnected |
| 102 | the meter was disconnected: too much power |
| 103 | the list stopped, for the reason given just before |
| 104 | RF comes in where the source was to go, or nobody can listen there |
| 105 | what was connected before the self-test is not connected again, for the reason given just before |
