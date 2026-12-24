"""What the firmware promises, tried on the simulated board. Every test starts a board of its own and ends by asking whether any rule
of the parts was broken meanwhile."""
import itertools
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "gen"))
from simboard import Board                                              # noqa: E402
import rfplan as RP                                                     # noqa: E402

CONFLICT, RANGE, ILLEGAL, HARDWARE, STORAGE, PROTECTED = -221, -222, -224, -240, -250, -258
DC, METER_LEFT, LIST_STOPPED, RF = 101, 102, 103, 104
JACKS = ["B%d" % k for k in range(1, 9)] + ["I%d" % k for k in range(1, 5)] + ["AUX1", "AUX2"] + \
        ["E%d%s" % (i, c) for i in range(1, 5) for c in "AB"]
OHMS = {"SHORT": "SHORT", "OPEN": "OPEN", "LOAD": "49.9", "R100": "100", "R25": "24.9"}


@pytest.fixture
def b():
    with Board() as board:
        yield board
        assert not board.breaches()


def settings(b):
    """Everything that can be read back, and where every switch really is."""
    q = [":ROUTe?", ":LINK?", ":LINK:ATT?", ":METer:PORT?", ":METer:FREQ?", ":LIMit:DC?", ":LIMit:POWer?", ":SOURce:FREQ?",
         ":SOURce:POWer?", ":SOURce:STATe?", ":SOURce:PORT?", ":LIST:COUNt?", ":LIST:SOURce?", ":LIST:INTerval?", ":LIST:REPeat?", ":LED?",
         ":LED:BLANk?"] + [":%s? %d" % (c, j) for c in ("PORT", "BOARd", "METer:CORR") for j in range(1, 9)]
    s = b.state()
    return [b.ask(x) for x in q], s["switches"], s["att"], s["oe"], s["synth"]["hz"]


def test_the_tables_are_what_gen_says_now():
    r = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "gen", "firmware_tables.py"), "--check"], stdout=subprocess.PIPE, text=True)
    assert r.returncode == 0, r.stdout


# ---- routes ---------------------------------------------------------------------------------------------------------

PARKED = {"T2": 8, "X2": 1, "T3": 1, "X3": 1}           # an idle I2 or I3 on its load: their trunk switches' common pins have no termination


def idle(b, but=()):
    """Every jack but these is terminated: by its switch, or, I2 and I3, by the load they are parked on."""
    return all(b.trace(j) == ("49.9" if j in ("I2", "I3") else "TERM") for j in JACKS if j not in but)


def all_off(b):
    """With no setting at all (no firmware, or a chain that has failed) I2 and I3 end at an open switch's common pin."""
    return all(b.trace(j) == ("COMMON" if j in ("I2", "I3") else "TERM") for j in JACKS)


def on(b):
    return {s: t for s, t in b.state()["switches"].items() if t}


def test_starts_with_everything_terminated(b):
    s = b.state()
    assert s["oe"] and on(b) == PARKED and s["att"] == [31.75, 31.75] and s["synth"]["rail"] == 0
    assert idle(b)
    assert b.errors() == []


def test_every_route(b):
    for i, j in itertools.product(range(1, 5), range(1, 9)):
        b.do(":ROUTe %d,B%d" % (i, j))
        assert b.ask(":ROUTe? %d" % i) == "B%d" % j
        assert b.trace("I%d" % i) == "B%d" % j and b.trace("B%d" % j) == "I%d" % i
        assert idle(b, ("I%d" % i, "B%d" % j)), (i, j)
        # and by the switches that the copper's own plan names
        want = {s: int(RP.throw_of(s, w)[2]) for s, w in RP.route(i, j)[1]}
        want.update({s: t for s, t in PARKED.items() if s[1] != str(i)})
        assert on(b) == want
        b.do(":ROUTe:CLEar %d" % i)


def test_four_instruments_at_once(b):
    for ports in [(1, 2, 3, 8), (8, 1, 7, 2), (5, 6, 1, 7), (2, 8, 4, 1)]:
        b.do(":ROUTe " + ",".join("%d,%d" % (i + 1, j) for i, j in enumerate(ports)))
        for i, j in enumerate(ports):
            assert b.trace("I%d" % (i + 1)) == "B%d" % j
    b.do(":ROUTe:CLEar")
    assert on(b) == PARKED


def test_other_destinations(b):
    for i in range(1, 5):
        for d, end in [("EXPA", "E%dA" % i), ("EXPB", "E%dB" % i), ("SHORT", "SHORT"), ("OPEN", "OPEN"), ("LOAD", "49.9"), ("R100", "100")]:
            b.do(":ROUTe I%d %s" % (i, d))
            assert b.trace("I%d" % i) == end and b.ask(":ROUTe? %d" % i) == d
        b.do(":ROUTe I%d NONE" % i)
    for i, aux in [(1, 2), (2, 1), (2, 2), (3, 1), (3, 2), (4, 1)]:
        b.do(":ROUTe %d,AUX%d" % (i, aux))
        assert b.trace("I%d" % i) == "AUX%d" % aux and b.ask(":ROUTe? %d" % i) == "AUX%d/B1" % aux
        b.do(":ROUTe %d,AUX%d/B6" % (i, aux))
        assert b.trace("AUX%d" % aux) == "I%d" % i and b.ask(":ROUTe? %d" % i) == "AUX%d/B6" % aux
        b.do(":ROUTe:CLEar")
    b.do(":ROUTe AUX1,B2,AUX2,B7")                  # the AUX jacks in the instruments' place: a filter between two boards
    assert b.trace("AUX1") == "B2" and b.trace("AUX2") == "B7"
    assert b.fails(":ROUTe 1,B3") == CONFLICT and b.fails(":ROUTe 4,B3") == CONFLICT
    assert b.fails(":ROUTe 1,AUX1") == CONFLICT


def test_change_goes_through_off_on_two_edges(b):
    b.do(":ROUTe 1,B1,2,B2,3,B3,4,B4")
    b.side("clear")
    b.do(":ROUTe 1,B2,2,B3,3,B4,4,B1")              # every one of the four moves
    s = b.state()
    assert s["latches"] == 2 and not s["breaches"]["direct"]
    b.side("clear")
    b.do(":ROUTe 1,B2")                             # nothing to change: no edge
    assert b.state()["latches"] == 0


# ---- what the instruments and the board see at a port -----------------------------------------------------------------

def test_standards_at_the_far_end(b):
    for i, j in [(1, 1), (2, 4), (3, 8), (4, 5)]:
        b.do(":ROUTe %d,B%d" % (i, j))
        for std, end in OHMS.items():
            b.do(":PORT %d %s" % (j, std))
            assert b.trace("I%d" % i) == end and b.ask(":PORT? %d" % j) == std
            assert b.trace("B%d" % j) == "TERM"
        b.do(":PORT %d JACK" % j)
        assert b.trace("I%d" % i) == "B%d" % j


