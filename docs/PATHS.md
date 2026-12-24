# Every path, hop by hop

Written by `python3 tools/path_walk.py` from the pads and nets of `hardware/BenchRF.kicad_pcb`: do not edit. The switches' pins are
typed there from the data sheet, apart from the generator's. `T1.RFC>RF7` is: into switch T1 at its common pin, out at throw 7.

## 1. Instrument to board port

| | Shortest way | Switches |
|---|---|---|
| I1-B1 | C1211 M1.RF5>RFC T1.RFC>RF8 X1.RFC>RF4 P1.RF2>RFC E1.RFC>RF5 C1201 J1 | 5 |
| I1-B2 | C1211 M1.RF5>RFC T1.RFC>RF7 P2.RF2>RFC E2.RFC>RF4 C1202 J2 | 4 |
| I1-B3 | C1211 M1.RF5>RFC T1.RFC>RF6 P3.RF2>RFC E3.RFC>RF5 C1203 J3 | 4 |
| I1-B4 | C1211 M1.RF5>RFC T1.RFC>RF5 P4.RF2>RFC E4.RFC>RF4 C1204 J4 | 4 |
| I1-B5 | C1211 M1.RF5>RFC T1.RFC>RF4 P5.RF2>RFC E5.RFC>RF5 C1205 J5 | 4 |
| I1-B6 | C1211 M1.RF5>RFC T1.RFC>RF3 P6.RF2>RFC E6.RFC>RF4 C1206 J6 | 4 |
| I1-B7 | C1211 M1.RF5>RFC T1.RFC>RF2 P7.RF2>RFC E7.RFC>RF5 C1207 J7 | 4 |
| I1-B8 | C1211 M1.RF5>RFC T1.RFC>RF1 P8.RF2>RFC E8.RFC>RF4 C1208 J8 | 4 |
| I2-B1 | C1212 T2.RFC>RF8 X2.RFC>RF4 P1.RF4>RFC E1.RFC>RF5 C1201 J1 | 4 |
| I2-B2 | C1212 T2.RFC>RF7 P2.RF4>RFC E2.RFC>RF4 C1202 J2 | 3 |
| I2-B3 | C1212 T2.RFC>RF6 P3.RF4>RFC E3.RFC>RF5 C1203 J3 | 3 |
| I2-B4 | C1212 T2.RFC>RF5 P4.RF4>RFC E4.RFC>RF4 C1204 J4 | 3 |
| I2-B5 | C1212 T2.RFC>RF4 P5.RF4>RFC E5.RFC>RF5 C1205 J5 | 3 |
| I2-B6 | C1212 T2.RFC>RF3 P6.RF4>RFC E6.RFC>RF4 C1206 J6 | 3 |
| I2-B7 | C1212 T2.RFC>RF2 P7.RF4>RFC E7.RFC>RF5 C1207 J7 | 3 |
| I2-B8 | C1212 T2.RFC>RF1 P8.RF4>RFC E8.RFC>RF4 C1208 J8 | 3 |
| I3-B1 | C1213 T3.RFC>RF8 P1.RF5>RFC E1.RFC>RF5 C1201 J1 | 3 |
| I3-B2 | C1213 T3.RFC>RF7 P2.RF5>RFC E2.RFC>RF4 C1202 J2 | 3 |
| I3-B3 | C1213 T3.RFC>RF6 P3.RF5>RFC E3.RFC>RF5 C1203 J3 | 3 |
| I3-B4 | C1213 T3.RFC>RF5 P4.RF5>RFC E4.RFC>RF4 C1204 J4 | 3 |
| I3-B5 | C1213 T3.RFC>RF4 P5.RF5>RFC E5.RFC>RF5 C1205 J5 | 3 |
| I3-B6 | C1213 T3.RFC>RF3 P6.RF5>RFC E6.RFC>RF4 C1206 J6 | 3 |
| I3-B7 | C1213 T3.RFC>RF2 P7.RF5>RFC E7.RFC>RF5 C1207 J7 | 3 |
| I3-B8 | C1213 T3.RFC>RF1 X3.RFC>RF5 P8.RF5>RFC E8.RFC>RF4 C1208 J8 | 4 |
| I4-B1 | C1214 M4.RF4>RFC T4.RFC>RF8 P1.RF7>RFC E1.RFC>RF5 C1201 J1 | 4 |
| I4-B2 | C1214 M4.RF4>RFC T4.RFC>RF7 P2.RF7>RFC E2.RFC>RF4 C1202 J2 | 4 |
| I4-B3 | C1214 M4.RF4>RFC T4.RFC>RF6 P3.RF7>RFC E3.RFC>RF5 C1203 J3 | 4 |
| I4-B4 | C1214 M4.RF4>RFC T4.RFC>RF5 P4.RF7>RFC E4.RFC>RF4 C1204 J4 | 4 |
| I4-B5 | C1214 M4.RF4>RFC T4.RFC>RF4 P5.RF7>RFC E5.RFC>RF5 C1205 J5 | 4 |
| I4-B6 | C1214 M4.RF4>RFC T4.RFC>RF3 P6.RF7>RFC E6.RFC>RF4 C1206 J6 | 4 |
| I4-B7 | C1214 M4.RF4>RFC T4.RFC>RF2 P7.RF7>RFC E7.RFC>RF5 C1207 J7 | 4 |
| I4-B8 | C1214 M4.RF4>RFC T4.RFC>RF1 X4.RFC>RF5 P8.RF7>RFC E8.RFC>RF4 C1208 J8 | 5 |

