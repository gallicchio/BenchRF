/* dczero.h: the DC taps' zeros, kept in the calibration flash.
 *
 * Two resistors of 1 % set what a tap reads with nothing on its jack, and move its zero by up to 0.26 V. What an empty jack ought
 * to read is known, so one reading of all taps with nothing connected gives every zero. dc_read() takes them off from then on. */
#pragma once
#include <stdbool.h>
void dczero_load(void);             /* at the start, and after its file has gone; without one every zero is 0 */
bool dczero_store(void);            /* read every tap and keep it. An error, and nothing changed, if a jack does not read as empty */
bool dczero_clear(void);
