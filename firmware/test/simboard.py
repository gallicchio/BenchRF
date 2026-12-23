"""The simulated board as a Python object: its serial port as a program on a PC would use it, and its side channel.

    with Board() as b:                      # or Board("--flash", path, "--fault", "dc B3 3.3")
        b.do(":ROUTe 1,B3")                 # a command that must succeed
        b.ask(":ROUTe? 1")                  # 'B3'
        b.fails(":ROUTe 2,B3")              # -221: the first error's number, after checking that nothing else is queued
        b.side("dc B5 3.3")                 # plant something; b.state() and b.trace("I1") look at the hardware
"""
import json
import os
import select
import subprocess
import termios
import threading
import time
import tty

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.environ.get("BENCHRF_SIM", os.path.join(os.path.dirname(HERE), "build-host", "benchrf-sim"))


class Board:
    def __init__(self, *options, sim=None):
        self.p = subprocess.Popen([sim or SIM, *options], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        first = self.p.stdout.readline()
        assert first, "the simulator did not start"
        self.port = json.loads(first)["pty"]
        self.fd = os.open(self.port, os.O_RDWR | os.O_NOCTTY)
        tty.setraw(self.fd, termios.TCSANOW)
        self.buf = b""

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        if self.p.poll() is None:
            self.p.stdin.close()
            try:
                self.p.wait(5)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait()
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        self.p.stdout.close()

    # ---- the serial port
    def send(self, line):
        os.write(self.fd, line.encode() + b"\n")

    def _more(self, end):
        left = end - time.monotonic()
        if left <= 0 or not select.select([self.fd], [], [], left)[0]:
            raise TimeoutError("no answer; the board has: %r" % self.buf)
        got = os.read(self.fd, 65536)
        if not got:
            raise EOFError
        self.buf += got

    def line(self, timeout=20):
        end = time.monotonic() + timeout
        while b"\n" not in self.buf:
            self._more(end)
        out, self.buf = self.buf.split(b"\n", 1)
        return out.decode()

    def bytes(self, n, timeout=20):
        end = time.monotonic() + timeout
        while len(self.buf) < n:
            self._more(end)
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def ask(self, line):
        self.send(line)
        return self.line()

    def block(self, line):
        """A reply of the form #<digits><length><data>."""
        self.send(line)
        assert self.bytes(1) == b"#"
        n = int(self.bytes(int(self.bytes(1))))
        data = self.bytes(n)
        assert self.line() == ""
        return data.decode()

    def errors(self):
        out = []
        while True:
            e = self.ask(":SYSTem:ERRor?")
            if e.startswith("0,"):
                return out
            out.append((int(e.split(",")[0]), e))

    def do(self, line):
        self.send(line)
        e = self.errors()
        assert not e, "%s: %s" % (line, e)

    def fails(self, line):
        """A command or query that must fail, and say nothing but one error."""
        self.send(line)
        n = self.ask(":SYSTem:ERRor:COUNt?")        # a reply here would show up in place of the count
        assert n == "1", "%s: %s, %s" % (line, n, self.errors())
        return self.errors()[0][0]

    # ---- the side channel
    def side(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        late = threading.Timer(30, self.p.kill)     # firmware that hangs is a failure, and not a test that never ends
        late.start()
        got = self.p.stdout.readline()
        late.cancel()
        if not got:
            raise EOFError("the simulator is gone, or has hung: " + line)
        out = json.loads(got) if got.strip() else {}
        assert "error" not in out, (line, out)
        return out

    def state(self):
        return self.side("state")

    def trace(self, jack):
        """Where a signal into this jack ends: 'B3', 'SHORT', '49.9' (ohms), 'TERM' (a switch's own 50 ohm), 'METER' .."""
        return self.side("trace " + jack)["trace"].split(" > ")[1]

    def met(self, jack):
        """Everything this jack has been connected to at any latch since `clear`, for however short a time."""
        return set(self.side("met")[jack])

    def breaches(self):
        return {k: v for k, v in self.state()["breaches"].items() if v}
