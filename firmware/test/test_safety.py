"""What the design reviews of 2026-12-23 found (design_reviews/): each of these failed on the firmware they read. Not only the end of a
command is looked at but everything that was connected on the way there: Board.met()."""
import itertools
import os
import re
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from simboard import Board                                              # noqa: E402
from test_board import (CONFLICT, DC, HARDWARE, LIST_STOPPED, METER_LEFT, RANGE, RF, all_off, b, failures, idle,   # noqa: E402,F401
                        settings, volts)

SELFTEST, NOT_BACK, TIMEOUT = -330, 105, -365
NOTHING = "NONE,NONE,NONE,NONE,NONE,NONE"
SOURCE = {"SOURCE"}


def codes(b):
    return [c for c, _ in b.errors()]


# ---- the self-test and what is plugged in: findings 07, 11, 45, 47, F-01 ------------------------------------------------------

def test_selftest_never_connects_the_source_to_a_jack_in_use(b):
    """"Untested" has to mean that nothing went there, not only that nothing is said about it."""
    b.side("dc B4 3.3")
    b.side("rf B5 12 2400")
    b.side("dc I1 0")
    b.side("rf I3 15 1000")                         # AC-coupled: its DC reads as an empty jack's
    b.side("advance 0.1")
    b.side("clear")
    assert b.ask("*TST?") == "0"
    for jack in ("B4", "B5", "I1", "I3"):
        assert not b.met(jack) & SOURCE, jack
    assert b.met("B6") & SOURCE and b.met("I2") & SOURCE      # the others are tried
    # instrument 3's jack is also the end that proves its trunk switch, so with it all of that is left out
    out = b.ask(":SELFtest:UNTESTED?").split(",")
    assert [x for x in out if "3" not in x] == ["E4 JACK", "E5 JACK", "M1 JACK"]
    assert b.errors() == []


def test_selftest_leaves_a_jack_that_comes_into_use_meanwhile(b):
    b.side("later 700 dc B3 5")
    b.side("later 720 clear")
    assert b.ask("*TST?") == "0"
    assert b.met("B6") & SOURCE and not b.met("B3") & SOURCE
    assert b.ask(":SELFtest:UNTESTED?") == "E3 JACK"


@pytest.mark.parametrize("fault,part", [("synth_dead 1", "SOURCE"), ("unlock 1", "SOURCE"), ("i2c_dead 0x49", "ADC"), ("stuck_shift 3 3 1", "CHAIN"),
                                        ("rf_rail_dead 1", None)])
def test_a_sweep_that_breaks_off_is_a_failure(b, fault, part):
    b.do(":ROUTe 2,B3")
    b.side("later 700 " + fault)
    assert int(b.ask("*TST?")) > 0
    assert b.ask(":SELFtest:SUMMary?").startswith("FAIL,0,0,0,180,28")
    assert part is None or part in failures(b)
    assert codes(b)
    assert b.state()["synth"]["hz"] == 0
    if part == "CHAIN":                             # it may break between the check and the latch: test_drift.py has every moment
        b.side("clear")


def test_nothing_is_learned_from_a_sweep_that_breaks_off(b):
    b.do(":SELFtest:LEARn")
    b.side("standard E3 3 12")                      # what the kept readings show and computed ones do not
    for force in ("", " FORCE"):
        b.side("later 700 synth_dead 1")
        b.send(":SELFtest:LEARn" + force)
        assert SELFTEST in codes(b)
        b.side("synth_dead 0")
        assert b.ask("*TST?") == "1" and failures(b) == ["E3 SHORT"]
    with_no_reference = Board()
    try:
        with_no_reference.side("later 700 synth_dead 1")
        with_no_reference.send(":SELFtest:LEARn FORCE")
        assert SELFTEST in codes(with_no_reference) and with_no_reference.ask(":SELFtest:REFerence?") == "COMPUTED"
    finally:
        with_no_reference.close()


