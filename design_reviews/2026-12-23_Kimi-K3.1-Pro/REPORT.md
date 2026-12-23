# BenchRF rev A independent design review

Reviewed commit: `0ae5c01`. Sources are the private clone, placed PCB/netlist, and local manufacturer data sheets. All commands and generated evidence are under this review directory.

## 1. Verdict

**Verdict: order after the listed fixes—not as it is.** No circuit or layout blocker was verified, but three findings matter most:
1. **F-01:** self-test makes eight source connections to each RF-live/DC jack it later calls skipped; apply the tested firmware patch.
2. **F-02:** delayed source enable ignores newly applied RF/DC; apply the same patch before any board is powered.
3. **DC-01:** guaranteed ADC leakage gives ±1 V jack-referred error, so the 0.5 V live-port interlock needs redesign or an explicitly wider safety policy.
Before ordering also confirm manual SMA assembly/quote (**MFG-04**), retain the existing ≤1.73 mm finished-thickness instruction, and correct the RF/link claims.
Likely dead-board causes and catches: **SMA fit/workmanship**—fab thickness/process confirmation, placement preview, visual/continuity checks; **repeated QFN joint/orientation**—JLC preview, X-ray and route self-test; **controller/USB**—unpowered rail-resistance check, current-limited 5 V, rail checks, BOOTSEL and SWD.

## 2. Findings table

| ID | Severity | Confidence | Question | Title | Smallest fix |
|---|---|---|---|---|---|
| F-01 | major | verified | F3 | Self-test stimulates RF-live/DC jacks before marking them skipped | Skip each excluded step before constructing or latching its route |
| F-02 | major | verified | F2 | Enabling an already routed source does not recheck DC or incoming RF | Revalidate the routed port on every off→on transition |
| DC-01 | major | verified | B4 | ADC leakage can move a DC reading by ±1 V referred to the jack | Use a lower-leakage/buffered tap or widen the safety/accuracy specification |
| LINK-01 | major | verified | B3 | 0.25 dB link steps are not specified across 6 GHz | Limit guaranteed step size by band or calibrate fractional steps |
| MFG-04 | major | likely; package omission verified, quote pending | E1/E2/E3 | Turnkey SMA hand assembly and its cost are not confirmed | Obtain written process confirmation and a quoted labor line |
| RF-01 | major | verified documentation gap; hardware risk unmeasured | A4 | Universal +20 dBm wording exceeds the switch's stated conditions | Qualify the limit and test unpowered/mismatch/low-frequency hot switching |
| LAY-01 | minor | verified geometry | D2 | Two small GND fill polygons are orphaned | Delete the orphan polygons and retain an explicit island check |
| LAY-02 | minor | verified geometry | D2 | 43 pour regions depend on one via/plated-pad connection | Add redundant stitching, especially the large controller-region pours |
| LAY-03 | minor | verified geometry; noise impact unmeasured | D4 | MAX2871 charge-pump net runs 14.923 mm including 7.513 mm on In2 | Move R655 to pin 7 and keep CP→R655→TUNE short on F.Cu |
| PWR-01 | minor | verified rating gap; likely safe electrically | A1/C2 | LED overvoltage protection relies on unguaranteed microamp M7 drop | Regulate/clamp VLED or verify minimum drop over temperature/spread |
| MFG-01 | minor | verified | E1 | Release says footprint checks pass despite two failed lookups | Fail on unresolved records or state exactly which patterns are unchecked |
| MECH-01 | minor | verified | E5 | Case buttons are recessed 5.9 mm behind 3.6 mm holes with no actuators | Add modeled/sourced button plungers or caps |
| FW-03 | minor | verified | F3 | Learned self-test reference hash omits path delay and loss | Hash `ns`, `d1`, `d2`, and switch-delay semantics |
| DC-02 | minor | verified rating gap; failure unlikely at calculated current | B4/A4 | Unpowered ±25 V ADC survival relies on unspecified clamp current | Add low-leakage external clamps or obtain an injection-current rating |
| LAY-04 | note | verified geometry; fab limit unconfirmed | D5 | D41/D42 have only 0.100 mm mask dams | Confirm JLCPCB capability or enlarge the openings' separation |
| MFG-03 | note | verified | E2/E5 | SMA wrench clearance is not part of the mechanical model | Add the selected wrench/torque-adapter envelope |
| MFG-05 | note | verified | E1 | BOM automation checks value/package but not rating/tolerance | Encode and validate voltage, tolerance, dielectric, and film requirements |
| MFG-06 | note | verified | E1 | Displayed cost lines and total differ by $0.01 | Total the same rounded lines that are printed |
| B-01 | note | verified | B1 | Calibration refresh has no measured uncertainty or standard-network parasitic model | Characterize every standard/route state over switching and temperature |

## 3. Findings in full

### F-01 — major, verified: self-test transmits into ports it later reports as skipped

- **Place:** `firmware/src/selftest.c:85-134` (`measure()`), especially busy/RF classification at 91-102, route/frequency loops at 103-127, and `S_SKIPPED` assignment only at 131-134; detection callers at 199-202. User-facing contradiction: `docs/COMMANDS.md` self-test and source sections say live/non-open jacks are passed over.
- **Evidence:** `busy[]` is known before the loops, but every `ST_STEPS` route is nevertheless applied at all eight frequencies by `switches_set(sw)`; only the saved result is subsequently relabelled skipped. With external RF on B5, `*TST?` therefore selects the B5 source route eight times before reporting `E5 JACK` untested. A jack at 0 V DC is treated the same way. **Reproduced on the unmodified firmware** with `work/reproduce_firmware_findings.py`: observability-only latch counters in the simulator counted exactly **8 SOURCE connections to RF-live B5** and **8 to DC-driven B4**, while each test returned 0 and reported the corresponding JACK untested (`work/firmware-finding-reproduction.log`; instrumentation diff `work/sim-instrumentation.diff`). Existing tests at `firmware/test/test_board.py:831-835,860-863` check final classifications, not latch history. The source uses chip setting +5 dBm, documented as about −6 dBm at a jack.
- **Impact:** the self-test can expose the MAX2871 output to the incoming RF that the guard just detected and can stimulate a DUT it claims to pass over. Damage is plausible but not asserted as measured.
- **Smallest fix:** calculate outcomes before routing, bypass skipped steps before constructing/applying `sw`, and add a simulator regression that records every latch with injected RF/DC and asserts no SOURCE route to those jacks. **Implemented in `patches/firmware_safety.diff`; all 160 tests pass.**

### F-02 — major, verified: delayed source enable bypasses both port-safety checks

- **Place:** `firmware/src/source.c:27-33` (`source_state()`), and the unchanged-source exemptions in `firmware/src/setup.c:261-267`.
- **Evidence:** `:SOURce:STATe ON` directly calls `synth_on()` without reading DC or listening for RF. Reproducer: select a quiet B6 with `:SOURce:PORT 6`; subsequently apply external DC or RF; then issue `:SOURce:STATe ON` without `FORCE`. No new check occurs. **Both cases were reproduced on an executable built from the original firmware:** after injecting +10 dBm at 2.4 GHz, and separately +3.3 V DC, ON returned zero errors, enabled the 3.3 V synthesizer rail/1 GHz output, and left B6 traced to SOURCE (`work/baseline-firmware-reproduction.log`). A 0 V input was not used as a failure case because it is inside the 0.5 V limit. `docs/COMMANDS.md` explicitly warns that incoming RF can destroy the source chip.
- **Impact:** a normal, documented two-step sequence can enable the source into a newly live port despite no `FORCE`; actual damage threshold remains unmeasured.
- **Smallest fix:** revalidate before every off→on transition, apply normal DC/incoming-RF policy, and leave output off on failure; add delayed-injection regressions. **Implemented with an explicit `ON,FORCE` escape in `patches/firmware_safety.diff`; all 160 tests pass.** Revalidating an already-running source during list/route changes needs a separate safe source-off teardown and is not claimed fixed by this patch.

### RF-01 — major, verified documentation gap: +20 dBm is not guaranteed “whatever the board does”

- **Place:** `PLAN.md:115-116`, `docs/COMMANDS.md` “How much it stands,” and jack/lid limit text generated from `gen/board_info.py`.
- **Evidence:** PE42482 DOC-75785-5 p.2 Table 1 and p.3 Table 2 qualify RF power ratings by **50 Ω, 100% duty cycle**; p.8 “Hot-switching capability” gives 20 dBm only above 100 MHz; p.9 Table 5 defines all-off; p.19 Table 9 note 1 requires 0 VDC on RF pins. The resistors establish the all-off code only with control power present. No manufacturer rating located establishes unpowered behavior, mismatch/short/open survival, or hot switching at/below 100 MHz.
- **Impact:** stationary powered all-off at +20 dBm into a 50 Ω source is supported; the broader universal wording is not. Actual unpowered and mismatched survival is unknown, not a proven failure.
- **Smallest fix:** print the qualified conditions, prohibit switching above the rated hot-switch level, and retain the stationary-route restriction. Test unpowered RF impedance/damage and short/open active-route survival before claiming them.

### DC-01 — major, verified: ADS7828 leakage dominates the DC safety/accuracy budget

