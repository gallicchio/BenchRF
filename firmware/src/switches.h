/* switches.h: the chain of shift registers and the 26 switches on it. */
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "board_tables.h"

#define SWITCH_SETTLE_US 5      /* PE42482 data sheet: within 0.05 dB 1.4 us after the edge, at the most */

/* The four lines are let go, as a reset leaves them: OE goes up by its own resistor, the registers stop driving, and the resistors on the
 * switches' control pins terminate every port. It asks nothing of the chain and nothing of the supply, so it is the way out of every fault.
 * switches_fault() is true from then on; the next switches_set() starts the chain again. */
void switches_off(void);

/* Every switch off, checked, and only then the registers' outputs on. False: 3V3_RF is not there or the chain does not read back, and all is as
 * after switches_off(). Without that supply no line is ever driven. */
bool switches_init(void);

/* Give every switch its throw (1 to 8, 0 = off, all terminated). Those that change go through off, on one edge, and take
 * their new throw on a second one, all together. The pattern is read back through the chain before each edge and after it.
 * False: queued as an error; the switches are as they were or, if that can no longer be told, all off with
 * switches_fault() true. */
bool switches_set(const uint8_t want[N_SWITCH]);

/* Read the chain back now, changing nothing; an error is queued if it differs, and everything goes off. What is read is what the registers hold:
 * a dead output, a broken line to a switch or a dead switch does not show. The self-test finds those. */
bool switches_verify(void);
bool switches_test(void);       /* both levels through every register bit, nothing latched: the switches do not move. Queues nothing */
const uint8_t *switches_now(void);
bool switches_fault(void);
