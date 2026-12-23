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
  CostasLink-FMC one Astra run took 4,554 credits (about $46), Grok 2,275, and Kimi 8,544; the same Kimi run is $30 to $45 at OpenRouter's cheaper hosts. Two at a time at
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

No person and no other model has reviewed it yet.

## What was found, and what was done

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
