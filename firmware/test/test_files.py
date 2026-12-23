"""The calibration files: what goes in comes out, the factory's are safe, and no loss of power takes anything already stored."""
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from simboard import Board                                              # noqa: E402

STORAGE, PROTECTED, CONFLICT, NO_FILE, RANGE, STALE_SUM = -250, -258, -221, -256, -222, -250


def write(b, set_, name, points, comments=(), finish=True):
    b.do(":COEFFicient:CREATE %s,%s" % (set_, name))
    for c in comments:
        b.do(":COEFFicient:ADD_COMMENT " + c)
    for p in points:
        b.send(":COEFFicient:ADD " + ",".join("%.9g" % x for x in p))
    assert b.errors() == []
    if finish:
        b.do(":COEFFicient:FINish")


def one_port(n, k=0.0):
    return [(0.01 * (i + 1), 0.9 - i / n + k, -i / n / 3) for i in range(n)]


def two_port(n):
    return [(0.1 + 0.001 * i,) + tuple(((i * 7 + k * 13) % 101 - 50) / 77 for k in range(8)) for i in range(n)]


def parse(text):
    return [tuple(float(x) for x in li.split()) for li in text.splitlines() if li[0] not in "#!"]


def same(a, b):
    return len(a) == len(b) and all(x == pytest.approx(y, rel=1e-6, abs=1e-9) for p, q in zip(a, b) for x, y in zip(p, q))


def test_round_trip(tmp_path):
    path = str(tmp_path / "flash")
    a, c = one_port(100), two_port(1601)            # 64 kB: 16 sectors
    with Board("--flash", path) as b:
        assert b.ask(":COEFFicient:LIST?") == "NONE"
        free = int(b.ask(":COEFFicient:FREE?"))
        assert free > 16e6
        write(b, "BENCH", "B3_OPEN", a, ["measured on the bench; by hand", "23.5 degC"])
        write(b, "BENCH", "B3_THRU", c)
        write(b, "OTHER", "b3_open", one_port(1))
        assert b.ask(":COEFFicient:LIST?") == "BENCH,OTHER" and b.ask(":COEFFicient:LIST? BENCH") == "B3_OPEN,B3_THRU"
        assert not b.breaches()
    with Board("--flash", path) as b:               # after a power-up
        assert b.ask(":COEFFicient:LIST?") == "BENCH,OTHER" and b.ask(":COEFFicient:NUMber? BENCH B3_THRU") == "1601"
        text = b.block(":COEFFicient:TOUCHstone? BENCH,B3_OPEN")
        assert text.startswith("! measured on the bench; by hand\n! 23.5 degC\n# GHz S RI R 50\n") and same(parse(text), a)
        assert same(parse(b.block(":COEFFicient:TOUCHstone? BENCH,B3_THRU")), c)
        for i in (0, 57, 99):
            assert same([tuple(float(x) for x in b.ask(":COEFFicient:GET? BENCH,B3_OPEN,%d" % i).split(","))], [a[i]])
        assert b.fails(":COEFFicient:GET? BENCH,B3_OPEN,100") == RANGE and b.fails(":COEFFicient:GET? BENCH,b3_open,0") == NO_FILE
        write(b, "BENCH", "B3_OPEN", one_port(7, 0.05))
        assert b.ask(":COEFFicient:NUMber? BENCH B3_OPEN") == "7"
        b.do(":COEFFicient:DELete BENCH,B3_THRU")
        b.do(":COEFFicient:DELete BENCH,B3_OPEN")
        assert b.ask(":COEFFicient:LIST?") == "OTHER" and b.fails(":COEFFicient:DELete BENCH,B3_OPEN") == NO_FILE
        assert not b.breaches()


def test_a_file_is_not_there_until_it_is_finished():
    with Board() as b:
        write(b, "U", "X", one_port(5))
        write(b, "U", "X", one_port(9), finish=False)
        assert b.ask(":COEFFicient:NUMber? U,X") == "5" and b.fails(":COEFFicient:CREATE U,Y") == CONFLICT
        b.do(":COEFFicient:ABORt")
        assert b.ask(":COEFFicient:NUMber? U,X") == "5" and b.fails(":COEFFicient:FINish") == CONFLICT
        b.do(":COEFFicient:CREATE U,X")
        assert b.fails(":COEFFicient:FINish") == CONFLICT       # nothing in it: a mistake, and the old one stays
        b.do(":COEFFicient:ADD 1,0.5,0.5")
        assert b.fails(":COEFFicient:ADD 1,0.5,0.5") == RANGE and b.fails(":COEFFicient:ADD_COMMENT late") == CONFLICT
        assert b.fails(":COEFFicient:ADD 2,0,0,0,0,0,0,0,0") == CONFLICT and b.fails(":COEFFicient:ADD 2,0,0,0") == -109
        assert b.fails(":COEFFicient:ADD_COMMENT") == -109
        b.do(":COEFFicient:FINish")
        assert b.ask(":COEFFicient:NUMber? U,X") == "1" and not b.breaches()


