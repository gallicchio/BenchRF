"""emu.py: the board as a whole: the program that was compiled for the RP2354A, on the wiring of KiCad's netlist.

    with Emu() as e:                    # powered up, started, enumerated, its serial port open
        e.ask("*IDN?")
        e.findings()

`python3 firmware/emu/emu.py` starts one, asks a few things and prints what it has found."""
import ctypes as ct
import glob
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import netlist as NL                                                    # noqa: E402

ROOT = NL.ROOT
DEPS = os.path.join(ROOT, "firmware", ".deps")
SRC = ["cpu.c", "chip.c", "usb.c", "board.c", "parts.c", "rf.c", "core.c"]
ELF = os.environ.get("BENCHRF_ELF", os.path.join(ROOT, "firmware", "build", "benchrf.elf"))
TICKS = 12_000_000_000
RP = {30: "RF"}


class Stopped(Exception):
    """The emulation cannot go on: what a debugger on the real board would find it stuck at."""


def build():
    if os.environ.get("BENCHRF_EMU_SO"):                                # a library that stays as it is while the sources are worked on
        return os.environ["BENCHRF_EMU_SO"]
    so = os.path.join(DEPS, "emu.so")
    dep = [os.path.join(HERE, f) for f in SRC] + glob.glob(os.path.join(HERE, "*.h")) + [os.path.join(ROOT, "firmware", "test", f) for f in ("sim_rf.c", "sim.h", "sim_tables.h")]
    if not os.path.exists(so) or any(os.path.getmtime(d) > os.path.getmtime(so) for d in dep):
        subprocess.run(["gcc", "-O2", "-g", "-fPIC", "-shared", "-Wall", "-Wextra", "-Wno-unused-function", "-fwrapv", "-fno-strict-aliasing", "-I.", "-I../test", *SRC, "-lm", "-o",
                        so + ".new"], cwd=HERE, check=True)
        os.replace(so + ".new", so)
    return so


def load():
    """A library of its own for every board: its state is in its variables."""
    import shutil
    import tempfile
    f = tempfile.NamedTemporaryFile(suffix=".so", delete=False)
    shutil.copyfile(build(), f.name)
    lib = ct.CDLL(f.name)
    os.unlink(f.name)
    d, i, s, p, u64 = ct.c_double, ct.c_int, ct.c_char_p, ct.c_void_p, ct.c_uint64
    for name, res, args in [
            ("emu_memory", p, [i]), ("emu_net", i, [s, d]), ("emu_res_set", None, [i, d]), ("emu_met", None, [p, i]), ("emu_pair", None, [i, i, i, i, d]), ("emu_res", None, [i, i, d]), ("emu_cap", None, [i, i, d]), ("emu_part", None, [i, s, p, i]), ("emu_stiff", None, [i]),
            ("emu_run", i, [u64]), ("emu_now", u64, []), ("emu_volts", d, [i]), ("emu_find_net", i, [s]), ("emu_reg", ct.c_uint32, [i]), ("emu_instructions", u64, []),
            ("emu_finding", i, [i, s, s, p, p]), ("emu_usb_control", None, [s, s]), ("emu_usb_control_data", i, [p]), ("emu_usb_send", None, [s, i]), ("emu_usb_take", i, [p, i]),
            ("emu_wire", None, [i, i, i, i, i, d, d, i]), ("emu_wire_theirs", None, [i, i, p]), ("emu_switch_name", s, [i]), ("emu_jack_name", s, [i]), ("emu_trace", None, [i, s, i]),
            ("emu_rf", None, [i, d, d]), ("emu_dc", None, [i, d]), ("emu_standard", None, [i, i, d]), ("emu_model", None, [i, d, d, d]), ("emu_levels", None, [p]), ("emu_breaches", None, [p, i]),
            ("emu_jack", None, [i, d, d]), ("emu_jack_volts", d, [i]), ("board_flash", p, []), ("emu_led_ns", d, [i]), ("chip_unmodelled", i, [i, p, p]), ("emu_switches", ct.c_uint32, [p, p]),
            ("emu_part_ref", s, [i, i]), ("chip_hz", ct.c_uint32, [i]), ("emu_button", None, [i, i, i]), ("emu_plug", None, [i, i]), ("emu_rd32", ct.c_uint32, [ct.c_uint32]),
            ("emu_wr32", None, [ct.c_uint32, ct.c_uint32])]:
        f = getattr(lib, name)
        f.restype, f.argtypes = res, args
    return lib