def test_nothing_is_learned_with_readings_left_out(b):
    b.side("dc B4 0")
    b.side("advance 0.1")
    for force in ("", " FORCE"):
        assert b.fails(":SELFtest:LEARn" + force) == SELFTEST
    assert b.ask(":SELFtest:REFerence?") == "COMPUTED"
    b.side("dc B4 open")
    b.side("advance 0.1")
    b.do(":SELFtest:LEARn")


def lone_pair():
    """Two throws that only one step has together, and it is one through to the meter whose every throw is proved by another step as well."""
    text = open(os.path.join(os.path.dirname(HERE), "src", "board_tables.c")).read().split("st_steps[ST_STEPS] = {")[1].split("\n};")[0]
    steps = [(kind, re.findall(r"\{SW_(\w+), (\d)\}", rest)) for kind, rest in re.findall(r"\{(ST_\w+),(.*)", text)]
    proves = [set(p) if kind in ("ST_REFLECT", "ST_THROUGH") else set() for kind, p in steps]
    for i, (kind, p) in enumerate(steps):
        if kind == "ST_THROUGH" and all(sum(x in s for s in proves) > 1 for x in p):
            for x, y in itertools.combinations(p, 2):
                if sum(x in q and y in q for _, q in steps) == 1:
                    return i, x, y


def test_a_wrong_reading_that_no_switch_explains_is_a_failure(b):
    """Two throws that are good each by itself and not together: the only step that has both reads 20 dB low."""
    step, x, y = lone_pair()
    b.side("pair %s %s %s %s 20" % (x + y))
    assert b.ask("*TST?") == "1"
    assert failures(b) == ["STEP %d" % step]
    assert b.ask(":SELFtest:SUMMary?") == "FAIL,180,0,0,0,28"
    for force in ("", " FORCE"):
        assert b.fails(":SELFtest:LEARn" + force) == SELFTEST
    assert b.ask(":SELFtest:REFerence?") == "COMPUTED"
    b.side("pair off")
    assert b.ask("*TST?") == "0"


def test_after_the_selftest_only_what_is_allowed_comes_back(b):
    b.do(":ROUTe 2,B3,3,B6")
    b.do(":PORT 7 SHORT")
    assert b.ask("*TST?") == "0" and b.errors() == []
    assert b.trace("I2") == "B3" and b.trace("I3") == "B6" and b.ask(":PORT? 7") == "SHORT"
    b.side("later 700 dc B3 5")
    b.side("later 720 clear")
    assert b.ask("*TST?") == "0"
    assert codes(b) == [DC, NOT_BACK]
    assert "B3" not in b.met("I2") and b.ask(":ROUTe?") == NOTHING and idle(b)


def test_after_the_selftest_the_source_is_not_put_back_unheard(b):
    b.do(":SOURce:PORT 6")
    assert b.ask("*TST?") == "0" and b.errors() == [] and b.trace("B6") == "SOURCE" and b.ask(":SOURce:STATe?") == "OFF"
    b.side("rf B6 12 2400")
    assert b.ask("*TST?") == "0"
    assert codes(b) == [RF, NOT_BACK] and b.ask(":SOURce:PORT?") == "NONE" and idle(b)


def test_a_link_turned_round_is_a_new_connection(b):
    """Port 1 comes from the attenuators' one end to the other: a new way, and its DC counts again."""
    b.do(":LINK 1,2,10,FORCE")                      # or the DC would have taken it off by itself
    b.side("dc B1 4")
    b.side("advance 0.1")
    b.do(":LINK:ATTenuation 12")                    # nothing is connected anew
    assert b.fails(":LINK 2,1,0") == DC and b.ask(":LINK?") == "B1,B2,12.00"


# ---- the source: findings 06, 10, F-02 ------------------------------------------------------------------------------------------