def test_thru_to_the_partner(b):
    for j, k in [(1, 2), (2, 1), (3, 4), (6, 5), (7, 8)]:
        b.do(":PORT %d THRU" % j)
        assert b.ask(":PORT? %d" % j) == b.ask(":PORT? %d" % k) == "THRU"
        b.do(":ROUTe 2,%d,3,%d" % (j, k))
        assert b.trace("I2") == "I3" and b.trace("B%d" % j) == b.trace("B%d" % k) == "TERM"
        b.do(":PORT %d JACK" % k)
        assert b.trace("I2") == "B%d" % j and b.trace("I3") == "B%d" % k
        b.do(":ROUTe:CLEar")


def test_what_the_board_sees(b):
    for j in range(1, 9):
        for std, end in [("SHORT", "SHORT"), ("OPEN", "OPEN"), ("LOAD", "49.9"), ("TERM", "TERM")]:
            b.do(":BOARd %d %s" % (j, std))
            assert b.trace("B%d" % j) == end and b.ask(":BOARd? B%d" % j) == std
    b.do(":BOARd 3 SHORT")
    assert b.fails(":ROUTe 1,B3") == CONFLICT and b.fails(":PORT 3 OPEN") == CONFLICT
    b.do(":BOARd 3 TERM")
    b.do(":ROUTe 1,B3")
    assert b.fails(":BOARd 3 OPEN") == CONFLICT and b.trace("I1") == "B3"


def test_link(b):
    for p, q, db, parts in [(2, 7, 0, [0, 0]), (1, 8, 20.25, [20.25, 0]), (8, 1, 31.75, [31, 0.75]), (3, 4, 32, [31, 1]), (4, 3, 62, [31, 31]), (3, 4, 62.75, [31, 31.75]), (5, 6, 63.5, [31.75, 31.75])]:
        b.do(":LINK %d,%d,%g" % (p, q, db))
        assert b.trace("B%d" % p) == "B%d" % q and b.trace("B%d" % q) == "B%d" % p
        assert b.state()["att"] == parts and b.ask(":LINK?") == "B%d,B%d,%.2f" % (p, q, db)
    a = [0, 0]
    for q in range(255):                            # neither chip ever goes back on the way up, and whole dB are whole in both: above 5 GHz
        b.do(":LINK:ATT %g" % (q / 4))              # the data sheet has an error for whole steps only
        old, a = a, b.state()["att"]
        assert sum(a) == q / 4 and a[0] >= old[0] and a[1] >= old[1] and (q % 4 or q > 248 or a[0] % 1 == a[1] % 1 == 0), a
    b.do(":LINK:ATT 3.5dB")
    assert b.ask(":LINK:ATT?") == "3.50" and b.state()["att"] == [3.5, 0]
    b.do(":ROUTe 2,B1,3,B2")                        # the two in the middle are free meanwhile
    assert b.fails(":ROUTe 1,B3") == CONFLICT and b.fails(":ROUTe 4,B3") == CONFLICT
    for line, words in ((":ROUTe 1,B3", "I1 and the link both need trunk 1"), (":MEASure:POWer? 5,1GHz", "the link and the meter both need trunk 1"),
                        (":ROUTe 3,B5", "I3 and the link both need port 5")):
        b.send(line)                                # the words name both, and not the one that is not there as the one that is
        said = b.errors()
        assert len(said) == 1 and words in said[0][1], (line, said)
    assert b.fails(":LINK 3,3,10") == CONFLICT and b.fails(":LINK 3,4,63.75") == RANGE and b.fails(":LINK 3,4,1.1") == ILLEGAL
    b.do(":LINK:CLEar")
    assert b.state()["att"] == [31.75, 31.75] and b.ask(":LINK?") == "NONE"
    assert b.fails(":LINK:ATT 3") == CONFLICT


# ---- the limits ----------------------------------------------------------------------------------------------------

def test_no_two_instruments_at_one_port(b):
    b.do(":ROUTe 1,B4")
    for i in (2, 3, 4):
        assert b.fails(":ROUTe %d,B4" % i) == CONFLICT
    assert b.fails(":ROUTe 2,B5,3,B5") == CONFLICT and b.fails(":ROUTe 2,B5,2,B6") == CONFLICT
    assert b.fails(":LINK 4,5,10") == CONFLICT and b.fails(":METer:PORT 4") == CONFLICT and b.fails(":SOURce:PORT 4") == CONFLICT
    assert b.trace("B4") == "I1" and b.trace("I2") == "49.9"


def test_dc_is_refused(b):
    b.side("dc B3 3.3")
    b.side("dc B4 -5")
    b.side("dc B5 0.3")
    b.side("advance 0.1")
    assert float(b.ask(":MEAS:VOLT? B3").split(",")[0]) == pytest.approx(3.3, abs=0.15)
    before = settings(b)
    for c in (":ROUTe 1,B3", ":ROUTe 2,B4", ":ROUTe 1,B5,2,B3", ":LINK 3,5,10", ":LINK 5,3,10", ":SOURce:PORT 3", ":ROUTe AUX1,B3"):
        assert b.fails(c) == DC
        assert settings(b) == before
    b.do(":ROUTe 1,B5")
    assert b.fails(":ROUTe 1,B3") == DC and b.trace("I1") == "B5"
    b.do(":ROUTe 1,B3,FORCE")
    assert b.trace("I1") == "B3"
    b.do(":LIMit:DC 4V")
    assert b.ask(":LIMit:DC?") == "4.000"
    b.do(":ROUTe 2,B3,1,NONE")
    assert b.fails(":ROUTe 3,B4") == DC             # -5 V is as far from ground as +5 V
    b.do(":LIMit:DC 0")
    assert b.fails(":ROUTe 3,B5") == DC


def test_dc_is_looked_at_when_a_standard_gives_way_to_the_jack(b):
    b.do(":PORT 3 SHORT")
    b.do(":ROUTe 1,B3")
    b.side("dc B3 2.5")
    b.side("advance 0.1")
    assert b.fails(":PORT 3 JACK") == DC and b.trace("I1") == "SHORT"
    b.do(":PORT 3 JACK FORCE")
    assert b.trace("I1") == "B3"


def test_an_empty_jack_is_not_dc(b):
    assert b.ask(":MEAS:VOLT? B1").endswith(",OPEN")
    b.side("dc B1 0")
    b.side("advance 0.1")
    v, what = b.ask(":MEAS:VOLT? B1").split(",")
    assert what == "DC" and abs(float(v)) < 0.15
    b.side("dc I2 -12")
    b.side("advance 0.1")
    assert float(b.ask(":MEAS:VOLT? I2").split(",")[0]) == pytest.approx(-12, abs=0.3)


