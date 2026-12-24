"""What the emulator found (firmware/emu, 2026-12-23), on the simulated board: an empty jack that needs its time, a supply that needs its time,
and triggers that do not wait. Each of these failed on the firmware that the emulator ran."""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from simboard import Board                                              # noqa: E402
from test_board import DC, HARDWARE, b, volts                           # noqa: E402,F401

EMPTY = 1.25                                                            # what a jack with nothing on it floats to


def codes(b):
    return [c for c, _ in b.errors()]


def connected(b):
    return b.trace("I2") == "B3"


# ---- a cable comes off, or goes on ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("volt", [0, -0.4, 0.4])
@pytest.mark.parametrize("jacks", [("B3",), ("I2",), ("B3", "I2")])
def test_a_cable_is_taken_off(b, jacks, volt):
    for j in jacks:
        b.side("dc %s %g" % (j, volt))
    b.side("advance 0.1")
    b.do(":ROUTe 2,B3")
    b.side("advance 0.05")
    for j in jacks:
        b.side("dc %s open" % j)
    b.side("advance 0.3")
    assert b.errors() == [] and connected(b)


def test_an_empty_jack_needs_its_time(b):
    """The simulator itself: 1.1 M and 10 nF, on the way up and on the way down."""
    for start in (0, 5):
        b.side("dc B3 %g" % start)
        b.side("advance 0.1")
        b.side("dc B3 open")
        b.side("advance 0.0115")
        assert 0.4 < volts(b, "B3") < 1.15 if start == 0 else 1.45 < volts(b, "B3") < 3.2     # 0.79 and 2.6, but for what this computer takes
        b.side("advance 0.1")
        assert abs(volts(b, "B3") - EMPTY) < 0.1


def test_a_plug_that_does_not_hold(b):
    b.do(":ROUTe 2,B3")
    for ms in (1, 3, 7, 20, 60, 11, 5, 2):
        b.side("dc B3 0")
        b.side("advance %g" % (ms / 1000))
        b.side("dc B3 open")
        b.side("advance %g" % (ms / 1000))
    b.side("advance 1.5")                                               # and what was before is forgotten
    b.side("dc B3 0")
    b.side("advance 0.05")
    b.side("dc B3 open")
    b.side("advance 0.2")
    assert b.errors() == [] and connected(b)


def test_a_cable_goes_on_at_any_moment(b):
    """The tap takes half a millisecond from 1.25 V to 0, and the watch may look at any point of it."""
    b.do(":ROUTe 2,B3")
    for k in range(40):
        b.side("later %g dc B3 0" % (3 + 0.05 * k))
        b.side("advance 0.02")
        b.side("dc B3 open")
        b.side("advance 0.1")
        assert b.errors() == [] and connected(b), k


def test_something_with_a_capacitor_goes_on(b):
    """100 nF at the other end of the cable: ten times as slow."""
    b.do(":ROUTe 2,B3")
    for ms, v in ((0, 0.1), (50, 0.45), (100, 0.7), (150, 0.87), (200, 0.98), (300, 1.12), (400, "open")):
        b.side("later %g dc B3 %s" % (ms + 1, v))
    b.side("advance 1.5")
    assert b.errors() == [] and connected(b)


def test_a_route_is_made_while_the_instruments_jack_is_on_its_way(b):
    b.side("dc I2 0")
    b.side("advance 0.1")
    b.side("dc I2 open")
    b.side("advance 0.009")                                             # 0.7 V, and that is no level to hold it to
    b.do(":ROUTe 2,B3")
    b.side("advance 0.2")
    assert b.errors() == [] and connected(b)
    b.side("dc I2 0")
    b.side("advance 0.2")
    assert b.errors() == [] and connected(b)


@pytest.mark.parametrize("volt", [5, 1.6, -0.6, -5])
def test_what_no_empty_jack_does_is_noticed_at_once(b, volt):
    for start in ("0", "open"):
        b.side("dc B3 " + start)
        b.side("advance 0.1")
        b.do(":ROUTe 2,B3")
        b.side("dc B3 %g" % volt)
        b.side("advance 0.02")
        assert codes(b) == [DC] and not connected(b)


@pytest.mark.parametrize("volt", [0.7, 1.0])
def test_a_supply_that_stops_where_an_empty_jack_passes(b, volt):
    b.side("dc B3 0")
    b.side("advance 0.1")
    b.do(":ROUTe 2,B3")
    b.side("dc B3 %g" % volt)
    b.side("advance 0.5")
    assert b.errors() == [] and connected(b)
    b.side("advance 0.7")
    assert codes(b) == [DC] and not connected(b)


