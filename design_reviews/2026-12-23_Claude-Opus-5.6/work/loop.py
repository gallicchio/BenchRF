"""The synthesizer's loop filter again, from the MAX2871 data sheet (p. 3: 100 MHz/V, ICP = 1.63/RSET x (1+CP); p. 12) and the netlist's values."""
import numpy as np
C1, R2, C2, R3, C3, RSET = 330e-12, 820.0, 6.8e-9, 2000.0, 150e-12, 5100.0
f = np.logspace(3.5, 6.5, 6001); s = 2j*np.pi*f
def pm(K, I, N):
    # CP_OUT: C1 || (R2+C2) || (R3 + C3); TUNE is the voltage on C3
    y = s*C1 + 1/(R2 + 1/(s*C2)) + 1/(R3 + 1/(s*C3))
    z = 1/y * (1/(s*C3))/(R3 + 1/(s*C3))
    G = I*z*K*2*np.pi/s/N/(2*np.pi)
    k = np.argmin(abs(np.log(abs(G))))
    return f[k], 180 + np.degrees(np.unwrap(np.angle(G)))[k]
for cp in (0, 1, 3, 5, 7, 11, 15):
    I = 1.63/RSET*(1+cp)
    print('CP %2d %.2f mA' % (cp, I*1e3), '  '.join('N%3d K%3d: %4.0f kHz %4.1f deg' % (N, K/1e6, *(lambda a: (a[0]/1e3, a[1]))(pm(K, I, N))) for N in (120, 240) for K in (60e6, 100e6, 150e6)))
