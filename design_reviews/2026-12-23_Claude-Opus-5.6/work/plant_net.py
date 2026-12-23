"""Plants one wrong connection at a time in a copy of the schematic's netlist, checks by reading the copy back that the pin really
moved, and runs the pin audit and the proposed straps check on it. The first row is the untouched netlist. Run in project/."""
import re, subprocess, os, sys
from concurrent.futures import ThreadPoolExecutor
src = open('hardware/checks/netlist.net').read(); out = os.path.abspath('../work/big/plant'); os.makedirs(out, exist_ok=True)
def end(t, i):                                      # the bracket that closes the one at i
    d = 0
    for m in re.compile(r'"(?:[^"\\]|\\.)*"|[()]').finditer(t, i):
        d += {'(': 1, ')': -1}.get(m.group(0), 0)
        if d == 0: return m.end()
def net_at(t, ref, pin):
    for m in re.finditer(r'\(net\s+\(code "[^"]*"\)\s+\(name "/?([^"]*)"\)', t):
        if re.search(r'\(ref "%s"\)\s+\(pin "%s"\)' % (ref, pin), t[m.start():end(t, m.start())]): return m.group(1)
def moved(ref, pin, net):
    i = re.search(r'\(node\s+\(ref "%s"\)\s+\(pin "%s"\)' % (ref, pin), src).start(); j = end(src, i)
    node, t = src[i:j], src[:i] + src[j:]
    k = end(t, re.search(r'\(net\s+\(code "[^"]*"\)\s+\(name "/?%s"\)' % re.escape(net), t).start()) - 1
    t = t[:k] + node + t[k:]; assert net_at(t, ref, pin) == net, (ref, pin, net); return t
P = [None, ('U11','1','3V3_RF','LS high'), ('R701','1','GND','OE pulled low'), ('U92','12','GND','both ADS7828 at 0x48'), ('U92','13','3V3_RF','ADS7828 at 0x4B'),
     ('R634','2','3V3_RF','TADJ to the supply'), ('C633','2','3V3_RF','CLPF to the supply'), ('R12','1','XIN','drive resistor off XOUT'), ('RN11','8','GND','V4 pull-up to ground'),
     ('U11','8','3V3_D','VDD on the other 3.3 V rail'), ('R653','2','3V3_S','RSET to the supply'), ('D100','1','VBUS','LED diode shorted'), ('U65','20','CP','TUNE before the last pole')]
def run(k):
    f = '%s/%d.net' % (out, k); open(f, 'w').write(src if P[k] is None else moved(*P[k][:3]))
    r = [subprocess.run([sys.executable] + c, capture_output=True, env=dict(os.environ, PIN_AUDIT_NETLIST=f, STRAPS_NETLIST=f)).returncode for c in
         (['tools/pin_audit/pin_audit.py', 'tools/pin_audit/BenchRF.py'], ['tools/straps_check.py'])]
    os.remove(f); return '%-46s pin audit %s   straps check %s' % (P[k] and '%s.%s to %s: %s' % P[k] or 'untouched (must pass)', *('passes' if x == 0 else 'CATCHES' for x in r))
with ThreadPoolExecutor(4) as e: print('\n'.join(e.map(run, range(len(P)))))