def test_switching_the_source_on_looks_again(b):
    b.do(":SOURce:PORT 6,FORCE")                    # what was forced for the port is not for the source
    b.side("rf B6 12 2400")
    b.side("clear")
    assert b.fails(":SOURce:STATe ON") == RF
    assert b.ask(":SOURce:STATe?") == "OFF" and b.state()["synth"]["rail"] == 0 and b.ask(":SOURce:PORT?") == "B6"
    b.side("rf B6 off")
    b.side("dc B6 3.3")
    b.side("advance 0.1")
    assert b.fails(":SOURce:STATe ON") == DC and b.state()["synth"]["rail"] == 0
    b.do(":SOURce:STATe ON,FORCE")
    assert b.state()["synth"]["hz"] == 1e9
    b.do(":SOURce:STATe ON")                        # it is on: nothing to look at
    b.do(":SOURce:STATe OFF")
    b.side("dc B6 open")
    b.side("advance 0.1")
    b.do(":SOURce:STATe ON")
    assert b.trace("B6") == "SOURCE" and b.ask(":METer:PORT?") == "NONE"
    b.do(":SOURce:STATe OFF")
    b.do(":ROUTe 1,B2")                             # and with the meter's place taken it cannot look
    assert b.fails(":SOURce:STATe ON") == RF
    b.do(":PORT 6 SHORT")                           # at a standard nothing can come in
    b.do(":SOURce:STATe ON")
    assert b.fails(":SOURce:STATe ON,OFF") == -108


@pytest.mark.parametrize("who", ["1", "AUX1"])
def test_a_port_that_cannot_be_listened_to_is_refused(b, who):
    b.do(":ROUTe %s,B2" % who)
    b.side("rf B6 20 2400")
    b.side("clear")
    before = settings(b)
    assert b.fails(":SOURce:PORT 6") == RF
    assert settings(b) == before and b.met("B6") == set() and b.state()["latches"] == 0
    b.do(":SOURce:PORT 6,FORCE")
    assert b.trace("B6") == "SOURCE"
    b.do(":ROUTe 3,B1")                             # the source stays where it was: nothing new to ask
    assert b.trace("B6") == "SOURCE" and b.trace("I3") == "B1"


@pytest.mark.parametrize("steps", [
    (":PORT 1 THRU", ":ROUTe 2,B2", ":SOURce:PORT 1"), (":PORT 1 THRU", ":SOURce:PORT 1", ":ROUTe 2,B2"),
    (":SOURce:PORT 1", ":ROUTe 2,B2", ":PORT 2 THRU"), (":PORT 2 THRU", ":ROUTe AUX1,B2", ":SOURce:PORT 1")])
def test_the_source_and_an_instrument_through_a_thru_are_refused(b, steps):
    *before, last = steps
    for c in before:
        b.do(c)
    b.side("clear")
    s = settings(b)
    assert b.fails(last) == RF and settings(b) == s
    assert not any(b.met(j) & SOURCE for j in ("I2", "AUX1"))
    b.do(last + (" FORCE" if "ROUTe" not in last else ",FORCE"))
    assert b.trace("AUX1" if "AUX1" in steps[1] else "I2") == "SOURCE"
    b.do(":SOURce:STATe OFF")
    assert b.fails(":SOURce:STATe ON") == RF        # every time it is switched on


def test_the_source_and_the_meter_through_a_thru(b):
    b.do(":PORT 1 THRU")
    b.do(":METer:PORT 2")
    b.do(":SOURce:STATe ON")
    b.do(":SOURce:PORT 1")
    assert b.errors() == [] and b.state()["meter_dbm"] > -40


def test_no_output_before_the_lock(b):
    """breaches() counts every moment at which the output is on and the loop is not locked."""
    b.do(":SOURce:STATe ON")
    for mhz in (100, 2450, 5999):
        b.do(":SOURce:FREQuency %dMHz" % mhz)
    assert b.state()["synth"]["hz"] == 5999e6 and not b.breaches()


def test_a_lock_that_flickers_is_none(b):
    b.side("flicker 35")
    assert b.fails(":SOURce:STATe ON") == HARDWARE and b.ask(":SOURce:STATe?") == "OFF"
    b.side("flicker 0")
    b.do(":SOURce:STATe ON")


@pytest.mark.parametrize("fault", ["unlock 1", "synth_dead 1"])
def test_a_source_that_loses_its_lock_is_switched_off(b, fault):
    b.do(":SOURce:STATe ON")
    b.do(":SOURce:PORT 6")
    b.side(fault)
    b.side("advance 0.01")
    assert codes(b) == [HARDWARE] and b.ask(":SOURce:STATe?") == "OFF" and b.state()["synth"]["hz"] == 0
    b.side("advance 0.1")
    assert b.state()["synth"]["rail"] < 0.01