def test_dc_that_cannot_be_read_is_refused():
    with Board("--fault", "i2c_dead 0x48") as b:
        assert [e[0] for e in b.errors()] == [HARDWARE]
        assert b.fails(":ROUTe 1,B2") == HARDWARE and b.trace("I1") == "TERM"
        assert b.fails(":MEAS:VOLT? B2") == HARDWARE
        b.do(":ROUTe 1,B2,FORCE")


def test_the_adcs_reference():
    """It is off at power-up, needs its time, and goes off with any command byte that forgets it: right from the first reading."""
    for jack, v in [("B1", 0), ("B8", 5), ("I4", -3.3)]:
        with Board("--fault", "dc %s %g" % (jack, v)) as b:
            assert float(b.ask(":MEAS:VOLT? " + jack).split(",")[0]) == pytest.approx(v, abs=0.2)
            assert not b.breaches()


# ---- the DC taps' zeros

def volts(b, jack):
    return float(b.ask(":MEASure:VOLTage? " + jack).split(",")[0])


def test_dc_zero(tmp_path):
    flash = str(tmp_path / "flash")
    # Two resistors of 0.1 % at their worst are 0.002; the buffer's and the ADC's offsets count here as resistors too, 0.0056 for their 3.2 mV
    taps = {"B1": 0.0075, "B2": -0.0075, "B5": 0.004, "I2": -0.006}
    faults = [x for j, e in taps.items() for x in ("--fault", "tap %s %g" % (j, e))]
    with Board("--flash", flash, *faults) as b:
        assert b.ask(":MEASure:VOLTage:ZERO?") == ",".join(["0.000"] * 12)
        assert abs(volts(b, "B1") - 1.25) > 0.09 and abs(volts(b, "B2") - 1.25) > 0.09
        b.side("dc B1 0.56")
        b.side("advance 0.1")
        b.do(":ROUTe 1,B1")                         # 0.56 V reads as 0.45: let through, which is what the zeros are for
        b.do(":ROUTe:CLEar")
        assert b.fails(":MEASure:VOLTage:ZERO") == DC and b.ask(":MEASure:VOLTage:ZERO?") == ",".join(["0.000"] * 12)
        b.side("dc B1 open")
        b.side("advance 0.1")
        b.do(":MEASure:VOLTage:ZERO")
        assert all(abs(volts(b, j) - 1.25) < 0.03 for j in ["B%d" % k for k in range(1, 9)] + ["I1", "I2", "I3", "I4"])
        zero = b.ask(":MEASure:VOLTage:ZERO?")
        assert -0.12 < float(zero.split(",")[0]) < -0.09 and 0.09 < float(zero.split(",")[1]) < 0.12
        assert not b.breaches()
    with Board("--flash", flash, *faults) as b:     # after a power cycle
        assert b.ask(":MEASure:VOLTage:ZERO?") == zero
        b.do("*RST")
        for v in (0.56, -0.56, 3.3, 0):
            b.side("dc B1 %g" % v)
            b.side("dc B2 %g" % v)
            b.side("advance 0.1")
            assert abs(volts(b, "B1") - v) < 0.04 and abs(volts(b, "B2") - v) < 0.04
        b.side("dc B1 0.56")
        b.side("advance 0.1")
        assert b.fails(":ROUTe 1,B1") == DC
        b.do(":MEASure:VOLTage:ZERO:CLEar")
        assert b.ask(":MEASure:VOLTage:ZERO?") == ",".join(["0.000"] * 12)
        b.do(":MEASure:VOLTage:ZERO:CLEar")         # nothing there: nothing to do
    with Board("--flash", flash, *faults) as b:
        assert b.ask(":MEASure:VOLTage:ZERO?") == ",".join(["0.000"] * 12)


def test_dc_zero_that_cannot_be_taken(b):
    b.do(":MEASure:VOLTage:ZERO")
    zero = b.ask(":MEASure:VOLTage:ZERO?")
    for plant, take_back, code in (("dc I3 0", "dc I3 open", DC), ("dc B7 3.3", "dc B7 open", DC), ("tap B4 0.02", "tap B4 off", DC),
                                   ("i2c_dead 0x49", "i2c_dead off", HARDWARE), ("flash_dead 1", "flash_dead 0", STORAGE)):
        b.side(plant)
        b.side("advance 0.1")
        assert b.fails(":MEASure:VOLTage:ZERO") == code, plant
        b.side(take_back)
        b.side("advance 0.1")
        assert b.ask(":MEASure:VOLTage:ZERO?") == zero, plant
    b.do(":MEASure:VOLTage:ZERO")
    b.do(":COEFFicient:DELete BOARD,DCZERO")        # it is deleted like any other file
    assert b.ask(":MEASure:VOLTage:ZERO?") == ",".join(["0.000"] * 12)


def test_the_boards_own_files_are_listed_and_deleted_and_never_written_by_the_file_commands(b):
    """The DC zeros and what the self-test learned are files in the same flash as the user's. One of the user's with their names
    replaced them without a word (found on 2026-12-24, on this simulator): the zeros were gone at the next start."""
    b.do(":MEASure:VOLTage:ZERO")
    zero = b.ask(":MEASure:VOLTage:ZERO?")
    b.do(":SELFtest:LEARn")
    assert b.ask(":COEFFicient:LIST?") == "BOARD,SELFTEST"
    assert b.ask(":COEFFicient:LIST? BOARD") == "DCZERO" and b.ask(":COEFFicient:LIST? SELFTEST") == "REFERENCE"
    for name in ("BOARD,DCZERO", "board,DCZERO", "BOARD,MINE", "SELFTEST,REFERENCE", "Selftest,X"):
        assert b.fails(":COEFFicient:CREATE " + name) == -258, name
        assert b.fails(":COEFFicient:ADD 1,0.5,0.5") == -221, name          # and no file was begun
    for query in (":COEFFicient:NUMber? BOARD,DCZERO", ":COEFFicient:GET? SELFTEST,REFERENCE,0", ":COEFFicient:TOUCHstone? BOARD,DCZERO"):
        assert b.fails(query) == -256, query                                # they are no coefficients
    assert b.ask(":MEASure:VOLTage:ZERO?") == zero and b.ask(":SELFtest:REFerence?") == "LEARNED"
    b.do(":COEFFicient:CREATE BENCH,DCZERO")                                # the names are free in every other set
    b.do(":COEFFicient:ADD 1,0.5,0.5")
    b.do(":COEFFicient:FINish")
    b.do(":COEFFicient:DELete BENCH,DCZERO")
    assert b.ask(":MEASure:VOLTage:ZERO?") == zero
    b.do(":COEFFicient:DELete SELFTEST,REFERENCE")                          # the way to forget what was learned
    assert b.ask(":SELFtest:REFerence?") == "COMPUTED" and b.ask(":COEFFicient:LIST?") == "BOARD"
    assert b.ask("*TST?") == "0"