## 2. What each switch's throws lead to

| Switch | Common pin | RF1 | RF2 | RF3 | RF4 | RF5 | RF6 | RF7 | RF8 |
|---|---|---|---|---|---|---|---|---|---|
| E1 | line EP1 | 49.9 ohm (R511) | line THRU12 | SHORT | open | line BP1 | open | 24.9 ohm (R513) | 100 ohm (R512) |
| E2 | line EP2 | 49.9 ohm (R521) | 24.9 ohm (R523) | SHORT | line BP2 | open | open | line THRU12 | 100 ohm (R522) |
| E3 | line EP3 | 49.9 ohm (R531) | line THRU34 | SHORT | open | line BP3 | open | 24.9 ohm (R533) | 100 ohm (R532) |
| E4 | line EP4 | 49.9 ohm (R541) | 24.9 ohm (R543) | SHORT | line BP4 | open | open | line THRU34 | 100 ohm (R542) |
| E5 | line EP5 | 49.9 ohm (R551) | line THRU56 | SHORT | open | line BP5 | open | 24.9 ohm (R553) | 100 ohm (R552) |
| E6 | line EP6 | 49.9 ohm (R561) | 24.9 ohm (R563) | SHORT | line BP6 | open | open | line THRU56 | 100 ohm (R562) |
| E7 | line EP7 | 49.9 ohm (R571) | line THRU78 | SHORT | open | line BP7 | open | 24.9 ohm (R573) | 100 ohm (R572) |
| E8 | line EP8 | 49.9 ohm (R581) | 24.9 ohm (R583) | SHORT | line BP8 | open | open | line THRU78 | 100 ohm (R582) |
| M1 | line TM1 | line METER | open | line AP1 | SHORT | line IP1 | SHORT | line LINK1 | 49.9 ohm (R311) |
| M4 | line TM4 | 49.9 ohm (R341) | line LINK4 | SHORT | line IP4 | SHORT | line AP4 | open | line SOURCE |
| P1 | line EP1 | 49.9 ohm (R411) | line X1_P1 | SHORT | line X2_P1 | line T3_P1 | open | line T4_P1 | open |
| P2 | line EP2 | 49.9 ohm (R421) | line T1_P2 | SHORT | line T2_P2 | line T3_P2 | open | line T4_P2 | open |
| P3 | line EP3 | 49.9 ohm (R431) | line T1_P3 | SHORT | line T2_P3 | line T3_P3 | open | line T4_P3 | open |
| P4 | line EP4 | 49.9 ohm (R441) | line T1_P4 | SHORT | line T2_P4 | line T3_P4 | open | line T4_P4 | open |
| P5 | line EP5 | 49.9 ohm (R451) | line T1_P5 | SHORT | line T2_P5 | line T3_P5 | open | line T4_P5 | open |
| P6 | line EP6 | 49.9 ohm (R461) | line T1_P6 | SHORT | line T2_P6 | line T3_P6 | open | line T4_P6 | open |
| P7 | line EP7 | 49.9 ohm (R471) | line T1_P7 | SHORT | line T2_P7 | line T3_P7 | open | line T4_P7 | open |
| P8 | line EP8 | 49.9 ohm (R481) | line T1_P8 | SHORT | line T2_P8 | line X3_P8 | open | line X4_P8 | open |
| T1 | line TM1 | line T1_P8 | line T1_P7 | line T1_P6 | line T1_P5 | line T1_P4 | line T1_P3 | line T1_P2 | line T1_X1 |
| T2 | line IP2 | line T2_P8 | line T2_P7 | line T2_P6 | line T2_P5 | line T2_P4 | line T2_P3 | line T2_P2 | line T2_X2 |
| T3 | line IP3 | line T3_X3 | line T3_P7 | line T3_P6 | line T3_P5 | line T3_P4 | line T3_P3 | line T3_P2 | line T3_P1 |
| T4 | line TM4 | line T4_X4 | line T4_P7 | line T4_P6 | line T4_P5 | line T4_P4 | line T4_P3 | line T4_P2 | line T4_P1 |
| X1 | line T1_X1 | 49.9 ohm (R211) | open | open | line X1_P1 | line XP1B | SHORT | line XP1A | 100 ohm (R212) |
| X2 | line T2_X2 | 49.9 ohm (R221) | open | open | line X2_P1 | line XP2B | SHORT | line XP2A | 100 ohm (R222) |
| X3 | line T3_X3 | 49.9 ohm (R231) | line XP3A | SHORT | line XP3B | line X3_P8 | open | open | 100 ohm (R232) |
| X4 | line T4_X4 | 49.9 ohm (R241) | line XP4A | SHORT | line XP4B | line X4_P8 | open | open | 100 ohm (R242) |

