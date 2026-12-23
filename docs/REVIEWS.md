# What the reviews found, and what was done

## Values, ratings, supplies, RF layout (2026-12-23)

By a second agent (Claude Opus 5.6) that had not designed the board: [the report](../design_reviews/2026-12-23_Claude-Opus-5.6_values/REPORT.md), of the
board of commit 13288dc. No blocker. Nothing here is measured.

| # | Severity | Finding | Done |
|---|---|---|---|
| 1 | HIGH | The 1/16 W standards and parking loads burn at the +30 dBm that the board allowed. | The board said +18 dBm for every RF jack; since then the 50 ohm loads are 0.105 W parts and it says +20 dBm (+18 below 100 MHz), the switches' own rating. What a steady route stands beyond that, and when, is in [COMMANDS.md](COMMANDS.md#how-much-it-stands) |
| 2 | HIGH | Every "all off" puts what arrives into a switch's own 50 ohm, 22 dBm absolute maximum. | The same |
| 3 | HIGH | The meter's detector dies at +30 dBm. | The same |
| 4 | HIGH | 25 V plugged in live goes through the 100 nF blocking capacitor into the switch. | 10 nF at every jack. The board says "connect DC first, then switch it on". **Some risk stays:** at 25 V the charge is still 2.5 times what the switch's ESD rating stands for, and its true limit is not published |
| 5 | MEDIUM | `:LINK` at +30 dBm is above the attenuator's rating. | As 1 |
| 6 | MEDIUM | A board that transmits can damage the source's chip. | Before the source goes to a jack the meter listens there: error 104. The self-test passes over such a port. It cannot listen while instrument 1 is in use, nor at the instruments' jacks: [COMMANDS.md](COMMANDS.md) says so |
| 7 | MEDIUM | The parts behind each jack match worse than estimated: 10.4 dB at 6 GHz. | The ground is opened under them: 25.3 dB, [solved](../sim/aslaid/README.md) |
| 8 | MEDIUM | `*TST?` may fail a good board, since the source gives 3 to 6 dB less than assumed. | It asks for a clear change between source off and on, and at least -20 dBm; tested on the simulated board from -9 to +5 dB |
| 9 | LOW | The limits are lower near 10 MHz. | The board says +18 dBm below 100 MHz |
| 10 | LOW | The detector's table counts the chip's loading twice: up to 1.6 dB high. | Corrected in `gen/firmware_tables.py`: 11.9 dB at every frequency |
| 11 | LOW | "50 ohm with no power" is not in the data sheet. | The pages say "with no firmware". To be measured on the first board |
| 12 | LOW | TRIG OUT is weak into 50 ohm. | Documented: for a high-impedance input |
| 13 | LOW | The source's regulator runs near 100 C at full current. | Left: inside its limits, the source is on for seconds, the case has vents |
| 14 | LOW | About 10 uF on VBUS at plug-in. | Left |

## Pins (2026-12-23)

[PIN_AUDIT.md](PIN_AUDIT.md): every pin of every part against its data sheet, by another agent. Its findings and what was done are in that page.
