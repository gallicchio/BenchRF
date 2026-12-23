/* Link-time observer only. sim_board.c calls changed() immediately after a
   physical latch. Look backwards from every jack on each new pattern. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "sim.h"
#include "sim_tables.h"

double __real_sim_meter_dbm(void);

double __wrap_sim_meter_dbm(void)
{
    static long last = -1;
    if (S.latches != last) {
        last = S.latches;
        sim_synth y = sim_synth_now();
        if (getenv("REVIEW_LIST")) {
            for (int i = 0; i < N_JK; ++i) {
                if (strcmp(sim_jack_name[i], "I2") && strcmp(sim_jack_name[i], "B6"))
                    continue;
                char path[512];
                sim_trace(i, path, sizeof path);
                fprintf(stderr, "%ld %.2f us %s %s\n", last, sim_ns()/1000.0, sim_jack_name[i], path);
            }
        } else if (y.hz > 0) {
            for (int i = 0; i < N_JK; ++i) {
                char path[512];
                sim_trace(i, path, sizeof path);
                if (strstr(path, " > SOURCE"))
                    fprintf(stderr, "%ld %.2f %s %s\n", last, y.hz / 1e6, sim_jack_name[i], path);
            }
        }
    }
    return __real_sim_meter_dbm();
}