def test_meter_is_left_at_once(b):
    b.do(":METer:PORT 5")
    assert b.trace("B5") == "METER"
    b.side("over 6.5")
    b.side("rf B5 5 1000")
    b.side("advance 0.5")
    assert b.ask(":METer:PORT?") == "B5"
    b.side("rf B5 16 1000")
    b.side("advance 0.01")
    s = b.state()
    assert b.trace("B5") == "TERM" and b.ask(":METer:PORT?") == "NONE" and [e[0] for e in b.errors()] == [METER_LEFT]
    assert s["over_us_max"] < 3000


@pytest.mark.parametrize("busy,ms", [(":SOURce:STATe ON", 5), (":SOURce:STATe ON", 18), (":SOURce:STATe ON", 38), (":COEFFicient:FINish", 5),
                                     (":SELFtest:REFerence?", 5)])
def test_meter_is_left_in_the_middle_of_a_long_command(b, busy, ms):
    """The power comes while the board waits for something else."""
    b.do(":COEFFicient:CREATE U,X")
    b.do(":COEFFicient:ADD 1,0,0")
    b.do(":METer:PORT 5")
    b.side("over 6.5")
    b.side("later %d rf B5 16 1000" % ms)
    if busy.endswith("?"):
        b.side("advance 0.02")
    b.send(busy)
    b.side("advance 0.02")
    b.ask("*OPC?") if not busy.endswith("?") else (b.line(), b.ask("*OPC?"))
    assert [e[0] for e in b.errors()] == [METER_LEFT]
    assert 0 < b.state()["over_us_max"] < 3000 and b.trace("B5") == "TERM"


def test_meter_limit_at_any_frequency(b):
    """With no frequency given the limit holds at the one where the detector's output says least."""
    for mhz in (900, 2200, 3600, 5800):
        b.do(":METer:PORT 2")
        b.side("rf B2 20 %d" % mhz)
        b.side("advance 0.01")
        assert b.ask(":METer:PORT?") == "NONE", mhz
        b.errors()
        b.side("rf B2 off")
        b.do(":METer:FREQuency %dMHz" % mhz)
        b.do(":LIMit:POWer -10")
        b.do(":METer:PORT 2")
        b.side("rf B2 -12 %d" % mhz)
        b.side("advance 0.01")
        assert b.ask(":METer:PORT?") == "B2", mhz
        b.side("rf B2 4 %d" % mhz)
        b.side("advance 0.01")
        assert b.ask(":METer:PORT?") == "NONE", mhz
        b.errors()
        b.side("rf B2 off")
        b.do(":METer:FREQuency UNKNOWN")
        b.do(":LIMit:POWer 5")


def test_meter_without_its_adc(b):
    b.do(":METer:PORT 2")
    b.side("i2c_dead 0x49")
    b.side("advance 0.01")
    assert b.ask(":METer:PORT?") == "NONE" and b.errors()[0][0] == METER_LEFT


# ---- power ---------------------------------------------------------------------------------------------------------

def test_power_at_a_port(b):
    b.do(":ROUTe 2,B7,3,B8")
    before = settings(b)
    for j, dbm, mhz in [(1, -10, 900), (4, 0, 2200), (5, -25, 5800), (6, -20, 3600)]:
        b.side("rf B%d %g %g" % (j, dbm, mhz))
        got, flag = b.ask(":MEASure:POWer? %d,%gMHz" % (j, mhz)).split(",")
        assert flag == "UNCAL" and float(got) == pytest.approx(dbm, abs=4)
        assert settings(b) == before
        b.side("rf B%d off" % j)
    assert b.ask(":MEAS:POW? 1,1e9").endswith(",UNDER")
    b.side("rf B1 -10 1000")
    a = float(b.ask(":MEAS:POW? 1,1GHz").split(",")[0])
    b.do(":METer:CORRection 1,%.2f" % (-10 - a))
    got, flag = b.ask(":MEAS:POW? 1,1GHz").split(",")
    assert flag == "CORR" and float(got) == pytest.approx(-10, abs=0.1)
    b.do(":ROUTe 1,B2")
    assert b.fails(":MEAS:POW? 3,1GHz") == CONFLICT and b.fails(":METer:POWer?") == -109


def test_power_too_high_to_measure(b):
    b.side("rf B3 20 1000")
    b.side("over 7")
    assert b.fails(":MEASure:POWer? 3,1GHz") == METER_LEFT
    assert b.state()["over_us_max"] < 1000 and b.trace("B3") == "TERM"


# ---- the source ------------------------------------------------------------------------------------------------------

def test_source(b):
    b.do(":SOURce:FREQuency 2.45GHz")
    b.do(":SOURce:POWer 2")
    assert b.state()["synth"]["rail"] == 0
    assert b.fails(":SOURce:REFLectometer?") == CONFLICT and b.ask(":SOURce:LOCKed?") == "FALSE"
    b.do(":SOURce:STATe ON")
    s = b.state()["synth"]
    assert s["hz"] == 2.45e9 and s["dbm"] == 2 and b.ask(":SOURce:LOCKed?") == "TRUE"
    b.do(":SOURce:PORT 6")
    assert b.trace("B6") == "SOURCE"
    for mhz in (23.4375, 100, 433.92, 750, 1575.42, 2999.99, 3000, 4321.0987, 6000):
        b.do(":SOURce:FREQuency %.7gMHz" % mhz)
        hz = b.state()["synth"]["hz"]
        assert hz == pytest.approx(mhz * 1e6, abs=3200) and float(b.ask(":SOURce:FREQuency?")) == pytest.approx(hz, abs=0.01)
    b.do(":SOURce:STATe OFF")
    assert b.ask(":SOURce:STATe?") == "OFF" and b.state()["synth"]["hz"] == 0
    b.do(":SOURce:STATe ON")
    b.do("*RST")
    b.side("advance 0.1")
    assert b.state()["synth"]["rail"] < 0.01 and b.trace("B6") == "TERM"
    assert b.fails(":SOURce:FREQuency 20MHz") == RANGE and b.fails(":SOURce:FREQuency 6.1GHz") == RANGE and b.fails(":SOURce:POWer 3") == ILLEGAL


def test_source_that_fails_is_off_again(b):
    for fault in ("rail_dead", "synth_dead"):
        b.side(fault + " 1")
        assert b.fails(":SOURce:STATe ON") == HARDWARE and b.ask(":SOURce:STATe?") == "OFF"
        b.side("advance 0.1")
        assert b.state()["synth"]["rail"] < 0.01
        b.side(fault + " 0")
    b.do(":SOURce:STATe ON")