# ---- a refused step of a list: finding 50 ---------------------------------------------------------------------------------------

def test_a_refused_step_connects_nothing_on_the_way(b):
    b.do(":ROUTe 2,B1")
    b.do(":SOURce:PORT 6")
    b.do(":LIST:ADD")
    b.do(":ROUTe:CLEar")
    b.do(":ROUTe 2,B3,3,B8")
    b.side("rf B6 12 1000")
    b.side("clear")
    before = settings(b)
    b.send(":LIST:STARt")
    assert codes(b) == [RF, LIST_STOPPED]
    assert settings(b) == before
    assert b.met("I2") <= {"B3"} and b.met("B1") == set() and b.met("I3") <= {"B8"} and b.met("B6") == {"METER"}


@pytest.mark.parametrize("now,new", [
    (":ROUTe 2,B1", ":ROUTe 2,B5"), (":ROUTe 1,B1", ":ROUTe 1,NONE,2,B5"), (":ROUTe 2,B6", ":ROUTe 2,B5"), (":ROUTe 3,B5;:PORT 6 THRU", ":ROUTe 3,B7")])
def test_what_listening_connects_is_the_meter_and_no_one_else(b, now, new):
    """From one setup to another with the source in it, refused: nobody may meet anybody new."""
    b.do(now)
    was = {j: b.trace(j) for j in ("I1", "I2", "I3", "I4")}
    b.do(":ROUTe:CLEar")
    b.do("*RST")
    for c in new.split(";") + [":SOURce:PORT 6"]:
        b.do(c)
    b.do(":LIST:ADD")
    b.do(":ROUTe:CLEar")
    b.do(now)
    b.side("rf B6 12 1000")
    b.side("clear")
    b.send(":LIST:STARt")
    assert codes(b) == [RF, LIST_STOPPED]
    for j, end in was.items():
        assert b.trace(j) == end and b.met(j) <= {end}, (j, b.met(j))
    assert b.met("B6") <= {"METER", "I2"}


# ---- off means off: findings 12, 20 -----------------------------------------------------------------------------------------------

def test_reset_disconnects_with_a_broken_chain(b):
    b.do(":ROUTe 2,B3")
    b.side("stuck_shift 1 3 0")
    b.send("*RST")
    assert codes(b) == [HARDWARE] and not b.state()["oe"] and all_off(b) and b.ask(":ROUTe?") == NOTHING
    b.side("stuck_shift off")
    b.do("*RST")
    assert idle(b) and b.state()["oe"]


def test_the_meter_is_left_with_a_broken_chain(b):
    b.do(":METer:PORT 5")
    b.side("stuck_shift 1 3 0")
    b.side("over 6.5")
    b.side("rf B5 16 1000")
    b.side("advance 0.01")
    assert METER_LEFT in codes(b) and not b.state()["oe"] and all_off(b) and b.ask(":METer:PORT?") == "NONE"
    assert b.state()["over_us_max"] < 5000


@pytest.mark.parametrize("ms,bit", [(0.2 + 0.15 * k, "1 3 0") for k in range(24)] + [(0.2 + 0.4 * k, "0 0 1") for k in range(9)])
def test_a_visit_of_the_meter_that_cannot_end_turns_everything_off(b, ms, bit):
    """The chain breaks at one moment after another of a visit that takes some 2 ms, or after it. The second bit sticks where the visit has it anyway:
    nothing shows until the visit is to end."""
    b.do(":ROUTe 2,B3")
    b.side("later %g stuck_shift %s" % (ms, bit))
    b.send(":MEASure:POWer? 5,1GHz")
    time.sleep(0.05)
    b.send("*OPC?")
    while b.line() != "1":
        pass
    assert HARDWARE in codes(b) and b.trace("B5") == "TERM" and b.ask(":METer:PORT?") == "NONE"
    b.side("clear")                                 # a bit that breaks in the middle of the checking pass is latched, once, and found right after


