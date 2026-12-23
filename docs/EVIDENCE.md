# Evidence behind the BenchRF plan

Collected on 2026-12-22 by the planning agent. `PLAN.md` holds the numbers; this page says where each came from and how far to trust it. The same day's evidence for the whole bench is in `~/mudd/other/big-plans/self-driving-bench/EVIDENCE_2026-12-22.md`.

Tags: [counted] counted in the named file that day. [checked] read in the named file that day. [survey] read by a sub-agent that day and not re-checked line by line. [data sheet] read in the maker's data sheet, which is in `datasheets/`. [read] the page itself was read. [listing] a seller's or JLCPCB's page, not a data sheet. [search summary] a search engine's summary of a page that was not opened. "From memory" means not checked at all.

---

## 1. The hand work, counted

**AMOD-and-RFMOD's bring-up plan** [counted: `~/pcbs/AMOD-and-RFMOD/bringup/VISITS.md`, its 128 third-level headings, by the word after the board letter; `bringup/STATUS.md` of 2026-11-16 says 0 of 128 are done]

| Board | v (generator, scope) | rf (network analyzer) | sa (spectrum analyzer) | every kind |
|---|---|---|---|---|
| AMOD-N | 4 | 15 | | 27 |
| RF-MOD | 1 | 4 | 5 | 14 |
| IQ-MOD | 1 | 7 | 3 | 16 |
| the six other boards | 23 | | | 71 |
| **all nine** | **29** | **26** | **8** | **128** |

Steps that are nothing but a cable move: 29 + 26 + 8 = 63.

**The jacks that each "rf" or "sa" step connects to an instrument** [counted by script in `~/pcbs/AMOD-and-RFMOD/BRINGUP.md`, from the tokens P1-, P2-, SA<-, G1-> and G2->]

| Board | Steps | Distinct jacks | Steps with a "terminator" note | Patch-cable mentions |
|---|---|---|---|---|
| AMOD-N | 15 | 23 | 4 | 0 |
| RF-MOD | 9 | 16 | 4 | 7 |
| IQ-MOD | 10 | 16 | 6 | 2 |

**What can hurt a switch or a board when software picks the route** [checked in the files]

- IQ-MOD q8 ANT carries 3.3 V DC by design: `~/pcbs/AMOD-and-RFMOD/bringup/REVB.md` row 3.3; `BRINGUP.md` line 216.
- PhMOD h2 OUT "never open, never a tee"; "only ever run terminated in 50 ohm": `~/pcbs/AMOD-and-RFMOD/BRINGUP.md` lines 201 and 262.
- AMOD inputs are a mix of 50 ohm, 1 k and 10 k, printed on only some jacks: `~/pcbs/AMOD-and-RFMOD/bringup/REVB.md` row 3.1.
- CostasLink rev A: "the LNA dies at +1 dBm"; the transmitter makes +3.8 dBm at 5.8 GHz and +15.2 dBm at 3 GHz: `~/pcbs/CostasLink-PYNQ-Z2/BRINGUP.md` lines 31, 207, 367; `bringup/REVB.md` row 6.
- CostasLink-FMC: "Each antenna jack has a bias tee that can put 10 to 15 V DC" on it: `~/pcbs/CostasLink-FMC/README.md` lines 90 and 119.
- Moving CostasLink to the 8720ES "takes one to two hours": `~/pcbs/CostasLink-PYNQ-Z2/bringup/TODO.md` line 4.

**Other boards' RF jacks** [survey]: AMOD-N has 28 SMA, the most on one board. CostasLink-PYNQ-Z2 has 9 SMA and 28 small jacks (RF monitors at 3 to 6 GHz, -8 to -50 dBm). CostasLink-FMC has 17 SMA (TX +20 dBm peak, RX +16 dBm maximum at 5 to 6 GHz). DroneChirp-TXR has 8 SMA and 10 MMCX, with outputs to 1.875 GHz and two jacks carrying 1.88 V DC. A 1 k monitor tap reads 1/21 (-26.4 dB) into 50 ohm.

