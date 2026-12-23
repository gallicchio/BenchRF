"""The netlist as a table: every net with its pins, functions and values. python3 work/nets.py [regex]   (run in project/)"""
import re, sys, json, collections
t = open('hardware/checks/netlist.net').read()
tok = re.findall(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()]+', t)
def rd(i):
    out = []
    while True:
        k = tok[i]
        if k == '(':
            v, i = rd(i + 1); out.append(v)
        elif k == ')':
            return out, i + 1
        else:
            out.append(k.strip('"')); i += 1
T, _ = rd(1)
g = lambda x, k: next((y for y in x if isinstance(y, list) and y[0] == k), None)
gv = lambda x, k: (g(x, k) or [None, ''])[1]
comps = {gv(c, 'ref'): (gv(c, 'value'), gv(c, 'footprint')) for c in g(T, 'components')[1:]}
nets = collections.OrderedDict((gv(n, 'name'), [(gv(k, 'ref'), gv(k, 'pin'), gv(k, 'pinfunction')) for k in n if isinstance(k, list) and k[0] == 'node']) for n in g(T, 'nets')[1:])
if __name__ == '__main__':
    pat = re.compile(sys.argv[1] if len(sys.argv) > 1 else '.')
    for n, ks in nets.items():
        if pat.search(n):
            print('%-12s %s' % (n, '  '.join('%s.%s%s' % (r, p, ('(%s)' % f if f and r[0] in 'UYQJ' else '=' + comps[r][0] if r[0] in 'RCLDS' else '')) for r, p, f in ks)))