Read a throw's standard as seen from the switch's common pin, and from nowhere else: an E switch's common pin faces the
instrument, a P switch's and an X switch's as the table's second column says.

## 3. The DC side of each jack

| Jack | Its blocking capacitor; what hangs on the switches' side of it | Tap ends at | Volts at the ADC with 0 / open / 3.3 / 25 V on the jack |
|---|---|---|---|
| J1 | C1201 10n; D1 ESD103-B1 to GND; R8014 10k to GND | U91 pin 1 through R8011 1M1 | 1.20 / 1.25 / 1.34 / 2.28 |
| J2 | C1202 10n; D2 ESD103-B1 to GND; R8024 10k to GND | U91 pin 2 through R8021 1M1 | 1.20 / 1.25 / 1.34 / 2.28 |
| J3 | C1203 10n; R8034 10k to GND; D3 ESD103-B1 to GND | U91 pin 3 through R8031 1M1 | 1.20 / 1.25 / 1.34 / 2.28 |
| J4 | C1204 10n; R8044 10k to GND; D4 ESD103-B1 to GND | U91 pin 4 through R8041 1M1 | 1.20 / 1.25 / 1.34 / 2.28 |
| J5 | C1205 10n; R8054 10k to GND; D5 ESD103-B1 to GND | U91 pin 5 through R8051 1M1 | 1.20 / 1.25 / 1.34 / 2.28 |
| J6 | C1206 10n; R8064 10k to GND; D6 ESD103-B1 to GND | U91 pin 6 through R8061 1M1 | 1.20 / 1.25 / 1.34 / 2.28 |
| J7 | C1207 10n; R8074 10k to GND; D7 ESD103-B1 to GND | U91 pin 7 through R8071 1M1 | 1.20 / 1.25 / 1.34 / 2.28 |
| J8 | C1208 10n; R8084 10k to GND; D8 ESD103-B1 to GND | U91 pin 8 through R8081 1M1 | 1.20 / 1.25 / 1.34 / 2.28 |
| J11 | C1211 10n; nothing | U92 pin 1 through R8111 1M1 | 1.20 / 1.25 / 1.34 / 2.28 |
| J12 | C1212 10n; nothing | U92 pin 2 through R8121 1M1 | 1.20 / 1.25 / 1.34 / 2.28 |
| J13 | C1213 10n; nothing | U92 pin 3 through R8131 1M1 | 1.20 / 1.25 / 1.34 / 2.28 |
| J14 | C1214 10n; nothing | U92 pin 4 through R8141 1M1 | 1.20 / 1.25 / 1.34 / 2.28 |

The reference is taken as 2.50 V and the ADC's input as no load.

## 4. The control lines

Followed on the board from the controller through the thirteen shift registers' outputs to each switch's V1 to V4, and compared
with the firmware's own tables (`firmware/src/board_tables.c`) and the data sheet's truth table (Table 5): 104 of 104 lines agree,
and with no firmware each switch's resistors give V4 high and V1 to V3 low, which is "off, every throw terminated".

What the firmware's table says each throw leads to (`throw_use`) is what the board has there: 208 of 208 throws.

## Result

**0 faults.**
