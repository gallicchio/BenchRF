/* watch.h: the DC at the jacks of whatever is connected, from then on. A step of it goes through the jack's capacitor to the switches, which are made
 * for 0 V: 10k at each jack carries off what comes slowly, and this takes off what has moved further than the limit (sim/spice/NOTES.md, f).
 * It is no fuse: it looks at one jack a millisecond, so that a dozen take 12 ms. */
#pragma once
#include <math.h>
#include <stdbool.h>

/* setup_apply(): this jack has just been connected. level: its DC then, as dc_level() has it, or NAN: what the first look finds.
 * watched: not with FORCE */
void watch_begin(int jack, bool watched, float level);
bool watch_on(int jack);
void watch_task(void);

float dc_level(float v, int what);      /* what a reading means: an empty jack floats, and nobody drives it: 0 */
