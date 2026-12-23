#include "adc.h"
#include <math.h>
#include "board_pins.h"
#include "board_tables.h"
#include "hal.h"

/* The command byte but for the channel: SD = 1, single-ended; PD1 = 1, the internal reference on; PD0 = 1, the converter on. The
 * reference is off at power-up and goes off again with any command byte that has PD1 = 0, so every one of them carries it */
#define COMMAND 0x8c

/* From the reference's start: it takes 1240 us to settle with its 1 uF, and the DC taps, which it feeds through 100k into 100 nF,
 * come up to it with 4.8 ms: to a quarter of a millivolt in 41 ms. Nothing read before that is right */
#define SETTLE_US 45000

static bool ok;

void adc_init(void)
{
    uint8_t cmd = COMMAND;
    ok = hal_i2c(I2C_ADC1, &cmd, 1, NULL, 0) & hal_i2c(I2C_ADC2, &cmd, 1, NULL, 0);
    hal_delay_us(SETTLE_US);
}

bool adc_ok(void) { return ok; }

bool adc_read(int kind, int jack, int n, float *x)
{
    for (int i = 0; i < N_ADC_CHANNEL; i++) {
        const adc_channel *c = &adc_channels[i];
        if (c->kind != kind || (kind == ADC_DC && c->jack != jack))
            continue;
        uint8_t cmd = (uint8_t)(COMMAND | (c->channel >> 1 | (c->channel & 1) << 2) << 4), r[2];
        long sum = 0;
        for (int k = 0; k < n; k++) {
            ok = hal_i2c(c->addr, &cmd, 1, r, 2) && r[0] < 16;    /* the top four bits are 0: a dead bus reads 0xff */
            if (!ok)
                return false;
            sum += r[0] << 8 | r[1];
        }
        float pin = (float)sum / (float)n / 4096 * ADC_VREF;
        *x = (pin - c->a * ADC_VREF) / c->b;
        return true;
    }
    return false;
}

float dc_zero[N_JACK];

bool dc_read(int jack, float *v, bool *open)
{
    if (!adc_read(ADC_DC, jack, 4, v))
        return false;
    *v -= dc_zero[jack];
    *open = fabsf(*v - DC_OPEN_V) < DC_OPEN_BAND_V;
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
