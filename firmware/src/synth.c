#include "synth.h"
#include <math.h>
#include "adc.h"
#include "board.h"
#include "board_pins.h"
#include "board_tables.h"
#include "errors.h"
#include "hal.h"

#define PFD 25e6                    /* the oscillator, undivided */
#define MODULUS 4000                /* 6.25 kHz at the VCO */
#define RAIL_UP_V 2.8f               /* a rail or none: off, the regulator discharges it to 0 V. Not 3.0: the tap has no buffer, and its
                                     * 100 k + 100 k with the ADC's 1 uA (typical, no maximum given) read a good 3.25 V as 3.09 */

/* The charge pump's code: with 820 ohm + 6.8 nF, 330 pF, 2k and 150 pF, and the VCO's 100 MHz/V, code 3 gives a loop of 123 kHz
 * at N = 120 and 69 kHz at N = 240, with 49 to 52 degrees: what gen/circuit.py says the filter was made for */
#define CP_CODE 3u

static bool rail_up, on;
static double now_hz;

/* The only place that writes the five lines. */
static void line(unsigned pin, bool level)
{
    hal_put(pin, level && rail_up);
}

/* 32 bits, the highest first, and LE up, which is what takes them. */
static void shift_out(uint32_t w)
{
    line(PIN_SYN_LE, false);
    for (int i = 31; i >= 0; i--) {
        line(PIN_SYN_DAT, w >> i & 1);
        hal_tick();
        line(PIN_SYN_CLK, true);
        hal_tick();
        line(PIN_SYN_CLK, false);
    }
    line(PIN_SYN_DAT, false);
    hal_tick();
    line(PIN_SYN_LE, true);
    hal_tick();
}

static void write_reg(uint32_t w)
{
    shift_out(w);
    line(PIN_SYN_LE, false);
}

typedef struct { uint32_t r[6]; double hz; } setting;

static setting plan(double hz, int power, bool out)
{
    setting s;
    uint32_t diva = 0;
    while (diva < 7 && hz * (1 << diva) < 3e9)
        diva++;
    uint32_t steps = (uint32_t)floor(hz * (1 << diva) / PFD * MODULUS + 0.5);
    uint32_t n = steps / MODULUS, f = steps % MODULUS;
    s.hz = (double)steps * PFD / MODULUS / (1 << diva);
    s.r[0] = (f ? 0 : 1u << 31) | n << 15 | f << 3;                       /* INT mode if there is no fraction */
    s.r[1] = (f ? 1u << 29 : 0) | 1u << 15 | (uint32_t)MODULUS << 3 | 1;   /* charge-pump linearity in fractional mode; phase 1 */
    s.r[2] = 6u << 26 | 1u << 14 | CP_CODE << 9 | (f ? 0 : 1u << 8) | 1u << 6 | 2;   /* MUX = lock; R = 1; lock detect to suit */
    s.r[3] = 0x0002000b;                                                  /* it picks its own VCO; clock divider 1 */
    /* band select 25 MHz / 500; output B off; output A mute until lock (MTLD), which with register 3's MUTEDEL is 160 us longer: CDIV 1 * 4000
     * / 25 MHz. It is the chip's own guard, behind RFEN and synth_guard() */
    s.r[4] = 3u << 29 | 1u << 24 | 1u << 23 | diva << 20 | 0xf4u << 12 | 1u << 10 | (out ? 1u << 5 : 0) | (uint32_t)power << 3 | 4;
    s.r[5] = 1u << 24 | 1u << 22 | 5;                                     /* N as written when it is an integer; LD = lock */
    return s;
}

double synth_nearest(double hz) { return plan(hz, 0, false).hz; }

void synth_init(void)
{
    static const unsigned pins[] = {PIN_SYN_CLK, PIN_SYN_DAT, PIN_SYN_LE, PIN_SYN_CE, PIN_SYN_RFEN};
    for (unsigned i = 0; i < sizeof pins / sizeof *pins; i++)
        hal_pin_out(pins[i], false);
    hal_pin_out(PIN_SYN_PWR_EN, false);
    hal_pin_off(PIN_SYN_LD);
    hal_pin_off(PIN_SYN_MUX);
    rail_up = on = false;
}

