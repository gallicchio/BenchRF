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
    ("the ADC's reference gets no time", "adc.c", "#define SETTLE_US 45000", "#define SETTLE_US 100", "test_the_adcs_reference"),
    ("the synthesizer's CE stays high", "synth.c", "    line(PIN_SYN_CE, false);\n", "", "test_the_synthesizers_lines"),
    ("its supply is not waited for", "synth.c", "#define RAIL_UP_V 3.0f", "#define RAIL_UP_V -1.0f", "test_the_synthesizers_lines"),
    ("it is programmed twice with no pause between", "synth.c", "        write_reg(s.r[i]);\n    board_wait_us(20000);", "        write_reg(s.r[i]);", "test_source"),
    ("the source is left on by a self-test", "selftest.c", "    synth_off();\n", "", "test_selftest_of_a_good_board"),
    ("throw to throw with no off between", "switches.c", "want[s] == now[s] ? now[s] : 0", "now[s]", "test_change_goes_through_off"),
    ("the chain is not read back", "switches.c", "same = false;\n            hal_put", "same = true;\n            hal_put", "test_a_stuck_register_bit"),
    ("the outputs go on before the chain is filled", "switches.c", "hal_pin_out(PIN_SR_OE_N, true);", "hal_pin_out(PIN_SR_OE_N, false);",
     "test_starts_with_everything_terminated"),
    ("two switches of one chip exchanged in the tables", "board_tables.c", "{SW_P3, SW_E3}", "{SW_E3, SW_P3}", "test_every_route"),
    ("two instruments at one port", "setup.c", "if (c->ok && c->by[sw_P[port]])", "if (0)", "test_no_two_instruments",
     "if (c->by[sw] && c->sw[sw] != rf)", "if (0)"),            # two things stand against it: both have to go
    ("the DC is not looked at", "setup.c", "if (!port_dc_ok(j, true))", "if (0)", "test_dc_is_refused"),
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
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "-k", who, HERE, "--ignore", os.path.abspath(__file__)],
                       env=dict(os.environ, BENCHRF_SIM=sim), stdout=subprocess.PIPE, text=True, timeout=300)
    assert r.returncode == 1, r.stdout[-3000:]      # 1: tests ran and one failed; 5 would be: no such test
