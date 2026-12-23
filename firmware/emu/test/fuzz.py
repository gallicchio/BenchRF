#!/usr/bin/env python3
"""fuzz.py: cpu.c against Unicorn's Cortex-M33, one instruction at a time with random registers.

    firmware/.deps/emu-venv/bin/python firmware/emu/test/fuzz.py program.elf [seconds] [seed]

The instructions are every different one of the program and, from those, ones with bits changed. Unicorn (QEMU) and cpu.c share no code."""
import ctypes, os, random, re, struct, subprocess, sys, time
from collections import Counter
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_PROT_READ, UC_PROT_EXEC
from unicorn import arm_const as A

HERE = os.path.dirname(os.path.abspath(__file__))
CODE, RAM, RAM_N, FL_N = 0x10001000, 0x20000000, 0x10000, 0x10000
GPR = [getattr(A, "UC_ARM_REG_R%d" % i) for i in range(13)] + [A.UC_ARM_REG_SP, A.UC_ARM_REG_LR, A.UC_ARM_REG_PC]
FPR = [getattr(A, "UC_ARM_REG_S%d" % i) for i in range(32)]
SPECIAL = [0, 0x80000000, 0x7f800000, 0xff800000, 0x7fc00000, 0x7f800001, 1, 0x3f800000, 0xbf800000, 0x4f000000, 0xcf000000, 0x4f800000, 0x3effffff, 0x3f000000, 0x3fc00000]

ROOT_DEPS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".deps")

def build():
    so = os.path.join(ROOT_DEPS, "fuzz%d.so" % os.getpid())
    subprocess.run(["gcc", "-O1", "-g", "-fPIC", "-shared", "-Wall", "-Wno-unused-function", "-fwrapv", "-fno-strict-aliasing", os.path.join(HERE, "fuzz_shim.c"), "-lm", "-o", so], check=True)
    lib = ctypes.CDLL(so)
    os.unlink(so)
    lib.shim_mem.restype = ctypes.c_void_p
    lib.shim_init()
    return lib


def program(elf):
    out = subprocess.run(["/usr/bin/arm-none-eabi-objdump", "-d", elf], capture_output=True, text=True, check=True).stdout
    seen = {}
    for line in out.splitlines():
        m = re.match(r"\s*[0-9a-f]+:\t([0-9a-f]{4})(?: ([0-9a-f]{4}))?\s*\t(\S+)", line)
        if m and not m[3].startswith("."):
            seen.setdefault((int(m[1], 16), int(m[2], 16) if m[2] else None), m[3])
    return seen


def sensible(h, l):
    """Not the ones the Armv8-M manual calls UNPREDICTABLE or gives to the A profile: there is nothing to compare."""
    if h >> 11 == 28 or (h & 0xff10) == 0xf900:                     # a 16-bit branch; NEON
        return False
    rn, rd, rt = h & 15, l >> 8 & 15, l >> 12
    if (h & 0xfe00) == 0xea00 or (h & 0xf800) == 0xf000 and not l & 0x8000:
        if rd == 15 and (h >> 5 & 15 not in (0, 4, 8, 13) or not h & 16 or h & 0x200) or rd == 13 or rn == 15:
            return False
    if (h & 0xfe40) == 0xe840 and h & 0x120:                        # LDRD, STRD
        if h & 0x20 and rn in (rt, rd, 15) or rt == rd or 15 in (rt, rd):
            return False
    if (h & 0xff00) == 0xfb00 and (rd == 15 or h & 0x80 and (rt == 15 or rt == rd) and l & 0xf0 != 0xf0 or (l & 0xf0) == 0x10 and rt == 15):
        return False
    if (h & 0xff60) == 0xf320 and not l & 0x70c0 and l & 0x30 or (h & 0xfff0) == 0xfb60 and rt == 15:      # SSAT16, USAT16 with a shift; SMMLS from R15
        return False
    if (h & 0xff00) == 0xfa00 and rd == 15 or (h & 0xfff0) == 0xeef0 and (l & 0xf10) == 0xa10 and (h & 15 == 0) or h >> 4 == 0xb65:        # shifts into R15; VMRS FPSID; SETPAN
        return False
    return True


