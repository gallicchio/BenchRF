/* Inject one frequency error into the acquired through data, before judgement.
   No change to the reflection data used for the board fit. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "judge.h"

void __real_judge(const int16_t (*)[ST_NF], const int16_t (*)[ST_NF],
                  const board_fit *, uint8_t *, uint8_t *);

void __wrap_judge(const int16_t (*y)[ST_NF], const int16_t (*ref)[ST_NF],
                  const board_fit *b, uint8_t *outcome, uint8_t *still)
{
    int16_t trial[ST_STEPS][ST_NF];
    memcpy(trial, y, sizeof trial);
    const char *row = getenv("REVIEW_PATH");
    int all = !strcmp(row, "all");
    for (int i = 0; i < ST_STEPS; i++)
        if (st_steps[i].kind == ST_THROUGH && (all || i == atoi(row)))
            trial[i][6] -= all ? 7500 : 10000;
    __real_judge(trial, ref, b, outcome, still);
    for (int i = 0; i < ST_STEPS; i++)
        if (y[i][6] != trial[i][6])
            fprintf(stderr, "step %d %.0f MHz: %d -> %d mdB, S_FAIL=%d\n",
                    i, st_freq_mhz[6], y[i][6], trial[i][6], outcome[i] == S_FAIL);
}
