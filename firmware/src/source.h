/* source.h: the self-test source as the user has it: settings that are kept while it is off, and its detector, which hears the
 * source and what comes back to it. */
#pragma once
#include <stdbool.h>

void source_init(void);
void source_reset(void);
/* On: with the checks of setup_source_ok() every time that it was off, unless force. */
bool source_state(bool on, bool force);
bool source_set(double hz, int power);      /* checked by the caller; on at once if the source is on */
bool source_reflectometer(float *dbm, int *range);
double source_hz(void);
int source_power(void);                     /* 0 to 3 */
/* The chip's own figures, which its data sheet gives with a choke to the supply (MAX2871 p. 5, note 4). This board has 50 ohm there,
 * which takes 3 to 6 dB, and the splitter takes 6: at its largest setting about -4 to -7 dBm reach the switches. Not measured. */
#define SOURCE_DBM(p) (-4 + 3 * (p))
