# Design reviews of BenchRF

Everything about reviews is in this directory. **To review the board, start with [`DESIGN_REVIEW_PROMPT.md`](DESIGN_REVIEW_PROMPT.md) and read nothing else
here until your report is written.**

| Path | What |
|---|---|
| [`DESIGN_REVIEW_PROMPT.md`](DESIGN_REVIEW_PROMPT.md) | the brief: give it whole to each reviewer |
| `<YYYY-MM-DD>_<Model-Version>/` | one reviewer's directory: `RUN.md`, `REPORT.md`, `work/`, `patches/`. Its `project/` (a clone) and `work/big/` stay out of git |
| [`start_reviewer.sh`](start_reviewer.sh) | starts one reviewer with GitHub's Copilot CLI, held to its own directory |

A second round is a later date and a second brief beside the first.

## Starting a reviewer

    design_reviews/start_reviewer.sh gpt-6.3-astra GPT-6.3-Astra max 5000        # Copilot's model id, the name, effort, most AI credits

- **Which:** GPT-6.3 Astra first, then Grok 4.7, both on the Copilot plan; Kimi K3.1 Pro through OpenRouter (`moonshotai/kimi-k3.1-pro:floor`, no cap argument). On
  CostasLink-FMC one Astra run took 4,554 credits (about $46), Grok 2,275, and Kimi 8,544. Through OpenRouter this board's Kimi run cost about $9 and took 70 minutes. Two at a time at
  most, counting other boards' runs on the same accounts. Look at what is left first: GitHub's billing page, and OpenRouter's credits page.
- **With any other agent:** start it in `~/pcbs/BenchRF` with a shell, tell it its model's name and version, and give it the brief.
- **When it stops:** does `REPORT.md` exist, with a verdict? Before committing its directory take out data sheet text and page images, files over 300 kB, and full paths.

## Afterwards

Weigh each finding by its evidence, not by how many reviewers raised it. Fix it in `gen/` and build again, or answer it with a reason, in the tables below.
**No board or circuit file changes while a round runs.**

## Rounds

