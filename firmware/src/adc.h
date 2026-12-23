/* adc.h: the two ADS7828s and the TMP117: DC at the jacks, the detectors' outputs, the two rails, the temperature. */
#pragma once
#include <stdbool.h>
void adc_init(void);
bool adc_ok(void);                              /* did the last conversion answer? */
/* x of the first channel of this kind (and jack, for ADC_DC), in volts, the mean of n conversions. False: no answer. */
bool adc_read(int kind, int jack, int n, float *x);
bool dc_read(int jack, float *volts, bool *open);   /* less its zero. open: it reads what a jack with nothing on it reads */
extern float dc_zero[];                         /* by jack: dczero.h */
bool temp_read(float *celsius);                 /* false: no answer, or no conversion since power-up */

/* The temperature is taken once a second in the background. stable: it moved less than TEMP_STABLE_C in the last
 * TEMP_WINDOW_S seconds, and all of them have been seen. */
#define TEMP_WINDOW_S 60
#define TEMP_STABLE_C 0.2f
void temp_task(void);
bool temp_stable(void);

/* The spread of the taps' zero: the two 1 % resistors that set it move it by up to 0.26 V, and the ADC's reference (1 %)
 * hardly at all, because it feeds both. */
#define DC_OPEN_BAND_V 0.30f
