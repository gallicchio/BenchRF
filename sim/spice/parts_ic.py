"""parts_ic.py - behavioural models of the board's chips, as far as a deck needs them. Each says what is from the data sheet and what is est."""


def opamp(d, name, inp, inn, out, vdd, gbw=1e6, slew=2e6, zo=1200., ib=0.0, vos=0.0):
    """A quad CMOS rail-to-rail op amp of the TLV9004's class (1 MHz, 2 V/us, open-loop output 1.2 k, inputs to 0.1 V beyond the rails,
    protection diodes to both rails, 10 mA in them at most). Figures of the class from memory: est.; check the chosen part's data sheet.
    Without its supply it drives nothing."""
    n = name
    d.model(".model DIN D(Is=1e-14 N=1.05 Rs=50)")
    d.add("D%s_h %s %s DIN" % (n, inp, vdd), "D%s_l 0 %s DIN" % (n, inp), "I%s_b %s 0 %.4g" % (n, inp, ib), "C%s_i %s 0 3p" % (n, inp),
          # one integrator: gm into 1 F-scaled capacitor, slew by the limit of its current
          "B%s_g 0 %s_i I=max(min(%.6g*(V(%s)+%.6g-V(%s)), %.6g), -%.6g)*(V(%s)>1.6 ? 1 : 0)" % (
              n, n, 6.2832 * gbw * 1e-9, inp, vos, inn, slew * 1e-9, slew * 1e-9, vdd),
          "C%s_c %s_i 0 1n" % (n, n), "R%s_c %s_i 0 1e8" % (n, n),
          "D%s_ch %s_i %s DIN" % (n, n, vdd), "D%s_cl 0 %s_i DIN" % (n, n),
          "B%s_o %s_o 0 V=max(min(V(%s_i), V(%s)-0.01), 0.005)" % (n, n, n, vdd), "R%s_o %s_o %s_z %.4g" % (n, n, n, zo),
          "S%s_o %s_z %s %s 0 SWON" % (n, n, out, vdd), "D%s_oh %s %s DIN" % (n, out, vdd), "D%s_ol 0 %s DIN" % (n, out))
    d.model(".model SWON SW(Vt=1.6 Vh=0.1 Ron=1 Roff=1e9)")


def tps7a20(d, ref, vset=3.3, en=None, discharge=False):
    """TPS7A2033, DBV: a pass PMOS with its body diode from OUT to IN. Data sheet: 1.5 %, dropout 145 mV at 300 mA, limit 360 to 730 mA
    (520 typ.), start 750 us with a limited inrush, UVLO about 1.35 V. The error loop's 100 kHz and the diode are est. TI's P version
    pulls OUT down with 150 ohm when off; whether this part has it, its page 25 leaves to the ordering code, so both are run."""
    i, o, e = d.pin(ref, 1), d.pin(ref, 5), en or d.pin(ref, 3)
    on = "(0.5+0.5*tanh((V(%s)-1.35)/0.03))" % i           # the UVLO, smooth so that the solver gets through it
    yes = on + "*(0.5+0.5*tanh((V(%s)-0.6)/0.03))" % e
    d.model(".model DBODY D(Is=1e-12 N=1.05 Rs=0.15)")
    d.add("D%s_b %s %s DBODY" % (ref, o, i),
          # the reference comes up in 750 us once EN and the UVLO allow it
          "B%s_r %s_r 0 V=%.4g*%s" % (ref, ref, vset, yes),
          "R%s_r %s_r %s_s 1k" % (ref, ref, ref), "C%s_r %s_s 0 0.25u" % (ref, ref),
          # what the loop asks for: 0 to 1 of 520 mA, within the channel's 0.45 ohm; about 100 kHz (est.)
          "B%s_e %s_g 0 V=max(min(40*(V(%s_s)-V(%s)), 1), 0)*%s" % (ref, ref, ref, o, yes),
          "R%s_h %s_g %s_h 1k" % (ref, ref, ref), "C%s_h %s_h 0 1.6n" % (ref, ref),
          # the channel conducts either way while the loop holds it on: in dropout OUT follows IN down through 0.45 ohm
          "B%s_p %s %s I=min(V(%s_h)*0.52, V(%s_h)*(V(%s)-V(%s))/0.45)" % (ref, i, o, ref, ref, i, o))
    if discharge:
        d.add("B%s_d %s 0 I=V(%s)/150*(1-%s)" % (ref, o, o, yes))