def test_the_bootloader_finds_every_switch_off():
    with Board() as board:
        board.do(":ROUTe 2,B3")
        board.send(":BOOTloader")
        assert '"oe": 0' in board.p.stdout.readline()


def test_nothing_is_driven_into_an_rf_side_without_its_supply():
    """breaches() counts a line of the shift registers or the attenuators that is high while 3V3_RF is not there."""
    with Board("--fault", "rf_rail_dead 1") as board:
        assert codes(board) == [HARDWARE] and not board.state()["oe"]
        for c in (":ROUTe 1,B3", ":LINK 1,2,3", "*RST", ":MEASure:VOLTage? B1", ":SYSTem:SWITches?"):
            assert board.fails(c) == HARDWARE, c
        board.side("advance 3")
        assert board.errors() == [] and not board.breaches()
        board.side("rf_rail_dead 0")                # it comes after all: the next command starts everything, the ADCs' reference first
        assert abs(volts(board, "B1") - 1.25) < 0.2
        board.do(":LINK 1,2,3")
        assert board.state()["att"] == [3, 0] and board.trace("B1") == "B2" and not board.breaches()


def test_the_rf_side_is_let_go_when_its_supply_fails(b):
    b.do(":ROUTe 2,B3")
    b.do(":LINK 5,6,10")
    b.side("rf_rail_dead 1")
    b.side("advance 2.5")
    assert codes(b) == [HARDWARE] and b.ask(":ROUTe?") == NOTHING and b.ask(":LINK?") == "NONE"
    b.side("rf_rail_dead 0")
    b.side("advance 0.1")
    assert not b.state()["oe"]                      # the registers woke up with anything: it must not reach the switches
    b.do(":ROUTe 2,B3")
    assert b.trace("I2") == "B3" and b.state()["att"] == [31.75, 31.75]


def test_a_supply_that_fails_with_nothing_to_watch(b):
    b.do(":BOARd 2 SHORT")
    b.side("rf_rail_dead 1")
    b.side("advance 2.5")
    assert codes(b) == [HARDWARE] and b.ask(":BOARd? 2") == "TERM"


def test_a_supply_that_fails_is_noticed_by_the_next_command(b):
    b.do(":ROUTe 2,B3")
    b.side("rf_rail_dead 1")
    b.send(":BOARd 5 SHORT")
    e = codes(b)                                    # one, or two if the look once a second came just before it
    assert e and set(e) == {HARDWARE} and b.ask(":ROUTe?") == NOTHING


def test_one_dead_adc_is_not_a_dead_supply(b):
    b.do(":ROUTe 2,B3")
    b.side("i2c_dead 0x48")
    b.side("advance 3")
    assert codes(b) == [HARDWARE] and b.trace("I2") == "B3"          # but its jacks are not watched any more: that is said, once


@pytest.mark.parametrize("port", range(1, 9))
def test_no_line_rests_high(b, port):
    """Whatever was shifted out last: a line that stays high would hold a dead 3V3_RF at 2.4 V until somebody notices."""
    for c in (":BOARd %d OPEN", ":BOARd %d TERM", ":PORT %d SHORT", ":PORT %d R25", ":PORT %d JACK", ":ROUTe 1,B%d", ":ROUTe 3,B%d,1,NONE", ":METer:PORT %d"):
        if c.startswith(":METer"):
            b.do(":ROUTe:CLEar")
        b.do(c % port)
        b.side("clear")
        b.side("rf_rail_dead 1")
        assert not b.breaches(), c
        b.side("advance 1.1")
        e = codes(b)                                # the meter's own guard may be the first to miss its ADC
        assert HARDWARE in e and not set(e) - {HARDWARE, METER_LEFT} and not b.breaches()
        b.side("rf_rail_dead 0")
        b.do("*RST")