def test_factory_set(tmp_path):
    path = str(tmp_path / "flash")
    with Board("--flash", path) as b:
        assert b.fails(":COEFFicient:CREATE FACTORY,B1_OPEN") == PROTECTED
        b.do(":FACTory:ENABLEWRITE I_AM_SURE")
        write(b, "FACTORY", "B1_OPEN", one_port(20))
    with Board("--flash", path) as b:               # locked again
        for c in ("CREATE FACTORY,B1_OPEN", "CREATE factory,B2_OPEN", "DELete FACTORY,B1_OPEN"):
            assert b.fails(":COEFFicient:" + c) == PROTECTED
        b.do("*RST")
        assert b.ask(":COEFFicient:NUMber? FACTORY,B1_OPEN") == "20"


def test_a_spoilt_file_is_not_given_out(tmp_path):
    path = str(tmp_path / "flash")
    with Board("--flash", path) as b:
        write(b, "U", "X", one_port(500))
        write(b, "U", "Y", one_port(5))
    with Board("--flash", path, "--fault", "flash_spoil 0x900") as b:
        for q in ("GET? U,X,3", "TOUCHstone? U,X", "NUMber? U,X"):
            assert b.fails(":COEFFicient:" + q) == STALE_SUM
        assert b.ask(":COEFFicient:NUMber? U,Y") == "5"


def test_no_flash_and_an_unprogrammed_one():
    with Board("--fault", "flash_dead 1") as b:
        assert [e[0] for e in b.errors()] == [STORAGE]
        for c in ("CREATE U,X", "NUMber? U,X", "DELete U,X"):
            assert b.fails(":COEFFicient:" + c) == STORAGE
        b.do(":ROUTe 1,B3")                         # the switches do not need it
        assert b.trace("I1") == "B3" and b.ask(":COEFFicient:FREE?") == "0"
    with Board() as b:
        assert b.errors() == [] and b.ask(":COEFFicient:LIST?") == "NONE" and b.fails(":COEFFicient:NUMber? FACTORY,B1_OPEN") == NO_FILE


def test_too_many_files():
    with Board() as b:
        for i in range(512):
            b.send(":COEFFicient:CREATE U,F%03d;:COEFFicient:ADD 1,0,0;:COEFFicient:FINish" % i)
        assert b.errors() == [] and b.fails(":COEFFicient:CREATE U,ONE_MORE") == -254
        write(b, "U", "F100", one_port(3))          # but one that is there may be replaced
        assert b.ask(":COEFFicient:NUMber? U,F100") == "3" and not b.breaches()


# 310 points take 2 erases and 20 pages, then come the header (23) and the end of the old one (24)
@pytest.mark.parametrize("n", [1, 2, 3, 9, 18, 22, 23, 24])
def test_power_lost_while_a_file_is_replaced(tmp_path, n):
    """From end to end, through the serial port; test_store.c does it at every place there is."""
    path = str(tmp_path / "flash")
    old, new, other = one_port(300), one_port(310, 0.02), two_port(50)
    with Board("--flash", path) as b:
        write(b, "U", "KEEP", other)
        write(b, "U", "X", old)
    with Board("--flash", path) as b:
        b.side("flash_die %d" % n)
        b.send(":COEFFicient:CREATE U,X")
        try:
            for p in new:
                b.send(":COEFFicient:ADD %.9g,%.9g,%.9g" % p)
            b.send(":COEFFicient:FINish")
            b.ask("*OPC?")
        except (OSError, EOFError):
            pass
        assert b.p.wait(10) == 3
    with Board("--flash", path) as b:
        assert b.errors() == [] and b.ask(":COEFFicient:LIST? U") == "KEEP,X"
        assert same(parse(b.block(":COEFFicient:TOUCHstone? U,KEEP")), other)
        got = parse(b.block(":COEFFicient:TOUCHstone? U,X"))
        assert same(got, old) or same(got, new)
        write(b, "U", "X", new)
        assert same(parse(b.block(":COEFFicient:TOUCHstone? U,X")), new) and not b.breaches()


def test_selftest_readings_are_a_file_of_their_own():
    with Board() as b:
        b.do(":SELFtest:LEARn")
        assert b.ask(":COEFFicient:LIST? SELFTEST") == "REFERENCE" and b.fails(":COEFFicient:TOUCHstone? SELFTEST,REFERENCE") == NO_FILE
        b.do(":COEFFicient:DELete SELFTEST,REFERENCE")
        assert b.ask(":SELFtest:REFerence?") == "COMPUTED"


def test_numbers_are_written_as_they_are():
    with Board() as b:
        pts = [(1e-3, 1, -1), (0.1, 1e-9, -1.5e-7), (1.25, 123456.78, 0.000123), (10, 0, 0.99999994), (999.999999, -0.5, 3)]
        write(b, "U", "N", pts)
        text = b.block(":COEFFicient:TOUCHstone? U,N")
        assert text.splitlines()[1:] == ["0.001 1 -1", "0.1 1e-09 -1.5e-07", "1.25 123456.78 0.000123", "10 0 0.99999994", "999.999999 -0.5 3"]
        assert re.fullmatch(r"0\.1,1e-09,-1\.5e-07", b.ask(":COEFFicient:GET? U,N,1"))