| Date | Reviewer | What was reviewed | Verdict |
|---|---|---|---|
| 2026-12-23 | an agent of the author's model that had not seen the reasons | pins against the data sheets: [`docs/PIN_AUDIT.md`](../docs/PIN_AUDIT.md) | nothing high |
| 2026-12-23 | another, the same way: [report](2026-12-23_Claude-Opus-5.6_values/REPORT.md) | values, ratings, supplies, RF layout | 4 high, no blocker; answered below |
| 2026-12-23 | the author itself, by the brief, as if for the first time: [report](2026-12-23_Claude-Opus-5.6/REPORT.md) | the whole board, commit 27efc6b | no blocker; one claim was wrong (the link's range); all five findings answered |
| 2026-12-23 | GPT-6.3 Astra, by the brief: [report](2026-12-23_GPT-6.3-Astra/REPORT.md) | the whole board, commit be219a8 | do not order yet: 2 blockers, 26 major, all answered below |
| 2026-12-23 | Kimi K3.1 Pro, by the brief: [report](2026-12-23_Kimi-K3.1-Pro/REPORT.md) | the same board, commit 0ae5c01 | order after its fixes: 6 major, no blocker, all answered below |
| 2026-12-24 | Claude Fable 5.2, asked by Jason for the concept, the parts and a second review from top to bottom: [report](2026-12-24_Claude-Fable-5.2/REPORT.md). Three agents of its own that had seen nothing of the history took the order's files, the firmware and the layout | **the corrected board,** commit 58cd335 | order it, once the field solves are through and JLCPCB has answered about the jacks: no blocker, 16 findings, 9 mended, none by moving copper |
| 2026-12-24 | Claude Opus 5.6, an agent of the big-plans session, by eye: [report](2026-12-24_Claude-Opus-5.6_by-eye/REPORT.md) | the board, the drawing and the jackless order, commit 7418ecd | order it: nothing high, three missing lines in the note on soldering the jacks; answered below |
| 2026-12-24 | another agent of the big-plans session, with a Gerber reader of its own (the report is with that session) | the order's files, both release folders | order from `mfg/release_jacks_by_hand/`; answered below |
| 2026-12-26 | the author itself again (Claude Opus 5.6), asked by Jason for everything from the concept to pads and screws: [report](2026-12-26_Claude-Opus-5.6/REPORT.md) | the board of commit 345e04b and the order's files, by the shared guide's gates ([`docs/GATES.md`](../docs/GATES.md)) | order it from the files made afterwards: 7 findings, none in the circuit, all mended; the board was routed again |

No person has reviewed it. Of the other models, none has seen the corrected board: Fable is the author's maker's own, a newer model.

## What was found, and what was done

### The order's files (2026-12-24)

Copper, drills, codes, pin 1 and polarity were found right in both zips.

| Finding | Done |
|---|---|
| Two release folders, and the one with the usual name cannot be ordered; `PLAN.md` and `HANDOFF.md` point to it | Both point to `mfg/release_jacks_by_hand/`. A release that is short of a part gets `00_STOP_DO_NOT_UPLOAD.txt`. Since 2026-12-25 that folder is the only one |
| The remark's 1.45 to 1.70 mm is narrower than JLCPCB's own tolerance and may bring a question | Taken out of the order without jacks, from the remark and the request. The 1.45 had no source |
| "Files:" names 18 of the 21 files in the zip | It is read from the zip now |
| The estimate leaves out the charge for drilling | Still: its size shows only in the cart. The total's own line says so now |
| `tools/check_order_notes.py` is older than the shared one | Copied again |
| Two drill maps in the zip; no ink at 14 front LEDs | Left: harmless, and their rotation agrees with JLCPCB's drawing |

### Claude Opus 5.6, the author, by the shared guide's gates (2026-12-26)

Seven findings, all mended; the table is in [the report](2026-12-26_Claude-Opus-5.6/REPORT.md), section 1: no baking asked for lights of moisture level 5a, 3.3 V at 0.2 mm from every screw hole, the USB socket's shell legs not soldered by anybody, 5 V bare
under its shell, no fiducials, ground pour 8.9 mm from a via, a board bent by the cable's wrench.

### Claude Opus 5.6, by eye (2026-12-24)

[The report](2026-12-24_Claude-Opus-5.6_by-eye/REPORT.md). Its three findings are about `JACKS_BY_HAND.txt`, and all three are right. No copper changes.

| # | Severity | Finding | Done |
|---|---|---|---|
| C1 | LOW | No check proves a jack's centre joint: an open pin reads 1.25 V like an empty jack, and `*TST?` probably misses it too. | **Simulated: it does miss it,** with all 22 pins off, on 40 of 40 boards. New: `bringup/jack_test.py`, a guided check with a short in hand, tested in `firmware/test/test_jacks.py`; an ohmmeter's list for the jacks without a tap; `docs/COMMANDS.md` says what the self-test does not see |
| C2 | LOW | Small parts 0.65 to 0.81 mm from the jacks' lands, and the note warns of the LED only. | Warned of, with the distances taken from the board file |
| C3 | LOW | The jack's slot can be 1.53 mm by the drawing's general tolerance, the board 1.70. | The first jack goes on an unassembled board |
| D1, D2 | LOW | Three lines with foreign copper 0.165 to 0.18 mm away for half a millimetre; chip names between two chips. | Left, as it advises |

### Claude Fable 5.2 (2026-12-24)

[The report](2026-12-24_Claude-Fable-5.2/REPORT.md) has each finding with how it was checked. The concept and the parts stand. Nothing is measured.

| # | Severity | Finding | Done |
|---|---|---|---|
| O1 | minor; major if it happened | The paste of all 28 QFN-24s is printed onto the nine holes of their centre pads, which the drill file calls component holes; the order did not say which holes to fill | The remark to JLCPCB names every plated hole of 0.20 and 0.25 mm, all 3,483, the centre pads' included. **Look for them in the production file** |
| O2 | minor | Paste on the 120 lands of the jacks, which go on by hand after the oven, into a slot of 1.73 mm | No paste there |
| F1 | major as a risk | `*TST?` broke off if the synthesizer's die number did not read back, the one read-back the data sheet leaves in doubt | It says so and goes on; the detector is the proof |
| F2 | minor | A fast signal at TRIG IN took every cycle of the processor, and the watchdog started after it | Deaf after 64 edges until somebody looks; the watchdog starts first. Tested on the emulated chip with 5 MHz |
| F3 | minor | 3.0 V as "the source's supply is up" was thin on a tap with no buffer | 2.8 V |
| F4 | minor, of the tests | On a busy PC the 365 tests failed one or two at a time: the simulator's time is the PC's | The tests of a dip in the supply put it at the moment the command arrives; two others try again. A clock of the simulator's own is **left** |
| L1 | minor | The controller's 1.1 V pins reach their capacitors by 8 to 15 mm of the third layer; on GPiBridge, which runs, 2 to 9 mm | **Left, for rev B:** nobody expects a failure, and mending it is a new route |
| L2 | minor | Each long-edge jack's LED is 0.4 mm from the land of a ground leg | **Left;** the remark says to keep solder off it |
| L3 | minor | Each port's LED stands beside the next port's name | The port's name once more, small, at each LED |
| L4 | minor | 139 small parts with one land in the ground pour: an end may lift | **Left;** a look at the standards' resistors before power is the first test |
| L5 | minor | The source's regulator has little copper: 95 to 110 C, estimated, if the source stays on | **Left, for rev B** |
| O3 to O6, L6 | notes | The coil's dot, the jacks' lands at the edge, and smaller things | In the order's notes, or left: the report |

### GPT-6.3 Astra (2026-12-23)

[The report](2026-12-23_GPT-6.3-Astra/REPORT.md). "Simulated" is [`sim/spice/NOTES.md`](../sim/spice/NOTES.md); every firmware answer has a test that failed before
(`firmware/test/test_safety.py`) unless it is a sentence in [COMMANDS.md](../docs/COMMANDS.md) or a matter of the build. Nothing is measured.

| # | Severity | Finding | Done |
|---|---|---|---|
| 10 | blocker | An unpowered synthesizer can meet a transmitter even without FORCE | The source is checked at every switch-on and refused (104) wherever nobody can listen; without its supply its lines stay low. **Left:** the chip stays joined to its port while it is off. Only a limiter in rev B would change that |
| 07 | blocker | The self-test drives the very jacks flagged busy | Jacks in use are left out before anything switches |
| 02 | major | No RF power rating for every state | The limits on board, lid, PLAN and COMMANDS.md now say: with the board powered, from and into about 50 ohm; power it first, switch it off last |
| 03 | major | The DC inputs leave their range through a power loss | Each tap is now 1.1 M into an op amp's input: 16 uA at 25 V with the supply on, off or collapsing, where 10 mA is allowed (simulated) |
| 12 | major | A failed reset can leave the old RF path | Every way out of a fault lets go of OE, whose resistor turns all switches off with no help from the chain |
| 50 | major | A rejected list step makes other new connections | A step is listened to with nobody new connected, and a refused one latches nothing |
| 11 | major | The self-test restores a port that has become live | What was connected comes back only through the same checks as a new route, else error 105. A link turned round counts as new |
| 04 | major | The DC trip leaves out 1 V per uA of leakage and milliseconds of lag | A buffer (TLV9004) stands between each tap and its ADC channel, with 0.1 % resistors: an empty jack reads right within 0.07 V in place of 1.3 V (simulated). The trip reads fresh values |
| 49 | major | A reading at B3 can be I2's | Power is read only at a jack that is connected as JACK, and only from 10 MHz to 6 GHz |
| 45 | major | Losing lock in the self-test can pass and save a bad reference | A sweep that breaks off is a failure, and nothing is learned from it, even with FORCE |
| 47 | major | A failed thru can vanish from a PASS | An unexplained step is a failure, named in the answer |
| 05 | major | The registers' read-back is no proof that the ports moved | COMMANDS.md says what the read-back proves: the registers, not the switches. Only the self-test sees a dead output |
| 20 | major | The controller can drive a dead shift-register rail | 330 ohm in all nine lines: 7 mA into a pin where 20 is allowed (simulated). Nothing is driven to that side until a part on it answers, and no line rests high |
| 21 | major | The USB boot loader can drive a control line as its activity LED | Built with no pin named; the program file is checked for it |
| 17 | major | The cut-out under the RP2354A's switch node is missing | In1 is cut away there as the maker's figure 27 shows (gen/copper.py) |
| 18 | major | USB start, suspend and peak current are not bounded | Plug-in simulated: 9.8 uF where 10 is allowed. **Left:** the board draws its 250 mA also before the computer agrees and while it sleeps: use a port that gives 500 mA. COMMANDS.md says so |
| 08 | major | "Trigger jacks: 0 to 5 V" invites driving the output | The board and the lid name them apart: IN 0 to 5 V, OUT a 3.3 V output |
| 44 | major | The lid hides the condition on 25 V DC | The lid says it: connect it, then switch it on |
| 09 | major | The LEDs' series diode has no guaranteed least drop | A 2.2 k bleed keeps current in it: 5.11 V at most with the LEDs dark, 5.3 allowed (simulated) |
| 14 | major | A collapsing VBUS can reverse-bias the regulators | One Schottky diode, D90, before all three: 0.01 V in place of 2.2 V (simulated) |
| 15 | major | 1.6 mm nominal does not promise a fit in the jacks' fork | When JLCPCB fits the jacks, the remark asks for a finished edge of 1.45 to 1.70 mm. By hand nothing is asked: JLCPCB's own +-10 % is 1.40 to 1.71. A jack is to be tried on a bare board |
| 33 | major | The edge jacks' second side needs an operation nobody has confirmed | **Open: Jason asks JLCPCB for written word and a price before he pays.** The remark is written |
| 34 | major | The gerber job file states another stack-up | The real one is in the board file, and the release stops if the job file differs |
| 30 | major | -25 V is exactly code zero | The range is now -27.5 to +30 V. Within 1 % of an end it answers OVER, which counts as DC |
| 19 | major | The check standards have no power margin | The 100 and 25 ohm parts are now 0.1 W. COMMANDS.md gives what each takes at +20 dBm: 100 mW at most in 0.105 W, 89 mW in 0.1 W |
| 06 | major | The source can sweep through other frequencies and stay on after losing lock | No output before the loop has locked, and none after it loses it |
| 13 | major | The link's "less than 1 dB" is not a delivered accuracy | COMMANDS.md gives the attenuators' step and error by frequency, and the path's own loss. A link is to be measured before its loss is relied on |
| 46 | major | A legal calibration file can outlast the watchdog | The watchdog and the meter's limit are served while a file is read |
| 52 | minor | Clearing all routes leaves the source on | COMMANDS.md has a table of what each command leaves; `*RST` parks the board |
| 48 | minor | A stalled USB reply can lose bytes or hold the bench | A reply that the computer does not take is cut off after one wait, with error -365 |
| 51 | minor | UNKNOWN misses the top of the band | The guard covers the band's end |
| 27 | minor | "At most" is a percentile | Reworded everywhere; draws in which a switch would amplify are thrown out (sim/aslaid/cascade.py) |
| 28 | minor | Two switch losses at 1 GHz | One table, from the data sheet: 0.9 dB at 1 GHz for throws 2, 3, 6 and 7 |
| 29 | minor | The divider's read-out is not the true frequency | COMMANDS.md gives the oscillator's 25 ppm: 61 kHz at 2.45 GHz |
| 31 | minor | Some links cost more than 22 dB before any attenuation | COMMANDS.md: 20 to 24 dB at 6 GHz, the most from port 1 to port 8 |
| 40 | minor | U1's stencil openings are doubled | The second opening is gone (gen/footprints.py) |
| 43 | minor | The USB shell's front slot is shorter than the maker's | Left: the legs are 0.80 mm long at most and our slot is 1.20 mm |
| 41 | minor | U91's reference capacitor is at the end of a long trace | C912 now stands at pin 10. U92's stays: it was near already |
| 37 | minor | Seven synthesizer grounds join the paddle directly | Six now reach the plane through a via of their own; pin 18 has no room for one |
| 23 | minor | The release accepts a wrong resistor | It now compares value, tolerance, voltage, dielectric and power with JLCPCB's data, and stops on what it cannot read; tried on five planted bad parts |
| 24 | minor | A lost via at an RF load passes every check | tools/ground_check.py: each of 69 parts from RF to ground needs one near its pad |
| 26 | minor | The cascade says it checks the gaps beside the lines, and does not | The same script measures them |
| 35 | minor | RF shunts do not all have their via in the pad | The detectors' and the source's now have |
| 36 | minor | Long single-ended ground pours | Second vias were added where one fits (gen/copper.py); the check lists what is left |
| 32 | minor | The chip's own pulls fight the I2C bus | The pull-ups are now 2.2 k: 153 ns at worst, 300 allowed (simulated). The chip's own are off |
| 25 | minor | The LEDs' bit is just under its minimum on alternate cycles | The LEDs' bit is longer; the compiler checks its times |
| 16 | minor | The far DVDD pin lacks its bulk capacitor | C15 is now 4.7 uF |
| 22 | minor | The drill count leaves out the footprints' holes | The release counts the drill files |
| 01 | minor | The first tests reject a good board; THRU reads like a cable | PLAN's tests 2 and 3 are corrected. COMMANDS.md says which ports a THRU joins |
| 39 | note | The delay uses another dielectric constant than the line | The solved velocity, by frequency |
| 38 | note | A second land-pattern lookup was not possible offline | The release names every part it could not look up, and stops unless a person has read its drawing |
| 53 | note | The list of third parties is older than the design | LICENSE is complete now |
| 42 | note | STATUS is not at the USB jack | The lid labels it |

### Kimi K3.1 Pro (2026-12-23)

[The report](2026-12-23_Kimi-K3.1-Pro/REPORT.md), of the same board (only the brief had changed), without knowledge of Astra's.

| # | Severity | Finding | Done |
|---|---|---|---|
| F-01 | major | The self-test drives busy jacks before it skips them | As Astra 07 |
| F-02 | major | Switching the source on does not look at its route again | As Astra 10: checked at every switch-on |
| DC-01 | major | The ADC's leakage moves a DC reading by 1 V | As Astra 04 |
| LINK-01 | major | 0.25 dB steps are not specified to 6 GHz | Whole dB above 5 GHz, 0.5 dB from 4 to 5, 0.25 dB below, as the data sheet has it. Settings to 62 dB are whole in both chips |
| MFG-04 | major | The jacks' soldering and its price are not confirmed | As Astra 33: open |
| RF-01 | major | "+20 dBm whatever the board does" is more than the switch's sheet says | As Astra 02 |
| LAY-01 | minor | Two orphans of ground copper | Removed by the build, and checked |
| LAY-02 | minor | 43 pieces of ground on one via | As Astra 36 |
| LAY-03 | minor | The charge pump's net is 15 mm long, half of it inside | Left: R655 stands at TUNE, where it keeps noise off the oscillator. The loop holds 41 degrees at worst with the copper as it is (simulated) |
| PWR-01 | minor | The LEDs' limit rests on a diode drop at microamperes | As Astra 09 |
| MFG-01 | minor | The release passes with two failed lookups | As Astra 38 |
| MECH-01 | minor | The case's buttons cannot be reached | Three printed plungers (mech/buttons.stl) |
| FW-03 | minor | The self-test's reference ignores the delays | Left: learned readings are the board's own, and stay true when a computed value changes |
| DC-02 | minor | 25 V with no supply rests on an unstated clamp current | As Astra 03 |
| LAY-04 | note | 0.100 mm of mask between D41's and D42's pads | Left: 0.10 mm is JLCPCB's least for a green board. If the mask fails there, solder can short a trigger jack, which the first test shows |
| MFG-03 | note | Room for the wrench is not in the case's model | mech/README.md gives the widest head, 18 mm |
| MFG-05 | note | Ratings are not compared | As Astra 23 |
| MFG-06 | note | The cost lines and their sum differ by a cent | The sum is of the printed lines |
| B-01 | note | The standards' own errors are not stated | REV_A_RISK.md: taken as ideal they are good to about 1 GHz (simulated); measure them once |

### By the brief, by the author (2026-12-23)

[The report](2026-12-23_Claude-Opus-5.6/REPORT.md). All five were answered the same morning (Prompt 10).

| # | Severity | Finding | Done |
|---|---|---|---|
| 1 | major, as a claim | The link leaks round its attenuators: at 6 GHz good to a setting of about 21 dB for a middling pair of ports, 8 dB for the worst (computed) | README, PLAN, REV_A_RISK and [COMMANDS.md](../docs/COMMANDS.md) state the range. To be measured on the first board |
| 2 | note | The cascade counts one of two ways through open switches: 46 dB, not 47, for the worst pair at 6 GHz | Corrected in `cascade.py`, and the figures in README, PLAN and REV_A_RISK |
| 3 | minor | No check sees a pull-up, strap or setting resistor on a wrong net; all are right today | `tools/straps_check.py`, one of `build.py`'s checks |
| 4 | minor | No fiducials, and the assembly remark allows an order without rails | The remark asks for rails with fiducials on the short edges, and a 10.5 mm gap at the edge with J41, J42 and J51. The report's own fix (take "or none" out) was not enough: the old text would have let a rail land on those jacks |
| 5 | note | The DC range is -25.0 to +27.5 V, not +-26 V as a comment says | The comment is corrected |

### Values, ratings, supplies, RF layout (2026-12-23)

By a second agent (Claude Opus 5.6) that had not designed the board: [the report](2026-12-23_Claude-Opus-5.6_values/REPORT.md), of the
board of commit 13288dc. No blocker. Nothing here is measured.

| # | Severity | Finding | Done |
|---|---|---|---|
| 1 | HIGH | The 1/16 W standards and parking loads burn at the +30 dBm that the board allowed. | The board said +18 dBm for every RF jack; since then the 50 ohm loads are 0.105 W parts and it says +20 dBm (+18 below 100 MHz), the switches' own rating. What a steady route stands beyond that, and when, is in [COMMANDS.md](../docs/COMMANDS.md#how-much-it-stands) |
| 2 | HIGH | Every "all off" puts what arrives into a switch's own 50 ohm, 22 dBm absolute maximum. | The same |
| 3 | HIGH | The meter's detector dies at +30 dBm. | The same |
| 4 | HIGH | 25 V plugged in live goes through the 100 nF blocking capacitor into the switch. | 10 nF at every jack. The board says "connect DC first, then switch it on". **Some risk stays:** at 25 V the charge is still 2.5 times what the switch's ESD rating stands for, and its true limit is not published |
| 5 | MEDIUM | `:LINK` at +30 dBm is above the attenuator's rating. | As 1 |
| 6 | MEDIUM | A board that transmits can damage the source's chip. | Before the source goes to a jack the meter listens there: error 104. The self-test passes over such a port. It cannot listen while instrument 1 is in use, nor at the instruments' jacks: [COMMANDS.md](../docs/COMMANDS.md) says so |
| 7 | MEDIUM | The parts behind each jack match worse than estimated: 10.4 dB at 6 GHz. | The ground is opened under them: 25.3 dB, [solved](../sim/aslaid/README.md) |
| 8 | MEDIUM | `*TST?` may fail a good board, since the source gives 3 to 6 dB less than assumed. | It asks for a clear change between source off and on, and at least -20 dBm; tested on the simulated board from -9 to +5 dB |
| 9 | LOW | The limits are lower near 10 MHz. | The board says +18 dBm below 100 MHz |
| 10 | LOW | The detector's table counts the chip's loading twice: up to 1.6 dB high. | Corrected in `gen/firmware_tables.py`: 11.9 dB at every frequency |
| 11 | LOW | "50 ohm with no power" is not in the data sheet. | The pages say "with no firmware". To be measured on the first board |
| 12 | LOW | TRIG OUT is weak into 50 ohm. | Documented: for a high-impedance input |
| 13 | LOW | The source's regulator runs near 100 C at full current. | Left: inside its limits, the source is on for seconds, the case has vents |
| 14 | LOW | About 10 uF on VBUS at plug-in. | Left |

### Pins (2026-12-23)

[PIN_AUDIT.md](../docs/PIN_AUDIT.md): every pin of every part against its data sheet, by another agent. Its findings and what was done are in that page.
