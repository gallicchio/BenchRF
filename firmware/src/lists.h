/* lists.h: a list of setups, stepped through by a timer, a command or the trigger input. */
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "setup.h"

#define LIST_MAX 100
#define LIST_LEAST_S 0.01           /* a step takes about 0.3 ms, and 0.5 ms more for every port whose DC is looked at */
#define LIST_MOST_S 3600.0

enum { LIST_TIMER, LIST_COMMAND, LIST_TRIGGER, N_LIST_SOURCE };
enum { LIST_IDLE, LIST_RUN, LIST_DONE };

void list_reset(void);
void list_task(void);
bool list_running(void);
bool list_clear(void);
bool list_add(const setup *s);
int list_count(void);
const setup *list_step(int n);      /* 1 .. count */
bool list_start(bool force);        /* sets the first step at once */
void list_stop(void);
bool list_next(void);               /* one step on, whatever the source is */

extern int list_source, list_repeat;    /* repeat 0: for ever */
extern double list_interval_s;
/* Where it is: state, step (1 ..), pass (1 ..), and the triggers that came while a step was still being set */
void list_where(int *state, int *step, int *pass, unsigned *missed);
