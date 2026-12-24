#include "adc.h"
#include <math.h>
#include "board_pins.h"
#include "board_tables.h"
#include "hal.h"

/* The command byte but for the channel: SD = 1, single-ended; PD1 = 1, the internal reference on; PD0 = 1, the converter on. The
 * reference is off at power-up and goes off again with any command byte that has PD1 = 0, so every one of them carries it */
#define COMMAND 0x8c

/* From the reference's start: it takes 1240 us to settle with its 1 uF, and the DC taps, which it feeds, come up to it with DC_TAP_US: to a
 * quarter of a millivolt of their 1.25 V in 8.5 times that. Nothing read before is right */
#define SETTLE_US (1300 + 9 * DC_TAP_US)

/* And a jack with nothing on it comes up to its 1.25 V through 1.1 M: to 3 mV in six of its time constants */
#define JACKS_US (SETTLE_US + 6 * DC_JACK_US)

#define RAIL_TRIES 20               /* at the start, 2 ms apart and more */

static const uint8_t adc_at[2] = {I2C_ADC1, I2C_ADC2};
/* When each ADC was told to start its reference; 0: it has not answered. Each by itself: while the supply rises the thermometer answers from 1.7 V and the ADCs
 * from 2.7 (their data sheets), so that the supply is there says nothing about them */
static uint64_t since[2];
static bool ok, rail;

static bool tell(uint8_t addr, uint8_t c) { return hal_i2c(addr, &c, 1, NULL, 0); }

static bool started(int chip)
{
    if (!since[chip] && tell(adc_at[chip], COMMAND))
        since[chip] = hal_us();
    return since[chip];
}

static bool both(void)
{
    bool a = started(0), b = started(1);
    return a && b;
}

bool rf_rail(void)
{
    if (rail)                                       /* one answer is enough while it goes on */
        return rail = tell(I2C_ADC1, COMMAND) || tell(I2C_ADC2, COMMAND) || tell(I2C_TEMP, 0);
    since[0] = since[1] = 0;
    ok = false;
    rail = both() || since[0] || since[1] || tell(I2C_TEMP, 0);
    if (rail) {
        hal_delay_us(SETTLE_US);                    /* long enough for a supply that was only half up as well */
        ok = both();
    }
    return rail;
}

void rf_rail_doubt(void) { rail = false; }

void adc_init(void)
{
    ok = rail = false;
    for (int i = 0; i < RAIL_TRIES && !rf_rail(); i++)
        hal_delay_us(2000);
}

bool adc_ok(void) { return ok; }

static const adc_channel *channel(int kind, int jack)
{
    for (int i = 0; i < N_ADC_CHANNEL; i++)
        if (adc_channels[i].kind == kind && (kind != ADC_DC || adc_channels[i].jack == jack))
            return &adc_channels[i];
    return NULL;
}

/* pin: the voltage there, as a part of the reference */
static bool convert(int kind, int jack, int n, float *pin, const adc_channel **which)
{
    const adc_channel *c = channel(kind, jack);
    if (!c)
        return false;
    int chip = c->addr == I2C_ADC2;
    if ((!rail && !rf_rail()) || !started(chip))
        return ok = false;
    while (hal_us() - since[chip] < (kind == ADC_DC ? JACKS_US : SETTLE_US)) {
        hal_delay_us(100);
        hal_poll();
    }
    uint8_t cmd = (uint8_t)(COMMAND | (c->channel >> 1 | (c->channel & 1) << 2) << 4), r[2];
    long sum = 0;
    for (int k = 0; k < n; k++) {
        ok = hal_i2c(c->addr, &cmd, 1, r, 2) && r[0] < 16;    /* the top four bits are 0: a dead bus reads 0xff */
        if (!ok) {
            since[chip] = 0;                        /* when it answers again its reference may have been off */
            return false;
        }
        sum += r[0] << 8 | r[1];
    }
    *pin = (float)sum / (float)n / 4096;
    *which = c;
    return true;
}

/* A DC reading would not have to wait. (An ADC that does not answer is no reason to: the reading says so) */
bool dc_settled(int jack)
{
    const adc_channel *c = channel(ADC_DC, jack);
    int chip = c && c->addr == I2C_ADC2;
    return !rail || !started(chip) || hal_us() - since[chip] >= JACKS_US;
}

static float input(float pin, const adc_channel *c) { return (pin - c->a) * ADC_VREF / c->b; }

bool adc_read(int kind, int jack, int n, float *x)
{
    float pin;
    const adc_channel *c;
    if (!convert(kind, jack, n, &pin, &c))
        return false;
    *x = input(pin, c);
    return true;
}

float dc_zero[N_JACK];

#define DC_END 0.01f                /* of the range, at either end */

bool dc_read(int jack, int n, float *v, int *what)
{
    float pin;
    const adc_channel *c;
    if (!convert(ADC_DC, jack, n, &pin, &c))
        return false;
    *v = input(pin, c);
    *v -= dc_zero[jack];
    *what = pin < DC_END || pin > 1 - DC_END ? DC_OVER : fabsf(*v - DC_OPEN_V) < DC_OPEN_BAND_V ? DC_OPEN : DC_THERE;
    return true;
}

bool temp_read(float *celsius)
{
    uint8_t reg = 0, r[2];
    if (!hal_i2c(I2C_TEMP, &reg, 1, r, 2))
        return false;
    int raw = (int16_t)(r[0] << 8 | r[1]);
    *celsius = (float)raw * 0.0078125f;
    return raw != -32768;                           /* what it holds until its first conversion is done */
}

static float ring[TEMP_WINDOW_S + 1];
static int have, at;
static uint64_t next_us;

void temp_task(void)
{
    float t;
    if (hal_us() < next_us)
        return;
    if (hal_us() - next_us > 5000000)               /* a gap, during a self-test: what is in the ring is not one a second */
        have = 0;
    next_us = hal_us() + 1000000;
    if (!temp_read(&t)) {
        have = 0;
        return;
    }
    ring[at] = t;
    at = (at + 1) % (TEMP_WINDOW_S + 1);
    if (have <= TEMP_WINDOW_S)
        have++;
}

bool temp_stable(void)
{
    if (have <= TEMP_WINDOW_S)
        return false;
    float lo = ring[0], hi = ring[0];
    for (int i = 1; i <= TEMP_WINDOW_S; i++) {
        lo = fminf(lo, ring[i]);
        hi = fmaxf(hi, ring[i]);
    }
    return hi - lo < TEMP_STABLE_C;
}
