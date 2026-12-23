"""Isolation again: the cascade counts one way through two open switches (T's off throw, then P's), but there are two: the
signal also reaches the other trunk through the first port's P switch and then T. Prints the worst pairs both ways, and what
the link's 63.5 dB are worth beside the leak between its own two routes. EM python, in project/."""
import sys, os, math
sys.path.insert(0, 'sim/aslaid'); sys.argv = ['x']
import cascade as C, board_geom, rfplan as RP
B = board_geom.Board(C.PCB); lens, rows, bad = C.audit(B)
base = C.leaks(B, lens)
one = dict(C.TWO_OFF)
C.TWO_OFF = {f: v - 20*math.log10(2) for f, v in one.items()}
two = C.leaks(B, lens)
for f in (1e9, 6e9):
    a = [x for x in base if x[1] == f]; b = [x for x in two if x[1] == f]
    print('%g GHz: one way worst %.1f middle %.1f; two ways worst %.1f middle %.1f, %d under target' % (f/1e9, a[0][0], a[len(a)//2][0], b[0][0], b[len(b)//2][0], sum(x[0] < C.TARGET[f] for x in b)))
    L = [x for x in b if x[2][:2] == 'I1' and x[3][:2] == 'I4']
    print('   trunks 1 and 4 (the link runs between them): worst %.1f (%s, %s), middle %.1f, best %.1f' % (L[0][0], L[0][2], L[0][3], L[len(L)//2][0], L[-1][0]))
# the link: the leak against the path through the attenuators. Path loss without them: docs/COMMANDS.md, 12-14 dB at 1 GHz, 18-22 dB at 6 GHz
print('largest setting with the leak 19.3 dB (1 dB of error at most) and 10.7 dB (3 dB) below the signal:')
for f, path in ((1e9, 13), (6e9, 20)):
    L = sorted(x[0] for x in two if x[1] == f and {x[2][:2], x[3][:2]} == {'I1', 'I4'})
    for name, v in (('worst pair', L[0]), ('middle pair', L[len(L)//2]), ('best pair', L[-1])):
        print('  %g GHz %-11s leak %5.1f dB: 1 dB to a setting of %4.1f dB, 3 dB to %4.1f' % (f/1e9, name, v, min(63.5, max(0, v - 19.3 - path)), min(63.5, max(0, v - 10.7 - path))))
