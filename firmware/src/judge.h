/* judge.h: what the self-test's readings say about the switches. Arithmetic only: no hardware, so that test/test_judge.c can put
 * thousands of boards through it.
 *
 * The layout gives each reflection's size and its ripple over the frequencies, but not well enough to compare with: the laminate's permittivity
 * alone moves every delay by several percent. What the whole board shares is therefore fitted first, to all reflections at once:
 * one scale for the lines' delay, one for the loss, one delay for a switch. A reading that no such board would give is not
 * allowed to pull at the fit. Then each step is judged by the fitted values, with some room for its own lines' lengths. */
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "board_tables.h"

typedef struct {
    float delay, loss;              /* the board's own, over what was computed from the layout */
    float switch_ns;                /* through one switch */
    int used, of;                   /* reflections that agree with these three, out of all that were read */
} board_fit;

/* a step's outcome. UNCLEAR: it failed, and every throw on its way has been proved good by another step: something is wrong, and no one
 * throw is to blame for it */
enum { S_SKIPPED, S_PASS, S_FAIL, S_UNCLEAR };
typedef struct { float size, shape, ns; } step_look;   /* over the expected one; 1: the same ripple, -1: turned over; its own delay */

/* outcome: S_SKIPPED where a step was not measured. y: thousandths of a dB */
void judge_fit(const int16_t (*y)[ST_NF], const uint8_t *outcome, board_fit *b);
step_look judge_look(int step, const board_fit *b);         /* after judge() */
/* Every step's outcome, from them selftest_result and the switches that do not move. ref: this board's own readings when it
 * was good, by which it is judged then; NULL: it is judged by the fit */
void judge(const int16_t (*y)[ST_NF], const int16_t (*ref)[ST_NF], const board_fit *b, uint8_t *outcome, uint8_t *still);
