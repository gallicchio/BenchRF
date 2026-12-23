"""What the emulator found in the firmware and nobody has changed yet: each fails as long as it is so (strict), and passes when it is put right.
Then its xfail goes, and it stays as a test."""
import pytest
from emuboard import Board

TRIG_IN = 22


@pytest.mark.xfail(strict=True, reason="adc.c, rf_rail(): the TMP117 answers from 1.7 V, the ADCs from 2.7 V. In between, the rail counts as there and the ADCs' "
                                       "references are never started: the next readings are 20 V off, without an error")
def test_a_command_while_the_rf_rail_rises():
    b = Board("--fault", "rf_rail_dead 1")
    b.errors()
    b.side("advance 3")
    b.errors()
    for us in range(700, 1000, 20):                                     # somewhere in the regulator's 200 us from 0 to 3.3 V
        b.variable("plant_ldo_dead").value = 1
        b.lib.ldo_again(1)
        b.run(0.02)
        b.ask(":MEASure:VOLTage? B1")
        b.errors()
        b.variable("plant_ldo_dead").value = -1
        b.lib.ldo_again(1)
        b.run(us * 1e-6)
        got = b.ask(":MEASure:VOLTage? B1")
        assert b.errors() or abs(float(got.split(",")[0]) - 1.25) < 2, "%d us after the regulator started: %s" % (us, got)


@pytest.mark.xfail(strict=True, reason="watch.c, moved(): a jack whose cable is taken off goes from 0 to 1.25 V in some 40 ms (1.1 M and the 10 nF of its coupling "
                                       "capacitor). On its way it is neither 0 V nor an empty jack: every time the connection is taken off, with error 101")
@pytest.mark.parametrize("jack", ["B3", "I2"])
def test_a_cable_is_taken_off(jack):
    with Board() as b:
        b.lib.emu_jack(b.jack(jack), 0.0, 50.0)
        b.run(0.1)
        b.do(":ROUTe 2,B3")
        b.run(0.05)
        b.lib.emu_jack(b.jack(jack), 0.0, 0.0)                          # nothing on it
        b.run(0.2)
        assert b.errors() == [] and b.trace("I2") == "B3"


@pytest.mark.xfail(strict=True, reason="adc.c, SETTLE_US: 5.8 ms are for the taps. A jack with nothing on it has 1.1 M and the 10 nF of its coupling capacitor: 11 ms time "
                                       "and again, 0.8 V low at the first reading after the RF side's supply was away")
def test_the_first_reading_after_the_rail_was_away():
    b = Board("--fault", "rf_rail_dead 1")
    b.errors()
    b.side("advance 3")
    b.errors()
    b.side("rf_rail_dead 0")
    assert abs(float(b.ask(":MEASure:VOLTage? B1").split(",")[0]) - 1.25) < 0.2


@pytest.mark.xfail(strict=True, reason="lists.c, list_task(): an edge while a step is being set is carried out as a step of its own right after it, and is not counted as too soon")
def test_a_trigger_during_a_step_is_counted_as_too_soon():
    with Board() as b:
        for j in (1, 2, 3):
            b.do(":LIST:ADD 1,B%d" % j)
        b.do(":LIST:SOURce TRIGger")
        b.do(":LIST:REPeat 0")
        b.do(":LIST:STARt")
        b.run(0.01)
        for _ in range(2):                                              # 60 us apart: the step takes some 400
            b.lib.emu_jack(TRIG_IN, 3.3, 50.0)
            b.run(5e-6)
            b.lib.emu_jack(TRIG_IN, 0.0, 50.0)
            b.run(55e-6)
        b.run(0.01)
        assert b.ask(":LIST:STATe?") == "RUN,2,1,1"