- **Place:** `gen/circuit.py:114-134`; U91/U92 analog inputs and the 1 MΩ/100 kΩ/100 kΩ taps (for example R8011/R8012/R8013).
- **Evidence:** ADS7828 p.3 Electrical Characteristics gives analog input leakage **±1 µA maximum**, including the ordered EB grade. The tap's Thévenin resistance is `1 MΩ || 100 kΩ || 100 kΩ = 47.619 kΩ`; leakage therefore produces up to `1 µA × 47.619 kΩ = 47.619 mV` at the ADC. Nominal slope is `1/21`, so this is **±1.000 V referred to the jack**, about 78 ideal LSB. EB offset+gain+INL limits total only about 6 LSB (~77 mV at the jack) before divider tolerance. Independent ±1% resistor extremes also give about ±0.505 V open/0-V-equivalent indication and allow the −25 V endpoint to straddle the ADC clamp.
- **Impact:** the 0.5 V route guard and stored open-jack zero cannot provide the implied guaranteed DC accuracy. Leakage can hide a bias outside the documented 0.95–1.55 V intentional empty-window or create a false DC refusal; polarity and temperature determine the actual error. This does not imply that a large ±25 V input goes unnoticed.
- **Smallest fix:** use a substantially lower-leakage converter or buffer each high-impedance tap; otherwise publish a much wider, temperature-aware DC tolerance and do not treat the 0.5 V interlock as a guaranteed protection threshold. One-point zeroing cannot bound leakage drift.

### LINK-01 — major, verified: 0.25 dB attenuator resolution is not specified to 6 GHz

- **Place:** `gen/circuit.py:147-156`; `gen/sheet_link.py` and `docs/COMMANDS.md` link descriptions.
- **Evidence:** PE43711 p.4 Table 3 specifies 0.25 dB-step error only through **4 GHz**, 0.5 dB-step error through **5 GHz**, and at 5–6 GHz gives a limit only in 1 dB-step mode: `±(0.25 + 6% of setting) dB`. At 31 dB one chip permits 2.11 dB error; two worst-case chips can sum to 4.22 dB before insertion-loss variation. The digital words still have 0.25 dB increments, but accuracy/monotonicity at 6 GHz is not guaranteed. Zero-attenuation insertion loss alone is 2.6 dB typical/3.0 maximum below 1 GHz and 4.8/5.6 dB at 4–6 GHz.
- **Impact:** “0 to 63.5 dB in 0.25 dB steps” overstates the guaranteed high-band link. Board leakage already restricts useful attenuation; this is a separate component-specification limit.
- **Smallest fix:** specify 0.25 dB steps only to 4 GHz, 0.5 to 5 GHz, and 1 dB to 6 GHz, or characterize/calibrate every fractional setting over frequency and temperature.

### DC-02 — minor, verified rating gap: unpowered ±25 V stresses unspecified ADC clamps

- **Place:** the same DC taps at `gen/circuit.py:120-134`, U91/U92 analog inputs.
- **Evidence:** ADS7828 p.3 restricts analog inputs to −0.2 V…VDD+0.2 V and provides no allowable injection current. With the ADC unpowered, its reference is off/high impedance; a ±25 V jack drives the ADC through roughly 1 MΩ+100 kΩ. At an assumed 0.3 V clamp, jack current is about 22.5 µA and about 19.5 µA takes the clamp branch after the 100 kΩ ground leg.
- **Impact:** the tiny calculated current is reassuring, so a failure is not claimed; nevertheless the universal preconnected-25 V claim is not manufacturer-backed in the unpowered state.
- **Smallest fix:** add external low-leakage clamps selected not to degrade DC accuracy, or obtain a guaranteed injection-current rating. Keep the 1 MΩ input resistor.

### FW-03 — minor, verified: stale learned references survive geometry changes

- **Place:** `gen/firmware_tables.py:467-477`; consumer `firmware/src/selftest.c:39-47`.
- **Evidence:** `st_plan_id` hashes frequencies, step kind, gamma, base index, and switch paths, but emitted `ns`, `d1`, and `d2` are omitted from `asked`. `selftest_learned()` accepts a reference solely when `ref.plan == st_plan_id`. Changing generated delays or one-way losses therefore leaves the identifier unchanged while old measurements are judged against new geometry.
- **Impact:** after such a firmware/generator update, a good board can false-fail or fault sensitivity can change silently; no effect when those definitions remain constant.
- **Smallest fix:** hash canonical `ns`, `d1`, `d2`, and switch-delay semantics. Add a mutation test requiring any minimal delay/loss change to invalidate the learned reference. **Implemented in `patches/firmware_safety.diff`: changing SW_DELAY 0.040→0.041 ns changed `st_plan_id` from `0xe5cd5f7c` to `0xed19c133`; restoring it returned the ID. All 160 tests pass.**

### LAY-01 — minor, verified geometry: two orphan GND fill polygons

- **Place:** filled F.Cu polygons near the core regulator; island-removal logic `gen/copper.py:644-652`.
- **Evidence:** independent placed-fill analysis found polygons of 0.020025 mm², bbox (−87.450,38.850)–(−87.406,39.300) mm, and 0.050208 mm², bbox (−88.314,38.051)–(−87.701,38.664) mm, with no via, plated pad or outgoing GND track. They are residual copper despite island removal being requested. No large disconnected pour was found.
- **Impact:** tiny isolated copper is a manufacturing/EMC quality defect, not a demonstrated functional failure.
- **Smallest fix:** delete those polygons/refill the local region and add an explicit no-isolated-copper assertion independent of KiCad severity settings.

### LAY-02 — minor, verified geometry: 43 ground regions have one connection

- **Place:** `gen/copper.py:470-510`; 15 F.Cu and 28 In2.Cu pour regions.
- **Evidence:** each listed region has exactly one via/plated-pad connection and no outgoing GND track. Largest examples are 21.033 mm², F.Cu bbox (−81.87,25.62)–(−68.33,31.06), and 33.584 mm², In2 bbox (−81.15,26.58)–(−69.86,31.22). These are connected, not islands, but one bad/omitted via disconnects each.
- **Smallest fix:** add redundant stitching where space permits, especially the two large controller-region pours, or document the accepted reliability tradeoff.

### LAY-03 — minor, verified geometry: long/internal MAX2871 charge-pump branch

- **Place:** U65 pin 7 CP at (65.5625,39.250) mm; `gen/place.py:172-185`, `gen/circuit.py:198-201`.
- **Evidence:** CP totals **14.923 mm**, including **7.513 mm on In2.Cu** and through-vias at (65.700,40.300) and (73.200,40.000). The branch feeds R655 toward TUNE; C661/R654/C662 and the 3.514 mm all-F.Cu TUNE route remain local. This is a PLL noise risk, not a demonstrated data-sheet violation or measured lock defect.
- **Smallest fix:** move R655 beside U65 pin 7 and keep the complete CP→R655→TUNE route short on F.Cu, away from RFOUT/REFIN.

### LAY-04 — note, verified geometry: minimum mask dam has no margin

- **Place:** D41/D42 pads 1–2; `hardware/BenchRF.kicad_pro:24-25`.
- **Evidence:** smallest distinct-pad solder-mask dam is **0.100 mm** at D41/D42, versus 0.140 mm on the PE42482 footprint. D41/D42 therefore sit exactly at a nominal 0.10 mm capability. Current JLCPCB acceptance could not be checked offline.
- **Smallest fix:** confirm the current fab rule or enlarge the separation of the D41/D42 mask openings for positive margin.

### PWR-01 — minor, verified rating gap: VLED's upper limit depends on an uncharacterized diode drop

- **Place:** D100 (M7), VBUS anode to VLED cathode; `gen/circuit.py:48,251-263`; D101–D123 pin 4.
- **Evidence:** WS2812B p.3 allows VDD=3.3–5.3 V. At VBUS=5.5 V at least 0.2 V must be dropped. M7 p.1 guarantees only maximum VF=1.1 V at 1 A; it supplies no minimum drop at the roughly 23 µA dark-chain current over spread/temperature. The model's 0.3 V microamp assumption and 3.4–5.2 V VLED range are estimates.
- **Impact:** silicon behavior makes the design likely safe, but the supplied manufacturer limits do not prove that a high USB-C source cannot overvoltage the LED chain.
- **Smallest fix:** regulate or clamp VLED, or measure/authorize the minimum drop over device spread and temperature.

### MFG-04 — major, likely: turnkey SMA assembly and cost are unconfirmed

- **Place:** `mfg/make_release.py:40,359-367`; `mfg/release/PLACEMENT_CHECKS.txt:34-37`, `cost_estimate.csv`, `FABRICATION_NOTES.txt`.
- **Evidence:** all 24 SMAs are classed SMT for cost, using SMD pad count plus a THT-joint charge. Their joints are SMD, so the THT charge does not represent the **24 × 5 × 3 = 360 hand-soldered joints**. JLCPCB has no drawing for the jacks and the placement instructions require manual fitting, including two bottom ground joints each. The generated estimate buys 72 jacks for $206.50 but has no separate manual-SMA labor quotation; the drilling surcharge is separately and explicitly excluded.
- **Impact:** the approximately $1,484 turnkey claim is not a confirmed buildable/price-complete order. JLCPCB may quote extra labor or require a different assembly process.
- **Smallest fix:** obtain written acceptance and pricing for all five joints on all 24 SMAs per board, including bottom-side work; add that line and the actual drilling quote before ordering.

### MFG-01 — minor, verified: unresolved footprint lookups are reported as a pass

- **Place:** `mfg/release/FOOTPRINT_CHECK.txt:18,45,80`; `FABRICATION_NOTES.txt:45-46`; `mfg/make_release.py:312-321`.
- **Evidence:** lookups failed for Amphenol C42394535 and resistor C49655028, yet the fabrication notes present the land-pattern check as passed. The release script ignores `nbad` and stops only for explicit `HOLE` lines. Independent inspection found the SMA land correct and the cached resistor record consistent with 93.1 Ω/0402/±1%, so no footprint defect is asserted.
- **Smallest fix:** fail release on unresolved/`?` records, or state “2 patterns unchecked” rather than an overall pass.

### MECH-01 — minor, verified: enclosure buttons need actuators

- **Place:** `mech/build.py:31,39,43,108-114`; `docs/images/case.png`.
- **Evidence:** switch tops are z=2.1 mm, inside ceiling z=6.0 mm, outside lid z=8.0 mm. PORT/STATE are therefore 3.9 mm below the interior ceiling and **5.9 mm below the exterior**, behind plain 3.6 mm holes with no plunger model.
- **Impact:** tool/paperclip access rather than practical finger operation; electrical function is unaffected.
- **Smallest fix:** add printed plungers/caps reaching the exterior, or model and source suitable switch actuators.

