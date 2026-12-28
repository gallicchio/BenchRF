# Data sheets

Vendors' documents are copyrighted and are **not in this repository**: keep them in
`datasheets/`, which git ignores. Other projects' files that are not ours to republish go
in `reference/`, ignored too. This page lists each one, where it came from and what was
read in it.

| Part or document | File | From | Read on | What was read, and what was not |
|---|---|---|---|---|
| pSemi PE42482, SP8T, 10 MHz to 8 GHz (DOC-75785-5, 09/2026) | `datasheets/pe42482ds.pdf` | psemi.com | 2026-12-22 | Read: the electrical tables (loss, isolation, return loss by band), power limits and Figure 2, the RF pins' 0 V DC rule, supply and control levels, switching and settling times, the spur, the truth table, the pin list. **Not read: the land pattern, the layout advice, the ESD ratings, the evaluation board** |
| pSemi PE42582, SP8T, 9 kHz to 8 GHz (DOC-76247-4.02, 10/2026) | `datasheets/pe42582ds.pdf` | psemi.com | 2026-12-22 | Read: the feature list, the lowest-band loss and isolation rows, pin 7 (VSS_EXT) and the bypass mode, the switching-rate limit, Figure 2 (power against frequency, read from the page image). **Not every row was compared with the PE42482's** |
| pSemi PE426462, SP6T, 10 MHz to 8 GHz (LibreCAL's switch) | `datasheets/pe426462ds.pdf` | psemi.com | 2026-12-22 | Only the front page: the rated range, 1.1 dB and 35 dB at 6 GHz, 31 dBm |
| LibreCAL SCPI Programming Guide (March 21, 2023) | `datasheets/LibreCAL_SCPI_API.pdf` | github.com/jankae/LibreCAL, `Documentation/` | 2026-12-22 | All of it: the port, temperature, heater, coefficient and factory commands. GPL-3.0 project |
| Opera Cake schematic (KiCad legacy format) | `reference/operacake.sch` | github.com/greatscottgadgets/hackrf, `hardware/operacake/` | 2026-12-22 | Searched for the switch parts only: U1 MASWSS0129, U2 and U3 SKY13322-375LF. GPL-2.0 or later |
| pSemi PE42482, the rest | `datasheets/pe42482ds.pdf` | as above | 2026-12-23 | The land pattern (figure 24, used in `gen/footprints.py`), the control pins' levels and the truth table again, against `gen/pins.py`. **Not read: the layout advice beyond the land, the ESD ratings** |
| pSemi PE43711, step attenuator, 9 kHz to 6 GHz | `datasheets/pe43711.pdf` | psemi.com, by way of CostasLink-FMC | 2026-12-23 | Pins, supply, serial timing, power-up state (31.75 dB): `gen/parts/pe43711.json`, extracted for CostasLink-FMC and reused. **Not read again for this board: attenuation accuracy by frequency** |
| Analog Devices AD8317, log detector | `datasheets/ad8317.pdf` | analog.com, by way of CostasLink-FMC | 2026-12-23 | Table 1 (its test conditions: 52.3 ohm at INHI; the input impedance at each frequency), the pin table, "Input signal coupling", "Setting the output slope", "Output filtering" (CLPF's capacitor goes to ground) |
| Maxim MAX2871, synthesizer, and its outline 21-0140 | `datasheets/max2871.pdf`, `max2871_outline_21-0140.pdf` | analog.com, by way of CostasLink-FMC | 2026-12-23 | Pins, supplies, registers and their traps: `gen/parts/max2871.json`, extracted for CostasLink-FMC. The loop filter was recalculated for a 25 MHz detector. **Not measured or simulated with the maker's tool** |
| Infineon ESD103-B1-02EL | `datasheets/esd103_C535146.pdf` | lcsc.com | 2026-12-23 | Working voltage +-15 V, trigger 21 V, capacitance 0.13 pF typical and 0.2 pF at most, the land (figure 14). **No large-signal RF data in it: that +30 dBm passes is from the 15 V limit against 10 V peak** |
| BORN BDFN2C181R (C600804), only if the ESD103 is sold out | `datasheets/born_bdfn2c181r_C600804.pdf` | lcsc.com | 2026-12-26 | Working voltage 18 V, breakdown 23 V, both ways alike, 0.2 pF typical and 0.25 pF at most at 1 MHz (nothing at RF), 22 kV; contacts 0.25 x 0.50 mm, 0.65 mm apart: on our pads of 0.35 x 0.60 mm. In the cascade: 6 GHz loses 0.1 dB more and 1 dB of match, 1 and 3 GHz nothing |
| TI ADS7828 (Chinese edition) | `datasheets/ads7828_C701650.pdf` | lcsc.com | 2026-12-23 | Pins, supply, address byte, reference. The reference is off after power-up until PD1 = 1 |
| TI TPS7A20 (Chinese edition) | `datasheets/tps7a20_C2862740.pdf` | lcsc.com | 2026-12-23 | Sections 4, 5.1, 5.3: pins, absolute limits, input range, dropout, enable levels |
| TI TMP117 | `datasheets/tmp117.pdf` | ti.com, by way of another of his boards | 2026-12-23 | Table 5-1 (pins, DRV package), 6.3, the address table |
| TI SN74LVC2G17 (Chinese edition) | `datasheets/sn74lvc2g17_C10429.pdf` | lcsc.com | 2026-12-23 | Pins, 5.1 and 5.3: inputs take 5.5 V at any supply |
| Nexperia 74HC595BQ | `datasheets/74hc595bq_C730243.pdf` | lcsc.com | 2026-12-23 | Tables 2 and 5, the output levels. **Not read: timing at 3.3 V (the clock is slow here)** |
| Winbond W25Q128JV | `datasheets/W25Q128JVSIQ_C97521.pdf` | lcsc.com | 2026-12-23 | 3.2 (pins), 9.1, 9.2 |
| SiTime SiT1602A, the revision ordered (SIT1602AI-22-33E-25.000000D) | `datasheets/sit1602a_C70743.pdf` | lcsc.com | 2026-12-23 | Electrical table, pin table, order code: 3.2 x 2.5 mm, 3.3 V, +-25 ppm, 25 MHz in its list, output enable on pin 1 with a pull-up. The B's sheet (`sit1602.pdf`) agrees |
| Worldsemi WS2812B-2020-V6 | `datasheets/ws2812b-2020-v6_C52917434.pdf` | lcsc.com | 2026-12-23 | Page 2 (pins, supply, input threshold 0.55 VDD), the land drawing against KiCad's |
| Xinglight XL-1615RGBC | `datasheets/xl1615rgbc_C41413180.pdf` | lcsc.com | 2026-12-23 | Compared with the above and not used |
| ST USBLC6-2SC6 | `datasheets/usblc6.pdf` | st.com, by way of another of his boards | 2026-12-23 | Figure 1 (pins) |
| Amphenol RF 132322, end-launch SMA | `datasheets/amphenol_132322_C42394535.pdf` | lcsc.com | 2026-12-23 | The drawing: the land, the pin's length, the slot for a 1.57 mm board, 50 ohm, VSWR 1.3 at most to 18 GHz |
| Samsung CL05B103KB5NNNC, 10 nF 50 V 0402, and the maker's catalogue | `datasheets/cl05b104kb54_C307331.pdf` (the catalogue) | lcsc.com | 2026-12-23 | The part number by the catalogue's code: X7R, 10 nF, 10 %, 50 V. The part's own sheet at LCSC did not download. **It has no S-parameters: the blocking capacitors' loss at 6 GHz is an estimate** |
| Yageo RT0402, thin film | `datasheets/rt0402_C852809.pdf` | lcsc.com | 2026-12-23 | Tolerance, power, size. **No high-frequency data: the standards' residuals are to be characterized on the board** |
| Vishay TNPW0402 e3, thin film (28758) | `datasheets/tnpw_e3.pdf` | vishay.com | 2026-12-23 | The 50 ohm loads. Power by operating mode: 0.070 W general, 0.105 W power (film to 155 C, drift 0.1 % in 1000 h), 0.130 W advanced, at 70 C. JLCPCB lists it as 100 mW. **No high-frequency data, as for the RT0402** |
| 4 x 10 k array | `datasheets/rarray4x10k_C25725.pdf` | lcsc.com | 2026-12-23 | Pins, size |
| HRO TYPE-C-31-M-12, USB-C jack | `datasheets/usbc_type-c-31-m-12_C165948.pdf` | lcsc.com | 2026-12-23 | By the pin auditor: the drawing, pad order, the board's edge |
| Nexperia PESD5V0R1BSF, trigger jacks | `datasheets/pesd5v0r1bsf_C461221.pdf` | lcsc.com | 2026-12-23 | By the pin auditor: 5 V working, both ways |
| JST SH, debug connector | `datasheets/jst_sh_C160389.pdf` | lcsc.com | 2026-12-23 | By the pin auditor: the drawing |
| TI TLV9004, quad op amp | `datasheets/tlv9004_C2058050.pdf` | lcsc.com | 2026-12-23 | Pins, supply, input bias, offset, clamp current (10 mA), figure 7-24 (overshoot against load) |
| Vishay TNPW0402100RBEED | `datasheets/tnpw_100r_C844260.pdf` | lcsc.com | 2026-12-23 | The part number, tolerance and power of the 100 ohm standard |
| Panasonic ERJ2RKF24R9X | `datasheets/erj2rkf_C2079459.pdf` | lcsc.com | 2026-12-23 | 0.1 W at 70 C, 1 %: the 24.9 ohm standard |
| M7, the LEDs' diode | `datasheets/m7_C95872.pdf` | lcsc.com | 2026-12-23 | 1.1 V at most at 1 A. **Its drop at microamps (0.3 V) is an estimate, not in the sheet**; R1000 now keeps 2 mA in it |
| B5819W, Schottky diode (D90) | `datasheets/b5819w_C64885.pdf` | lcsc.com | 2026-12-23 | 40 V, 1 A, 0.6 V at most at 1 A; the bar marks the cathode |
| FBF05FT-R470, 0.47 ohm (R908) | `datasheets/fbf05ft_C382278.pdf` | lcsc.com | 2026-12-23 | 0805, 1 %, 0.25 W |
| Yageo RT0402BRD07100KL | `datasheets/rt0402_100k_C852472.pdf` | lcsc.com | 2026-12-23 | The part number and its 0.1 %: the DC taps' two 100 k |
| Abracon AOTA-B201610, core regulator's coil | `datasheets/aota-b201610_C42411119.pdf` | lcsc.com | 2026-12-23 | By the pin auditor. The part and its land are Raspberry Pi's and GPiBridge's |
| Starwave X322541201210A (C5128505), the 12 MHz crystal on the board | `datasheets/xtal_starwave_x322541201210a_C5128505.pdf` | jlcpcb.com | 2026-12-28 | Page 3: 12 pF, 65 ohm at most, C0 1.3 pF and C1 3.0 fF typical, 100 uW typical (no upper limit given), 10 and 30 ppm, -40 to 85 C; page 4: pads 1 and 3 the crystal, 2 and 4 the can |
| Abracon ABM8-272-T3 (C20625731), Raspberry Pi's crystal for the RP2350: **what the board had until 2026-12-28,** when JLCPCB had none free | `datasheets/xtal_abm8-272-t3_C20625731.pdf` | lcsc.com | 2026-12-28 | 10 pF, 50 ohm at most, C0 3 pF at most, 200 uW at most |
| JWT CF4012M00010 (C5765982), only if Starwave's is sold out | `datasheets/xtal_jwt_cf4012m00010_C5765982.pdf` | lcsc.com | 2026-12-28 | Page 3 (in Chinese): 10 pF, 80 ohm at most, C0 3 pF at most, 1 to 300 uW |
| Huaxin CF4012M00010001 (C7294549), not used | `datasheets/xtal_hx_cf4012m00010001_C7294549.pdf` | lcsc.com | 2026-12-28 | **80 ohm at most, where JLCPCB's listing says 40** |
| Lucki L327S120H11L (C5261127), not used | not kept | jlcpcb.com | 2026-12-28 | 10 pF, "50 ohm" without "at most", C0 2 pF at most: the nearest to Raspberry Pi's on paper. JLCPCB has no drawing of it, so nothing could be held against our pads |
| TS-1088 buttons | not kept | | | As on GPiBridge |
| Raspberry Pi RP2350 data sheet, hardware design guide, RP2354A brief | `datasheets/rp2350-datasheet.pdf`, `hardware-design-with-rp2350.pdf`, `RP2354A.pdf` | raspberrypi.com, by way of GPiBridge | 2026-12-23 | The QFN-60 pin table, the GPIO function table, the electrical limits, the regulator's layout (as GPiBridge built it) |

"By way of" means the file was copied from another of Jason's projects, where it had been fetched from the maker.
