"""Can the tests fail? Each line below breaks the firmware in one place, builds it, and runs the test that is there to notice.
A test that passes on the broken firmware is no test."""
import os
import shutil
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.dont_write_bytecode = True
import build                                                            # noqa: E402

MUTANTS = [     # what is broken, the file, what stands there, what stands there instead, who must notice
    ("the ADC's reference is never turned on", "adc.c", "#define COMMAND 0x8c", "#define COMMAND 0x84", "test_the_adcs_reference"),
    ("the ADC's reference gets no time", "adc.c", "#define SETTLE_US (1300 + 9 * DC_TAP_US)", "#define SETTLE_US 100", "test_the_first_supply_reading"),
    ("the synthesizer's CE stays high", "synth.c", "    line(PIN_SYN_CE, false);\n", "", "test_the_synthesizers_lines"),
    ("its supply is not waited for", "synth.c", "#define RAIL_UP_V 2.8f", "#define RAIL_UP_V -1.0f", "test_the_synthesizers_lines"),
    ("it is programmed twice with no pause between", "synth.c", "        write_reg(s.r[i]);\n    board_wait_us(20000);", "        write_reg(s.r[i]);", "test_source"),
    ("the source is left on by a self-test", "selftest.c", "    synth_off();\n", "", "test_selftest_of_a_good_board"),
    ("throw to throw with no off between", "switches.c", "want[s] == now[s] ? now[s] : 0", "now[s]", "test_change_goes_through_off"),
    ("the chain is not read back", "switches.c", "same = false;\n            hal_put", "same = true;\n            hal_put", "test_a_stuck_register_bit"),
    ("the outputs go on before the chain is filled", "switches.c", "hal_pin_out(PIN_SR_OE_N, true);", "hal_pin_out(PIN_SR_OE_N, false);",
     "test_starts_with_everything_terminated"),
    ("two switches of one chip exchanged in the tables", "board_tables.c", "{SW_P3, SW_E3}", "{SW_E3, SW_P3}", "test_every_route"),
    ("two instruments at one port", "setup.c", "if (c->ok && c->by[sw_P[port]])", "if (0)", "test_no_two_instruments",
     "if (c->by[sw] && c->sw[sw] != rf)", "if (0)"),            # two things stand against it: both have to go
    ("the DC is not looked at", "setup.c", "!force && !port_dc_ok(j, true, &level[j])", "0", "test_dc_is_refused"),
    ("a failed command has changed the setup", "setup.c", "    if (!setup_compile(s, sw))\n        return false;\n    for", "    now = *s;\n    if (!setup_compile(s, sw))\n        return false;\n    for",
     "test_failures_change_nothing"),
    ("the meter is not guarded", "meter.c", "    if (too_much())\n", "    if (0 && too_much())\n", "test_meter_is_left_at_once"),
    ("the meter is not guarded during a wait", "synth.c", "board_wait_us(20000)", "hal_delay_us(20000)", "test_meter_is_left_in_the_middle"),
    ("a list lets everything through", "commands.c", "return !list_running() ||", "return true ||", "test_list_by_trigger"),
    ("the factory's files are not locked", "store.c", "same_word(set, FACTORY) && !unlocked", "0", "test_factory_set"),
    ("a spoilt file is given out", "store.c", "crc == head[0] ? 1 : 2", "1", "test_a_spoilt_file"),
    ("the old file goes before the new one is there", "store.c", "    w.open = true;\n    return true;",
     "    w.open = true;\n    if (store_find(set, name))\n        kill(store_find(set, name)->at);\n    return true;", "./test_store"),
    ("a file is listed before it is whole", "store.c", "    w.h.sectors = w.erased;\n", "    w.h.sectors = w.erased;\n    w.h.data_len += 1;\n", "./test_store"),
    ("of two files of one name the older one counts", "store.c", "files[i].seq > h->seq", "files[i].seq < h->seq", "./test_store"),
    ("a switch that does not move goes unnamed", "judge.c", "moves[s] = seen > 1 || bad < 2;", "moves[s] = true;", "test_selftest_finds_a_switch"),
    ("a wrong standard passes", "judge.c", "outcome[i] = (uint8_t)look(i, y[i], ref ? ref[i] : NULL, b);", "outcome[i] = S_PASS;",
     "test_selftest_finds_a_wrong_standard"),
    ("nothing is fitted", "selftest.c", "judge_fit(got.y, outcome, &selftest_fit);", "", "test_selftest_measures_the_board"),
    ("the delay is taken as computed", "judge.c", "b->delay * s->ns", "s->ns", "./test_judge"),
    ("a step's own lines get no room, and the limit is close", "judge.c", "#define OWN_NS 0.06f", "#define OWN_NS 0.0f", "./test_judge", "l.shape > 0.4f", "l.shape > 0.9f"),
    ("wrong readings pull at the fit", "judge.c", "#define FAR 0.8f", "#define FAR 1e9f", "./test_judge"),
    ("a group's LOAD is not taken off the others", "judge.c", "heard[i][f] -= off[f];", ";", "./test_judge"),
    ("a small reflection counts alone", "judge.c", "if (!alive)", "if (0)", "./test_judge"),
    ("learned readings are compared by the present fit", "judge.c", "        b = &own;\n", "", "./test_judge"),
    ("two faults at once make each other doubtful", "judge.c", "n > 1; s++)", "true; s++)", "./test_judge"),
    ("the zeros are not taken off", "adc.c", "    *v -= dc_zero[jack];\n", "", "test_dc_zero"),
    ("the zeros are not read at the start", "board.c", "    dczero_load();\n", "", "test_dc_zero"),
    ("a zero is taken with something connected", "dczero.c", "> DC_OPEN_BAND_V", "> 100", "test_dc_zero_that_cannot"),
    ("the end of the range is taken for a voltage", "adc.c", "pin < DC_END || pin > 1 - DC_END ? DC_OVER : ", "", "test_dc_over_the_whole_range"),
    # the self-test
    ("it connects the source before it looks", "selftest.c", "left_out[i] = left_out[i] || (jack >= 0 && !is_free(jack));", "left_out[i] = false;", "test_selftest_never_connects"),
    ("a reading that no switch explains is passed over", "judge.c", "            outcome[i] = S_UNCLEAR;", "            ;", "./test_judge"),
    ("and is not counted", "selftest.c", "bad += selftest_unclear(i);", ";", "test_a_wrong_reading_that_no_switch"),
    ("a throw that never closes passes", "judge.c", "if (!small(i) && silent(y))", "if (0 && silent(y))", "./test_judge"),
    ("what was forced once comes back unasked", "selftest.c", "if (!setup_apply(&was, false))", "if (!setup_apply_internal(&was))", "test_after_the_selftest"),
    ("half a sweep is learned", "selftest.c", "    if (!swept)\n        return err", "    if (0)\n        return err", "test_nothing_is_learned_from",
     "if (outcome[i] == S_SKIPPED && st_steps[i].kind != ST_BASE)", "if (0)",
     "if (selftest_part[p] != R_PASS)\n            return err", "if (0)\n            return err"),    # what was not measured is "left out" as well, and its part has failed
    ("a sweep with steps left out is learned", "selftest.c", "if (outcome[i] == S_SKIPPED && st_steps[i].kind != ST_BASE)", "if (0)", "test_nothing_is_learned_with"),
    # the source
    ("switching it on asks nothing", "source.c", "(synth_is_on() || force || setup_source_ok())", "true", "test_switching_the_source_on_looks_again"),
    ("a port nobody can hear is taken for quiet", "setup.c", "return err(E_RF, \"the meter cannot listen", "return true || err(E_RF, \"the meter cannot listen", "test_a_port_that_cannot_be_listened_to"),
    ("a THRU is taken for the end of the way", "setup.c", " : u && u != 8 ? 20 + u : 0;", " : 0;", "test_the_source_and_an_instrument_through"),
    ("a link may turn round unasked", "setup.c", "(u != 7 || (s->link[0] == port) == (now.link[0] == port))", "true", "test_a_link_turned_round"),
    ("listening connects the new setup already", "setup.c", "    setup l = now;\n    int q", "    setup l = *s;\n    int q", "test_a_refused_step_connects_nothing or test_what_listening_connects"),
    ("the output is on while it looks for its lock", "synth.c", "    line(PIN_SYN_RFEN, false);                      /* nothing", "    /* nothing", "test_no_output_before_the_lock",
     "| 1u << 10 | (out", "| (out"),                                                                # the chip's own mute stands behind it
    ("one high look is a lock", "synth.c", "if (high > 20)", "if (high > 0)", "test_a_lock_that_flickers"),
    ("a lost lock goes unnoticed", "board.c", "    synth_guard();\n", "", "test_a_source_that_loses_its_lock"),
    # faults
    ("*RST trusts the chain", "board.c", "    setup_off();                                    /* first", "    /* first", "test_reset_disconnects"),
    ("the meter's guard trusts the chain", "meter.c", "it is everything, by the way that needs no chain */\n        setup_off();", "it is everything */\n        ;", "test_the_meter_is_left_with"),
    ("a visit of the meter stays", "meter.c", "        setup_off();                                /* a meter", "        /* a meter", "test_a_visit_of_the_meter_that_cannot_end"),
    ("the bootloader finds the switches on", "commands.c", "    board_park();\n    hal_bootloader();", "    board_reset();\n    hal_bootloader();", "test_the_bootloader"),
    ("the chain is fed without its supply", "switches.c", "    switches_off();\n    if (!rf_rail())\n        return no_rail();", "    switches_off();", "test_nothing_is_driven_into"),
    ("the attenuators are fed without theirs", "atten.c", "sent = rf_rail();", "sent = true;", "test_nothing_is_driven_into"),
    ("a supply that fails is noticed at the next command only", "board.c", "    rail_task();\n", "", "test_a_supply_that_fails_with_nothing_to_watch"),
    ("the shift clock is too fast for its lines", "hal.h", "#define HAL_TICK_NS 150", "#define HAL_TICK_NS 90", "test_starts_with", "HAL_TICK_NS >= 100", "HAL_TICK_NS >= 0"),
    ("the data line rests high", "switches.c", "    hal_put(PIN_SR_DAT, false);                     /* no line", "    /* no line", "test_no_line_rests_high"),
    ("a gap in the supply is not noticed", "switches.c", "return shift(p, p) || lost();", "return shift(p, p) || shift(p, p) || lost();", "test_a_supply_that_was_gone"),
    ("DC that comes later is not looked at", "board.c", "    watch_task();\n", "", "test_dc_that_comes_to_a_connected"),
    ("an empty jack counts as 1.25 V", "watch.c", "what == DC_OPEN ? 0 : v", "v + 0 * (float)what", "test_a_plug_that_does"),
    ("FORCE is forgotten", "watch.c", "alone[jack] = !watched;", "alone[jack] = !watched && 0;", "test_force_stays_forced"),
    ("the instruments' own jacks are not watched", "watch.c", "n < N_PORT + N_INST; n++", "n < N_PORT; n++", "test_an_instrument_may_have_dc",
     "k % (N_PORT + N_INST) + 1", "k % N_PORT + 1"),
    ("a cable that comes off is DC", "watch.c", "#define DRIFT_US 1000000", "#define DRIFT_US 5000", "test_a_cable_is_taken_off"),
    ("a supply that stops where an empty jack passes is let be", "watch.c", "return hal_us() - since[jack] > DRIFT_US;", "return 0;", "test_a_supply_that_stops"),
    ("the time on the way is counted from the first cable", "watch.c", "        since[jack] = 0;\n        return 0;", "        return 0;", "test_a_plug_that_does"),
    ("what goes away from an empty jack's level waits as well", "watch.c", "*level < first[jack] || ", "", "test_what_no_empty_jack_does"),
    ("what goes beyond an empty jack's level waits as well", "watch.c", " || *level > DC_OPEN_V + DC_OPEN_BAND_V", "", "test_what_no_empty_jack_does"),
    ("a jack is held to a level on the way", "watch.c", "        first[jack] = 0;   ", "        ;   ", "test_a_route_is_made_while"),
    ("one step of the ADC is DC", "watch.c", " + 2 * DC_STEP_V", "", "test_one_step_of_the_adc"),
    ("an ADC that does not answer counts as started", "adc.c", "tell(adc_at[chip], COMMAND))", "(tell(adc_at[chip], COMMAND) || true))", "test_an_adc_that_comes_late"),
    ("the thermometer's answer is one for the ADCs", "adc.c", "        ok = both();\n", "        ok = since[0] && since[1];\n", "test_a_supply_that_rises"),
    ("a reading is believed after a gap", "commands.c", "        if (!setup_no_gap())\n            return;\n", "", "test_right_after_a_gap"),
    ("DC is believed after a gap", "setup.c", "say && !setup_no_gap()", "0", "test_right_after_a_gap"),
    ("a power is believed after a gap", "meter.c", "!setup_no_gap()", "0", "test_right_after_a_gap"),
    ("a change wipes out the trace of a gap", "switches.c", "    if (!ours) {", "    if (0 && !ours) {", "test_right_after_a_gap"),
    ("an ADC that was away keeps its start", "adc.c", "            since[chip] = 0;", "            ", "test_an_adc_that_was_away"),
    ("an empty jack gets no time after the supply", "adc.c", "#define JACKS_US (SETTLE_US + 6 * DC_JACK_US)", "#define JACKS_US SETTLE_US", "test_the_first_reading_after"),
    ("a trigger during a step is a step", "lists.c", "    edges += came;\n", "", "test_a_trigger_during_a_step"),
    ("the board's own pulse is a trigger", "lists.c", "    hal_put(PIN_TRIG_OUT, true); ", "    uint32_t pulse = hal_trigger_edges();\n    hal_put(PIN_TRIG_OUT, true); ",
     "test_the_boards_own_pulse", "hal_trigger_edges() - before;", "pulse - before;"),
    ("the ADC is blamed for a gap in the supply", "watch.c", "(!said || !rf_rail())", "!rf_rail()", "test_a_gap_under_a_route"),
    ("a trigger is counted that nobody asked for", "lists.c", "    if (list_source == LIST_TRIGGER)\n        missed", "    missed", "test_with_another_source"),
    ("the shift registers' answer floats without its supply", "switches.c", "hal_pin_in(PIN_SR_RD, PULL_DOWN)", "hal_pin_in(PIN_SR_RD, PULL_NONE)", "test_no_input_floats"),
    ("the synthesizer's answer floats until it is told", "synth.c", "hal_pin_in(PIN_SYN_MUX, PULL_DOWN)", "hal_pin_in(PIN_SYN_MUX, PULL_NONE)", "test_no_input_floats"),
    ("a list goes on without its port", "watch.c", "        list_stop();\n", "", "test_dc_stops_a_list"),
    # replies and readings
    ("power is read at a standard", "commands.c", "return end == U_JACK || err(", "return true || err(", "test_power_is_read_at_a_jack"),
    ("power is read where the board has no figures", "detector.h", "BAND_MOST_HZ 6e9", "BAND_MOST_HZ 8e9", "test_power_outside"),
    ("the limit forgets the end of the band", "detector.c", "float v = detector_volts(dbm, BAND_MOST_HZ);", "float v = -10;", "./test_util"),
    ("the watchdog waits for a file's check", "store.c", "        board_poll();                       /* 5 MB", "        /* 5 MB", "test_the_watchdog_and_the_host"),
    ("a reply goes on after a hole", "commands.c", "if (cut || hal_write", "if (hal_write", "test_a_host_that_stops_reading"),
]