def test_reflectometer_hears_a_short(b):
    b.do(":SOURce:STATe ON")
    b.do(":SOURce:PORT 5")
    read = []
    for std in ("LOAD", "SHORT", "OPEN"):
        b.do(":PORT 5 " + std)
        y = []
        for mhz in range(500, 1000, 40):
            b.do(":SOURce:FREQuency %dMHz" % mhz)
            y.append(float(b.ask(":SOURce:REFLectometer?").split(",")[0]))
        read.append(max(y) - min(y))
    assert read[0] < 0.6 < 1.5 < min(read[1:])


# ---- temperature -----------------------------------------------------------------------------------------------------

def test_temperature(b):
    b.side("advance 2")
    assert b.ask(":TEMPerature?") == "23.500" and b.ask(":TEMPerature:STABLE?") == "FALSE"
    b.side("advance 62")
    assert b.ask(":TEMPerature:STABLE?") == "TRUE"
    b.side("temp 24")
    b.side("advance 2")
    assert b.ask(":TEMPerature:STABLE?") == "FALSE"
    b.side("advance 62")
    assert b.ask(":TEMPerature:STABLE?") == "TRUE"


# ---- lists -----------------------------------------------------------------------------------------------------------

def test_list_by_timer(b):
    b.do(":LIST:CLEar")
    for j in (2, 5, 8):
        b.do(":LIST:ADD 1,B%d,2,B%d" % (j, j - 1))
    b.do(":LIST:INTerval 0.5")
    b.do(":LIST:REPeat 2")
    assert b.ask(":LIST:COUNt?") == "3" and b.ask(":LIST:STEP? 2") == "B5,B4,NONE,NONE,NONE,NONE"
    b.side("clear")
    b.do(":LIST:STARt")
    seen = []
    for _ in range(6):
        seen.append((b.trace("I1"), b.trace("I2"), b.ask(":LIST:STATe?")[:7]))
        b.side("advance 0.5")
    assert seen == [("B2", "B1", "RUN,1,1"), ("B5", "B4", "RUN,2,1"), ("B8", "B7", "RUN,3,1"),
                    ("B2", "B1", "RUN,1,2"), ("B5", "B4", "RUN,2,2"), ("B8", "B7", "RUN,3,2")]
    assert b.ask(":LIST:STATe?") == "DONE,3,2,0" and b.trace("I1") == "B8" and b.state()["trig_out"] == 6


def test_list_by_trigger_and_command(b):
    for d in ("SHORT", "OPEN", "LOAD"):
        b.do(":LIST:ADD 3,%s" % d)
    b.do(":LIST:SOURce TRIGger")
    b.do(":LIST:REPeat 0")
    b.do(":LIST:STARt")
    for want in ("SHORT", "OPEN", "49.9", "SHORT", "OPEN"):
        assert b.trace("I3") == want
        b.side("trigger 1")
        b.side("advance 0.01")
    b.side("trigger 3")
    b.side("advance 0.01")
    assert b.ask(":LIST:STATe?") == "RUN,1,3,2"     # one step on, and two triggers that came too soon are counted
    for c in (":ROUTe 1,B2", ":PORT 3 SHORT", ":LINK 1,2,0", ":METer:PORT 1", ":LIST:ADD", ":LIST:CLEar", "*TST?", ":ROUTe:CLEar", ":BOARd 1 SHORT",
              ":MEASure:POWer? 1,1GHz", ":SOURce:PORT 1", ":LIST:STARt", ":LIST:INTerval 1"):
        assert b.fails(c) == CONFLICT, c
    b.do(":LIST:STOP")
    b.do(":LIST:SOURce COMMand")
    b.do(":LIST:STARt")
    b.do("*TRG")
    assert b.trace("I3") == "OPEN"
    b.do(":LIST:NEXT")
    assert b.trace("I3") == "49.9"
    b.do(":LIST:STOP")
    assert b.fails("*TRG") == CONFLICT


def test_list_stops_at_dc(b):
    b.do(":LIST:ADD 1,B1")
    b.do(":LIST:ADD 1,B2")
    b.do(":LIST:SOURce COMMAND")
    b.do(":LIST:STARt")
    b.side("dc B2 5")
    b.side("advance 0.1")
    b.send("*TRG")
    assert [e[0] for e in b.errors()] == [DC, LIST_STOPPED] and b.trace("I1") == "B1" and b.ask(":LIST:STATe?").startswith("IDLE")
    b.do(":LIST:STARt FORCE")
    b.do("*TRG")
    assert b.trace("I1") == "B2"


def test_list_keeps_a_whole_setup(b):
    b.do(":LINK 2,3,12.5")
    b.do(":PORT 7 SHORT")
    b.do(":LIST:ADD")
    b.do("*RST")
    assert b.ask(":LIST:COUNt?") == "0"
    b.do(":PORT 7 SHORT")
    b.do(":LINK 2,3,12.5")
    b.do(":LIST:ADD")
    b.do(":LINK:CLEar")
    b.do(":PORT 7 JACK")
    assert b.ask(":LIST:STEP? 1") == "NONE,NONE,NONE,NONE,NONE,NONE,LINK B2 B3 12.50,PORT B7 SHORT"
    b.do(":LIST:STARt")
    assert b.ask(":LINK?") == "B2,B3,12.50" and b.ask(":PORT? 7") == "SHORT"
    b.do(":LIST:STOP")
    b.do(":LIST:CLEar")
    for _ in range(100):
        b.do(":LIST:ADD 1,B1")
    assert b.fails(":LIST:ADD 1,B1") == -223


# ---- LEDs and buttons ------------------------------------------------------------------------------------------------

def leds(b):
    import circuit
    b.side("advance 0.1")
    return dict(zip(circuit.LED_ORDER, b.state()["leds"]))


def test_leds(b):
    b.do(":ROUTe 1,B3,2,EXPB")
    on = leds(b)
    assert {k for k, v in on.items() if v} == {"B3", "I1", "I2", "E2B", "STATUS"} and on["B3"] == on["I1"] != on["I2"] == on["E2B"]
    b.do(":LED DIM")
    dim = leds(b)
    assert {k for k, v in dim.items() if v} == {"B3", "I1", "I2", "E2B", "STATUS"} and 0 < dim["B3"] < on["B3"]
    b.do(":LED OFF")
    assert not any(leds(b).values()) and b.ask(":LED?") == "OFF"
    b.do(":LED ON")
    b.do(":LED:BLANk ON")
    assert not any(leds(b).values()) and b.ask(":LED:BLANk?") == "ON"
    b.do(":ROUTe:CLEar")
    assert {k for k, v in leds(b).items() if v} == {"STATUS"}
    n = b.state()["led_frames"]
    b.side("advance 5")
    assert b.state()["led_frames"] == n             # a wire that changes nothing is quiet


def press(b, which, bounce=0):
    for _ in range(bounce):
        b.side("button %s 1" % which)
        b.side("advance 0.003")
        b.side("button %s 0" % which)
        b.side("advance 0.003")
    b.side("button %s 1" % which)
    b.side("advance 0.05")
    b.side("button %s 0" % which)
    b.side("advance 0.05")