### MFG-03 — note, verified: wrench access is outside the case check

- **Place:** `mech/build.py:201-204`, 14 mm SMA pitch on three edges.
- **Evidence:** the model uses an 8 mm across-flats/9.24 mm corner plug-nut envelope, leaving 4.76 mm between adjacent envelopes, but no wrench/torque-adapter head envelope. The connector/body clearance check cannot prove tightening access.
- **Smallest fix:** select the actual slim 8 mm wrench or torque adapter, add its envelope to `parts()`, and document any required tightening sequence.

### MFG-05 — note, verified: BOM rating/tolerance validation is manual

- **Place:** `mfg/make_release.py:256-288`.
- **Evidence:** automated matching checks package tokens and numeric value, not voltage/tolerance/dielectric/film. Manual comparison of all 55 cached manufacturer records found no value/package/MPN mismatch, including 10 nF/50 V and 0.1% resistor requirements, so this is a blind-gate robustness issue rather than a wrong BOM.
- **Smallest fix:** encode and validate those rating fields for every relevant BOM line.

### MFG-06 — note, verified: one-cent display inconsistency

- **Place:** `mfg/release/FABRICATION_NOTES.txt:25-38`; `mfg/make_release.py:343-370`.
- **Evidence:** displayed cost lines sum to $1,484.34 while the displayed total is $1,484.33 because unrounded internal values are totaled.
- **Smallest fix:** sum the same rounded values printed in the notes.

### B-01 — note, verified: calibration refresh is topologically sound but its accuracy is unquantified

- **Place:** `PLAN.md:149-160`; standard definitions `gen/circuit.py:74-104`; topology `gen/rfplan.py:62-77`.
- **Evidence:** E-switch shorts are pin-to-ground, opens unconnected, and LOAD/R100/R25 are 49.9/100/24.9 Ω to ground, all facing the instrument. A characterized standard behind a switch need not be an ideal 49.9 Ω. However, PLAN calls the 0.05 dB/0.5° repeatability target a guess, and the route cascade omits the 0402 standard networks. Illustratively, 0.5 nH series inductance at 6 GHz has 18.85 Ω reactance, making a 49.9 Ω load's return loss about 14.6 dB; characterization can remove its static part but not assembly, switching, or temperature variation.
- **Impact:** this does not disprove refresh; it means no numerical refreshed-calibration uncertainty is yet supported.
- **Smallest fix:** measure every standard/route state across repeated switching and temperature, include launch/0402/return parasitics in characterized standards, and publish refresh uncertainty from repeatability data.

## 4. Section 7 answered by number

### A. Would it be dead, or do harm?
- **A1. Power:** LDO pinouts/decoupling/enable wiring pass; minimum 4.5 V VBUS gives 1.1505 V headroom over the highest 3.3 V output, far above TPS7A20 p.6's 145 mV/300 mA dropout. U4 at 125.8 mA and 5.5 V dissipates about 0.277 W, a JEDEC estimate of 52 °C rise (187.1 °C/W); actual copper/ambient is unmeasured. Initial concern that 23 full-white WS2812Bs could draw 828 mA was **closed after firmware inspection**: ON scales each channel by 24/255 and DIM by 3/255, so even an unreachable all-23/all-channel bound is 77.9 mA and self-test total is about 300 mA typical, below a 500 mA USB source. No hardware limit protects against arbitrary replacement firmware. **PWR-01** records the unguaranteed microamp M7 drop. About 68.2 µC of direct/LED hot-plug charge before downstream LDO capacitance is not compliance-tested.
- **A2. Controller:** independently checked RP2354A supply pins, L1 direction (pad 1=1V1, pad 2=VREG_LX), 33 Ω/4.7 µF VREG_AVDD filter, 12 MHz ABM8 crystal and 15 pF loads (`15/2+3=10.5 pF`), BOOT QSPI_SS pull-down path, internal 2 MB boot flash versus separate SPI calibration flash, unused GPIO/QSPI, and USB. BOOT-at-plugin UF2 and the 3-pin SWD port can program an empty chip. RUN relies on its internal pull-up; no external reset is provided. No controller-circuit blocker found.
- **A3. Parked state:** with 3V3_RF present and controller blank/reset, R701=4.7 kΩ holds OE high despite the strongest 36 kΩ RP pull-down (worst calculated 2.876 V), all 104 switch controls are high-Z, and resistor arrays select V4:V1=`1000` on every switch. 3V3_S defaults off; attenuator LEs are low. RF-on/controller-off is therefore parked correctly, except the documented I2/I3 common-pin opens. Logic-on/RF-off requires U3 failure or external bench powering, not a normal firmware path; then HC595 inputs are not partial-power-down rated and 33 Ω clock/latch links do not guarantee safe injection. A software hang can retain the last switch/source state until watchdog reset; no independent hardware all-off exists before watchdog action.
- **A4. Limits:** **RF-01** is a verified overbreadth in the universal rating. Under the manufacturer's powered/stationary/50 Ω conditions, +20 dBm is consistent with the terminated-switch rating and +18 dBm is conservative at 10 MHz. PE42482 p.8 Table 4's 63 °C/W gives only about 6.3 °C junction rise if one switch dissipates the entire 100 mW (not a board measurement). TNPW0402 p.2's 0.105 W power-mode load has adequate nominal matched power margin: even zero switch-loss credit leaves 100 mW, and 0.7 dB loss leaves 85.1 mW; 25/100 Ω checks absorb about 8/9 before switch loss. AD8317 p.5's +12 dBm absolute input has about 4 dB nominal margin behind the 12 dB pad; PE43711 p.3 Table 2 supports +20 dBm from 48 MHz–6 GHz. Preconnected 25 V is blocked from RF pins by 50 V 10 nF capacitors; each 1 MΩ tap carries about 25 µA/0.625 mW. Live connection, actual load temperature, unpowered RF, mismatch/short/open, and low-frequency hot switching remain unverified.
- **A5. Effects on others:** **F-01/F-02** leave real source reverse-power safety gaps. Normal route compilation otherwise prevents incompatible simultaneous internal routes and changes pass through all-off; there is no analog isolator/limiter, so external output-to-output connection through external cabling or misuse still relies on operating discipline. PE42482 p.8's typical −162 dBm/Hz charge-pump spur per switch would aggregate to about −147.9 dBm/Hz for 26 equal uncorrelated contributors (about −103 dBm in 30 kHz) before coupling losses; jack level is not modelled/measured. SMA shells and USB share ground, so ground-loop immunity is not provided. Every RF jack is DC-blocked, while its separate 1 MΩ sense tap remains a deliberate DC path.

### B. Does it do what it is for?
- **B1. Standards:** independently traced all E/P/X throws: shorts are switch-pin-to-ground, opens are unconnected, and 49.9/100/24.9 Ω standards face the intended common-pin side. A characterized 49.9 Ω standard behind a switch is valid in principle; raw ideality is unnecessary. **B-01** records the missing measured refresh uncertainty and omitted standard-network parasitics. PLAN's repeatability number remains a guess, not evidence of refresh accuracy.
- **B2. Loss, match and isolation:** hand check of I2–B4 at 6 GHz: 58.9 mm × 0.0266 = 1.567 dB copper; three switches contribute 3.3–4.2 dB typical or 5.7–6.9 dB maximum (PE42482 p.4 Table 3); launches/vias/jack groups add about 0.30 dB. The resulting 5.17–6.07 dB simple typical range is consistent with the cascade's 6.07 dB median, 6.60 dB 95th percentile and 9.31 dB maximum-switch result. Switch leakage **is included** in `sim/aslaid/cascade.py:126-156`; two 29 dB isolations give 58 dB before route loss and two coherent equal ways give 55 dB, so no missing 10 dB term was found. Worst-pair results reproduce at 59/46 dB at 1/6 GHz. Return-loss tails of 8–10 dB are plausible and already acknowledged; they are Monte Carlo percentiles, not guaranteed limits.
- **B3. Meter, link and source:** **LINK-01** limits guaranteed fractional-step accuracy. The meter's independently calculated pad loss is 11.793 dB at 0.9 GHz and 13.388 dB at 5.8 GHz; +20 dBm therefore gives +8.21/+6.61 dBm at INHI, below AD8317 p.5's +12 dBm absolute maximum. Fixed TADJ=510 Ω matches AD8317 p.12 Table 4 only around 5.3/5.8 GHz (18 kΩ is specified at 0.9 GHz, 8 kΩ at 1.8–3.6 GHz), so the documented UNCAL/3–4 dB status must not be read as ±1 dB broadband accuracy. MAX2871 CP=3, N=120–240 and reference/splitter wiring are correct, but resistor-pullup single-ended level, muted leakage and harmonics require measurement; external reverse RF and F-01/F-02 remain the safety concern.
- **B4. DC sense:** nominal driven-jack equation is `VADC=1.190476+Vjack/21`, range −25 to +27.5 V; an open jack is instead 1.250 V (ideal code 2048), distinct from driven 0 V (codes about 1950–1951). Actual input loading is about 1.05 MΩ and +25 V draws 23.81 µA; tap τ=4.762 ms and one-LSB step settling is about 39.6 ms. **DC-01** shows ±1 µA ADC leakage becomes ±1 V at the jack and dominates converter errors; **DC-02** records the unpowered clamp-rating gap. The documented ±0.30 V open classification/zero behavior is otherwise correctly implemented.
- **B5. Low end:** one 10 nF block is 1.5915 Ω at 10 MHz, giving about 35.96 dB return loss and 0.0011 dB mismatch loss in a 50 Ω environment; it is not the low-end problem. PE42482 is rated from 10 MHz, PE43711 from 9 kHz, AD8317 from 1 MHz, and the source only from 23.4375 MHz. PE43711's +23 dBm CW rating starts at 48 MHz, so its 10 MHz power requires Figure 5 rather than the high-band row. PE42482 hot switching is explicitly rated only above 100 MHz; remove RF before low-frequency route changes unless tested.

