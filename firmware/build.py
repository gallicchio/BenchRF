#!/usr/bin/env python3
"""BenchRF's firmware and its simulator, built and tested by one command.

    python3 firmware/build.py               build/benchrf.uf2 for the board, build-host/benchrf-sim for a PC
    python3 firmware/build.py --host        the simulator only: needs gcc and nothing else
    python3 firmware/build.py --test        both, and every test
    python3 firmware/build.py --bare        build-bare/benchrf-bare.uf2 only: the program for any RP2350A board, touching no pin of it (bare/README.md)

The board's part needs arm-none-eabi-gcc 12 or later and cmake: the system's are taken first (/usr/bin), because other tools bring old ones
along on PATH. The Pico SDK (2.1.1, with TinyUSB) goes into firmware/.deps/, which git ignores: copied from a GPiBridge repository beside
this one if it has it, otherwise fetched from GitHub. No picotool: the .uf2 is packed here.
"""
import argparse
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SDK = os.path.join(HERE, ".deps", "pico-sdk")
SDK_VERSION = "2.1.1"
SDK_URL = "https://github.com/raspberrypi/pico-sdk.git"
OUT, HOST, BARE = os.path.join(HERE, "build"), os.path.join(HERE, "build-host"), os.path.join(HERE, "build-bare")
FLASH_START, FLASH_SIZE, RAM_SIZE = 0x10000000, 2 << 20, 520 << 10
WARN = ["-std=gnu11", "-Wall", "-Wextra", "-Wshadow", "-Werror", "-O2", "-g"]
ENV = dict(os.environ, PATH="/usr/bin:/bin:" + os.environ.get("PATH", ""))


def run(cmd, **kw):
    r = subprocess.run(cmd, env=kw.pop("env", ENV), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **kw)
    if r.returncode:
        sys.exit("%s\n%s" % (" ".join(cmd), r.stdout[-6000:]))
    return r.stdout


def rel(p):
    return os.path.relpath(p, ROOT)


def tables():
    """The generated tables must be what gen/ says now: a pin that has moved there must not be built from an old file here."""
    r = subprocess.run([sys.executable, os.path.join(ROOT, "gen", "firmware_tables.py")], stdout=subprocess.PIPE, text=True)
    if r.returncode:
        sys.exit("gen/firmware_tables.py failed")
    for line in r.stdout.splitlines():
        if line.startswith("wrote"):
            print(line)


TARGET_ONLY = ("hal_rp2350.c", "main.c", "usb_descriptors.c")


def host(out=None, src=None, quick=False):
    """The same core, compiled for this computer. src: another copy of src/, quick: at -O0 and as it is (test_mutants.py's)."""
    out = out or HOST
    os.makedirs(out, exist_ok=True)
    test, core = os.path.join(HERE, "test"), src or os.path.join(HERE, "src")
    c = [os.path.join(core, f) for f in sorted(os.listdir(core)) if f.endswith(".c") and f not in TARGET_ONLY]
    inc = ["-I" + core, "-I" + test]
    cc = ["gcc", "-std=gnu11", "-O0", "-w"] if quick else ["gcc", *WARN]
    run([*cc, *inc, "-o", os.path.join(out, "benchrf-sim"), *[os.path.join(test, "sim_%s.c" % x) for x in ("main", "board", "rf", "flash")],
         *c, "-lm", "-lutil"])
    pick = lambda *names: [os.path.join(core, n + ".c") for n in names]  # noqa: E731
    run([*cc, *inc, "-o", os.path.join(out, "test_store"), os.path.join(test, "test_store.c"), os.path.join(test, "sim_flash.c"),
         *pick("store", "flashdev", "errors", "util"), "-lm"])
    run([*cc, *inc, "-o", os.path.join(out, "test_util"), os.path.join(test, "test_util.c"), *pick("util", "detector", "board_tables"), "-lm"])
    run([*cc, *inc, "-o", os.path.join(out, "test_judge"), os.path.join(test, "test_judge.c"), os.path.join(test, "sim_rf.c"),
         *pick("judge", "board_tables"), "-lm"])
    return os.path.join(out, "benchrf-sim")


def sdk():
    if os.path.exists(os.path.join(SDK, "lib", "tinyusb", "src", "tusb.h")):
        return
    os.makedirs(os.path.dirname(SDK), exist_ok=True)
    shutil.rmtree(SDK, ignore_errors=True)
    near = os.path.join(os.path.dirname(ROOT), "GPiBridge", "firmware", "external", "pico-sdk")
    version = os.path.join(near, "pico_sdk_version.cmake")
    want = ["set(PICO_SDK_VERSION_%s %s)" % (k, v) for k, v in zip(("MAJOR", "MINOR", "REVISION"), SDK_VERSION.split("."))]
    if os.path.exists(os.path.join(near, "lib", "tinyusb", "src", "tusb.h")) and all(w in open(version).read() for w in want):
        print("the Pico SDK: copied from the GPiBridge repository beside this one")
        shutil.copytree(near, SDK, symlinks=True, ignore=shutil.ignore_patterns(".git"))
        return
    print("the Pico SDK %s: from GitHub" % SDK_VERSION)
    run(["git", "-c", "http.userAgent=git", "clone", "--quiet", "--depth", "1", "--branch", SDK_VERSION, SDK_URL, SDK])
    run(["git", "-c", "http.userAgent=git", "-C", SDK, "submodule", "--quiet", "update", "--init", "--depth", "1", "lib/tinyusb"])