def test_one_step_of_the_adc_is_no_change(b):
    b.side("dc I2 3")
    b.side("advance 0.1")
    b.do(":LIMit:DC 0")
    b.do(":ROUTe 2,B3")
    b.side("advance 3")
    assert b.errors() == [] and connected(b)
    b.side("dc I2 3.08")
    b.side("advance 0.05")
    assert codes(b) == [DC] and not connected(b)


# ---- the RF side's supply comes back --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("us", [(300, 300), (900, 900), (0, 400), (400, 0), (3000, 3000), (40000, 40000)])
def test_the_adcs_answer_later_than_the_thermometer(b, us):
    b.side("advance 0.5")
    b.side("rf_rail_rise %d %d" % us)
    b.side("later 100 dc B2 0")                                         # B1 stays empty
    for jack in ("B1", "I1", "B1", "I1"):
        b.send(":MEASure:VOLTage? " + jack)
        b.send("*OPC?")
        got = b.line()
        assert got == "1" and set(codes(b)) == {HARDWARE} or got != "1" and b.line() == "1" and abs(float(got.split(",")[0]) - EMPTY) < 0.1, got
    b.side("advance 1.5")
    b.errors()
    assert abs(volts(b, "B1") - EMPTY) < 0.1 and abs(volts(b, "I1") - EMPTY) < 0.1
    b.side("clear")                                                     # what the registers came up with: test_safety.py


def test_the_first_reading_after_the_rail_was_away(b):
    b.side("rf_rail_dead 1")
    b.side("advance 3")
    assert HARDWARE in codes(b)
    b.side("rf_rail_dead 0")
    assert abs(volts(b, "B1") - EMPTY) < 0.1 and abs(volts(b, "I4") - EMPTY) < 0.1


def test_the_first_supply_reading_after_the_rail_was_away(b):
    """It has no jack to wait for, but the ADC's reference."""
    b.side("rf_rail_dead 1")
    b.side("advance 3")
    assert HARDWARE in codes(b)
    b.side("rf_rail_dead 0")
    assert abs(float(b.ask(":SYSTem:VOLTage?").split(",")[0]) - 5.02) < 0.1
    assert b.state()["breaches"]["reference"] == 0


def test_the_first_route_after_the_rail_was_away(b):
    b.side("rf_rail_dead 1")
    b.side("advance 3")
    assert HARDWARE in codes(b)
    b.side("rf_rail_dead 0")
    b.do(":ROUTe 2,B3")
    b.side("advance 0.3")
    assert b.errors() == [] and connected(b)


def test_the_first_reading_after_power_on():
    with Board() as board:
        assert abs(volts(board, "B1") - EMPTY) < 0.1


@pytest.mark.parametrize("addr,jack", [("0x48", "B1"), ("0x49", "I1")])
def test_an_adc_that_comes_late_gets_its_reference(addr, jack):
    with Board("--fault", "i2c_dead " + addr) as board:
        assert codes(board) == [HARDWARE]
        assert board.fails(":MEASure:VOLTage? " + jack) == HARDWARE
        board.side("i2c_dead off")
        assert abs(volts(board, jack) - EMPTY) < 0.1
        assert not board.breaches()


@pytest.mark.parametrize("command", [":MEASure:VOLTage? B1", ":ROUTe 2,B1", ":SYSTem:VOLTage?", ":METer:POWer? 1GHz", ":MEASure:POWer? 5,1GHz"])
def test_right_after_a_gap_that_nobody_has_noticed(b, command):
    """The supply was away for a moment, and the references with it. What the ADC says then is 8 V off."""
    b.do(":METer:PORT 7")
    b.side("advance 0.5")
    b.side("at_command rf_rail_gap")                                    # as the command arrives: the firmware's own look, once a second, cannot come between
    b.send(command)
    b.send("*OPC?")
    assert b.line() == "1" and codes(b) == [HARDWARE]                   # no reading, and no DC that is not there
    assert abs(volts(b, "B1") - EMPTY) < 0.1
    b.side("clear")
    b.do(":ROUTe 2,B1")


@pytest.mark.parametrize("us", [0, 200, 900, 3000])
def test_a_gap_under_a_route_is_said_once(b, us):
    """The thermometer answers and the ADCs do not yet: that is no dead ADC."""
    b.do(":ROUTe 2,B3")
    b.side("advance 0.5")
    b.side("rf_rail_rise %d %d" % (us, us))
    b.side("advance 1.2")
    assert codes(b) == [HARDWARE] and not connected(b)
    b.side("clear")


