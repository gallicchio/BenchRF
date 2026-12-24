"""The life of a board, from the empty chip: what only the real program on the wired chip can show. Times are the board's, by its pins."""
import ctypes as ct
import os

import pytest
from emu import ELF, Emu, Stopped, elf_segments
from emuboard import KNOWN, Board

ROM = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".deps", "bootrom.bin")
needs_rom = pytest.mark.skipif(not os.path.exists(ROM), reason="the boot ROM's image is not there: README.md says where it comes from")
WATCHDOG_US = 2e6                                                       # hal_target.h
TRIG_IN, TRIG_OUT = 22, 23                                              # emu_jack()'s numbers


def new(e, *but):
    """What the emulator found, less what is known of every board."""
    return [f for f in e.findings() if not any(k in f[1] for k in KNOWN + but) and f[0] != "adc"]


@pytest.fixture
def b():
    with Board() as board:
        yield board
        assert not board.breaches()


# ---- the first power-up
@needs_rom
def test_an_empty_chip_takes_the_program_over_usb():
    """Raspberry Pi's own ROM, from reset: a drive appears, the .uf2 is copied, the program starts and is a serial port."""
    e = Emu(boot_rom=True, blank=True)
    assert e.names["product"] == "RP2350 Boot" and [i["class"][0] for i in e.interfaces] == [8, 255]
    assert e.scsi([0x12, 0, 0, 0, 36, 0], want=36)[8:14] == b"RPI   " and e.sectors(0)[510:] == b"\x55\xaa"
    e.copy_uf2(ELF)
    assert e.until(lambda: e.lib.emu_usb_state() != 3, 3, 0.001)
    flash = ct.string_at(e.lib.emu_memory(1), 1 << 21)
    assert all(flash[at - 0x10000000:][:len(d)] == d for at, d in elf_segments(ELF))
    e.boot()
    assert e.names["product"].startswith("BenchRF") and e.ask("*IDN?").split(",")[1] == "BenchRF" and not new(e)


@needs_rom
def test_the_boot_button():
    """SW3 held at plug-in: the ROM's drive in place of the program. Not held: the program, by way of the ROM."""
    e = Emu(boot_rom=True, start=False)
    e.lib.emu_button(2, 1, 0)
    e.boot()
    assert e.names["product"] == "RP2350 Boot"
    e = Emu(boot_rom=True)
    assert e.names["product"].startswith("BenchRF") and not new(e)


@pytest.mark.parametrize("flip", [0, 1])
def test_the_plug_goes_in_either_way(flip):
    e = Emu(flip=flip)
    assert e.us < 1e6 and e.ask("*IDN?").split(",")[1] == "BenchRF" and not new(e)
    e.unplug()
    e.run(0.1)
    assert e.volts("3V3_D") < 0.1 and e.volts("3V3_RF") < 0.1
    e.plug(1 - flip)
    e.boot()
    assert e.ask(":SYSTem:ERRor?").startswith("0,")


def test_nothing_reaches_a_switch_before_the_firmware():
    """Power-up and reset: SR_OE_N stays high by its pull-up until the registers hold what they should, and every port is terminated."""
    e = Emu(start=False)
    seen = []
    while e.lib.emu_usb_state() != 3 and e.us < 2e6:
        e.run(0.0002)
        if e.volts("3V3_RF") > 3.2 and not e.lib.emu_oe():
            seen.append(e.switches())
    assert len(seen) > 5 and all(s == seen[0] for s in seen[2:]), "the switches move while the outputs are off"
    assert all(e.volts("P%d_V4" % k) > 3.0 for k in range(1, 9))


# ---- the host
def test_a_host_that_never_raises_dtr():
    """Some terminal programs leave DTR low, which TinyUSB takes for nobody there."""
    e = Emu()
    e.dtr(False)
    e.run(0.05)
    assert e.ask("*IDN?", 1).count(",") == 3 and e.ask(":SYSTem:ERRor?", 1).startswith("0,")
    e.dtr(True)
    assert e.ask("*IDN?", 1).count(",") == 3 and not new(e)


def test_reset_of_the_bus_and_a_new_enumeration():
    e = Emu()
    e.ask("*IDN?")
    e.lib.emu_usb_bus_reset()
    e.boot()
    assert e.ask("*IDN?").count(",") == 3 and not new(e)