### C. Circuit against the data sheets
- **C1. MAX2871:** all six supply groups, decoupling, 25 MHz reference, RSET=5.1 kΩ, CE/RFEN pull-downs, lock-detect MUX and 16.5 Ω three-way splitter are consistent with the data sheet. Using exact netlist impedance and actual firmware CP=3 (`ICP=1.27843 mA`), fundamental feedback N=120–240, independent calculation gives crossover **69.02–125.93 kHz** and phase margin **58.72–61.84°**; the schematic's approximate 70–120 kHz/≥49° is reasonable, not a defect. Firmware waits >40 ms before full configuration/RF enable, ample for the 6.15 ms LDO+oscillator startup bound. Resistor-pullup single-ended output level/harmonics, reverse unpowered RF, and fault-time logic injection are not guaranteed and need measurement or tighter operating limits.
- **C2. Other ICs:** PE43711 serial/power-up wiring, AD8317 typical circuit, ADS7828 addresses/reference, TMP117 0x4A strap, W25Q128 /CS-/WP-/HOLD, 74HC595 supplies/MR/OE, SN74LVC2G17 inputs, SiT1602A OE, and WS2812B cascade were checked against their typical circuits. TRIG OUT is documented for a high-impedance receiver: 49.9 Ω source resistance is appropriate; a 50 Ω-terminated load would draw 33 mA and should not be substituted without a stronger driver. **DC-01/DC-02/PWR-01/LINK-01** are the outstanding component-level findings. Fixed TADJ is a known calibration limitation, not claimed as new.
- **C3. Levels and edges:** RP→HC595, HC595→PE42482/PE43711, Q7S readback, I2C, and LED cascade levels are compatible. Thirteen HC inputs give about 45.5 pF typical IC capacitance before routing; clock speed is slow and the chain was traced end-to-end. With 4.7 kΩ I2C pulls, the 30–70% rise equation `tr=0.8473RpCb` permits about 250.7 pF at 100 kHz or 75.2 pF at 400 kHz; complete bus capacitance is unmeasured. The first WS2812 input is formally close to its threshold at high VLED but has only ±1 µA load and is followed by regenerated outputs. One-rail-off injection into HC595/MAX2871 is fault-only or externally induced, not normal sequencing, but is not hardware-protected.
- **C4. Equation inputs:** independently rederived DC `a=0.4761905`, `b=0.0476190`, open=1.25 V, driven-zero=1.190476 V, 1/21 slope, tap τ=4.762 ms; V_SYN=3V3_S/2 with τ=5 ms; V_USB=`VBUS×49.9/149.9` with τ=3.329 ms; meter pad loss=11.793/13.388 dB at 0.9/5.8 GHz and input match about 49.65/48.38 Ω; source splitter arms=16.5 Ω with 6.02 dB input-to-output and about 12 dB output-to-output isolation; loop time constants 300 ns and 5.576 µs. Nominal equations agree with netlist. The missing guaranteed input is ADC leakage (**DC-01**), not an algebra error.

### D. Layout
- **D1. RF lines:** a second scikit-rf Ghione/Naldi grounded-CPW calculation with W=0.32, gap=0.25, H=0.2104, t=35 µm and εr=4.4 gives **54.93 Ω** (55.81 Ω zero-thickness), versus existing FEM 52.73 Ω unmasked and 50.575 Ω masked. It does not independently prove exactly 50.6 Ω, but agrees with unmasked FEM within 2.20 Ω/4.17%; even 54.93 Ω has ideal 27.6 dB return loss into 50 Ω. Placed geometry has continuous In1/In4 reference fills, no extra planned-width RF stubs, worst non-launch 1 mm-corridor coverage 92.747%, every RF transition ≥2 GND vias within 1.15 mm, and maximum second-nearest-via distance 3.122 mm. All 24 launch ground openings match the intended In1/In4/B.Cu sequence.
- **D2. Grounding:** all 26 PE42482 paddles are 2.75×2.75 mm with nine 0.45/0.25 mm through-vias (234 total) and nine paste windows (~56.3%); GND/SHORT pins connect inward and shunt standards have local ground vias. Board-wide return/stitching geometry includes 2,298 GND via/plated-pad centers. **LAY-01** identifies two orphan micro-polygons and **LAY-02** 43 singly connected pour regions; no large wholly disconnected pour was found.
- **D3. Bypassing and supplies:** every switch C1/C2 has supply/GND vias in its pads and C2 connects directly to VDD pin 8. U65 pin-to-cap distances are 0.923–1.486 mm with local supply/ground vias. In3 minimum-width rule is 0.20 mm; a 0.10 mm erosion test leaves main supply bodies intact, with one near-0.20 mm 3V3_RF neck at (13.685,23.074) but no sub-rule width established. Control tracks stay on In2/In3 between solid In1/In4 return planes; no control track cuts either RF reference plane.
- **D4. Synthesizer and core regulator:** U65 NF/TUNE/BF/VREG/REFIN/RSET/RFOUT parts are local; REFIN is 1.284 mm F.Cu and TUNE 3.514 mm F.Cu; paddle and grounds are stitched. **LAY-03** is the 14.923 mm CP exception. RP2354 core geometry matches the copied regulator: VREG_LX is a compact 2.242 mm² zone with L1 direction correct, no foreign-net track, and close 1V1/VREG_AVDD/3V3_D bypass loops. No core-regulator layout defect found.
- **D5. DRC rules:** placed minima are track 0.150 mm (limit 0.127), smallest via 0.35/0.20 mm with 0.075 mm ring (all exactly at configured limits), and 0.45/0.25 mm general vias with 0.100 mm rings. Via counts: 2,879×0.45/0.25, 40×0.35/0.20, 8×0.60/0.25. Baseline DRC has 0 violations/unconnected/parity errors. **LAY-04** is the 0.100 mm D41/D42 mask dam. Filled/capped via-in-pad and routed-edge SMA pads are intentional but require current JLCPCB acceptance; no authoritative current vendor capability document was offline.

### E. Building it
- **E1. Order package:** generated successfully. ZIP/loose files match; 18 expected fabrication files include six copper, pastes, masks, silks, outline, separate PTH/NPTH drills/maps and job file. Drill comparison matched all 3,201 holes/slots (40×0.20, 3148×0.25 mm, USB slots and mounting holes). BOM/CPL contain the same 467 references and 55 manufacturer codes, all top-side; native positions/rotations match the PCB after origin/Y transform, and assembly PDFs include every ordered designator. Manual BOM review found no value/package/MPN mismatch. **MFG-01/MFG-04/MFG-05/MFG-06** remain. JLCPCB preview, rails and actual quote are external prerequisites.
- **E2. End-launch jacks:** against Amphenol p.1 in generator coordinates (board x<0, body x>0): center 1.50×4.25 mm from the edge, four grounds 1.50×3.95 mm starting 0.30 mm inside, 2.77 mm center-ground pitch, 0.76 mm center pin lying 3.81 mm onto the pad, and 6.35 mm flange all match `gen/footprints.py:95-106`. Both-side paste is present as intended. **MFG-03/MFG-04** cover wrench and manual-assembly uncertainty. **Thickness correction:** an initial major finding was withdrawn after rereading `FABRICATION_NOTES.txt:4-5`: its ±10% line is impedance control, not board-thickness tolerance, and the notes already require 1.6 mm/“no thicker” than the 1.73 mm slot. Retain that requirement and confirm the production board meets it; no thickness defect is asserted.
- **E3. Assembly:** no board fiducials by decision; seven mounting holes and JLCPCB-added short-edge rails/fiducials are requested, with long SMA edges kept rail-free. QFN exposed-pad paste uses nine windows/about 56% coverage. Top paste includes SMA center/grounds and bottom paste contains the 48 bottom ground apertures. Production-panel proof and placement-preview inspection remain mandatory. **MFG-04** requires explicit manual SMA process acceptance/pricing.
- **E4. Silkscreen:** renders show every jack, TRIG IN/OUT, USB, PORT/STATE/BOOT, test points and major functions; bottom legends are mirrored for bottom viewing. Text is at least 0.8 mm high/0.15 mm stroke and generator placement rejects pads, vias, bodies and edges. Passive designators on Fab rather than silk are intentional; ordered designators occur in the top assembly PDF. No wrong or misleading silk label was identified.
- **E5. Case:** generated base/lid total 203.8×77.8×16.0 mm and check reports 0 faults/0.30 mm closest board-base clearance. SMA openings have 0.30 mm per side; USB opening gives 0.425 mm horizontal/0.45 mm vertical per side around the modeled plug; screws are accessible in the documented order; 35 base slots (~1820 mm²) and 27 lid slots (~648 mm²) provide vents. **MECH-01** requires button actuators and **MFG-03** a real wrench envelope. Physical print, heat-set insert and cable-overmold fit remain unverified.

