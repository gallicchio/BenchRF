"""The test build for a strange board (firmware/bare/): it runs, and it never touches a pin.

    BENCHRF_ELF=firmware/build-bare/benchrf.elf python3 -m pytest firmware/emu/test/test_bare.py

It is BenchRF's netlist that the emulated chip stands on; with no pin touched, that makes no difference to the program."""
import ctypes as ct
import os
import re
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.dirname(os.path.dirname(HERE))
BARE = os.path.join(FW, "build-bare", "benchrf.elf")
sys.path.insert(0, os.path.dirname(HERE))
import emu as E                                                         # noqa: E402

if not os.path.exists(BARE):
    pytest.skip("no build-bare/benchrf.elf: python3 firmware/build.py --bare", allow_module_level=True)
needs_rom = pytest.mark.skipif(not os.path.exists(os.path.join(E.DEPS, "bootrom.bin")), reason="no image of the boot ROM")


def writes(e):
    return list((ct.c_uint32 * 4).in_dll(e.lib, "chip_pin_writes"))


def fields(line):
    return {k: v for k, v in (x.split("=") for x in line.split()[1:])}


def untouched(e):
    """No write by the program to a pin's function, pad, level or output enable since the chip woke up, and no output ever on, in the boot ROM's time either."""
    assert writes(e) == [0, 0, 0, 0]
    assert not ct.c_uint32.in_dll(e.lib, "chip_driven").value
    assert e.ask("!PINS") == "PINS no_function=30 isolated=30 input_on=0 driven=0 sio_oe=00000000"


@pytest.fixture(scope="module")
def b():
    e = E.Emu(elf=BARE)
    yield e
    e.close()


def test_the_counter_counts():
    """The same count on the real program, or a zero would mean nothing."""
    e = E.Emu(elf=os.path.join(FW, "build", "benchrf.elf"))
    assert all(n > 20 for n in writes(e))
    e.close()


def test_what_it_says_it_is(b):
    assert b.names["product"] == "BenchRF bare test"
    assert b.ask("*IDN?").split(",")[1] == "BenchRF"
    assert b.ask("!?").startswith("? INFO")
    untouched(b)


def test_the_program_runs_on_the_model(b):
    for c in (":ROUTe 2,B3", ":ROUTe 3,B4", ":SOURce:FREQuency 1GHZ", ":SOURce:PORT 7", ":SOURce:STATe ON"):
        b.send(c)
        assert b.ask(":SYSTem:ERRor?").startswith("0,"), c
    assert b.ask(":ROUTe? 2").startswith("B3")
    b.send("*RST")
    assert b.ask("*TST?", 240).startswith("0"), b.ask(":SYSTem:ERRor?")
    m = fields(b.ask("!MODEL"))
    assert int(m["latches"]) > 100 and int(m["leds"]) > 0
    assert not any(int(m[k]) for k in ("undefined", "direct", "held", "synth", "reference", "backfed", "unlocked", "floating", "flash", "bad_latches", "full")), m
    untouched(b)


def test_what_it_measures(b):
    c = fields(b.ask("!CLOCKS"))
    assert int(c["sys_khz"]) == 150000 and int(c["usb_khz"]) == 48000 and abs(int(c["cycles_a_ms"]) - 150000) < 20
    assert 150 <= int(c["tick_ns"].split("/")[0]) < 400
    s = fields(b.ask("!SPI"))
    assert s["wrong"] == "0" and 15e6 < int(s["hz"]) <= 20e6
    for stall in (8, 0):                                                # clocks more for every instruction from the flash, as on the real chip or worse
        b.variable("emu_stall").value = stall
        d = fields(b.ask("!LEDS"))
        assert d["bits"] == "96" and d["wrong"] == "0", (stall, d)
        lo, hi = (int(x) for x in d["zero_ns"].split("/"))
        assert 200 < lo <= hi < 400
        lo, hi = (int(x) for x in d["one_ns"].split("/"))
        assert 560 < lo <= hi < 1000
        assert 1250 <= int(d["bit_ns"]) <= 1300
    b.send("!BURST 16")
    assert len(b.bytes(16 * 1024, 20)) == 16384 and b.line() == "BURST end"
    i = fields(b.ask("!INFO"))
    assert int(i["poll_gap_us"]) < 1000000 and int(i["stack"]) < 7000, i
    untouched(b)


@needs_rom
def test_three_hangs_lead_home():
    e = E.Emu(elf=BARE, boot_rom=True)
    for k in range(3):
        assert fields(e.ask("!INFO"))["hangs"] == str(k)
        untouched(e)
        t = e.us
        e.send("!HANG")
        assert e.until(lambda: e.lib.emu_usb_state() != 3, 4, 0.002)
        assert 1.8e6 < e.us - t < 2.3e6
        e.boot()
        e.run(0.05)
    assert e.names["product"] == "RP2350 Boot"
    assert not e.lib.emu_oe()
    e.close()


@needs_rom
def test_it_goes_home_by_itself():
    """Ten minutes, of which the emulator is spared most: the start is set back in RAM, to half a second before the time is up."""
    e = E.Emu(elf=BARE, boot_rom=True)
    out = subprocess.run(["/usr/bin/arm-none-eabi-nm", BARE], capture_output=True, text=True).stdout
    at = [int(x, 16) for x in re.findall(r"^([0-9a-f]{8}) b started$", out, re.M)]
    assert len(at) == 1
    assert 590 <= int(fields(e.ask("!INFO"))["home_s"]) <= 600
    started = e.lib.emu_rd32(at[0]) | e.lib.emu_rd32(at[0] + 4) << 32
    back = (started - 599_500_000) % (1 << 64)
    e.lib.emu_wr32(at[0], back & 0xffffffff)
    e.lib.emu_wr32(at[0] + 4, back >> 32)
    assert e.until(lambda: e.lib.emu_usb_state() != 3, 2, 0.002), "it stays"
    e.boot()
    assert e.names["product"] == "RP2350 Boot" and not e.lib.emu_oe()
    e.close()


def test_no_way_to_a_pin_in_the_image():
    """None of the SDK's functions for a pin, no instruction of the GPIO coprocessor, nothing that writes flash or OTP is in it."""
    names = {x.split()[-1] for x in subprocess.run(["/usr/bin/arm-none-eabi-nm", BARE], capture_output=True, text=True).stdout.splitlines()}
    bad = {n for n in names if re.match(r"(gpio_|pio_gpio|_gpio|flash_range|flash_do|otp_|rom_flash|rom_func_otp|i2c_)", n)}
    assert not bad
    code = subprocess.run(["/usr/bin/arm-none-eabi-objdump", "-d", BARE], capture_output=True, text=True).stdout
    assert not re.search(r"\s(mcrr?2?|mcr2?)\s+(0|p0|15 ?,)", code)