void synth_off(void)
{
    line(PIN_SYN_RFEN, false);
    line(PIN_SYN_CE, false);
    line(PIN_SYN_LE, false);
    line(PIN_SYN_CLK, false);
    line(PIN_SYN_DAT, false);
    rail_up = on = false;
    hal_pin_off(PIN_SYN_LD);
    hal_pin_off(PIN_SYN_MUX);
    hal_put(PIN_SYN_PWR_EN, false);
}

/* The data sheet (p. 15, 16): LD means nothing while the chip chooses its VCO, which takes 200 us, nor until the loop has settled, and it may go high
 * for moments before. So it is not looked at for 300 us, and then has to stay high for 200. */
static bool wait_lock(void)
{
    hal_delay_us(300);
    for (int i = 0, high = 0; i < 500; i++) {
        high = hal_get(PIN_SYN_LD) ? high + 1 : 0;
        if (high > 20)
            return true;
        hal_delay_us(10);
    }
    return false;
}

static bool failed(const char *what)
{
    synth_off();
    return err(E_HARDWARE, "the source: %s", what);
}

bool synth_on(double *hz, int power)
{
    float v = 0;
    if (on)
        return synth_tune(hz, power);
    hal_put(PIN_SYN_PWR_EN, true);
    for (int i = 0; i < 20 && v < RAIL_UP_V; i++) {  /* TPS7A20: 1150 us at the most; the reading lags by the tap's 5 ms */
        board_wait_us(2000);
        if (!adc_read(ADC_RAIL_SYN, 0, 1, &v))
            return failed("its supply cannot be read");
    }
    if (v < RAIL_UP_V)
        return failed("its supply does not come up");
    rail_up = true;
    hal_pin_in(PIN_SYN_LD, PULL_NONE);
    hal_pin_in(PIN_SYN_MUX, PULL_DOWN);         /* in its third state until register 2 is written */
    line(PIN_SYN_CE, true);
    board_wait_us(1000);
    setting s = plan(*hz, power, false);            /* twice, 20 ms apart, with the output off: the data sheet's start-up */
    write_reg(s.r[5]);
    board_wait_us(20000);
    for (int i = 4; i >= 0; i--)
        write_reg(s.r[i]);
    board_wait_us(20000);
    for (int i = 5; i >= 0; i--)
        write_reg(s.r[i]);
    on = true;
    return synth_tune(hz, power);
}

bool synth_tune(double *hz, int power)
{
    if (!on)
        return synth_on(hz, power);
    setting s = plan(*hz, power, true);
    line(PIN_SYN_RFEN, false);                      /* nothing comes out until it is what was asked for */
    for (int i = 5; i >= 0; i--)                    /* register 0 last: it starts the search for the VCO */
        write_reg(s.r[i]);
    if (!wait_lock())
        return failed("it does not lock");
    line(PIN_SYN_RFEN, true);
    hal_delay_us(10);
    *hz = now_hz = s.hz;
    return true;
}

bool synth_is_on(void) { return on; }
bool synth_locked(void) { return on && hal_get(PIN_SYN_LD); }

void synth_guard(void)
{
    for (int i = 0; i < 5; i++) {                   /* not for one low look: 80 us of them */
        if (!on || hal_get(PIN_SYN_LD))
            return;
        hal_delay_us(20);
    }
    failed("it has lost its lock and is off");
}

/* Register 6, read through the MUX pin: its number is written, LE rises after the 32nd clock, one more clock, and then the
 * bits come out, the highest first. The data sheet leaves room for one clock more or less, so both places are looked at. */
int synth_die(void)
{
    if (!on)
        return -1;
    setting s = plan(now_hz, 0, true);
    line(PIN_SYN_RFEN, false);
    write_reg((s.r[2] & ~(7u << 26)) | 4u << 26);    /* MUX = 1100: this register's three bits and register 5's one */
    write_reg(s.r[5] | 1u << 18);
    shift_out(6);
    uint64_t in = 0;
    for (int i = 0; i < 34; i++) {
        line(PIN_SYN_CLK, true);
        hal_tick();
        in = in << 1 | hal_get(PIN_SYN_MUX);
        line(PIN_SYN_CLK, false);
        hal_tick();
    }
    line(PIN_SYN_LE, false);
    write_reg(s.r[5]);
    write_reg(s.r[2]);
    write_reg(s.r[0]);                              /* which has it look for its VCO again */
    if (!wait_lock())
        return -1;
    line(PIN_SYN_RFEN, true);
    for (int k = 0; k < 3; k++)
        if ((in >> (28 + k) & 15) == 7)
            return 7;
    return -1;
}