---

## 2. Data sheets read [data sheet]

| Part | Document | Facts used |
|---|---|---|
| pSemi PE42482, SP8T, 10 MHz to 8 GHz | `datasheets/pe42482ds.pdf`, DOC-75785-5 (09/2026) | Absorptive. Loss, isolation and return-loss rows as in `PLAN.md` section 5. 33 dBm CW; a terminated port 20 dBm (absolute 22); hot switching 20 dBm above 100 MHz. RF pins "must be at 0 VDC". VDD 2.3 to 5.5 V, 120 uA. Control inputs to 3.6 V. Switching 227 ns; settling to 0.05 dB 870 ns typical, 1400 maximum. With V4 = 1, "all ports are terminated". Spur fundamental near 5 MHz, -162 dBm/Hz typical. Pin 7 is GND. 24-lead 4 x 4 mm QFN |
| pSemi PE42582, SP8T, 9 kHz to 8 GHz | `datasheets/pe42582ds.pdf`, DOC-76247-4.02 (10/2026) | The same feature list (1.1 dB and 41 dB at 6 GHz, 227 ns, 33 dBm). Its loss row "9 kHz-100 MHz 0.7 typ 0.9 max" and isolation row "61 min 65 typ" match the PE42482's 10-100 MHz rows; not every row was compared. Pin 7 is VSS_EXT: grounded in "normal mode", -3.0 V in "bypass mode" (VDD then at least 3.4 V), which removes the spur. 25 kHz maximum switching rate in normal mode. Figure 2, read from the page image: maximum CW power about 33 dBm above 100 MHz, 28 dBm at 10 MHz, 16 dBm at 1 MHz, 12 to 13 dBm at 9 to 100 kHz; a terminated port 20 dBm above 100 MHz, about 10 dBm below 100 kHz |
| pSemi PE426462, SP6T (LibreCAL's switch) | `datasheets/pe426462ds.pdf` | "SP6T RF Switch, 10 MHz-8 GHz"; 1.1 dB and 35 dB at 6 GHz; 31 dBm. So LibreCAL, sold as 9 kHz to 6 GHz, runs it below its rated edge |

---

## 3. Opera Cake and LibreCAL

### The comparison

| | Opera Cake | LibreCAL | BenchRF (this plan) |
|---|---|---|---|
| Made for | antennas and filters on a HackRF One | calibrating a network analyzer | routing bench instruments to a board, with calibration |
| Ports | 2 primary, 8 secondary in two banks of 4. Both primaries cannot use the same bank | 4, any to any | 4 instrument and 8 board ports a board; chains to 24 |
| Range | 1 MHz to 4 GHz "recommended" | 9 kHz to 6 GHz | 10 MHz (or 9 kHz) to 6 GHz |
| Switch parts | 2 x SKY13322-375LF and 1 x MASWSS0129 | 4 x PE426462 (1 to 6), rated from 10 MHz | 26 x PE42482 or PE42582 (1 to 8) |
| Standards | none | open, short, load on each port, facing outward | open, short, load at the far end of every route, facing the analyzer; open and short facing the board; 50 ohm on every port not routed |
| Loss, isolation | not published | not in the pages read | to be measured and published a route |
| Stored calibration | none | Touchstone files on the unit: a read-only factory set and user sets, on a USB drive it presents | the same form |
| Temperature | none | a heater holds its parts at a set temperature and cannot be disabled | sensors and a "stable" flag on rev A |
| Control | only through a HackRF (`hackrf_operacake`); modes manual, by tuned frequency, by time | SCPI over a USB serial port; two buttons | SCPI over a USB serial port; stored sequences stepped by a timer or a trigger |
| Extras | an LED a port; 8 boards stack | emulates three Siglent calibrators | attenuator link, power detector, DC sense |
| Board | 4-layer FR408 | not read | to be decided |
| Licence, price | GPL-2.0 or later; $190 at launch, $276 on Newegg | GPL-3.0; about EUR 136 | CERN-OHL-P; about $220 of parts a board (estimate) |

### Opera Cake

- Pages read [read, by a fetch agent]: https://greatscottgadgets.com/hackrf/operacake/ ; https://hackrf.readthedocs.io/en/latest/opera_cake.html and its pages `opera_cake_hardware.html`, `opera_cake_modes_of_operation.html`, `opera_cake_port_configuration.html`, `opera_cake_faq.html`; the README of https://github.com/greatscottgadgets/hackrf/tree/main/hardware/operacake
- Two primary ports (A0, B0), eight secondary (A1-A4, B1-B4). "Each primary port is always connected to one secondary port." "It is not possible to connect both primary ports to secondary ports in the same bank at the same time."
- "Its recommended frequency range is 1 MHz to 4 GHz." No loss, isolation, power or DC figures on any page read.
- Modes: `manual`; `frequency` ("the A0 port connection switches automatically whenever the HackRF is tuned to a different frequency"); `time` (A0 "switches automatically over time, counted in units of the sample period", for pseudo-doppler direction finding).
- "Up to eight Opera Cakes may be stacked onto a single HackRF One." A green LED for A0's connection and a yellow one for B0's.
- Board: "4 layer PCB 0.0646 in", "FR408 or similar substrate with Er=3.66". GPL, version 2 or later. On sale since 2022; the design public since 2016.
- Switch parts, from the schematic (`reference/operacake.sch`): U2 and U3 SKY13322-375LF; U1 MASWSS0129. That U1 is the cross-over is the planning agent's reading, not stated.
- Price: $190 at launch; $275.99 on Newegg [search summary].

### LibreCAL

- Read [read]: the README, `Hardware/BOM.csv` and `Documentation/manual.tex` of https://github.com/jankae/LibreCAL , and its SCPI guide (`datasheets/LibreCAL_SCPI_API.pdf`).
- "4-port, 9kHz to 6GHz eCal module for VNAs". Its README says that without coefficients it "is nothing more than an ordinary RF switch matrix". GPL-3.0. Four PE426462 in the parts list.
- Commands: `:PORT <port> <standard> [<dest>]` with OPEN, SHORT, LOAD, THROUGH, NONE; `:PORT 2 THROUGH 3` sets both ports; `:PORT? <port>`; `:PORTS?` ("usually 4"); `:TEMPerature <temp>` and `:TEMPerature?`; `:TEMPerature:STABLE?`; `:HEATer:POWer?`; `:COEFFicient:LIST?`, `:GET`, `:CREATE`, `:ADD`, `:FINish`, `:DELete`; `:FACTory:ENABLEWRITE`. `*IDN?` answers `LibreCAL,LibreCAL,<serial>,<firmware_version>`.
- Two transports: a virtual COM port, or a custom USB interface.
- "While it is possible to change the target temperature, this is not recommended as calibration coefficients will no longer be accurate due to temperature drift." The heater "can not be disabled".
- A factory coefficient set (read-only, USB drive `LIBRECAL_R`) and user sets (`LIBRECAL_RW`), as Touchstone files: 18 coefficients a set (open, short, load on four ports; six thrus).
- Buttons: Port Select and Function Select. "It requires 5 V and draws up to 0.5 A."
- Emulation modes for the "Siglent SVA1000X series", "Siglent SSA3000X-R series" and "Siglent SNA5000A series".
- Not stated in what was read: the heater's set temperature, through loss, isolation, power and DC limits, repeatability.
- Price: EUR 136.32 before tax at eleshop.eu [search summary].

---

## 4. Other open RF switching found

Five searches in all. "None found" would be a count of searches, not a finding (`~/pcbs/ai-pcb-design/guide/planning/`).

| What | Facts | Source | Tag |
|---|---|---|---|
| 202Q-lab switch matrix (Chalmers) | A controller for latching RF relays at room and cryogenic temperature: an Arduino Mega with Ethernet drives 3 SP6T or 18 SPDT a board (Radiall R591763600); CERN-OHL-S; KiCad. No RF board, no loss or isolation figures | https://202q-lab.github.io/switch-matrix | [read] |
| Denton and Porter, "Design of an Open-Source Modular RF Switch Matrix for Microwave Imaging" (University of Texas at Austin; IEEE MTT-S scholarship report, 2025) | 4 x 2; 0.1 to 6 GHz; six copper layers on 0.203 mm Rogers RO4003C; grounded coplanar line; four SKY13587-378LF and two SKY13575-639LF; goals 1 dB at 1 GHz and 2 dB at 6 GHz; "the insertion loss did not meet our design standards"; "another design iteration is required before this work could be made open source" | https://mtt.org/app/uploads/2025/04/08_UGS_FR_Denton.pdf | [read] in full |
| OHWR "RF Multiplexer 8ch 1GHz" | An Ethernet-controlled 1:8 multiplexer; the wiki page returned 404 that day | https://www.ohwr.org/projects/rf-mux-8ch/wiki/ | [search summary] |
| DS Instruments SW6004 | A commercial 4-port 6 GHz switch with SCPI over USB | https://www.dsinstruments.com/product/rf-switch-matrix/4-port-rf-microwave-sp4t-switch-matrix-6ghz/ | [search summary] |
| JFW Industries, on port extension | "some additional loss and mismatch"; "ensuring accurate calibration is more complex" | https://www.jfwindustries.com/?p=41988 | [search summary] |

---

## 5. JLCPCB stock, 2026-12-22 [listing]

From JLCPCB's parts search through a copy of `~/pcbs/DroneChirp-TXR/tools/jlc_api.py`, run from a scratch directory, 18:20 to 18:29 PST; the two pSemi SP8T rows again at about 20:30 with the free count. "Stock" is `stockCount`. Price is at 10 pieces. The descriptions are JLCPCB's.

| Part | Code | Stock | $ | JLCPCB's description |
|---|---|---|---|---|
| PE42482A-X (SP8T) | C5121458 | 291 (284 free) | 5.45 | 10 MHz to 8 GHz |
| PE42582A-X (SP8T) | C500479 | 1 (1 free) | 12.71 | 9 kHz to 8 GHz |
| PE426462A-X (SP6T; LibreCAL's part) | C5349078 | 0 | | |
| PE42562A-X (SP6T) | C24834148 | 0 | 12.17 | 9 kHz to 8 GHz |
| PE42512A (SP12T) | C726154 | 0 | 33.84 | |
| PE42540G-Z (SP4T) | C17553633 | 3 | 9.17 | 10 Hz to 8 GHz |
| PE42442A-Z (SP4T) | C470913 | 314 | 4.38 | 30 MHz to 6 GHz |
| ADRF5040BCPZ-R7 (SP4T) | C481900 | 615 | 13.02 | 9 kHz to 12 GHz |
| HMC7992LP3DETR (SP4T) | C514406 | 186 | 9.45 | 100 MHz to 6 GHz |
| SKY13575-639LF (SP4T) | C2654730 | 25,633 | 1.34 | 100 MHz to 6 GHz |
| SKY13418-485LF (SP8T) | C150871 | 3,848 | 0.83 | 100 MHz to 3.8 GHz |
| HMC8038LP4CETR (SPDT) | C208270 | 213 | 7.39 | 100 MHz to 6 GHz, 60 dB |
| HMC1118LP3DETR (SPDT) | C461515 | 816 | 9.83 | 9 kHz to 13 GHz |
| PE43711B-Z (step attenuator) | C470929 | 1,058 | 3.55 | 0 to 31.75 dB in 0.25 dB |
| PE4312C-Z (step attenuator) | C500480 | 2,202 | 1.80 | 1 MHz to 4 GHz, 31.5 dB |
| HMC624ALP4ETR (step attenuator) | C662314 | 199 | 10.69 | 100 MHz to 6 GHz, 31.5 dB |
| AD8317ACPZ-R7 (log detector) | C578693 | 2,465 | 11.55 | 1 MHz to 10 GHz, -50 to 0 dBm |

- No stocked row for AD8318, LTC5596 or ADL5902.
- **A trap in the results:** 51 of 412 rows had an eleven-character code beginning C99, no stock and a price of a few cents (an AD8317 "at $0.04" beside the real row at $11.55). They are catalogue placeholders, not offers.
- 26 switches a board against 284 free: ten boards' worth. Check before any order.

---

## 6. Prices and other facts from the web

| What | Fact | Source | Tag |
|---|---|---|---|
| PE42582A-X at distributors | DigiKey: 2,884 in stock, about $18.82 in ones, $10.19 at 500, 16 weeks' factory lead. Mouser: 2,858 at $16.76. LCSC: 3 at $14.81. Aggregator snapshots of unknown date | https://www.digikey.com/en/products/detail/psemi/PE42582A-X/22251084 ; https://octopart.com/part/psemi/PE42582A-X | [search summary] |
| Keysight CalPod 85530B | A calibration refresh module, 100 MHz to 20 GHz: "refresh a network analyzer calibration, at the push of a button and without removing the DUT or re-connecting standards". RM 56,033 at element14 Malaysia; no Keysight price shown. "Roughly $12,000" uses a remembered exchange rate of about 4.5 | https://www.keysight.com/us/en/product/85530B ; https://my.element14.com/keysight-technologies/85530b-std/standard-calpod-20ghz-350w/dp/4854361 | [search summary] |
| Mini-Circuits USB-1SP8T-852H | $1,668.33 at Mini-Circuits; 10 MHz to 8.5 GHz. It replaces the obsolete USB-1SP8T-63H | https://www.minicircuits.com/WebStore/dashboard.html?model=USB-1SP8T-852H | [search summary] |
| Mini-Circuits PWR-6GHS (USB power sensor) | $1,183.27; 1 MHz to 6 GHz, -30 to +20 dBm | https://www.minicircuits.com/WebStore/dashboard.html?model=PWR-6GHS | [search summary] |
| LibreVNA, 2 ports, 100 kHz to 6 GHz | EUR 359.10 before tax in a promotion that ran to 2026-11-30; listed dynamic range above 95 dB below 3 GHz and above 50 dB below 6 GHz; a SCPI guide exists | https://eleshop.eu/librevna-2-ports-full-vna-100khz-6ghz.html ; https://github.com/jankae/LibreVNA/wiki | [search summary] |

**Line loss used in the targets:** 0.034 dB/mm at 5.8 GHz for CostasLink-FMC's 0.30 mm grounded coplanar line over 0.21 mm of 7628, and 0.08 to 0.1 dB/cm near 1.5 GHz, both from `~/pcbs/ai-pcb-design/guide/rf/lines-launches-and-layout.md` [checked].

---

## 7. Not verified

- **Every loss, isolation, match and repeatability target:** estimates. Nothing has been solved or simulated.
- **The two SP8T data sheets:** compared in the rows quoted only. The land pattern, layout advice and ESD ratings were not read.
- **Whether the PE42482 works below 10 MHz:** no data.
- **Every part but the switch:** listings.
- **The corner frequencies of the blocking capacitors:** arithmetic for an ideal capacitor in a 50 ohm line on each side.
- **Whether a set of Touchstone files fits the controller's flash:** an estimate.
- **Whether LibreVNA's control program runs without a display:** the search did not show it.
- **All costs:** estimates from the listed prices with assumed assembly fees and an assumed 35% duty, which is the figure Jason's earlier orders used.
- **Whether an open matrix of this kind already exists:** five searches. Search again before publishing a claim.