@pytest.mark.parametrize("mutant", MUTANTS, ids=[m[0].replace(" ", "_") for m in MUTANTS])
def test_it_is_noticed(tmp_path, mutant):
    _, file, old, new, who, *more = mutant
    src = str(tmp_path / "src")
    shutil.copytree(os.path.join(os.path.dirname(HERE), "src"), src)
    path = os.path.join(src, file)
    text = open(path).read()
    for a, b in [(old, new)] + list(zip(more[::2], more[1::2])):
        assert a in text, "the firmware has changed: this line has to follow"
        text = text.replace(a, b)
    open(path, "w").write(text)
    sim = build.host(str(tmp_path / "out"), src, quick=True)
    if who.startswith("./"):
        r = subprocess.run([os.path.join(str(tmp_path / "out"), who)], stdout=subprocess.PIPE, text=True, timeout=120)
        assert r.returncode and "FAILED" in r.stdout, r.stdout
        return
    for again in range(3):                          # the simulator's time is the PC's: on a busy one a test of a moment can miss it, and then it passes
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "-k", who, HERE, "--ignore", os.path.abspath(__file__)],
                           env=dict(os.environ, BENCHRF_SIM=sim), stdout=subprocess.PIPE, text=True, timeout=300)
        if r.returncode:
            break
    assert r.returncode == 1, r.stdout[-3000:]      # 1: tests ran and one failed; 5 would be: no such test