def main():
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 30
    rnd = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    lib = build()
    ram = (ctypes.c_ubyte * RAM_N).from_address(lib.shim_mem(0))
    fl = (ctypes.c_ubyte * FL_N).from_address(lib.shim_mem(1))
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_M33)
    uc.mem_map(RAM, RAM_N)
    uc.mem_map(0x10000000, FL_N, UC_PROT_READ | UC_PROT_EXEC)
    clean = uc.context_save()
    noise = bytes(rnd.getrandbits(8) for _ in range(FL_N))
    uc.mem_write(0x10000000, noise)
    ctypes.memmove(fl, noise, FL_N)
    noise = bytes(rnd.getrandbits(8) for _ in range(RAM_N))
    prog = program(sys.argv[1])
    skip = re.compile(r"mcr|mrc|cdp|mrs|msr|bkpt|svc|cps|wf[ei]|udf|tt|sev|sg|bxns|blxns|it|strex|ldrex|ldaex|stlex")
    base = [(k, m) for k, m in prog.items() if not skip.match(m)]
    print("%d different instructions in the program, %d to try" % (len(prog), len(base)))
    tried, bad, refused, why = Counter(), {}, 0, Counter()
    start, n, turn = time.time(), 0, 0
    while time.time() - start < seconds:
        if turn < len(base):
            (h, l), name = base[turn]
        else:
            (h, l), name = rnd.choice(base)
            x = h << 16 | l if l is not None else h
            for _ in range(rnd.randint(1, 5)):
                x ^= 1 << rnd.randrange(28 if l is not None else 11)
            h, l = (x >> 16, x & 0xffff) if l is not None else (x, None)
            if l is not None and h >> 11 in (29, 31) and l >> 8 & 15 in (0, 4, 5, 7) and h >> 8 & 15 in (12, 13, 14):
                continue
            if (h & 0xff00) in (0xbe00, 0xdf00, 0xde00) or (h & 0xffe8) == 0xb660 or (h & 0xff00) == 0xbf00 or (h & 0xff07) == 0x4704:
                continue
            if l is not None and (h & 0xff80) == 0xf380 and (l & 0xd000) == 0x8000:
                continue
            if l is not None and (h & 0xffe0) in (0xe840, 0xe8c0) and (h & 0xff80 == 0xe800 or l & 0xf0 not in (0, 0x10)):
                continue                                    # the exclusives: Unicorn's monitor is its own affair
            if l is not None and not sensible(h, l):
                continue
            name = "~" + name
        turn += 1
        g = [rnd.choice((rnd.getrandbits(32), rnd.getrandbits(8), RAM + 0x4000 + 4 * rnd.randrange(0x1000), 0xffffffff, 0x80000000, rnd.getrandbits(3))) for _ in range(16)]
        if re.match(r"~?(ld|st|vld|vst|push|pop|tb|vpush|vpop)", name):
            for i in range(15):
                if rnd.random() < 0.8:
                    g[i] = RAM + 0x4000 + 4 * rnd.randrange(0x1000)
            if l is not None and (h & 0xfe80) == 0xf800 and not l & 0x800 or l is None and h >> 12 == 5:      # an index register
                r = l & 15 if l is not None else h >> 6 & 7
                g[r] = rnd.randrange(64)
        g[13] = RAM + 0x8000 + 8 * rnd.randrange(0x400)
        g[14] = CODE + 2 * rnd.randrange(64) | 1
        if re.match(r"~?(bx|blx)", name):
            g[h >> 3 & 15] |= 1
        g[15] = CODE
        it = 0
        if rnd.random() < 0.15 and not re.match(r"~?(b|cb|it|tb|vsel|vmaxnm|vminnm|vrint|vcvt)", name):
            it = rnd.randrange(14) << 4 | 8                 # the last one of a block
        psr = rnd.getrandbits(4) << 28 | rnd.getrandbits(4) << 16 | 1 << 24
        g.append(psr | (it & 3) << 25 | it >> 2 << 10)
        g.append(rnd.choice((0, 0, 0x01000000)) & 0)
        g += [rnd.choice((rnd.getrandbits(32), rnd.choice(SPECIAL), struct.unpack("<I", struct.pack("<f", rnd.uniform(-1000, 1000)))[0])) for _ in range(32)]
        code = struct.pack("<H", h) + (struct.pack("<H", l) if l is not None else b"") + b"\x00\xbf\x00\xbf"
        uc.mem_write(CODE, code)
        uc.ctl_remove_cache(CODE, CODE + 16)
        ctypes.memmove(ctypes.addressof(fl) + CODE - 0x10000000, code, len(code))
        uc.mem_write(RAM, noise)
        ctypes.memmove(ram, noise, RAM_N)
        uc.reg_write(A.UC_ARM_REG_CPSR, g[16] & 0xf80f0000 | uc.reg_read(A.UC_ARM_REG_CPSR) & 0x1ff)     # the only way to its GE bits
        uc.reg_write(A.UC_ARM_REG_XPSR, g[16])
        for r, v in zip(GPR[:15], g):
            uc.reg_write(r, v)
        for r, v in zip(FPR, g[18:]):
            uc.reg_write(r, v)
        uc.reg_write(A.UC_ARM_REG_FPSCR, g[17])
        a = (ctypes.c_uint32 * 50)(*g)
        mine = lib.shim_step(a)
        try:
            uc.emu_start(CODE | 1, 0xfffffff0, count=1)
            ok = True
        except UcError as e:
            ok, err = False, str(e)
            uc.context_restore(clean)
        key = "%04x %s" % (h, "%04x" % l if l is not None else "")
        n += 1
        if not ok or mine == 1:
            refused += 1
            if ok and mine == 1 or not ok and mine == 0:
                why["%s: unicorn %s, cpu.c %d" % (name, "ran" if ok else err, mine)] += 1
            continue
        tried[name.lstrip("~").split(".")[0]] += 1
        u = [uc.reg_read(r) & 0xffffffff for r in GPR] + [uc.reg_read(A.UC_ARM_REG_XPSR), uc.reg_read(A.UC_ARM_REG_FPSCR)] + [uc.reg_read(r) for r in FPR]
        u[15] &= ~1
        if it and u[15] == a[15] + 2:                       # Unicorn does not count one that is skipped: it has run the NOP after it too
            u[15] -= 2
        diff = []
        if mine == 2:
            diff.append("cpu.c does not know it")
        else:
            for i in range(50):
                x, y = a[i], u[i]
                if i == 16:
                    x &= 0xf80f0000; y &= 0xf80f0000
                if i == 17:
                    x &= 0xf0000000; y &= 0xf0000000
                if x != y:
                    diff.append("%s %08x, unicorn %08x" % ("r%d" % i if i < 16 else ("psr", "fpscr")[i - 16] if i < 18 else "s%d" % (i - 18), x, y))
            if bytes(ram) != bytes(uc.mem_read(RAM, RAM_N)):
                diff.append("memory")
        if diff:
            bad.setdefault(name, []).append((key, it, "; ".join(diff[:4]), " ".join("%x" % v for v in g[:18])))
    print("%d tried in %.0f s, %d of them outside memory or refused; %d names" % (n, time.time() - start, refused, len(tried)))
    for k, v in why.most_common(12):
        print("   only one refused:", v, k)
    for name, l in sorted(bad.items(), key=lambda x: -len(x[1]))[:40]:
        print("%5d %-10s %s it %x: %s" % (len(l), name, *l[0][:3]))
        if "-v" in sys.argv:
            print("      ", l[0][3])
    print("differences: %d" % sum(map(len, bad.values())))
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