def test_a_gap_while_the_readings_pass_through_zero(b):
    """The reference comes up, and what is read goes from -8 V to 1.25: for a moment every jack is at 0 V. Each round meets another moment."""
    for _ in range(60):
        b.do(":METer:PORT 7")                                           # its guard's readings delay the other ones to where it happens
        b.side("advance 0.3")
        b.side("at_command rf_rail_gap")
        b.send(":ROUTe 2,B1")
        assert codes(b) == [HARDWARE] and b.trace("I2") != "B1"
        b.do("*RST")
    b.side("clear")


def test_an_adc_that_was_away_gets_its_reference_again(b):
    b.side("i2c_dead 0x48")
    assert b.fails(":MEASure:VOLTage? B1") == HARDWARE
    b.side("i2c_dead off")
    assert abs(volts(b, "B1") - EMPTY) < 0.1


def test_a_supply_that_rises_at_power_on():
    with Board("--fault", "rf_rail_rise 1000 1000") as board:
        assert board.errors() == [] and abs(volts(board, "B1") - EMPTY) < 0.1


# ---- an input that nothing drives -----------------------------------------------------------------------------------------------

def test_no_input_floats(b):
    b.do(":SOURce:STATe ON")
    b.do(":SOURce:STATe OFF")
    assert b.state()["breaches"]["floating"] == 0
    b.side("rf_rail_dead 1")
    b.side("advance 3")
    b.errors()
    b.send(":ROUTe 2,B3")
    b.errors()
    assert b.state()["breaches"]["floating"] == 0


# ---- a trigger during a step ----------------------------------------------------------------------------------------------------

def a_list(b, source="TRIGger"):
    for j in (1, 2, 3):
        b.do(":LIST:ADD 1,B%d" % j)
    b.do(":LIST:SOURce " + source)
    b.do(":LIST:REPeat 0")


def test_a_trigger_during_a_step_came_too_soon(b):
    a_list(b)
    b.do(":LIST:STARt")
    b.side("trigger_at_latch 1")
    b.side("trigger 1")
    b.side("advance 0.05")
    assert b.ask(":LIST:STATe?") == "RUN,2,1,1"
    b.side("trigger_at_latch 2")
    b.side("trigger 2")
    b.side("advance 0.05")
    assert b.ask(":LIST:STATe?") == "RUN,3,1,4"
    b.side("trigger 1")
    b.side("advance 0.05")
    assert b.ask(":LIST:STATe?") == "RUN,1,2,4"                         # and the next one counts


def test_a_trigger_during_the_first_step_or_a_commanded_one_came_too_soon(b):
    a_list(b)
    b.side("trigger 5")                                                 # before the list runs: nobody's
    b.side("trigger_at_latch 1")
    b.do(":LIST:STARt")
    b.side("advance 0.05")
    assert b.ask(":LIST:STATe?") == "RUN,1,1,1"
    b.side("trigger_at_latch 1")
    b.do(":LIST:NEXT")
    b.side("advance 0.05")
    assert b.ask(":LIST:STATe?") == "RUN,2,1,2"


def test_the_boards_own_pulse_is_no_trigger(b):
    """TRIG OUT at TRIG IN, by a cable or by a fault: the list would run away by itself."""
    a_list(b)
    b.side("trigger_loop 1")
    b.do(":LIST:STARt")
    b.side("advance 0.05")
    assert b.ask(":LIST:STATe?") == "RUN,1,1,1"
    b.side("trigger 1")
    b.side("advance 0.05")
    assert b.ask(":LIST:STATe?") == "RUN,2,1,2"


def test_with_another_source_a_trigger_is_not_counted(b):
    a_list(b, "COMMand")
    b.do(":LIST:STARt")
    b.side("trigger_at_latch 1")
    b.do(":LIST:NEXT")
    b.side("advance 0.05")
    assert b.ask(":LIST:STATe?") == "RUN,2,1,0"


def test_a_register_that_breaks_at_any_moment_is_latched_once_at_most():
    """The pass that fills the registers can be read back only after the latch, by the next one. A bit that breaks within its 31 us reaches the switches, as with any
    chain of registers; once, and then the board lets go of them all."""
    seen = []
    for k in range(240):                            # the simulator's time is the PC's: on a busy one 80 rounds may all miss the 31 us
        with Board() as b:
            b.do(":ROUTe 2,B3")
            b.side("later %.3f stuck_shift 3 3 1" % (700 + 0.0137 * (k % 80)))
            assert int(b.ask("*TST?")) > 0 and HARDWARE in codes(b)
            s = b.state()
            assert s["bad_latches"] <= 1 and not s["oe"], k
            assert {q for q, n in s["breaches"].items() if n} <= {"undefined", "direct"}, k
            seen.append(s["bad_latches"])
        if k >= 79 and 0 < sum(seen) < len(seen) / 2:
            break
    assert 0 < sum(seen) < len(seen) / 2            # both kinds of moment were met
