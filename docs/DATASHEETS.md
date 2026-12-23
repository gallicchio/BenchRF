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

**Still to fetch and read,** each before its block is designed: the PE43711 step attenuator,
the AD8317 detector, the RP2354A (its data sheet and hardware design guide may already be in
`~/pcbs/GPiBridge/datasheets/`), the ADC for DC sense, the temperature sensor, the flash
chip, the shift registers or expanders, the SMA jack's drawing, and the blocking capacitors'
and the load resistors' high-frequency data.