def test_a_supply_that_was_gone_for_a_moment(b):
    """The ADCs answer again before anybody asks them. The registers have woken up with anything in them, and OE is low."""
    b.do(":ROUTe 2,B3")
    b.side("rf_rail_gap")                           # in one step: between two commands a busy computer lets the firmware look
    b.side("advance 1.1")
    assert codes(b) == [HARDWARE] and b.ask(":ROUTe?") == NOTHING and not b.state()["oe"]
    b.side("clear")                                 # for that second the switches were anywhere: that is counted, and is not the firmware's
    b.do(":ROUTe 2,B3")                            # and the ADCs' references had gone off
    assert b.trace("I2") == "B3" and abs(volts(b, "B1") - 1.25) < 0.2


# ---- DC that comes after the connection: sim/spice/NOTES.md, f ---------------------------------------------------------------------

def moves(b, jack, v):
    b.side("dc %s %s" % (jack, v))
    b.side("advance 0.05")


def test_dc_that_comes_to_a_connected_port_disconnects_it(b):
    b.do(":ROUTe 2,B3,3,B5")
    b.side("later 40 dc B3 3.3")
    b.side("advance 0.03")
    assert b.trace("I2") == "B3"
    b.side("advance 0.03")
    assert codes(b) == [DC] and b.ask(":ROUTe?") == "NONE,NONE,B5,NONE,NONE,NONE" and b.trace("B3") == "TERM" and b.trace("I3") == "B5"
    b.side("advance 1")
    assert b.errors() == []


def test_a_cable_may_be_plugged_in_and_out(b):
    """An empty jack floats to 1.25 V, which is nobody's DC: from there to a short and back nothing has moved."""
    b.do(":ROUTe 2,B3")
    for v in (0, "open", 0.2, -0.2, "open", 0.45, "open"):
        moves(b, "B3", v)
        moves(b, "I2", v)
        assert b.errors() == [] and b.trace("I2") == "B3", v


def test_how_far_it_may_move_is_the_limit(b):
    b.do(":LIMit:DC 2")
    moves(b, "B3", -1)
    b.do(":ROUTe 2,B3")
    moves(b, "B3", 0.9)
    assert b.errors() == [] and b.trace("I2") == "B3"
    moves(b, "B3", 1.6)                             # which would have been allowed at the start: it is the step that hurts
    assert codes(b) == [DC] and b.ask(":ROUTe? 2") == "NONE"


def test_an_instrument_may_have_dc_and_may_not_change_it(b):
    moves(b, "I2", 5)
    b.do(":ROUTe 2,B3")
    b.side("advance 0.1")
    b.do(":ROUTe 2,B4")
    b.side("advance 0.1")
    assert b.errors() == [] and b.trace("I2") == "B4"
    moves(b, "I2", 0)
    assert codes(b) == [DC] and b.ask(":ROUTe? 2") == "NONE"
    b.do(":ROUTe 2,LOAD")
    b.side("advance 0.1")
    moves(b, "I2", 12)
    assert codes(b) == [DC]


def test_force_stays_forced(b):
    b.do(":ROUTe 2,B3,FORCE")
    b.do(":ROUTe 3,B5")
    for v in (3.3, -5, 25, "open"):
        moves(b, "B3", v)
        moves(b, "I2", v)
    assert b.errors() == [] and b.trace("I2") == "B3"
    moves(b, "B5", 2)
    assert codes(b) == [DC] and b.trace("I2") == "B3" and b.ask(":ROUTe? 3") == "NONE"
    b.do(":ROUTe 2,B4")                            # without FORCE: watched again
    moves(b, "B4", 3)
    assert codes(b) == [DC]


def test_dc_takes_off_the_link_and_the_source_too(b):
    b.do(":LINK 2,7,20")
    moves(b, "B7", 3)
    assert codes(b) == [DC] and b.ask(":LINK?") == "NONE" and b.state()["att"] == [31.75, 31.75]
    b.do(":SOURce:PORT 6")
    b.do(":SOURce:STATe ON")
    moves(b, "B6", -2)
    assert codes(b) == [DC] and b.ask(":SOURce:PORT?") == "NONE" and b.trace("B6") == "TERM"