def uf2(binary, family=0xE48BFF59):
    """An RP2350 (Arm, secure) image as the bootloader's drive takes it: 256 bytes a block, padded with zeros."""
    data = binary + bytes(-len(binary) % 256)
    n = len(data) // 256
    return b"".join(struct.pack("<8I", 0x0A324655, 0x9E5D5157, 0x2000, FLASH_START + 256 * k, 256, k, n, family)
                    + data[256 * k:256 * k + 256] + bytes(220) + struct.pack("<I", 0x0AB16F30) for k in range(n))


def target(bare=False):
    out, name = (BARE, "benchrf-bare") if bare else (OUT, "benchrf")
    sdk()
    run(["cmake", "-S", HERE, "-B", out, "-DPICO_TOOLCHAIN_PATH=/usr", "-DCMAKE_BUILD_TYPE=Release", "-DBENCHRF_BARE=%d" % bare])
    log = run(["cmake", "--build", out, "-j", str(os.cpu_count() or 4)])
    warnings = [x for x in log.splitlines() if "warning" in x.lower()]
    if warnings:
        sys.exit("warnings:\n" + "\n".join(warnings))
    elf, image = os.path.join(out, "benchrf.elf"), os.path.join(out, "benchrf.bin")
    run(["arm-none-eabi-objcopy", "-O", "binary", elf, image])
    data = open(image, "rb").read()
    with open(os.path.join(out, name + ".uf2"), "wb") as f:
        f.write(uf2(data))
    size = {}
    for line in run(["arm-none-eabi-size", "-A", elf]).splitlines():
        w = line.split()
        if len(w) == 3 and w[1].isdigit():
            size[w[0]] = (int(w[1]), int(w[2]))
    ram = sum(n for n, at in size.values() if 0x20000000 <= at < 0x20082000 and n)
    stack = sum(n for k, (n, at) in size.items() if k.startswith(".stack"))
    print("%s: flash %d bytes of %d (%.1f %%), RAM %d of %d (%.1f %%), the stack's %d among them" % (
        rel(os.path.join(out, name + ".uf2")), len(data), FLASH_SIZE, 100 * len(data) / FLASH_SIZE, ram, RAM_SIZE, 100 * ram / RAM_SIZE, stack), flush=True)


def test():
    for t in ("test_util", "test_store", "test_judge"):
        print(run([os.path.join(HOST, t)]).strip(), flush=True)
    # Each test has a simulator and a directory of its own, so they run side by side: in as many processes as BENCHRF_JOBS says, or else in a quarter
    # of the processor's threads, and at most 8.
    # Every test that pytest finds is dealt to one process, and the number that ran is held against the number found.
    pt = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    found = [x for x in run(pt + ["--collect-only", os.path.join(HERE, "test")], cwd=HERE).splitlines() if "::" in x]
    n = max(1, int(os.environ.get("BENCHRF_JOBS") or min(8, (os.cpu_count() or 4) // 4)))
    with tempfile.TemporaryDirectory(prefix="benchrf-test-") as tmp:
        ps = []
        for k in range(n):
            names, log = os.path.join(tmp, "names%d" % k), open(os.path.join(tmp, "log%d" % k), "w+")
            with open(names, "w") as f:
                f.write("\n".join(found[k::n]))
            ps.append((subprocess.Popen(pt + ["--basetemp", os.path.join(tmp, "t%d" % k), "@" + names], cwd=HERE, stdout=log, stderr=subprocess.STDOUT), log))
        bad = passed = 0
        for p, log in ps:
            rc = p.wait()
            log.seek(0)
            text = log.read()
            m = re.findall(r"(\d+) passed", text)
            passed += int(m[-1]) if m else 0             # the last one: a failure quotes others
            if rc:
                bad += 1
                print(text)
    print("%d tests found, %d passed, in %d processes" % (len(found), passed, n), flush=True)
    return 1 if bad or not found or passed != len(found) else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", action="store_true", help="the simulator only")
    ap.add_argument("--test", action="store_true", help="and run every test")
    ap.add_argument("--bare", action="store_true", help="only the test build that touches no pin")
    a = ap.parse_args()
    if a.bare:
        tables()
        target(bare=True)
        return 0
    tables()
    print("%s: the simulated board" % rel(host()), flush=True)
    if not a.host:
        target()
    return test() if a.test else 0


if __name__ == "__main__":
    sys.exit(main())