### F. Firmware and driver
- **F1. Hardware layer:** static audit found generated GPIO peripheral functions consistent with RP2350 tables; I2C0/SPI0 mapping and chain order agree with netlist. WS2812 PIO timing arithmetic gives 300/950 ns zero and 650/600 ns one at 20 MHz. Calibration flash is a separate SPI W25Q128, so writes do not suspend execution from the RP2354A's packaged program flash. USB writes time out while servicing polling; watchdog/three-timeout BOOTSEL logic is coherent; synthesizer controls initialize low. The target image compiled cleanly and 159 host tests passed, but **real USB, watchdog/reset, PIO/SPI/I2C timing and electrical behavior remain untested**.
- **F2. Safety:** **F-02** is a concrete no-`FORCE` delayed-source-enable bypass. Normal `setup_apply()` otherwise checks changed routes before commit, prevents resource conflicts, moves changed switches through all-off, and handles post-latch chain faults by disabling outputs/resetting logical setup/maximizing attenuation. Lists use the same checks for changed routes and meter overpower/ADC failure disconnects the meter; safe revalidation of an already-running source retained across a list/route change remains separate work, as noted in F-02. **F-01** nevertheless stimulates excluded ports during self-test.
- **F3. Self-test reasoning:** **F-01** and **FW-03** are verified logic defects. Positive checks: 180 reachable/28 unreachable throws are accounted consistently; through thresholds are 6 dB computed/1.5 dB learned; reflection tests require size/shape and a full-reflection companion, reducing trivial dead-route passes. `ST_MATCH` proves only its final throw, not every switch on a path; physical stuck outputs and multiple faults still require hardware tests. Existing 159 tests pass but miss latch history and stale-reference identity.
- **F4. Commands:** documentation examples are test-backed and error-queue semantics are clear, but the statements that self-test “passes over” transmitting/non-open jacks are false at the hardware-action level (**F-01**): only the reported result is skipped. Source documentation should also state that every off→on transition revalidates its port once **F-02** is fixed. Students need a prominent warning to disable all external sources before self-test and before delayed source enable.

### G. Whole
- **G1. Right board:** the 4×8 architecture, far-end standards, separate calibration flash, and simulated command interface are useful and worth a prototype; do not add more RF features before measuring rev A. Before $1,484, fix F-01/F-02 in firmware, resolve DC-01's interlock uncertainty, and close MFG-04 with the fab and retain the ≤1.73 mm thickness instruction. Cheap robustness additions worth considering are external low-leakage ADC clamps, power-good isolation for off domains, a defined source reverse-power interlock, and case button plungers. Keep the existing switches/jacks/FR-4 decisions. After a week the owner will most want measured route/standard Touchstone data, real source/meter calibration, and confirmed wrench/button usability—not more standards or LEDs.
- **G2. Documents:** concrete inconsistencies are F-01 (“passed over” is only a result label, not skipped stimulus), LINK-01 (fractional attenuator accuracy above 4/5 GHz), RF-01 (universal RF conditions), DC-01 (0.5 V guard precision versus guaranteed leakage), and MFG-06 ($0.01 display rounding). README's about-$495 per assembled board is consistent with $1,484.33/3 before the explicitly missing charges. PLAN's 23.5 MHz source endpoint is reasonable rounding of 23.4375 MHz. No route-table, loss-extrema, isolation, jack-count, or open-versus-driven-zero contradiction survived independent recalculation.
- **G3. Blind gates:** mutations were made only in the private clone with originals in `work/big/`; logs are `work/blind-*`. **U31 V1/V3 exchanged** → `path_walk.py` reports both wrong control lines and `pcb_check.py` reports 14 DRC/parity errors plus 2 unconnected. **D100 pin 1/2 reversed in netlist** → `straps_check.py` reports both wrong rails, while `pin_audit` still PASSes (its diode section covers rail-to-rail diodes, not this series diode). **R511 LOAD 49.9→100 Ω** → `path_walk.py` reports both the E1 standard-set error and firmware LOAD mismatch. **U51 center paddle through-pad/via at PCB (101,74.4) deleted** → both `pcb_check.py` and `cascade.py` still return 0, as expected with eight other paddle vias; this is a negative blind control proving those gates do not detect every ground-return degradation. No main-tree file was touched.

## 5. Section 4 tables

### 5.1 Every IC power pin

Audit rail ranges: VBUS=4.5–5.5 V; enabled 3.3 V rails=3.2505–3.3495 V from TPS7A2033 ±1.5%; 3V3_S is otherwise off; DVDD=1.067–1.133 V from nominal ±3%; VLED=estimated 3.4–5.2 V subject to PWR-01. “Page” means the local manufacturer PDF, not `PIN_AUDIT.md`. All listed nets were checked against `hardware/checks/netlist.net`; repeated references are grouped explicitly.

| Reference / physical pin | Data-sheet name | Required range/connection and evidence | Netlist rail / own range | Verdict |
|---|---|---|---|---|
| U2/U3/U4 pin 1 | IN | 1.6–6.0 V; TPS7A20 p.5 §5.3 | VBUS, 4.5–5.5 V | Pass |
| U2/U3 pin 3 | EN | 0–6 V; high ≥0.9 V, low ≤0.3 V; pp.5,7 | VBUS | Pass, always on |
| U4 pin 3 | EN | Same | SYN_PWR_EN; reset 0 V, high≈3.3 V; R907 100 kΩ down | Pass |
| U2 pin 5 | OUT | Fixed 3.3 V ±1.5%; p.6 §5.5 | 3V3_D, 3.2505–3.3495 V | Pass |
| U3 pin 5 | OUT | Same | 3V3_RF, same | Pass |
| U4 pin 5 | OUT | Same | 3V3_S, off or same | Pass |
| U1 pins 1,11,20,30,38,45 | IOVDD | 1.62–3.63 V; RP2350 p.1340 Table 1688 | 3V3_D | Pass |
| U1 pin 54 | QSPI_IOVDD | RP2354: 2.97–3.63 V; same | 3V3_D | Pass |
| U1 pin 53 | USB_OTP_VDD | 3.135–3.63 V; same | 3V3_D | Pass |
| U1 pin 44 | ADC_AVDD | 1.62–3.63 V; <2.97 V compromises ADC; p.1340 | 3V3_D | Pass |
| U1 pin 49 | VREG_VIN | 2.7–5.5 V; p.1340 Table 1688 | 3V3_D | Pass |
| U1 pin 46 | VREG_AVDD | 3.135–3.63 V; p.1340 Table 1688 | VREG_AVDD via 33 Ω/4.7 µF; ≈3.244–3.343 V | Pass |
| U1 pins 6,23,39 | DVDD | 1.05–1.16 V; p.1340 Table 1688 | 1V1, 1.067–1.133 V | Pass |
| U1 pin 50 | VREG_FB | Filtered DVDD feedback; §6.1/p.401 | 1V1 | Pass |
| U1 pin 48 | VREG_LX | Switching node, not static supply; §6.3/hardware guide pp.5–7 | VREG_LX to L1 pad 2; L1 pad 1=1V1 | Pass, direction correct |
| U71–U83, each pin 16 | VCC | 2.0–6.0 V; 74HC595 p.7 Table 5 | 3V3_RF | Pass, all 13 |
| U94 pin 8 | VCC | 2.7–3.6 V family; W25Q128 pp.60–62 §§9.2–9.4 | 3V3_D | Pass |
| U5 pin 5 | VCC | 1.65–5.5 V; SN74LVC2G17 p.4 §5.3 | 3V3_D | Pass |
| Y2 pin 4 | VDD | 2.97–3.63 V for 3.3 V option; SiT1602A pp.1–2 | 3V3_S | Pass |
| D101–D123, each pin 4 | VDD | 3.3–5.3 V; WS2812B p.3 | VLED, estimated 3.4–5.2 V | Conditional: **PWR-01** |
| U11–U14, U21–U24, U31/U34, U41–U48, U51–U58, each pin 8 | VDD | 2.3–5.5 V; PE42482 p.3 Table 2 | 3V3_RF | Pass, all 26 |
| U61/U62 pin 2 | VDD | 2.3–5.5 V; PE43711 p.3 Table 2 | 3V3_RF | Pass |
| U63/U64 pin 7 | VPOS | 3.0–5.5 V; AD8317 p.3 Table 1 | 3V3_RF | Pass |
| U65 pin 6 | VCC_CP | 3.0–3.6 V; MAX2871 p.2 DC Electrical Characteristics | 3V3_S | Pass |
| U65 pin 10 | VCC_PLL | Same | 3V3_S | Pass |
| U65 pin 16 | VCC_RF | Same | 3V3_S | Pass |
| U65 pin 17 | VCC_VCO | Same | 3V3_S | Pass |
| U65 pin 28 | VCC_DIG | Same | 3V3_S | Pass |
| U65 pin 32 | VCC_SD | Same | 3V3_S | Pass |
| U65 pin 24 | REG | Reference-voltage compensation; 1 µF to GND; MAX2871 p.12 Pin Description | VREG, C660=1 µF to GND; internally generated, no published voltage range | Pass for required connection |
| U65 pin 23 | BIAS_FILT | VCO noise decoupling; 1 µF to GND; p.12 | BF, C659=1 µF | Pass for required connection |
| U65 pin 19 | NOISE_FILT | Same | NF, C658=1 µF | Pass for required connection |
| U91/U92 pin 16 | +VDD | 2.7–3.6 V for specified 2.7 V-table performance; ADS7828 p.3 | 3V3_RF | Pass |
| U91 pin 10 | REFIN/REFOUT | Internal reference 2.475–2.525 V; ADS7828 p.3 | REF_91; C912=1 µF and eight bias legs | Pass; firmware enables it, ratiometric loading intentional |
| U92 pin 10 | REFIN/REFOUT | Same | REF_92; C922=1 µF and four bias legs | Pass |
| U93 pin 5 | V+ | 1.8–5.5 V over full temperature (1.7 V permitted to 70 °C); TMP117 p.5 §6.3 | 3V3_RF | Pass |
| U63/U64 pin 1 | INHI internal bias | VPOS−0.6 V typical common mode; AD8317 p.3 Table 1 | METER_IN/REFL_IN via 47 nF; typical bias 2.6505–2.7495 V | Pass; internally biased input, not supply output |
| U63/U64 pin 8 | INLO internal bias | AC-couple to ground; AD8317 p.6 Table 3 and p.14 | METER_LO/REFL_LO via 47 nF to GND | Pass |
| D51 pin 5 | VBUS protection rail | Leakage characterized at VRM=5.25 V (150 nA max), VBR≥6 V at 1 mA; USBLC6 p.2 Table 2 | VBUS, 4.5–5.5 V | Breakdown margin ≥0.5 V; 5.5 V leakage is outside characterization point, conditional note |