# ---- hangs
def symbol(name):
    import subprocess
    for line in subprocess.run(["/usr/bin/arm-none-eabi-nm", ELF], capture_output=True, text=True).stdout.splitlines():
        at, _, n = line.split()[-3:] if len(line.split()) == 3 else ("0", "", "")
        if n == name:
            return int(at, 16) & ~1
    raise KeyError(name)


def test_the_watchdog_ends_a_hang(b):
    """The main loop runs into 'b .': 2 s later the board is another one. The third time in a row the boot ROM has it."""
    b.do(":ROUTe 1,B3")
    at = b.lib.emu_memory(1) + symbol("board_task") - 0x10000000
    was = ct.string_at(at, 2)
    ct.memmove(at, b"\xfe\xe7", 2)
    t = b.us
    assert b.until(lambda: b.trace("I1") != "B3", 3, 0.01), "the route is still there"
    assert 1.9e6 < b.us - t < 2.1e6
    ct.memmove(at, was, 2)
    b.boot()                                                            # once is forgiven
    assert b.ask("*IDN?").count(",") == 3 and b.ask(":ROUTe?").startswith("NONE")
    ct.memmove(at, b"\xfe\xe7", 2)
    b.until(lambda: b.ended, 8, 0.05)
    assert b.ended == "bootloader"


@needs_rom
@pytest.mark.parametrize("how", ["the command", "picotool", "three hangs"])
def test_the_bootloader_leaves_nothing_on(how):
    """In the boot ROM no program watches anything. Whichever way the chip gets there, the resistors must have ended every route and the source."""
    e = Emu(boot_rom=True)
    for c in (":ROUTe 2,B3", ":SOURce:FREQuency 1GHZ", ":SOURce:PORT 7", ":SOURce:STATe ON"):
        e.send(c)
        assert e.ask(":SYSTem:ERRor?").startswith("0,"), c
    assert e.trace("I2").endswith("B3") and e.volts("3V3_S") > 3.2 and e.volts("SR_OE_N") < 0.3
    if how == "the command":
        e.send(":BOOTloader")
    elif how == "picotool":
        e.lib.emu_usb_control(bytes([0x21, 1, 0, 0, 2, 0, 0, 0]), b"")  # RESET_REQUEST_BOOTSEL to interface 2; the chip is gone before it answers
    else:
        at = e.lib.emu_memory(1) + symbol("board_task") - 0x10000000
        was = ct.string_at(at, 2)
        for k in range(3):
            ct.memmove(at, b"\xfe\xe7", 2)
            assert e.until(lambda: e.lib.emu_usb_state() != 3, 3, 0.002)
            ct.memmove(at, was, 2)
            if k < 2:
                e.boot()
                e.run(0.05)
    assert e.until(lambda: e.volts("SR_OE_N") > 3.0 and e.lib.emu_usb_state() != 3, 0.2, 0.0002)
    e.run(0.02)                                                         # 3V3_S has its capacitors to empty
    seen = []
    while e.lib.emu_usb_state() != 3 and len(seen) < 20000:             # while the ROM starts
        e.run(0.0002)
        seen.append((e.volts("SR_OE_N") > 3.0, e.volts("SYN_PWR_EN") < 0.4, e.volts("TRIG_OUT") < 0.4))
    e.boot()
    assert e.names["product"] == "RP2350 Boot"
    e.run(1)
    assert len(seen) > 5 and all(all(s) for s in seen), "something was driven on the way into the ROM"
    assert not e.lib.emu_oe() and e.volts("3V3_S") < 0.3 and e.volts("SYN_PWR_EN") < 0.4 and e.volts("TRIG_OUT") < 0.4
    assert {e.trace("B%d" % k).split(" > ")[-1] for k in range(1, 9)} == {"TERM"}
    assert all(e.volts("P%d_V4" % k) > 3.0 for k in range(1, 9))


@needs_rom
def test_a_restart_asked_for_over_usb():
    """picotool's other request to the reset interface (`picotool reboot -f`): the board parks, restarts by way of the ROM, and no hang is counted or reported."""
    e = Emu(boot_rom=True)
    e.send(":ROUTe 2,B3")
    assert e.ask(":SYSTem:ERRor?").startswith("0,") and e.trace("I2").endswith("B3")
    e.lib.emu_usb_control(bytes([0x21, 2, 0, 0, 2, 0, 0, 0]), b"")      # RESET_REQUEST_FLASH to interface 2
    assert e.until(lambda: e.volts("SR_OE_N") > 3.0 and e.lib.emu_usb_state() != 3, 0.5, 0.0002)
    e.boot()
    assert e.names["product"].startswith("BenchRF") and e.ask(":ROUTe?").startswith("NONE") and e.ask(":SYSTem:ERRor?").startswith("0,")
    assert not new(e)


