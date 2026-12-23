"""Exercise the stock firmware; observe simulated latch outputs, not just replies."""
from collections import Counter
from pathlib import Path
import os
import subprocess
import sys

here = Path(__file__).resolve().parent
fw = here.parent / "project/firmware"
sys.path.insert(0, str(fw / "test"))
from simboard import Board

observe = here / "big/observe"
core = sorted(p for p in (fw / "src").glob("*.c")
              if p.name not in {"main.c", "usb_descriptors.c", "hal_rp2350.c"})
sim = [fw / "test" / ("sim_" + name + ".c") for name in ("main", "board", "rf", "flash")]
subprocess.run(["gcc", "-std=gnu11", "-O2", "-I", fw / "src", "-I", fw / "test",
                "-o", observe, *sim, *core, here / "observe.c", "-lm", "-lutil",
                "-Wl,--wrap=sim_meter_dbm"], check=True)

trace = here / "big/latches.txt"
saved = os.dup(2)
with trace.open("w") as log:
    os.dup2(log.fileno(), 2)
    try:
        with Board(sim=observe) as b:
            os.dup2(saved, 2)
            b.do(":ROUT 2,B3")
            b.side("dc B4 3.3")
            b.side("rf B5 12 2400")
            b.side("dc I1 0")
            b.side("later 500 dc B3 5")
            b.side("advance 0.05")
            print("B4=3.3V B5=+12dBm I1=0V, B3 rises midtest; *TST?", b.ask("*TST?"))
            print("untested", b.ask(":SELF:UNTESTED?"), b.ask(":SELF:SUMM?"), b.errors())
            print("restore", b.ask(":MEAS:VOLT? B3"), b.side("trace B3"))
    finally:
        os.dup2(saved, 2)
        os.close(saved)
seen = trace.read_text().splitlines()
print("latched with RF on", sorted(Counter(r.split()[2] for r in seen).items()))
for jack in ["B4", "B5", "I1", "AUX1", "E4A"]:
    print(jack, next((r for r in seen if r.split()[2] == jack), "none"))


def exercise(label, seq):
    print("\n" + label)
    with Board() as b:
        for cmd in seq:
            if cmd[0] == "@":
                v = b.side(cmd[1:])
                if cmd == "@state":
                    v = {k: v[k] for k in ("oe", "synth", "breaches", "att")}
            elif cmd[0] == "!":
                v = b.fails(cmd[1:])
            elif "?" in cmd:
                v = b.ask(cmd)
            else:
                b.send(cmd)
                v = b.errors()
            print(cmd, v)


exercise("no meter resource", [":ROUT 1,B2", "@rf B6 20 1000", ":SOUR:PORT 6",
                               "@trace B6", ":SOUR:STAT?", "@state"])
exercise("partner port", [":PORT 1 THRU", ":ROUT 2,B2", "@rf I2 20 1000", ":SOUR:PORT 1",
                          "@trace I2", "@trace B1", ":SOUR:STAT ON", ":SOUR:STAT OFF",
                          "@trace I2", "@advance 0.1", "@state"])
exercise("THRU", [":ROUT 2,B1,3,B2", ":PORT 1 THRU", "@trace I2", "@trace B1"])
exercise("I side", ["@dc I3 -9", "@advance 0.05", ":MEAS:VOLT? I3", ":ROUT 3,B6", "@trace I3"])
exercise("link reversal", [":LINK 1,2,10", "@dc B1 4", "@advance 0.1", ":MEAS:VOLT? B1",
                           ":LINK 2,1,0", ":LINK?", "@trace B1"])
exercise("readback", [":ROUT 2,B3", "@stuck_switch E3 0", ":SYST:SWIT?", "@trace I2"])
exercise("reset with a chain fault", [":ROUT 2,B3", "@stuck_shift 1 3 0", "*RST", ":ROUT?",
                                      "@trace I2", "@state", "!:SYST:SWIT?", "@trace I2"])
exercise("loss of shift chain with source on", [":SOUR:STAT ON", ":SOUR:PORT 1",
                                               "@stuck_shift 1 3 0", ":ROUT 2,B2",
                                               "@trace B1", ":SOUR:STAT?", "@state"])
exercise("what is the meter reading?", ["@rf B3 -8 1000", ":MEAS:POW? 3,1GHz", ":PORT 3 SHORT",
                                        ":MEAS:POW? 3,1GHz", ":MET:PORT 3", "@trace B3", ":MET:POW? 1GHz",
                                        "@rf B3 off", "@rf I2 -3 1000", ":PORT 3 THRU", ":ROUT 2,B4",
                                        "@trace B3", "@trace I2", ":MET:PORT?", ":MET:POW? 1GHz",
                                        ":MEAS:POW? 3,1GHz", ":SYST:ERR?"])
exercise("clear with a board-side standard", [":BOAR 2 SHORT", ":SOUR:STAT ON", ":SOUR:PORT 1",
                                              ":ROUT:CLE", ":ROUT?", ":SOUR:PORT?", ":SOUR:STAT?",
                                              ":BOAR? 2", "@trace B2"])
os.environ["REVIEW_LIST"] = "1"
print("\nlist with I2-B1 and SOURCE-B6, listening before accepting it")
with Board(sim=observe) as b:
    for cmd in (":ROUT 2,B1", ":SOUR:PORT 6", ":LIST:ADD", ":ROUT:CLE", ":ROUT 2,B3"):
        b.do(cmd)
    b.side("rf B6 12 1000")
    print("before", b.state()["latches"], b.ask(":ROUT?"), b.ask(":LIST:STEP? 1"))
    b.send(":LIST:STAR")
    print("errors", b.errors())
    s = b.state()
    print("after", s["latches"], b.ask(":ROUT?"), "trig_out", s["trig_out"])
del os.environ["REVIEW_LIST"]
for op in ["*TST?", ":SELF:LEAR"]:
    exercise("lock lost after presence test", [":SELF:REF?", "@later 500 synth_dead 1", op,
                                              ":SELF:SUMM?", ":SELF:FAIL?", ":SELF:REF?",
                                              ":SYST:ERR?", "@synth_dead 0", "*TST?", ":SELF:SUMM?"])

classifier = here / "big/classifier"
subprocess.run(["gcc", "-std=gnu11", "-O2", "-I", fw / "src", "-I", fw / "test",
                "-o", classifier, *sim, *core, here / "classify.c", "-lm", "-lutil",
                "-Wl,--wrap=judge"], check=True)
for path in ["64", "65", "all"]:
    os.environ["REVIEW_PATH"] = path
    with Board(sim=classifier) as b:
        print("\nthrough path", path, b.ask("*TST?"), b.ask(":SELF:SUMM?"), b.ask(":SELF:FAIL?"), b.errors())
