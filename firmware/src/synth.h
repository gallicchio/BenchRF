/* synth.h: the self-test source, a MAX2871 on a supply of its own.
 *
 * THE RULE: SYN_CLK, SYN_DAT, SYN_LE, SYN_CE and SYN_RFEN are low whenever that supply is off (or not yet up): a chip
 * without its supply must not be fed through its inputs. One function in synth.c writes those five pins and keeps the
 * rule; the simulated board watches the pins and counts every breach. */
#pragma once
#include <stdbool.h>

#define SYNTH_MIN_HZ 23.4375e6      /* the lowest VCO frequency over its largest divider */
#define SYNTH_MAX_HZ 6e9

void synth_init(void);
/* Supply on, programmed, locked, and only then the output on: hz becomes what it is programmed to (the oscillator's 25 ppm on top). power: 0 to 3, for -4, -1, +2, +5 dBm.
 * False: an error is queued and everything is off again. */
bool synth_on(double *hz, int power);
bool synth_tune(double *hz, int power);         /* the same with the supply already on: quicker */
void synth_off(void);
bool synth_is_on(void);
bool synth_locked(void);
void synth_guard(void);                         /* off, with an error, as soon as the lock is lost: looked at in board_poll() */
double synth_nearest(double hz);                /* the frequency it would give */
int synth_die(void);                            /* the chip's own number for itself (7), or -1: read while on */
