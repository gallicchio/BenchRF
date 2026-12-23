"""docs/COMMANDS.md against the board: every example is run, and what is described is what is accepted, no more and no less."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
from simboard import Board                                              # noqa: E402


def examples():
    """[(section, command, 'reply' or 'error' or '', what, line number)]"""
    out, section, inside = [], "", False
    for n, line in enumerate(open(os.path.join(ROOT, "docs", "COMMANDS.md"), encoding="utf-8"), 1):
        line = line.rstrip("\n")
        if line.startswith("## "):
            section = line[3:]
        if line.startswith("```"):
            inside = not inside
            continue
        if not inside or not line.strip():
            continue
        line = re.sub(r"\s+# .*$", "", line)
        m = re.fullmatch(r"(.*?)\s*(?:(→|✗)\s*(.*?))?\s*", line)
        out.append((section, m[1], {"→": "reply", "✗": "error", None: ""}[m[2]], m[3] or "", n))
    return out


def fits(name, header):
    """Does a command's name in *LST? stand for this header?"""
    a, b = name.lstrip(":").rstrip("?").split(":"), header.lstrip(":").rstrip("?").split(":")
    return name.endswith("?") == header.endswith("?") and len(a) == len(b) and all(
        y.upper() in (x.upper(), re.match(r"[^a-z]*", x)[0]) for x, y in zip(a, b))


def test_every_example():
    done, last = 0, None
    b = Board()
    b.side("advance 2")
    for section, cmd, kind, what, n in examples():
        if section != last:
            b.do("*RST")
            last = section
        where = "COMMANDS.md line %d: %s" % (n, cmd)
        if cmd.upper().startswith(":BOOT"):
            assert done > 90 and not b.breaches()
            b.send(cmd)
            assert "bootloader" in b.p.stdout.readline(), where
            done = 0
            break
        if kind == "error":
            assert b.fails(cmd) == int(what), where
        elif kind == "reply":
            assert "?" in cmd, where
            pattern = ".*".join(re.escape(x) for x in what.split("..."))
            got = b.ask(cmd)
            if got.startswith("#"):                 # a block: its other lines
                head = 2 + int(got[1])
                got += "\n" + b.bytes(int(got[2:head]) - (len(got) + 1 - head) + 1).decode()
            assert re.fullmatch(pattern, got, re.S), "%s: %s" % (where, got)
            assert not b.errors(), where
        else:
            assert "?" not in cmd, where + ": a query without its reply"
            b.do(cmd)
        done += 1
    assert done == 0, "the last example is the bootloader's"
    b.close()


def test_described_is_accepted_and_accepted_is_described():
    with Board() as b:
        names = b.ask("*LST?").split(",")
        used = {name: 0 for name in names}
        for _, cmd, _, _, n in examples():
            header = cmd.split()[0]
            hit = [x for x in names if fits(x, header)]
            assert len(hit) == 1 or header == ":NONSENSE", "line %d: %s" % (n, header)
            for x in hit:
                used[x] += 1
        assert not [x for x, k in used.items() if not k], "not in COMMANDS.md"
        for name in names:                          # and each is really known, in both its forms
            if name == ":BOOTloader":
                continue
            for form in (name, re.sub("[a-z]", "", name), name.lower()):
                b.send(form + " ,")                 # a parameter that cannot be right: any error but "undefined header"
                e = [c for c, _ in b.errors()]
                assert e and -113 not in e, form


def test_errors_are_explained():
    table = open(os.path.join(ROOT, "docs", "COMMANDS.md"), encoding="utf-8").read().split("| Error |")[1]
    described = {int(x) for row in table.splitlines() if row.startswith("|") for x in re.findall(r"-?\d+", row.split("|")[1])}
    source = open(os.path.join(ROOT, "firmware", "src", "errors.h")).read()
    codes = {name: int(v) for name, v in re.findall(r"\b(E_\w+) = (-?\d+)", source)}
    used = set()
    for f in os.listdir(os.path.join(ROOT, "firmware", "src")):
        if f.endswith(".c"):
            used |= set(re.findall(r"\bE_[A-Z_]+\b", open(os.path.join(ROOT, "firmware", "src", f)).read().replace("{E_EXECUTION,", "")))
    assert {codes[x] for x in used} == described
