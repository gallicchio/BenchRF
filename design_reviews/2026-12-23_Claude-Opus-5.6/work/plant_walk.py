"""The path walk on copies of the board with one pad moved to another net (WALK_BOARD). Text edit, so nothing else changes. Run in project/."""
import re, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
src = open('hardware/BenchRF.kicad_pcb').read(); out = '../work/big/plant'; os.makedirs(out, exist_ok=True)
def move(ref, pad, net):
    i = src.index('(property "Reference" "%s"' % ref); j = src.find('\n\t(footprint ', i); j = len(src) if j < 0 else j
    b = src[i:j]; m = re.search(r'\(pad "%s" (?:(?!\n\t\t\)).)*?\(net (?:\d+ )?"([^"]*)"\)' % pad, b, re.S)
    s, e = m.span(1); return src[:i] + b[:s] + net + b[e:] + src[j:], m.group(1)
P = [None, ('R701','1','GND'), ('RN11','8','GND'), ('R634','2','3V3_RF'), ('U92','12','GND'), ('U65','20','CP'), ('R511','2','3V3_RF'), ('R8011','1','BJ2'), ('U71','13','GND')]
def run(k):
    t, was = (src, '') if P[k] is None else move(*P[k]); f = os.path.abspath('%s/w%d.kicad_pcb' % (out, k)); open(f, 'w').write(t)
    r = subprocess.run([sys.executable, 'tools/path_walk.py'], capture_output=True, text=True, env=dict(os.environ, WALK_BOARD=f)); os.remove(f)
    bad = [l for l in (r.stdout + r.stderr).splitlines() if re.search('fault|wrong|not |error', l, re.I)]
    return '%s exit %d %s (was %s) %s' % ('control' if P[k] is None else 'MISSED' if r.returncode == 0 else 'caught', r.returncode, P[k], was, bad[:1] if r.returncode else '')
with ThreadPoolExecutor(4) as e: print('\n'.join(e.map(run, range(len(P)))))
