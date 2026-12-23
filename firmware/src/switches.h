/* switches.h: the chain of shift registers and the 26 switches on it. */
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "board_tables.h"

#define SWITCH_SETTLE_US 5      /* PE42482 data sheet: within 0.05 dB 1.4 us after the edge, at the most */

/* Every switch off, checked, and only then the registers' outputs on. False: the chain does not read back, the outputs
 * stay off, and the pull-ups on the switches keep every port terminated. */
bool switches_init(void);

/* Give every switch its throw (1 to 8, 0 = off, all terminated). Those that change go through off, on one edge, and take
 * their new throw on a second one, all together. The pattern is read back through the chain before each edge and after it.
 * False: queued as an error; the switches are as they were or, if that can no longer be told, all off with
 * switches_fault() true. */
bool switches_set(const uint8_t want[N_SWITCH]);

bool switches_verify(void);     /* read the chain back now, changing nothing; an error is queued if it differs */
bool switches_test(void);       /* both levels through every register bit, nothing latched: the switches do not move. Queues nothing */
const uint8_t *switches_now(void);
bool switches_fault(void);