def test_dc_stops_a_list(b):
    b.do(":LIST:ADD 1,B1,2,B3")
    b.do(":LIST:ADD 1,B2,2,B3")
    b.do(":LIST:SOURce COMMand")
    b.do(":LIST:STARt")
    b.do(":LIST:NEXT")
    moves(b, "B3", 5)
    assert codes(b) == [DC, LIST_STOPPED] and b.ask(":LIST:STATe?").startswith("IDLE") and b.trace("I1") == "B2"


# ---- readings that are not what they look like: finding 49, the ends of the DC range ----------------------------------------------

@pytest.mark.parametrize("end", ["SHORT", "OPEN", "LOAD", "R100", "R25", "THRU"])
def test_power_is_read_at_a_jack_or_not_at_all(b, end):
    b.side("rf B3 -8 1000")
    b.do(":PORT 3 " + end)
    assert b.fails(":MEASure:POWer? 3,1GHz") == CONFLICT
    b.do(":METer:PORT 3")
    assert b.fails(":METer:POWer? 1GHz") == CONFLICT and b.fails(":MEASure:POWer? 3,1GHz") == CONFLICT
    b.do(":PORT 3 JACK")
    assert float(b.ask(":METer:POWer? 1GHz").split(",")[0]) == pytest.approx(-8, abs=4)


def test_power_outside_the_boards_band_is_refused(b):
    assert b.fails(":MEASure:POWer? 3,6.1GHz") == RANGE and b.fails(":METer:FREQuency 9MHz") == RANGE


def test_dc_over_the_whole_range(b):
    """1.1 M into 100 k and 100 k: 0 to 2.5 V at the ADC are -27.5 to +30 V at the jack. Within 1 % of an end it may be anything beyond."""
    for v, flag in [(-26.5, "DC"), (-12, "DC"), (0, "DC"), (5, "DC"), (28, "DC"), (28.9, "DC"), (29.7, "OVER"), (35, "OVER"), (-27.2, "OVER"), (-40, "OVER")]:
        b.side("dc B2 %g" % v)
        b.side("advance 0.1")
        got, what = b.ask(":MEASure:VOLTage? B2").split(",")
        assert what == flag, (v, got, what)
        assert float(got) == pytest.approx(max(-27.5, min(30, v)), abs=0.45), v
        if abs(v) > 0.5:
            assert b.fails(":ROUTe 1,B2") == DC
    b.do(":LIMit:DC 25")
    assert b.fails(":ROUTe 1,B2") == DC


# ---- the host: findings 46, 48 ------------------------------------------------------------------------------------------------------

def big(b, points):
    b.do(":COEFFicient:CREATE U,BIG")
    for i in range(points):
        b.send(":COEFFicient:ADD %.5f,0.123456789,0.123456789,0.123456789,0.123456789,0.123456789,0.123456789,0.123456789,0.123456789" % (0.01 + 1e-5 * i))
    assert b.errors() == []


def test_the_watchdog_and_the_host_are_served_while_a_file_is_read(tmp_path):
    """The gap must not grow with the file: at 5 MB it was more than the watchdog's 2 s."""
    path = str(tmp_path / "flash")
    with Board("--flash", path) as board:
        big(board, 1500)
        board.side("clear")
        board.do(":COEFFicient:FINish")
        assert board.state()["poll_gap_us"] < 5000
    with Board("--flash", path) as board:           # its checksum, at the first use after a start
        board.side("clear")
        assert board.ask(":COEFFicient:NUMber? U,BIG") == "1500"
        assert board.state()["poll_gap_us"] < 5000


def test_a_host_that_stops_reading(b):
    """One wait for the whole reply, an error that says so, and the next reply starts on a line of its own."""
    big(b, 1500)
    b.do(":COEFFicient:FINish")
    b.do(":ROUTe 1,B2")
    b.send(":COEFFicient:TOUCHstone? U,BIG")        # 200 kB, and nobody takes them
    start = time.monotonic()
    b.side("state")                                 # answered when the command is over
    assert time.monotonic() - start < 4
    b.send(":ROUTe? 1")
    while b.line(5) != "B2":
        pass
    assert codes(b) == [TIMEOUT]
    text = b.block(":COEFFicient:TOUCHstone? U,BIG")
    assert text.count("\n") == 1501 and b.errors() == []
