/* selftest.h: the board looks at its own switches and standards with its own source, reflectometer and meter.
 *
 * It follows the plan in board_tables.c. What it can say of a throw:
 *   PASS         some path through it reads as it should
 *   FAIL         the fewest faults that explain every wrong reading include it
 *   SUSPECT      it, or another one that no reading tells it from
 *   UNTESTED     every path to it is blocked by a fault, or something is connected to the jack it leads to
 *   UNREACHABLE  no path from the source leads through it (28 of the 208: a fixed property of the board)
 * Something that ends in 50 ohm reads the same as a switch that is off: a LOAD that passes is not open and not shorted. */
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "board_tables.h"
#include "judge.h"

enum { R_UNREACHABLE, R_UNTESTED, R_PASS, R_FAIL, R_SUSPECT, N_RESULT };
enum { PART_CHAIN, PART_ADC, PART_TEMP, PART_FLASH, PART_USB, PART_SOURCE, N_PART };
extern const char *const result_name[N_RESULT];
extern const char *const part_name[N_PART];

void selftest_init(void);
/* Runs it: about 3 s, and an estimated half a second of arithmetic (twice that against learned readings). Whatever was connected is
 * disconnected meanwhile. It comes back by setup_apply(), with its checks, or, if they fail, not at all, and an error says so. The source is off
 * afterwards, always. The source goes to no jack that has DC or, where that can be heard, RF on it.
 * Returns the number of throws and parts that failed and of wrong readings that no throw explains; never 0 if the sweep broke off. */
int selftest_run(void);
/* Run, and keep the readings to compare later runs with. Not even force keeps those of a sweep that broke off, with readings left out, or with one
 * that nothing explains. */
bool selftest_learn(bool force);
bool selftest_unclear(int step);        /* this one was wrong, and no throw explains it */
bool selftest_done(void);
bool selftest_learned(void);            /* are there stored readings that fit this plan? */
int selftest_still(int sw);             /* R_FAIL: the last run found that the switch does not move at all; R_SUSPECT: it, or another */

extern uint8_t selftest_result[N_SWITCH][9];
extern board_fit selftest_fit;         /* how this board differs from what was computed for it; used 0: nothing to fit */
extern uint8_t selftest_part[N_PART];   /* R_PASS, R_FAIL, R_UNTESTED */