def test_the_watchdog_is_fed_in_time_whatever_the_board_does(b):
    fed = b.variable("chip_fed_gap", ct.c_uint64)
    worst = {}
    for what in (["*RST"], [":ROUTe 1,B1", ":LINK 2,3,6"], ["*TST?"], ["*RST", ":SOURce:FREQuency 5.9GHZ", ":SOURce:PORT 6", ":SOURce:STATe ON", ":SOURce:STATe OFF"],
                 [":COEFFicient:CREate U,W"] + [":COEFFicient:ADD %d,0.5,0.5" % (k + 1) for k in range(400)] + [":COEFFicient:FINish"]):
        fed.value = 0
        for c in what:
            b.send(c)
        if "TST" in what[0]:
            b.line(20)
        b.errors()
        worst[what[-1]] = fed.value / 12000
    print({k: "%.0f us" % v for k, v in worst.items()})
    assert max(worst.values()) < WATCHDOG_US / 4, worst


# ---- the pins' timing over some busy seconds
def busy(e):
    for c in (":ROUTe 1,B1,2,B2,3,B3,4,B4", ":ROUTe:CLEar", ":LINK 5,6,12.25", "*RST", ":SOURce:FREQuency 2.4GHZ", ":SOURce:PORT 6", ":SOURce:STATe ON", "*RST"):
        e.send(c)
        assert e.ask(":SYSTem:ERRor?").startswith("0,"), c
    e.run(1)                                                            # the temperature sensor's first conversion
    for q in (":MEASure:VOLTage? B1", ":TEMPerature?", ":SYSTem:VOLTage?", ":SYSTem:SWITches?"):
        assert e.ask(q)
    e.send(":COEFFicient:CREate U,T;:COEFFicient:ADD 1,0.5,0.5;:COEFFicient:FINish")
    assert e.ask(":SYSTem:ERRor?").startswith("0,")


@pytest.mark.parametrize("stall, pull", [(0, 32e3), (0, 113e3), (3, 50e3), (12, 50e3)])
def test_timing_at_the_corners(stall, pull):
    """The processor's fastest and slow (so many clocks more for every instruction from the flash), the pads' pulls from end to end
    (32 k to 113 k: the chip's data sheet). Every part's setup, hold, widths and rates are looked at at its own pins, by parts.c."""
    e = Emu(start=False, pull=pull)
    e.variable("emu_stall").value = stall
    e.boot()
    busy(e)
    assert not new(e)


def test_the_leds_bits():
    """WS2812B-2020: a 0 is high for 0.22 to 0.38 us, a 1 for 0.58 to 1 us, low for 0.22 us or more (0) and 0.22 to 0.42 (1), its data sheet's table."""
    e = Emu()
    busy(e)
    low, high0, high1, max0, max1 = (e.lib.emu_led_ns(k) for k in (1, 2, 3, 4, 5))
    assert e.variable("led_frames", ct.c_long).value > 0
    assert 220 <= high0 and max0 <= 380 and 580 <= high1 and max1 <= 1000 and low >= 220, (low, high0, high1, max0, max1)


# ---- lists, by what comes out of the jacks
def moves(b, *nets):
    b.wave()
    b.watch(*nets)


def rises(b, net):
    return [t for t, n, v in b.wave() if n == net and v > 1.5]


def test_a_list_by_the_timer_measured_at_trig_out(b):
    b.do(":LIST:CLEar")
    for j in (2, 5, 8):
        b.do(":LIST:ADD 1,B%d" % j)
    b.do(":LIST:INTerval 20ms")
    b.do(":LIST:REPeat 3")
    moves(b, "TRIG_OUT")
    b.do(":LIST:STARt")
    b.run(0.3)
    w = b.wave()
    up, down = [t for t, _, v in w if v > 1.5], [t for t, _, v in w if v < 1.5]
    assert len(up) == 9 and b.ask(":LIST:STATe?") == "DONE,3,3,0" and b.trace("I1") == "B8"
    gaps = [q - p for p, q in zip(up, up[1:])]
    assert all(19900 < g < 20100 for g in gaps[1:]) and 19900 < gaps[0] < 22000, gaps       # the first counts from the end of step 1
    wide = [d - u for u, d in zip(up, [x for x in down if x > up[0]])]
    assert all(9 < x < 20 for x in wide), wide