def test_buttons(b):
    press(b, "port", bounce=3)
    press(b, "port")                                # the first press chooses port 1, the second port 2
    press(b, "state")
    assert b.ask(":ROUTe?") == "B2,NONE,NONE,NONE,NONE,NONE"
    press(b, "state")
    assert b.ask(":ROUTe?") == "NONE,B2,NONE,NONE,NONE,NONE"
    b.do(":ROUTe 3,B8")
    press(b, "state")                               # instrument 3 is busy elsewhere: passed over
    assert b.ask(":ROUTe?") == "NONE,NONE,B8,B2,NONE,NONE"
    press(b, "state")
    assert b.ask(":ROUTe?") == "NONE,NONE,B8,NONE,NONE,NONE"
    b.side("dc B3 5")
    press(b, "port")
    press(b, "state")                               # a button never forces
    assert b.ask(":ROUTe?") == "NONE,NONE,B8,NONE,NONE,NONE" and b.errors() == []


# ---- a failed command changes nothing -----------------------------------------------------------------------------------

def test_failures_change_nothing(b):
    b.do(":ROUTe 1,B3,2,AUX2/B5")
    b.do(":PORT 3 R25")
    b.do(":BOARd 8 OPEN")
    before = settings(b)
    for line, code in [
            (":ROUTe 3", -109), (":ROUTe 3,B9", ILLEGAL), (":ROUTe 5,B1", ILLEGAL), (":ROUTe 3,B1,2", -109), (":ROUTe 3,B1,2,B9", ILLEGAL),
            (":ROUTe 3,EXPA/B2", ILLEGAL), (":ROUTe 4,B1", CONFLICT), (":ROUTe 3,B5", CONFLICT), (":PORT 5 SHORT", CONFLICT),
            (":PORT 3 SHORTED", ILLEGAL), (":PORT 3", -109), (":PORT 3 SHORT OPEN", -108), (":BOARd 3 SHORT", CONFLICT), (":LINK 1,2,3", CONFLICT),
            (":LINK 1,2,x", -104), (":LIMit:DC -1", RANGE), (":LIMit:DC 1kV", -104), (":LIMit:POWer 30", RANGE), (":SOURce:POWer 7", RANGE),
            (":SOURce:STATe MAYBE", ILLEGAL), (":LED BRIGHT", ILLEGAL), (":LIST:INTerval 0", RANGE), (":LIST:REPeat 1.5", -104), (":NONSENSE", -113),
            (":ROUTe,1", -113), (":ROUTe 1,,B3", -102), (":ROUTe 3,B1,", -102), (":FREQuency 3", -113), (":ROUTe:", -113), ("?", -113), (":", -113),
            (":SOURce:FREQuency nan", -104), (":SOURce:FREQuency inf", -104), (":SOURce:FREQuency 0x10", -104), (":SOURce:FREQuency 1e999", -104),
            (":METer:CORRection 3,99", RANGE), (":METer:PORT 0", ILLEGAL), (":FACTory:ENABLEWRITE yes", ILLEGAL), (":SELFtest:SUMMary?", -230),
            (":COEFFicient:ADD 1,0,0", CONFLICT), (":COEFFicient:GET? A,B,0", -256), (":COEFFicient:CREATE A", -109), ("*IDN", -113),
            (":COEFFicient:CREATE a/b,c", -257), (":COEFFicient:CREATE FACTORY,X", PROTECTED), (":COEFFicient:DELete factory,X", PROTECTED)]:
        assert b.fails(line) == code, line
        assert settings(b) == before, line
    b.send("x" * 3000)
    assert [e[0] for e in b.errors()] == [-363]
    b.send(":PORT 3 SHORT;:NONSENSE;:PORT 3 OPEN")  # what follows a failure in a line is not done
    assert [e[0] for e in b.errors()] == [-113] and b.ask(":PORT? 3") == "SHORT"


def test_the_error_queue(b):
    for _ in range(40):
        b.send(":NONSENSE")
    e = b.errors()
    assert [c for c, _ in e] == [-113] * 15 + [-350]
    b.send(":NONSENSE")
    b.do("*CLS")
    assert b.ask(":SYSTem:ERRor?") == '0,"No error"'
    b.send(':NON"SENSE\x01')
    assert b.ask(":SYSTem:ERRor?").count('"') == 2


def test_the_parser(b):
    assert b.ask("*idn?") == "Gallicchio,BenchRF,SIM00001," + b.ask(":FIRMWARE?")
    b.send("*OPC?\r")
    assert b.line() == "1"
    b.do("rout i1 b3")
    assert b.ask("ROUTE? 1") == b.ask(":rout? I1") == "B3"
    assert b.ask(":ROUTe? 1;*OPC?;:PORTS?") == "B3;1;8"
    b.do("  :ROUTe   2 ,  B4  ")
    assert b.ask(":ROUTe? 2") == "B4"
    b.send("\n\n ; ;")
    assert b.errors() == []
    assert b.fails(":ROU? 1") == -113 and b.fails(":ROUTes? 1") == -113


def test_reset(b):
    fresh = settings(b)
    for c in (":ROUTe 2,B3", ":LINK 1,2,10", ":PORT 5 OPEN", ":BOARd 6 SHORT", ":LIMit:DC 3", ":LIMit:POWer 0", ":SOURce:FREQuency 2GHz", ":SOURce:POWer 5",
              ":SOURce:STATe ON", ":METer:FREQuency 3GHz", ":METer:CORRection 4,1", ":LIST:ADD", ":LIST:INTerval 3", ":LIST:REPeat 4", ":LED DIM", ":LED:BLANk ON"):
        b.do(c)
    assert settings(b) != fresh
    b.do("*RST")
    assert settings(b) == fresh


def test_bootloader():
    with Board() as b:
        b.do(":ROUTe 1,B3")
        b.do(":SOURce:STATe ON")
        b.send(":BOOTloader")
        assert '"event": "bootloader"' in b.p.stdout.readline()
        assert b.p.wait(5) == 0


# ---- faults of the chain ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("chip,bit,level", [(0, 0, 0), (0, 7, 1), (5, 3, 0), (5, 3, 1), (12, 7, 0), (12, 0, 1)])
def test_a_stuck_register_bit_is_caught(chip, bit, level):
    fault = "stuck_shift %d %d %d" % (chip, bit, level)
    with Board("--fault", fault) as b:              # from the start: the outputs never go on
        assert [e[0] for e in b.errors()][:1] == [HARDWARE] and not b.state()["oe"]
        assert b.fails(":ROUTe 1,B3") == HARDWARE and all_off(b)
        assert b.fails(":SYSTem:SWITches?") == HARDWARE
        assert not b.breaches()
        b.side("stuck_shift off")                   # and once it is well again, the next command starts it
        b.do(":ROUTe 1,B3")
        assert b.trace("I1") == "B3"
    with Board() as b:                              # in the middle of things: what was connected stays, or all is off
        b.do(":ROUTe 1,B3,3,B6")
        was = b.state()["switches"]
        b.side(fault)
        assert b.fails(":ROUTe 2,B4") == HARDWARE
        assert b.state()["switches"] == was and b.trace("I2") == "49.9"
        assert b.fails(":SYSTem:SWITches?") == HARDWARE
        assert not b.state()["oe"] and all_off(b) and b.ask(":ROUTe? 1") == "NONE"
        assert not b.breaches()


