/* adc.h: the two ADS7828s and the TMP117: DC at the jacks, the detectors' outputs, the two rails, the temperature. */
#pragma once
#include <stdbool.h>
void adc_init(void);
bool adc_ok(void);                              /* did the last conversion answer? */
/* Is 3V3_RF there? It feeds both ADCs, the thermometer, the shift registers, the switches and the attenuators, and the controller has no other
 * sight of it: one of the three on I2C answers. To be asked before any line of the RF side is driven high, because a chip without its supply must
 * not be fed through its inputs. When the supply has come (back), the ADCs' reference is started and given its time */
void rf_rail_doubt(void);           /* it may have been gone for a moment: the next look starts the ADCs' references again */
bool rf_rail(void);
/* x of the first channel of this kind (and jack, for ADC_DC), in volts, the mean of n conversions. False: no answer. */
bool adc_read(int kind, int jack, int n, float *x);
enum { DC_THERE, DC_OPEN, DC_OVER };
/* less its zero. what: DC_OPEN reads as a jack with nothing on it; DC_OVER is within 1 % of an end of the range and may be anything beyond */
bool dc_read(int jack, int n, float *volts, int *what);     /* the mean of n conversions, 0.12 ms each. The first one after the supply has come waits up to
                                                             * 75 ms, until a jack with nothing on it has come to what it reads */
bool dc_settled(int jack);          /* it would not wait */
extern float dc_zero[];                         /* by jack: dczero.h */
bool temp_read(float *celsius);                 /* false: no answer, or no conversion since power-up */

/* The temperature is taken once a second in the background. stable: it moved less than TEMP_STABLE_C in the last
 * TEMP_WINDOW_S seconds, and all of them have been seen. */
#define TEMP_WINDOW_S 60
#define TEMP_STABLE_C 0.2f
void temp_task(void);
bool temp_stable(void);