PE43711 and TMP117 have no additional reference/internal-regulator outputs. D41/D42 and the RF-port ESD protectors are two-terminal devices without powered supply pins. Ground pins were checked separately in the netlist/layout audit; no power pin is hidden in the pin-audit script's PASS result.

### 5.2 Pairs and ordered sets

**USB D+/D−, independently walked from placed connector nets through protection/termination to U1 (USBLC6 figure 1; RP2350 pin table):**

| Signal | J51 | D51 | Series element | U1 | Verdict |
|---|---|---|---|---|---|
| D+ | A6+B6, `USB_CP` | pins 1+6 `USB_CP`; pin 5 VBUS, pin 2 GND | R13 27 Ω, pad 2 `USB_CP`→pad 1 `USB_DP` | pin 52 USB_DP | Straight, correct |
| D− | A7+B7, `USB_CM` | pins 3+4 `USB_CM` | R14 27 Ω, pad 2 `USB_CM`→pad 1 `USB_DM` | pin 51 USB_DM | Straight, correct |

CC1/CC2 have independent 5.1 kΩ Rd; VBUS and ground duplicates are joined. The 27 Ω values match Raspberry Pi hardware-guide p.15.

**Crystal ordered set:** U1 pin 21 XIN → Y1.1; Y1.3 XO_12 → R12 1 kΩ → U1 pin 22 XOUT; Y1.2/Y1.4=GND; C17 on XIN and C18 on XO_12 are each 15 pF. Including an estimated 3 pF stray gives 10.5 pF, consistent with the guide's approximately 10 pF target. **Pass.**

**MAX2871 differential output:** U65 pin 12 RFOUTA_P=`RFA_P` → C666 → R660/SRC_A/SRC_STAR source splitter → SOURCE/M4.RF8 path; pin 13 RFOUTA_N=`RFA_N` has the symmetric 49.9 Ω VCC_RF pull-up and passive termination, not a crossed RF route. RFOUTB pins 14/15 are tied directly to VCC_RF as required when unused. The 49.9 Ω pull-ups are permitted, but single-ended output power must not be borrowed from the choke test condition. **Connectivity/polarity pass; amplitude characterization required.**

**Complete shift chain (74HC595 pin 14=DS, 9=Q7S):**

```text
U1.19 GPIO15 SR_DAT → U71.14; U71.9 SR_1 → U72.14; U72.9 SR_2 → U73.14;
U73.9 SR_3 → U74.14; U74.9 SR_4 → U75.14; U75.9 SR_5 → U76.14;
U76.9 SR_6 → U77.14; U77.9 SR_7 → U78.14; U78.9 SR_8 → U79.14;
U79.9 SR_9 → U80.14; U80.9 SR_10 → U81.14; U81.9 SR_11 → U82.14;
U82.9 SR_12 → U83.14; U83.9 SR_RD → U1.7 GPIO4.
```

Shared SHCP: U1.18→R702 33 Ω→all pin 11. STCP: U1.27→R703 33 Ω→all pin 12. OE: U1.28→all pin 13, with R701 4.7 kΩ to 3V3_RF. MR pin 10 is high on every device; outputs are high-Z until OE is driven low. Loading the last chip first matches the physical chain.

**Representative V1…V4 end-to-end mapping:** PE42482 V1/V2/V3/V4=pins 9/10/11/12; HC595 Q0…Q7=pins 15/1/2/3/4/5/6/7.

| Switch | Register | V1 | V2 | V3 | V4 | Verdict |
|---|---|---|---|---|---|---|
| M1/U31 | U82 Q0…Q3 | 15→U31.9 | 1→U31.10 | 2→U31.11 | 3→U31.12 | Pass |
| T1/U11 | U82 Q4…Q7 | 4→U11.9 | 5→U11.10 | 6→U11.11 | 7→U11.12 | Pass |
| X1/U21 | U83 Q4…Q7 | 4→U21.9 | 5→U21.10 | 6→U21.11 | 7→U21.12 | Pass |
| P1/U41 | U71 Q0…Q3 | 15→U41.9 | 1→U41.10 | 2→U41.11 | 3→U41.12 | Pass |
| E1/U51 | U71 Q4…Q7 | 4→U51.9 | 5→U51.10 | 6→U51.11 | 7→U51.12 | Pass |

PE42482 p.9 Table 5 with LS=0: `V4V3V2V1=0000/0100/0010/0110/0001/0101/0011/0111` selects RF1/RF2/RF3/RF4/RF5/RF6/RF7/RF8; `1000` is all-off with throws terminated. The resistor arrays pull V4 high and V1–V3 low, giving `1000` whenever the registers are high-Z. `path_walk.py` independently agrees for all 104 controls; the intentional U31 V1/V3 swap was caught.

### 5.3 Connector and IC pad 1

Coordinates below are **design-frame mm**, board center X=0/north Y=0/Y downward; rotations are KiCad **top-view CCW**. Quadrants describe pin 1 after rotation. Drawing viewpoints were independently checked against: Amphenol 132322 p.1 recommended PCB layout (board x<0/body x>0 in generator coordinates); HRO USB-C drawing; JST SH/BM03B drawing; PE42482 pp.19–20 Figure 24 (unrotated pin 1 upper-left, numbering down the left and counterclockwise); and the manufacturer outlines listed below. Coordinates come from the placed PCB, not the netlist-only audit.

**All 24 SMA launches:** signal pad 1 is centered 2.125 mm inward; grounds straddle at ±2.77 mm. The 1.50×4.25 mm signal and 1.50×3.95 mm ground lands match Amphenol p.1.

| Ref | Pad 1 (mm) | Rotation | Edge/inward | Ref | Pad 1 (mm) | Rotation | Edge/inward |
|---|---|---:|---|---|---|---:|---|
| J1 | (−49,2.125) | 90° | North/south | J2 | (−35,2.125) | 90° | North/south |
| J3 | (−21,2.125) | 90° | North/south | J4 | (−7,2.125) | 90° | North/south |
| J5 | (7,2.125) | 90° | North/south | J6 | (21,2.125) | 90° | North/south |
| J7 | (35,2.125) | 90° | North/south | J8 | (49,2.125) | 90° | North/south |
| J11 | (−21,71.875) | 270° | South/north | J12 | (−7,71.875) | 270° | South/north |
| J13 | (7,71.875) | 270° | South/north | J14 | (21,71.875) | 270° | South/north |
| J21 | (−77,71.875) | 270° | South/north | J22 | (−91,71.875) | 270° | South/north |
| J23 | (−49,71.875) | 270° | South/north | J24 | (−63,71.875) | 270° | South/north |
| J25 | (49,71.875) | 270° | South/north | J26 | (63,71.875) | 270° | South/north |
| J27 | (77,71.875) | 270° | South/north | J28 | (91,71.875) | 270° | South/north |
| J31 | (−35,71.875) | 270° | South/north | J32 | (35,71.875) | 270° | South/north |
| J41 | (−97.875,15) | 180° | West/east | J42 | (−97.875,29) | 180° | West/east |

**Other connectors:** J51 has A1 and B1 (no contact literally “1”): A1=(−93.505,40.750), B1=(−93.505,47.250), rotation 270°, both GND. A6/B6=(−93.505,43.750)/(−93.505,44.750)=USB_CP; A7/B7=(−93.505,44.250)/(−93.505,43.250)=USB_CM. This matches the HRO drawing's two rows and board edge. J52 pin 1=(−75,25.825)=SWCLK, pin 2=(−74,25.825)=GND, pin 3=(−73,25.825)=SWDIO, rotation 0°, matching the JST/Raspberry Pi debug ordering. **Pass.**

**All 26 PE42482 placements:** pin 1=GND; land/pad order agrees with Figure 24.

| Ref/function | Pad 1 | Rotation / quadrant | Ref/function | Pad 1 | Rotation / quadrant |
|---|---|---|---|---|---|
| U11/T1 | (−20.5,52.65) | 180°/SE | U12/T2 | (−6.5,52.65) | 180°/SE |
| U13/T3 | (10.3,52.65) | 180°/SE | U14/T4 | (24.3,52.65) | 180°/SE |
| U21/X1 | (−53.75,52.95) | 270°/NE | U22/X2 | (−39.75,52.95) | 270°/NE |
| U23/X3 | (39.75,56.75) | 90°/SW | U24/X4 | (53.75,56.75) | 90°/SW |
| U31/M1 | (−24.3,57.75) | 0°/NW | U34/M4 | (20.5,57.75) | 0°/NW |
| U41/P1 | (−50.9,20.75) | 0°/NW | U42/P2 | (−36.9,20.75) | 0°/NW |
| U43/P3 | (−22.9,20.75) | 0°/NW | U44/P4 | (−8.9,20.75) | 0°/NW |
| U45/P5 | (5.1,20.75) | 0°/NW | U46/P6 | (19.1,20.75) | 0°/NW |
| U47/P7 | (33.1,20.75) | 0°/NW | U48/P8 | (47.1,20.75) | 0°/NW |
| U51/E1 | (−47.1,15.65) | 180°/SE | U52/E2 | (−33.1,15.65) | 180°/SE |
| U53/E3 | (−19.1,15.65) | 180°/SE | U54/E4 | (−5.1,15.65) | 180°/SE |
| U55/E5 | (8.9,15.65) | 180°/SE | U56/E6 | (22.9,15.65) | 180°/SE |
| U57/E7 | (36.9,15.65) | 180°/SE | U58/E8 | (50.9,15.65) | 180°/SE |

U61/U62 are **PE43711**, not part of that count of 26. Their pad 1 coordinates are (−5.2,56.25) and (1.4,56.25), both 0°/NW, matching the PE43711 p.24 land orientation.