def test_switches_query(b):
    b.do(":ROUTe 1,B3")
    got = dict(x.split() for x in b.ask(":SYSTem:SWITches?").split(","))
    assert len(got) == 26 and {k: v for k, v in got.items() if v != "OFF"} == {"M1": "JACK", "T1": "P3", "P3": "T1", "E3": "JACK", "T2": "X", "X2": "LOAD",
                                                                                "T3": "X", "X3": "LOAD"}


# ---- the synthesizer's rule ------------------------------------------------------------------------------------------------

def test_the_synthesizers_lines_are_never_fed_without_its_supply(b):
    for _ in range(3):
        b.do(":SOURce:STATe ON")
        b.do(":SOURce:FREQuency 1.5GHz")
        b.do(":SOURce:STATe OFF")
        b.do(":SOURce:FREQuency 1.6GHz")            # programs nothing: the supply is off
        b.do(":SOURce:STATe ON")
        b.do("*RST")
        assert b.ask("*TST?") == "0"
    b.side("rail_dead 1")
    b.send(":SOURce:STATe ON")
    b.errors()
    assert not b.breaches()


# ---- the self-test ----------------------------------------------------------------------------------------------------------

def failures(b):
    f = b.ask(":SELFtest:FAILures?")
    return [] if f == "NONE" else f.split(",")


def test_selftest_of_a_good_board(b):
    b.do(":ROUTe 1,B3,2,AUX2/B5")
    b.do(":SOURce:STATe ON")
    before = settings(b)
    assert b.ask("*TST?") == "0" and b.errors() == []
    after = settings(b)
    assert b.ask(":SOURce:STATe?") == "OFF" and after[1:4] == before[1:4] and after[4] == 0
    assert b.ask(":SELFtest:SUMMary?") == "PASS,180,0,0,0,28" and failures(b) == [] and b.ask(":SELFtest:UNTESTED?") == "NONE"
    assert len(b.ask(":SELFtest:UNREACHable?").split(",")) == 28 and b.ask(":SELFtest:REFerence?") == "COMPUTED"


def test_selftest_against_its_own_readings(b):
    b.do(":SELFtest:LEARn")
    assert b.ask(":SELFtest:REFerence?") == "LEARNED" and b.ask("*TST?") == "0"
    b.side("standard E3 3 12")                      # a short with 12 ohm: too little for the computed values, enough for these
    assert b.ask("*TST?") == "1" and failures(b) == ["E3 SHORT"]
    assert b.fails(":SELFtest:LEARn") == -330 and b.ask(":SELFtest:REFerence?") == "LEARNED"


# one of each kind of switch, and the throw it stays at
@pytest.mark.parametrize("learned", [False, True])
@pytest.mark.parametrize("switch,at", [("P3", 0), ("E3", 0), ("E3", 2), ("P6", 7), ("E8", 5), ("T1", 0), ("T2", 4), ("T3", 0), ("T4", 5), ("X4", 0), ("M1", 0), ("M4", 0)])
def test_selftest_finds_a_switch_that_does_not_move(b, switch, at, learned):
    if learned:
        b.do(":SELFtest:LEARn")
    b.side("stuck_switch %s %d" % (switch, at))
    assert b.ask("*TST?") != "0"
    f = failures(b)
    # A switch that stays off in the middle of the only way to a neighbour cannot be told from that neighbour: both are named
    series = {"P3": "E3", "E3": "P3", "E8": "P8", "T1": "M1", "M1": "T1"}
    if f != [switch + " STILL"]:
        assert switch + (" SOURCE?" if switch == "M4" else " STILL?") in f and len(f) <= 3, f
        assert switch in ("M4", "X4") or switch in series and series[switch] + " STILL?" in f, f
    assert b.ask(":SOURce:STATe?") == "OFF" and b.state()["synth"]["hz"] == 0


@pytest.mark.parametrize("switch,throw,ohms,name", [
    ("E3", 3, 1e9, "SHORT"), ("P5", 6, 0, "OPEN"), ("X4", 8, 0, "R100"), ("E6", 2, 1e9, "R25"), ("E2", 1, 1e9, "LOAD"), ("M1", 8, 0, "LOAD"),
    ("P1", 1, 0, "LOAD"), ("P8", 3, 200, "SHORT"), ("M1", 4, 1e9, "SHORT")])
def test_selftest_finds_a_wrong_standard(b, switch, throw, ohms, name):
    b.side("standard %s %d %g" % (switch, throw, ohms))
    assert b.ask("*TST?") == "1" and failures(b) == ["%s %s" % (switch, name)]
    assert b.ask(":SELFtest:RESult? " + switch).count("FAIL") == 1


# Boards that are not the computed one: a factor on the lines' delay and on the loss, ns a switch, and the seed by which every line is
# up to 3 mm longer or shorter. Two opposite corners and two between; test_judge.c has more boards and every fault there can be
OTHERS = [(0.93, 0.8, 0.03, 1), (1.07, 1.25, 0.07, 2), (0.957, 1.13, 0.061, 3), (1.041, 0.87, 0.036, 4)]
PLANTED = [("stuck_switch P3 0", "P3 STILL?,E3 STILL?"), ("stuck_switch E3 2", "E3 STILL"), ("stuck_switch P6 7", "P6 STILL"),
           ("stuck_switch E8 5", "P8 STILL?,E8 STILL?"), ("stuck_switch T1 0", "T1 STILL?,M1 STILL?"), ("stuck_switch T2 4", "T2 STILL"),
           ("stuck_switch T3 0", "T3 STILL"), ("stuck_switch T4 5", "T4 STILL"), ("stuck_switch X4 0", "T4 X?,X4 STILL?"),
           ("stuck_switch M4 0", "T4 STILL?,M4 SOURCE?"), ("standard E3 3 1e9", "E3 SHORT"), ("standard P5 6 0", "P5 OPEN"),
           ("standard X4 8 0", "X4 R100"), ("standard E6 2 1e9", "E6 R25"), ("standard E2 1 1e9", "E2 LOAD"), ("standard M1 8 0", "M1 LOAD"),
           ("standard P1 1 0", "P1 LOAD"), ("standard P8 3 200", "P8 SHORT"), ("standard M1 4 1e9", "M1 SHORT")]


