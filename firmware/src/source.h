/* source.h: the self-test source as the user has it: settings that are kept while it is off, and its detector, which hears the
 * source and what comes back to it. */
#pragma once
#include <stdbool.h>

void source_init(void);
void source_reset(void);
bool source_state(bool on);
bool source_set(double hz, int power);      /* checked by the caller; on at once if the source is on */
bool source_reflectometer(float *dbm, int *range);
double source_hz(void);
int source_power(void);                     /* 0 to 3 */
#define SOURCE_DBM(p) (-4 + 3 * (p))        /* at the chip; 6 dB less after the splitter */