**Remaining ICs, oscillators and protection array:** drawing references are RP2350 p.1331; TPS7A20 p.62; SN74LVC2G17 p.36; PE43711 p.24; AD8317 p.19; MAX2871 outline 21-0140; 74HC595 pp.4,17; ADS7828 p.20; TMP117 p.41; W25Q128 p.68; SiT1602A pp.2,11; USBLC6 pp.1,12. No pad-1 orientation error was found.

| Ref | Pad 1 coordinate | Rotation | Pad-1 net | Ref | Pad 1 coordinate | Rotation | Pad-1 net |
|---|---|---:|---|---|---|---:|---|
| U1 | (−81.55,36.8) | 180° | 3V3_D | U2 | (−80.7375,52.65) | 0° | VBUS |
| U3 | (−71.1375,52.65) | 0° | VBUS | U4 | (76.8625,31.05) | 0° | VBUS |
| U5 | (−95.3375,21.25) | 0° | TRIG_B | U63 | (−32.66,57.7) | 180° | METER_IN |
| U64 | (33.4,49.14) | 90° | REFL_IN | U65 | (65.5625,36.25) | 0° | SYN_CLK_R |
| U71 | (−43.6875,21.45) | 90° | P1_V2 | U72 | (−29.6875,21.45) | 90° | P2_V2 |
| U73 | (−15.6875,21.45) | 90° | P3_V2 | U74 | (−1.6875,21.45) | 90° | P4_V2 |
| U75 | (12.3125,21.45) | 90° | P5_V2 | U76 | (26.3125,21.45) | 90° | P6_V2 |
| U77 | (40.3125,21.45) | 90° | P7_V2 | U78 | (54.3125,21.45) | 90° | P8_V2 |
| U79 | (62.25,51.8125) | 0° | X4_V2 | U80 | (12.35,54.9125) | 0° | T4_V2 |
| U81 | (−1.6875,63.55) | 90° | T3_V2 | U82 | (−12.85,54.9125) | 0° | M1_V2 |
| U83 | (−62.75,51.8125) | 0° | X2_V2 | U91 | (−30.275,13.6625) | 90° | DC_B1 |
| U92 | (−16.6625,61.925) | 0° | DC_I1 | U93 | (27.1125,8.35) | 0° | SCL |
| U94 | (−91.0875,16.495) | 0° | FL_CS_N | Y2 | (67.7,27.85) | 180°/NE | 3V3_S (OE) |
| D51 | (−88.35,45.7375) | 90°/SW | USB_CP |  |  |  |  |

**All 23 WS2812B smart LEDs:** manufacturer pin drawing WS2812B p.2. Pad 1 is DO; the first 22 drive the next device and D123 DO is correctly unconnected.

| Ref | Pad 1 | Rotation/quadrant | Net | Ref | Pad 1 | Rotation/quadrant | Net |
|---|---|---|---|---|---|---|---|
| D101 | (−42.885,3.05) | 180°/SE | LED_1 | D102 | (−28.885,3.05) | 180°/SE | LED_2 |
| D103 | (−14.885,3.05) | 180°/SE | LED_3 | D104 | (−0.885,3.05) | 180°/SE | LED_4 |
| D105 | (13.115,3.05) | 180°/SE | LED_5 | D106 | (27.115,3.05) | 180°/SE | LED_6 |
| D107 | (41.115,3.05) | 180°/SE | LED_7 | D108 | (55.115,3.05) | 180°/SE | LED_8 |
| D109 | (95.285,70.95) | 0°/NW | LED_9 | D110 | (81.285,70.95) | 0°/NW | LED_10 |
| D111 | (67.285,70.95) | 0°/NW | LED_11 | D112 | (53.285,70.95) | 0°/NW | LED_12 |
| D113 | (39.285,70.95) | 0°/NW | LED_13 | D114 | (25.285,70.95) | 0°/NW | LED_14 |
| D115 | (11.285,70.95) | 0°/NW | LED_15 | D116 | (−2.715,70.95) | 0°/NW | LED_16 |
| D117 | (−16.715,70.95) | 0°/NW | LED_17 | D118 | (−30.715,70.95) | 0°/NW | LED_18 |
| D119 | (−44.715,70.95) | 0°/NW | LED_19 | D120 | (−58.715,70.95) | 0°/NW | LED_20 |
| D121 | (−72.715,70.95) | 0°/NW | LED_21 | D122 | (−86.715,70.95) | 0°/NW | LED_22 |
| D123 | (−57.415,4.45) | 0°/NW | unconnected DO |  |  |  |  |

Two-terminal ESD devices/diodes and passive resistor arrays are not ICs; their polarity/pad mapping was covered in the circuit audit. Every connector and multi-pin IC/oscillator/smart-LED placement is accounted for above.

### 5.4 Autonomous states

| State | Supplies/control behavior | RF/result and verdict |
|---|---|---|
| **No board power; RF on a jack** | 3V3_D/RF/S absent; resistor pulls cannot establish a logic code; all ICs unpowered | PE42482 unpowered impedance, isolation and power handling are unspecified; MAX2871 reverse output RF is unspecified. **Not guaranteed safe (RF-01).** |
| **No board power; preconnected ±25 V DC** | Jack 10 nF blocks DC from RF ICs; 1 MΩ sense network remains connected | About 20–23 µA can enter an unpowered ADS7828 clamp, whose injection rating is absent. **Small calculated stress, but no manufacturer-backed universal proof (DC-02).** |
| **Power present, blank/no firmware** | U2/U3 on, U4 off; OE high; registers high-Z; every switch pulled to `1000`; attenuator LEs low and power-up attenuation 31.75 dB each | Board ports, I1/I4/AUX/expansion terminate; **I2/I3 remain open by accepted design**; source off; detectors powered. Otherwise pass. |
| **Reset or ROM bootloader** | QSPI_SS BOOT path selects ROM when held; GPIOs return to pulls; OE is forced high and 3V3_S off | Same parked RF state as blank controller; UF2 can program internal flash. Previously lit pixels can persist until a new black frame, an indication issue only. |
| **Hung program before watchdog** | Last latched switch and synthesizer states persist; no independent analog all-off | A route or tone can persist until watchdog recovery; hot/external signals must observe the stationary-route limits. Chain readback fault instead raises OE and resets logical setup. |
| **Watchdog/three repeated hangs** | Two-second watchdog resets; three timeout boots enter ROM USB boot; count clears after 60 s of healthy operation | Recovery logic is coherent in code; real timing and source-off interval require hardware measurement. |
| **USB unplugged while +20 dBm or DC is present** | All rails collapse; firmware cannot preserve the parked code | Same unpowered limitations as rows 1–2. The printed “whatever the board does” claim is therefore too broad. |
| **3V3_RF present, controller absent/reset** | R701 to 3V3_RF holds OE high; I2C pulls remain high | Parked switch state is correctly maintained. This is also the normal blank-controller condition. |
| **3V3_D present, 3V3_RF absent** | Not reachable by normal firmware because U2/U3 enables are both hard-wired to VBUS; requires U3/assembly fault or external powering | HC595 inputs are not partial-power-down tolerant; driven high data/clock/latch can inject through clamps, with only 0/33 Ω series resistance on data/clock/latch. Fault-tolerance note, not a normal sequence defect. |
| **Source enabled/self-test** | U4/3V3_S and Y2 start; normal configuration/RF enable waits >40 ms; source routes through M4 | Normal configuration timing is ample. **F-01/F-02** are verified exceptions to the intended RF/DC safety policy. |

## 6. Checked and found right

- **Baseline generators and gates (verified):** `gen/circuit.py` reports 472 parts, 389 nets, zero errors; its five notes are the intentionally firmware-held-low MAX2871 inputs. `gen/draw.py` reproduces the schematic with model/netlist parity and ERC at 0 errors/0 warnings. `build.py --only checks` completes with DRC 0 errors/0 warnings/0 unconnected, pin audit PASS (525 power rows and 194 pair rows), 144 strap checks with 0 faults, path/RF/as-laid checks passing. Raw logs: `work/circuit.log`, `work/draw.log`, `work/checks.log`. These are gate results, not substitutes for the independent data-sheet audits below.
- **As-laid cascade reproduced (verified):** the independent rerun gives the documented 59 dB worst simultaneous-route isolation at 1 GHz and 46 dB at 6 GHz, typical route-loss extrema of 3.8–5.8, 4.9–7.4, and 6.1–9.6 dB at 1/3/6 GHz, and the documented return-loss summaries. It also confirms the model's limitation: only 93% minimum ground coverage is required by this gate, and its RF figures remain computed rather than measured.
- **Firmware baseline (verified):** `firmware/build.py --test` built the RP2354A image and host simulated board and finished with **159 passed in 78.89 s** (`work/firmware-tests.log`). This exercises neither `hal_rp2350.c` on hardware nor real timing/levels.
- **Independent power/pair audit (verified):** every supply/reference/internal-regulator connection is listed in §5.1. Apart from explicitly conditional VLED and USBLC leakage-characterization notes, required voltage ranges and decoupling are met. USB D±, crystal, synthesizer output, full 13-register chain, and representative M/T/X/P/E control mappings are correct; no swapped pair was found.
- **Controller and parked default (verified):** RP2354A regulator/coil/crystal/BOOT/flash wiring supports first UF2 or SWD programming. With RF power and a blank/reset controller, OE is held high and all 26 switches take the data-sheet `1000` terminated state; 3V3_S is off. The accepted I2/I3 exceptions remain.
- **RF arithmetic (verified):** representative I2–B4 hand calculation agrees with the cascade; switch isolation is included. Standards face the intended directions, and nominal resistor/load/detector/attenuator ratings are adequate under their documented 50 Ω conditions.
- **MAX2871 loop (verified):** actual CP=3 and N=120–240 give nominal 69.02–125.93 kHz crossover and 58.72–61.84° phase margin from the exact passive impedance. Reference, RSET, register feedback choice, decoupling and >40 ms normal startup timing are consistent.
- **Layout (verified):** a second CPW method is consistent with the masked FEM within its expected mask correction; In1/In4 references are continuous, every RF transition has nearby return vias, all 24 launch openings match intent, switch paddles/shunts are stitched, bypass loops are local, and no control track cuts In1/In4. Every connector and multi-pin IC/oscillator/smart-LED pad 1 is accounted for in §5.3 with no orientation error.
- **Fabrication/mechanical outputs (verified):** generated Gerber/drill archive matches loose files and all 3,201 PCB holes/slots; 467 BOM/CPL references match, native placements agree with the PCB, and manual BOM review found no value/package/MPN mismatch. SMA land dimensions match Amphenol p.1. Case meshes and clearances reproduce with zero rule faults; silkscreen labels were found usable and correct.
- **Blind gates (verified):** independent control-swap, reversed-series-diode and wrong-LOAD mutations were all caught by at least one named check; details and the pin-audit diode blind spot are in G3.
- **Proposed firmware patch (verified):** `patches/firmware_safety.diff` addresses F-01/F-02/FW-03 and adds latch-level/live-enable regressions. The original executable reproduces 8+8 skipped stimuli and both live-enable failures; the patched target builds without warnings and the complete suite reports **160 passed in 78.62 s** (`work/fix-full-tests.log`). A delay mutation changes and restores the learned-reference ID as intended.