@pytest.mark.parametrize("delay,loss,switch_ns,seed", OTHERS)
def test_selftest_on_a_board_that_is_not_as_computed(b, delay, loss, switch_ns, seed):
    b.side("model %g %g %g" % (delay, loss, switch_ns))
    b.side("lengths 3 %d" % seed)
    b.side("mismatch 0.07 0.18 %d" % seed)          # the switches' typical return loss, at other phases
    assert b.ask("*TST?") == "0" and failures(b) == [] and b.ask(":SELFtest:SUMMary?") == "PASS,180,0,0,0,28"
    for fault, says in PLANTED:
        b.side(fault)
        assert b.ask("*TST?") != "0" and b.ask(":SELFtest:FAILures?") == says, fault
        b.side(fault.rsplit(" ", 1)[0] + " off")
    b.side("stuck_output 2 6 1")
    assert b.ask("*TST?") != "0" and {x.split()[0] for x in failures(b)} == {"E3"}
    b.side("stuck_output off")
    b.side("clear")                                 # as in test_selftest_finds_a_stuck_output
    assert b.ask("*TST?") == "0"


def test_selftest_measures_the_board(b):
    """:SELFtest:FIT? with every line as long as drawn: good to 0.04, and to 0.1 in the loss, which the detector's slope is part of."""
    assert b.fails(":SELFtest:FIT?") == -230
    for delay, loss, switch_ns, _ in OTHERS:
        b.side("model %g %g %g" % (delay, loss, switch_ns))
        assert b.ask("*TST?") == "0"
        d, a, ns, used, of = map(float, b.ask(":SELFtest:FIT?").split(","))
        assert abs(d - delay) < 0.04 and abs(a - loss) < 0.1 and abs(ns - switch_ns) < 0.012 and 95 <= used <= of == 99, (delay, loss, d, a)
    b.side("standard E3 3 1e9")                     # what is wrong is left out
    assert b.ask("*TST?") == "1" and float(b.ask(":SELFtest:FIT?").split(",")[3]) == used - 1
    b.side("synth_dead 1")
    assert b.ask("*TST?") != "0" and b.errors()[0][0] == HARDWARE and b.fails(":SELFtest:FIT?") == -230


def test_selftest_finds_a_stuck_output(b):
    """SR_RD reads the registers and not their outputs: only the self-test sees this one. E3's V3 (chip 3, Q6) always high."""
    b.side("stuck_output 2 6 1")
    assert b.ask("*TST?") != "0"
    f = failures(b)
    assert f and all(x.split()[0] == "E3" for x in f), f
    b.side("stuck_output off")
    b.side("clear")                                 # "off" with V3 high is a code that is not defined: the fault's doing


@pytest.mark.parametrize("fault,part", [("synth_dead 1", "SOURCE"), ("rail_dead 1", "SOURCE"), ("flash_dead 1", "FLASH"), ("i2c_dead 0x4a", "TEMPERATURE"),
                                        ("i2c_dead 0x48", "ADC"), ("i2c_dead 0x49", "ADC"), ("stuck_shift 3 3 1", "CHAIN"), ("stuck_shift 3 3 0", "CHAIN"),
                                        ("stuck_shift 12 7 1", "CHAIN"), ("stuck_shift 0 0 0", "CHAIN")])
def test_selftest_finds_a_dead_part(b, fault, part):
    b.side(fault)
    assert b.ask("*TST?") != "0" and part in failures(b)
    assert b.ask(":SELFtest:SUMMary?").startswith("FAIL")
    s = b.state()
    assert s["synth"]["hz"] == 0
    b.side("advance 0.1")
    assert b.state()["synth"]["rail"] < 0.01


def test_selftest_goes_on_without_the_chips_number(b):
    """The read-back through the MUX pin is the one sequence in which the data sheet leaves a clock in doubt. If it fails, that is said
    and nothing else is lost: every path is measured, and the readings can be kept."""
    b.side("number_dead 1")
    assert b.ask("*TST?") == "0"
    said = b.errors()
    assert len(said) == 1 and said[0][0] == HARDWARE and "number" in said[0][1], said
    assert b.ask(":SELFtest:SUMMary?").startswith("PASS,180,") and failures(b) == []
    assert b.fails(":SELFtest:LEARn") == HARDWARE and b.ask(":SELFtest:REFerence?") == "LEARNED"     # said once more, and stored
    b.side("number_dead 0")
    b.side("source_level -60")                      # and with a source that is silent as well, both are said in one
    assert b.ask("*TST?") != "0" and "number" not in b.errors()[0][1]
    b.side("number_dead 1")
    assert b.ask("*TST?") != "0" and "number" in b.errors()[0][1]


def test_selftest_passes_over_a_jack_in_use(b):
    b.side("dc B4 0")
    b.side("advance 0.1")
    assert b.ask("*TST?") == "0" and b.ask(":SELFtest:UNTESTED?") == "E4 JACK"
    assert b.ask(":SELFtest:SUMMary?") == "PASS,179,0,0,1,28"


# ---- RF coming in where the source is to go -----------------------------------------------------------------------

def test_source_is_kept_from_a_board_that_transmits(b):
    b.do(":ROUTe 2,B1")
    b.do(":SOURce:STATe ON")
    b.side("rf B6 10 2400")
    before = b.ask(":SYSTem:SWITches?")
    assert b.fails(":SOURce:PORT 6") == RF
    assert b.ask(":SYSTem:SWITches?") == before and b.ask(":SOURce:PORT?") == "NONE" and b.ask(":METer:PORT?") == "NONE"
    b.do(":SOURce:PORT 6,FORCE")
    assert b.trace("B6") == "SOURCE"
    b.do(":SOURce:PORT NONE")
    b.side("rf B6 -20 2400")
    b.do(":SOURce:PORT 6")
    assert b.trace("B6") == "SOURCE" and b.trace("I2") == "B1" and b.ask(":METer:PORT?") == "NONE"
    b.do("*RST")
    b.do(":ROUTe 1,B2")                                 # the meter's place is taken: nothing is known, and that is not enough
    assert b.fails(":SOURce:PORT 6") == RF
    b.do(":SOURce:PORT 6,FORCE")
    assert b.trace("I1") == "B2" and b.trace("B6") == "SOURCE"


def test_selftest_keeps_the_source_from_a_board_that_transmits(b):
    b.side("rf B5 12 2400")
    assert b.ask("*TST?") == "0" and b.ask(":SELFtest:UNTESTED?") == "E5 JACK"


def test_selftest_hears_the_source_whatever_its_detector(b):
    """The detector's intercept is 12 to 21 dBm where 15 is typical, and the source gives 3 to 6 dB less than its setting."""
    for db in (-9, 0, 5):
        b.side("source_level %g" % db)
        assert b.ask("*TST?") == "0", db
    b.side("source_level -30")
    assert b.ask("*TST?") != "0" and "SOURCE" in failures(b)