def elf_segments(path):
    """(load address, bytes) of a 32-bit little-endian ELF."""
    b = open(path, "rb").read()
    phoff, phn = int.from_bytes(b[28:32], "little"), int.from_bytes(b[44:46], "little")
    for k in range(phn):
        w = [int.from_bytes(b[phoff + 32 * k + 4 * j:phoff + 32 * k + 4 * j + 4], "little") for j in range(8)]
        if w[0] == 1 and w[4]:
            yield w[3], b[w[1]:w[1] + w[4]]


class Emu:
    def __init__(self, netlist=None, elf=ELF, boot_rom=False, flash=None, blank=False, flip=0, start=True, pull=None):
        self.nl = netlist or NL.Netlist()
        self.lib = load()
        self.lib.emu_init()
        ct.c_int.in_dll(self.lib, "chip_boot_rom").value = int(boot_rom)
        if pull:
            ct.c_double.in_dll(self.lib, "corner_pull").value = pull
        self.flash_path = flash
        self.notes = []                                                 # what the wiring itself shows, before anything runs
        self.rx = b""
        self.wire()
        rom = os.path.join(DEPS, "bootrom.bin")
        if os.path.exists(rom):
            self.poke_rom(open(rom, "rb").read())
        elif not blank:
            self.notes.append(("setup", "no boot ROM image: see README.md"))
        if not blank:
            for at, data in elf_segments(elf):
                ct.memmove(self.lib.emu_memory(1) + at - 0x10000000, data, len(data))
        if flash and os.path.exists(flash):
            data = open(flash, "rb").read()
            ct.memmove(self.lib.board_flash(), data, len(data))
        self.lib.emu_plug(1, flip)
        if start:
            self.boot()

    def poke_rom(self, data):
        ct.memmove(self.lib.emu_memory(0), data, len(data))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        if self.flash_path and self.lib:
            open(self.flash_path, "wb").write(ct.string_at(self.lib.board_flash(), 1 << 24))
        if self.lib:
            handle, self.lib = self.lib._handle, None
            import _ctypes
            _ctypes.dlclose(handle)

    # ---- the wiring
    def wire(self):
        nl, lib = self.nl, self.lib
        nl.index()
        res, cap, unknown = nl.passive()
        for r in unknown:
            self.notes.append(("no model", "%s (%s) has no model" % (r, nl.value[r])))
        length = track_lengths()
        nets = sorted(set(nl.at) | {n for t in nl.extra for n in t[:2]})
        self.net = {n: lib.emu_net(n[:39].encode(), 5.0 * len(nl.at.get(n, ())) + 0.12 * length.get(n, 10.0)) for n in nets}       # pF: 5 a pin, 1.2 a cm (estimates)
        for a, b, x in res:
            lib.emu_res(self.net[a], self.net[b], x)
        self.res = res
        for a, b, x in cap:
            lib.emu_cap(self.net[a], self.net[b], x)
        for kind, pins in NL.SUPPLY_OUT.items():
            for r in nl.of(kind):
                for p in pins:
                    self.stiff(nl.pins[r].get(NL.USB_PINS[p] if kind == NL.USBC else str(p)), res, set())
        names = [lib.emu_switch_name(k).decode() for k in range(26)]
        order = {}
        for r in nl.of(NL.SWITCH):                                      # which of the 26 it is: by the net of its V1, which is named after it
            order[r] = next((k for k, n in enumerate(names) if nl.pins[r].get("9", "").startswith(n + "_") or nl.pins[r].get("10", "").startswith(n + "_") or nl.pins[r].get("11", "").startswith(n + "_")), 99)
        self.switch = sorted(order, key=order.get)
        self.shift = nl.chain()
        for kind in range(1, 22):
            refs = self.switch if kind == NL.SWITCH else self.shift if kind == NL.HC595 else self.leds() if kind == NL.LED else nl.of(kind)
            for r in refs:
                _, n = nl.kind(r)
                names_ = NL.USB_PINS if kind == NL.USBC else [str(k) for k in range(n + 1)]
                arr = (ct.c_int * len(names_))(*[self.net.get(nl.pins[r].get(p), -1) if p else -1 for p in names_])
                for p in nl.pins[r]:
                    if p not in names_ and kind not in (NL.USBC, NL.TEST, NL.ESD):
                        self.notes.append(("no model", "%s has a pin %s that its data sheet does not have" % (r, p)))
                lib.emu_part(kind, r.encode(), arr, len(names_))
        self.rf_wires()
        lib.emu_build()

    def leds(self):
        """The LEDs in the order of their data line."""
        nl = self.nl
        by_in = {nl.pins[r].get("3"): r for r in nl.of(NL.LED)}
        outs = {nl.pins[r].get("1") for r in nl.of(NL.LED)}
        order = [r for n, r in by_in.items() if n not in outs][:1]
        while order and nl.pins[order[-1]].get("1") in by_in and by_in[nl.pins[order[-1]]["1"]] not in order:
            order.append(by_in[nl.pins[order[-1]]["1"]])
        return order + [r for r in nl.of(NL.LED) if r not in order]

    def stiff(self, net, res, seen):
        if net is None or net == "GND" or net in seen:
            return
        seen.add(net)
        self.lib.emu_stiff(self.net[net])
        for a, b, x in res:
            if x < 2 and net in (a, b):
                self.stiff(b if a == net else a, res, seen)

    def rf_wires(self):
        """sim_wires from the netlist, and where it differs from gen/firmware_tables.py's."""
        nl, lib = self.nl, self.lib
        lib.emu_rf_init()
        rf_pin = {0: "22", 1: "24", 2: "2", 3: "4", 4: "6", 5: "13", 6: "15", 7: "17", 8: "19"}       # PE42482: RFC, RF1 to RF8
        pin_rf = {v: k for k, v in rf_pin.items()}
        jacks = nl.of(NL.JACK)
        kinds = "OPEN GND SWITCH OHMS JACK METER SOURCE ATT".split()
        self.differ = []
        for s, ref in enumerate(self.switch):
            for k, pin in rf_pin.items():
                net = nl.pins[ref].get(pin, "")
                w = (0, 0, 0, 0.0)
                if net == "GND":
                    w = (1, 0, 0, 0.0)
                else:
                    ends = [(r, p) for r, p in nl.ends(net, (ref, pin)) if not (nl.kind(r)[0] == NL.ESD or r.startswith("R") and nl.value[r].startswith("1M"))]
                    sw = [(r, p) for r, p in ends if nl.kind(r)[0] == NL.SWITCH]
                    jk = [r for r, p in ends if nl.kind(r)[0] == NL.JACK]
                    at = [r for r, p in ends if nl.kind(r)[0] == NL.ATT]
                    rs = [(r, p) for r, p in ends if r.startswith("R")]
                    if sw:
                        if sw[0][1] not in pin_rf:
                            self.notes.append(("rf", "%s pin %s is on %s pin %s, which is no RF pin" % (ref, pin, *sw[0])))
                        else:
                            w = (2, self.switch.index(sw[0][0]), pin_rf[sw[0][1]], 0.0)
                    elif jk:
                        w = (4, jacks.index(jk[0]), 0, 0.0)
                    elif at:
                        w = (7, 0, 0, 0.0)
                    elif rs:
                        to_gnd = [r for r, p in rs if nl.pins[r]["2" if p == "1" else "1"] == "GND"]
                        others = [r for r, p in rs if r not in to_gnd]
                        if to_gnd and not others:
                            w = (3, 0, 0, 1 / sum(1 / NL.number(nl.value[r]) for r in to_gnd))
                        elif self.reaches(net, NL.DET) and not self.reaches(net, NL.SYNTH, 3):
                            w = (5, 0, 0, 0.0)
                        elif self.reaches(net, NL.SYNTH, 3):
                            w = (6, 0, 0, 0.0)
                        else:
                            self.notes.append(("rf", "%s pin %s (%s): what is behind its resistors is not understood" % (ref, pin, net)))
                    if len(sw) + len(jk) + len(at) > 1:
                        self.notes.append(("rf", "%s pin %s (%s) meets more than one thing: %s" % (ref, pin, net, ends)))
                v = (ct.c_double * 6)()
                lib.emu_wire_theirs(s, k, v)
                theirs = (int(v[0]), int(v[1]), int(v[2]), round(v[3], 1))
                same = theirs[0] == w[0] and theirs[1:3] == w[1:3] and abs(theirs[3] - w[3]) < 0.11
                if not same:
                    self.differ.append("%s RF%s: %s in the netlist, %s in the firmware's tables" % (lib.emu_switch_name(s).decode(), k or "C", (kinds[w[0]],) + w[1:], (kinds[theirs[0]],) + theirs[1:]))
                lib.emu_wire(s, k, *w, v[4] if same else 50.0, int(v[5]) if same else 0)
        lib.emu_wires_done()
        for k, r in enumerate(nl.of(NL.DET)):
            net = nl.pins[r].get("1", "")
            hears = -1
            if self.reaches(net, NL.SYNTH, 5):
                hears = 1
            elif self.reaches(net, NL.SWITCH, 3):
                hears = 0
            lib.emu_detector(k, hears)
            if hears < 0:
                self.notes.append(("rf", "%s hears nothing" % r))

    def reaches(self, net, kind, hops=3):
        """Through resistors and capacitors in series, but not through GND or a supply."""
        nl, seen, todo = self.nl, {net}, [(net, hops)]
        while todo:
            n, h = todo.pop(0)
            for r, p in nl.at.get(n, ()):
                if nl.kind(r)[0] == kind:
                    return True
                if r[0] in "RC" and h and r[1].isdigit():
                    m = nl.pins[r]["2" if p == "1" else "1"]
                    if m not in seen and m != "GND" and not m.startswith("3V3"):
                        seen.add(m)
                        todo.append((m, h - 1))
        return False

    # ---- time
    @property
    def us(self):
        return self.lib.emu_now() / 12000

    def run(self, seconds):
        if not self.lib.emu_run(int(seconds * TICKS)):
            why = ct.string_at(ct.addressof(ct.c_char.in_dll(self.lib, "stop_why"))).decode()
            raise Stopped(why + self.where())

    def where(self):
        pcs = [self.lib.emu_reg(15), self.lib.emu_reg(14)]
        r = subprocess.run(["/usr/bin/arm-none-eabi-addr2line", "-f", "-s", "-p", "-e", ELF, *("%x" % p for p in pcs)], capture_output=True, text=True)
        return " [%s]" % "; called from ".join(r.stdout.split("\n")[:2])

    def until(self, what, seconds, step=0.0002):
        end = self.us + seconds * 1e6
        while not what():
            was = self.us
            if was >= end:
                return False
            self.run(step)
            if self.us == was:                                          # the board has no power any more
                return bool(what())
        return True

    # ---- the host's side of USB
    def boot(self):
        if not self.until(lambda: self.lib.emu_usb_state() == 3, 6, 0.001):
            raise Stopped("no USB device appears within 6 s (VBUS %.2f V, 3V3_D %.2f V, state %d)%s" % (self.volts("VBUS"), self.volts("3V3_D"), self.lib.emu_usb_state(), self.where()))
        self.enumerate()

    def control(self, kind, request, value=0, index=0, data=b"", length=0, may_fail=False):
        n = length if kind & 0x80 else len(data)
        setup = bytes([kind, request, value & 255, value >> 8, index & 255, index >> 8, n & 255, n >> 8])
        self.lib.emu_usb_control(setup, data)
        if not self.until(lambda: self.lib.emu_usb_control_done(), 6):
            raise Stopped("a USB control transfer does not end")
        r = self.lib.emu_usb_control_done()
        if r != 1:
            if may_fail:
                return None
            raise Stopped("USB request %02x %02x %04x: %s" % (kind, request, value, {2: "stalled", 3: "no answer in 5 s"}[r]))
        buf = (ct.c_ubyte * 1024)()
        got = self.lib.emu_usb_control_data(buf)
        return bytes(buf[:got])

    def string(self, k):
        d = self.control(0x80, 6, 0x300 | k, 0x409, length=255)
        return d[2:d[0]].decode("utf-16-le")

    def enumerate(self):
        """As Linux and Windows do it: 64 bytes of the device descriptor, reset, address, all descriptors, the configuration, the line."""
        self.control(0x80, 6, 0x100, length=64)
        self.lib.emu_usb_bus_reset()
        self.until(lambda: self.lib.emu_usb_state() == 3, 1)
        self.run(0.02)
        self.control(0, 5, 7)
        self.run(0.003)
        self.device = self.control(0x80, 6, 0x100, length=18)
        total = self.control(0x80, 6, 0x200, length=9)
        self.config = self.control(0x80, 6, 0x200, length=total[2] | total[3] << 8)
        self.names = {k: self.string(self.device[j]) for k, j in (("vendor", 14), ("product", 15), ("serial", 16)) if self.device[j]}
        self.interfaces, ep, k, cur = [], {}, 0, None
        while k < len(self.config):
            d = self.config[k:k + self.config[k]]
            if d[1] == 4:
                cur = {"number": d[2], "class": tuple(d[5:8]), "in": [], "out": []}
                self.interfaces.append(cur)
            elif d[1] == 5:
                cur["in" if d[2] & 0x80 else "out"].append((d[2] & 15, d[3] & 3))
            k += self.config[k]
        self.control(0, 9, self.config[5])
        if not any(i["class"][0] == 10 for i in self.interfaces):       # the boot ROM's drive
            disk = next(i for i in self.interfaces if i["class"][0] == 8)
            self.lib.emu_usb_endpoints(disk["in"][0][0], disk["out"][0][0], 0)
            self.tag = 0
            return
        cdc = next(i for i in self.interfaces if i["class"][0] == 10)
        ctl = next(i for i in self.interfaces if i["class"][:2] == (2, 2))
        self.cdc = ctl["number"]
        self.lib.emu_usb_endpoints(cdc["in"][0][0], cdc["out"][0][0], ctl["in"][0][0])
        self.control(0x21, 0x20, 0, self.cdc, bytes([0x00, 0xc2, 1, 0, 0, 0, 8]))
        self.dtr(True)

    def dtr(self, on):
        self.control(0x21, 0x22, 3 if on else 0, self.cdc)

    # ---- the drive of the boot ROM: SCSI over bulk-only transport
    def scsi(self, cdb, out=b"", want=0, seconds=5):
        self.tag += 1
        cbw = b"USBC" + self.tag.to_bytes(4, "little") + (len(out) or want).to_bytes(4, "little") + bytes([0 if out else 0x80, 0, len(cdb)]) + bytes(cdb).ljust(16, b"\0")
        self.lib.emu_usb_send(cbw, 31)
        if out:
            self.until(lambda: not self.lib.emu_usb_unsent(), seconds)      # a transfer of its own: its packets do not join the first one's
            self.lib.emu_usb_send(out, len(out))
        data = self.bytes(want, seconds) if want else b""
        csw = self.bytes(13, seconds)
        assert csw[:4] == b"USBS" and csw[4:8] == self.tag.to_bytes(4, "little") and csw[12] == 0, csw
        return data

    def sectors(self, lba, n=1):
        return self.scsi([0x28, 0, *lba.to_bytes(4, "big"), 0, *n.to_bytes(2, "big")], want=512 * n)

    def write_sectors(self, lba, data):
        self.scsi([0x2a, 0, *lba.to_bytes(4, "big"), 0, *(len(data) // 512).to_bytes(2, "big")], out=data)

    def copy_uf2(self, elf, family=0xe48bff59):
        """What copying a .uf2 onto the drive does: its blocks are written somewhere among the drive's sectors."""
        pages = {}
        for at, data in elf_segments(elf):
            for k, x in enumerate(data):
                pages.setdefault((at + k) & ~255, bytearray(b"\xff" * 256))[(at + k) & 255] = x
        w, blocks = (lambda *v: b"".join(x.to_bytes(4, "little") for x in v)), []
        for k, (at, d) in enumerate(sorted(pages.items())):
            blocks.append(w(0x0a324655, 0x9e5d5157, 0x2000, at, 256, k, len(pages), family) + bytes(d).ljust(476, b"\0") + w(0x0ab16f30))
        for k in range(0, len(blocks), 32):
            try:
                self.write_sectors(1000 + k, b"".join(blocks[k:k + 32]))
            except TimeoutError:
                if k + 32 < len(blocks):
                    raise                                               # after the last block the ROM may be gone before it says so
        return len(blocks)

    def unplug(self):
        self.lib.emu_plug(0, 0)

    def plug(self, flip=0):
        self.lib.emu_plug(1, flip)

    # ---- the serial port
    def send(self, line):
        data = line.encode() + b"\n"
        self.lib.emu_usb_send(data, len(data))

    def more(self):
        n = self.lib.emu_usb_got()
        if n:
            b = (ct.c_ubyte * n)()
            self.lib.emu_usb_take(b, n)
            self.rx += bytes(b)
        return n

    def line(self, seconds=20):
        end = self.us + seconds * 1e6
        while b"\n" not in self.rx:
            if not self.more():
                if self.us > end:
                    raise TimeoutError("no answer in %g s; the board has sent %r%s" % (seconds, self.rx, self.where()))
                self.run(0.0002)
        out, self.rx = self.rx.split(b"\n", 1)
        return out.decode()

    def bytes(self, n, seconds=20):
        end = self.us + seconds * 1e6
        while len(self.rx) < n:
            if not self.more():
                if self.us > end:
                    raise TimeoutError("%d of %d bytes in %g s" % (len(self.rx), n, seconds))
                self.run(0.0002)
        out, self.rx = self.rx[:n], self.rx[n:]
        return out

    def ask(self, line, seconds=20):
        self.send(line)
        return self.line(seconds)

    # ---- looking
    def volts(self, net):
        return self.lib.emu_volts(self.net[net])

    def watch(self, *nets):
        for n in nets:
            self.lib.emu_watch(self.net[n], 1)

    def wave(self):
        """What the watched nets did since the last call: (us, net, volts), at the moment when the last input on the net saw it."""
        class Move(ct.Structure):
            _fields_ = [("t", ct.c_uint64), ("net", ct.c_int), ("v", ct.c_float)]
        buf, names = (Move * 65536)(), {k: n for n, k in self.net.items()}
        return [(m.t / 12000, names[m.net], m.v) for m in buf[:self.lib.emu_moves(buf, 65536)]]

    def findings(self):
        out, k = list(self.notes) + [("rf", d) for d in self.differ], 0
        kind, text, n, first = ct.create_string_buffer(24), ct.create_string_buffer(200), ct.c_uint32(), ct.c_double()
        while self.lib.emu_finding(k, kind, text, ct.byref(n), ct.byref(first)):
            out.append((kind.value.decode(), text.value.decode(), n.value, first.value))
            k += 1
        return out

    def switches(self):
        at, code = (ct.c_int * 26)(), (ct.c_int * 26)()
        self.lib.emu_switches(at, code)
        return {self.lib.emu_switch_name(k).decode(): at[k] for k in range(26)}

    def levels(self):
        v = (ct.c_double * 8)()
        self.lib.emu_levels(v)
        return dict(zip(("meter_dbm", "refl_dbm", "rail", "hz", "dbm", "att1", "att2", "over_us_max"), v))

    def trace(self, jack):
        b = ct.create_string_buffer(400)
        self.lib.emu_trace(self.jack(jack), b, 400)
        return b.value.decode()

    def jack(self, name):
        return next(k for k in range(22) if self.lib.emu_jack_name(k).decode().lower() == name.lower())

    def variable(self, name, kind=ct.c_int):
        return kind.in_dll(self.lib, name)

    def unmodelled(self):
        out, a, n, k = [], ct.c_uint32(), ct.c_uint32(), 0
        while rw := self.lib.chip_unmodelled(k, ct.byref(a), ct.byref(n)):
            out.append((chr(rw), "%08x" % a.value, n.value))
            k += 1
        return out


_lengths = None


def track_lengths():
    """Millimetres of track in each net, from the board file, for the nets' capacitance."""
    global _lengths
    if _lengths is None:
        path, cache = os.path.join(ROOT, "hardware", "BenchRF.kicad_pcb"), os.path.join(DEPS, "emu_lengths.json")
        if not os.path.exists(cache) or os.path.getmtime(cache) < os.path.getmtime(path):
            import math
            import re
            out, text = {}, open(path).read()
            for m in re.finditer(r'\(segment\s+\(start ([-\d.]+) ([-\d.]+)\)\s+\(end ([-\d.]+) ([-\d.]+)\).*?\(net (?:\d+ )?"?([^")]*)"?\)', text, re.S):
                n = m[5].lstrip("/")
                out[n] = out.get(n, 0) + math.hypot(float(m[3]) - float(m[1]), float(m[4]) - float(m[2]))
            json.dump(out, open(cache, "w"))
        _lengths = json.load(open(cache))
    return _lengths


if __name__ == "__main__":
    import time
    t = time.time()
    e = Emu(start=False)
    try:
        e.boot()
        print("up after %.3f s, %.0f MIPS" % (e.us / 1e6, e.lib.emu_instructions() / 1e6 / (time.time() - t)))
        print(e.names, [i["class"] for i in e.interfaces])
        for q in sys.argv[1:] or ["*IDN?", ":SYSTem:ERRor?", ":ROUTe? 1", ":METer:POWer?", ":METer:DC? B1", ":SYSTem:TEMPerature?"]:
            e.send(q)
            print(q, "->", e.line() if "?" in q else e.ask(":SYSTem:ERRor?"))
    except (Stopped, TimeoutError) as x:
        print("STOPPED at %.3f s: %s" % (e.us / 1e6, x))
    for f in e.findings():
        print(f)
    print("unmodelled:", e.unmodelled())
    print("%.1f s of the board in %.1f s" % (e.us / 1e6, time.time() - t))