## 7. Could not check

- **No physical board exists:** no USB enumeration/current/inrush, rail ripple/thermal image, regulator startup, real watchdog/BOOTSEL, signal-integrity/timing, RF power handling, unpowered impedance, mismatch/short/open survival, ESD/cable discharge, hot switching, ground-loop/EMI, charge-pump noise, source lock/phase noise/harmonics, detector accuracy, switch lifetime, or self-test false-pass/fail rate was measured. Use a current-limited source and USB compliance load, oscilloscope/logic analyzer, VNA, spectrum analyzer/power meter, programmable RF/DC stresses with safe limiting, thermal camera, and repeated-switch/temperature tests.
- **Calibration evidence:** no real 0402 standard parasitics, switch/state repeatability, temperature drift, refreshed-calibration uncertainty, or stored-correction residual can be established offline. Use VNA calibration at the cable ends, repeated standard/route Touchstone measurements, a temperature chamber, and an independent check standard/LibreCAL comparison.
- **New field solves:** committed openEMS launch/via/window results were reviewed and the cascade rerun, but no new plane-resonance, full-board crosstalk, standard-fixture, mismatch, or SMA-slot tolerance solve was run. A commercial full-wave solver (HFSS/CST/ADS) or focused openEMS models plus VNA/TDR validation would close the RF gaps; SPICE/ADS transient and PLL tools would cover overload/back-power and loop tolerances. No SPICE/Qucs/commercial solver was installed.
- **Manufacturing without network/fab output:** live stock/price, drilling surcharge, manual-SMA acceptance/labor, finished-thickness distribution, production panel/rails/fiducials, JLCPCB placement preview, solderability of bottom SMA grounds, and final landed cost require JLCPCB quotations and production files. Do not infer them from cached JSON.
- **Mechanical fit:** the case was not printed; heat-set inserts, actual USB overmold, SMA cable/wrench/torque adapter, button actuators and print shrinkage require a physical fit check.
- **Offline documentation:** exact USB hot-plug compliance criteria, allocated USB PID, current JLCPCB rules/pricing, and any manufacturer clarification of unpowered/clamp/reverse-RF ratings would have been looked up with network access. Local sheets were sufficient for the reported pinout/topology checks; no external content was sent anywhere.

## 8. Publishing concerns and unsupported claims

- **Verified publishing hygiene:** no tracked paths under `datasheets/`, `reference/`, `mfg/release/`, or `firmware/.deps/`; no machine-specific `/home`, `/Users`, `/tmp`, or `/mnt` paths in tracked content except the rule text that tells maintainers to scan for them (`work/publishing-scan.log`). The report intentionally cites PDF pages/figures without reproducing vendor content.
- **Intentional public identifiers:** the README includes a personal contact email and the USB pages name the owner; these should be confirmed as intended before publication. No private credential was found in the scan.
- **USB identity:** firmware still uses the documented shared test ID 1209:0001 and the requested 1209:BE4F has not been granted. The project's own `docs/usb/README.md` says the test ID must not be used on manufactured/redistributed devices; obtain the allocated PID before distribution. This is a known release dependency, not a new circuit finding.
- **Evidence labels:** all loss, isolation, match, thermal, cost, source-lock, calibration-refresh, and self-test figures are computed/estimated, not measured. The README does label the measured column empty; any procurement decision must not treat those values as prototype evidence.
- **Claims requiring correction before release:** F-01 makes “passed over” false as an action statement; RF-01/DC-02 make universal unpowered stress wording too broad; DC-01 prevents a guaranteed 0.5 V DC-interlock interpretation; LINK-01 requires band-qualified attenuation steps; MFG-04 leaves turnkey manufacturability/cost open; MFG-06 is a one-cent display error.
- **Claims whose evidence is necessarily pending:** B-01 calibration refresh is plausible but has no uncertainty; fixed-510 Ω AD8317 TADJ supports neither ±1 dB broadband accuracy nor the data sheet's 0.9 GHz test condition, so the README's UNCAL qualification is essential. MAX2871 resistor-pullup single-ended output/mute/harmonic levels and computed return-loss percentiles are design estimates, not guaranteed specifications.

## 9. Commands, scripts and patches

All commands below run in the private clone `project/` unless stated otherwise; `D` is this review directory. The main repository was only read. `TMPDIR` and `EM_SCRATCH` were set to `D/work/big/tmp`, `OMP_NUM_THREADS=6`, and `PYTHONDONTWRITEBYTECODE=1`.

1. Recorded `git log -1 --format='%h %ci %s'` and created `RUN.md` and this report skeleton.
2. `git clone -q --no-hardlinks <main-repository> D/project`; linked the read-only data sheets and Pico SDK, copied cached placement/JLCPCB inputs, and created `work/`, `work/big/tmp/`, and `patches/`.
3. `pdftotext -layout docs/BenchRF_schematic.pdf D/work/schematic.txt` for searchable schematic reading.
4. `python3 gen/circuit.py` → `work/circuit.log`.
5. `python3 gen/draw.py` → `work/draw.log`.
6. `python3 build.py --only checks` → `work/checks.log`.
7. `nice -n 19 ionice -c 3 python3 firmware/build.py --test` → `work/firmware-tests.log`; 159 tests passed.
8. `nice -n 19 ionice -c 3 python3 mfg/make_release.py --boards 5 --assembled 3` → `work/release.log`; then the same resource limits for `EM mech/build.py` → `work/mech.log` and `python3 tools/readme_figures.py` → `work/figures.log`.
9. Read-only publishing scan with `git ls-files` and `git grep` → `work/publishing-scan.log`.
10. `python3 -B work/reproduce_firmware_findings.py` after adding observability-only counters to the host simulator (`work/sim-instrumentation.diff`, subsequently reverted). Rebuilt with `python3 firmware/build.py --host`; output `work/firmware-finding-reproduction.log` proves F-01/F-02. The design firmware was not changed for this reproduction.
11. Release, case and figures in item 8 all completed successfully. `work/release.log` reports the release checks passed; `work/mech.log` reports 0 faults/0.30 mm closest base-board clearance; figure outputs are in `work/figures.log`.
12. Backed up the board/netlist/PATHS and ran `python3 -B work/blind_mutations.py {control|diode|load}` with targeted `pcb_check.py`, `path_walk.py`, `pin_audit.py`, and `straps_check.py`; restored originals after each mutation. Logs are `work/blind-*`.
13. Ran `python3 -B work/blind_mutations.py via` to delete U51's center paddle through-pad/via at (101,74.4) mm, then `pcb_check.py` and `EM sim/aslaid/cascade.py`; both passed, logs `work/blind-via-*`. Restored the original board.
14. Implemented F-01/F-02/FW-03 in the clone, ran `python3 firmware/build.py --host`, and ran the three focused regressions: `3 passed` (`work/fix-targeted-tests.log`). For FW-03, changed SW_DELAY 0.040→0.041 ns and back with `python3 gen/firmware_tables.py`; the ID changed and returned (`work/hash-mutation.log`).
15. Ran `nice -n 19 ionice -c 3 python3 firmware/build.py --test`. A repeat CMake configure first exposed a real-path/symlink mismatch in the review environment, not the design; copied the 52 MB Pico SDK into the clone, removed only the generated target build directory, and reran. Final result: **160 passed in 78.62 s**, target UF2 builds cleanly (`work/fix-full-tests.log`).
16. Archived original firmware with `git archive HEAD firmware/src`, built that executable with the observability-enabled simulator, and ran `work/reproduce_firmware_findings.py`; `work/baseline-firmware-reproduction.log` proves 8 RF and 8 DC skipped stimuli plus zero-error source enable at +10 dBm RF and +3.3 V DC.
17. `git diff --check` and `git diff <listed files> > patches/firmware_safety.diff` created the proposed patch (13 files, 62 insertions/19 deletions). Only this tested firmware patch is supplied; hardware/mechanical/fab changes remain recommendations requiring design-owner or JLCPCB decisions, not untested patches.
18. Verified `patches/firmware_safety.diff` with `git apply --check` in a fresh clone of `0ae5c01`; reran `python3 build.py --only checks` after restoring all mutation targets (`work/final-checks.log`). A final script confirmed all 19 finding IDs have full sections and every A1–G3 item is answered. `git diff --quiet` in the main repository confirms no tracked main-tree file changed.