def test_a_list_by_real_pulses_at_trig_in(b):
    """1 us of 3.3 V behind 50 ohm. TRIG OUT says when the step is done; the route is looked at then."""
    b.do(":LIST:CLEar")
    for j in (1, 2, 3):
        b.do(":LIST:ADD 1,B%d" % j)
    b.do(":LIST:SOURce TRIGger")
    b.do(":LIST:REPeat 0")
    b.do(":LIST:STARt")
    b.run(0.01)
    seen, late = [b.trace("I1")], []
    for _ in range(5):
        b.watch("TRIG_OUT")
        b.wave()
        t = b.us
        b.lib.emu_jack(TRIG_IN, 3.3, 50.0)
        b.run(1e-6)
        b.lib.emu_jack(TRIG_IN, 0.0, 50.0)
        assert b.until(lambda: b.lib.emu_jack_volts(TRIG_OUT) > 2.5, 0.02, 2e-6)
        late.append(b.us - t)
        seen.append(b.trace("I1"))
        b.run(0.002)
    assert seen == ["B1", "B2", "B3", "B1", "B2", "B3"] and max(late) < 1500, late      # COMMANDS.md: 0.4 ms, 0.5 more for the port
    print("from the trigger to TRIG OUT: %.0f to %.0f us" % (min(late), max(late)))
    assert b.ask(":LIST:STATe?").startswith("RUN,3,2,0")
    b.do(":LIST:STOP")


def signal(b, hz, seconds, done=lambda: False):
    """A square wave at TRIG IN, 3.3 V behind 50 ohm, for so long or until done(). The board's time it took, in us."""
    t, half = b.us, 0.5 / hz
    while b.us - t < seconds * 1e6 and not done():
        b.lib.emu_jack(TRIG_IN, 3.3, 50.0)
        b.run(half)
        b.lib.emu_jack(TRIG_IN, 0.0, 50.0)
        b.run(half)
    return b.us - t


def test_a_signal_at_trig_in_does_not_stop_the_board(b):
    """A 10 MHz reference in the wrong socket, say: here 5 MHz, an edge every 200 ns, each of them an interrupt. Before, they left the
    main loop no time at all, and the watchdog found a board that did nothing. Now the input goes deaf after 64 edges that nobody asked about."""
    def answered():
        b.more()
        return b"\n" in b.rx
    b.send("*IDN?")
    took = signal(b, 5e6, 0.02, answered)
    assert answered() and took < 5000, took
    assert b.line().split(",")[1] == "BenchRF"
    b.do(":LIST:CLEar")
    for j in (1, 2, 3):
        b.do(":LIST:ADD 1,B%d" % j)
    b.do(":LIST:SOURce TRIGger")
    b.do(":LIST:REPeat 0")
    b.do(":LIST:STARt")                             # now somebody asks, at every turn of the main loop
    b.run(0.01)
    b.send(":LIST:STATe?")
    busy = signal(b, 5e6, 0.02, answered)           # every turn finds new edges and takes a step of the list: slower, and not stopped
    assert answered(), busy
    assert b.line().startswith("RUN,3,")
    b.run(0.005)                                    # the signal is gone: a pulse is a trigger again
    was = b.trace("I1")
    b.lib.emu_jack(TRIG_IN, 3.3, 50.0)
    b.run(1e-6)
    b.lib.emu_jack(TRIG_IN, 0.0, 50.0)
    b.run(0.003)
    assert b.trace("I1") != was and b.ask(":LIST:STATe?").startswith("RUN,3,")
    b.do(":LIST:STOP")
    print("answered in the middle of 5 MHz at TRIG IN after %.0f us, and after %.0f us with a list that steps on it" % (took, busy))


# ---- the buttons, with their bounces
def test_a_bouncing_button_counts_once(b):
    led = b.variable("led_frames", ct.c_long)
    for k in (0, 1):
        was = led.value
        b.lib.emu_button(k, 1, 7)
        b.run(0.1)
        b.lib.emu_button(k, 0, 7)
        b.run(0.1)
        assert led.value > was, "button %d does nothing" % k
