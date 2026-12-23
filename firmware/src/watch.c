#include "watch.h"
#include "adc.h"
#include "board_tables.h"
#include "errors.h"
#include "hal.h"
#include "lists.h"
#include "setup.h"
#include "util.h"

#define WATCH_US 1000

static bool alone[N_JACK];          /* connected with FORCE */
static float first[N_JACK];
static bool blind[N_JACK];          /* its ADC does not answer, and that has been said */

float dc_level(float v, int what) { return what == DC_OPEN ? 0 : v; }

void watch_begin(int jack, bool watched, float level)
{
    alone[jack] = !watched;
    first[jack] = level;
    blind[jack] = false;
}

bool watch_on(int jack) { return !alone[jack]; }

/* 1: moved. 0: not. -1: nobody knows */
static int moved(int jack, float *level)
{
    float v;
    int what;
    if (!dc_read(jack, 1, &v, &what))
        return -1;
    *level = dc_level(v, what);
    if (isnan(first[jack]))
        first[jack] = *level;
    return fabsf(*level - first[jack]) > limit_dc_v;
}

static void look(int jack)
{
    float level = 0;
    char a[24], b[24];
    int is = moved(jack, &level);
    if (is)                                         /* a second look, for one bad conversion */
        is = moved(jack, &level);
    if (is < 0) {
        if (!rf_rail())
            setup_verify();                         /* which says so, and lets everything go */
        else if (!blind[jack])
            err(E_HARDWARE, "the ADC does not answer: the DC at %s is not watched", jack_name[jack]);
        blind[jack] = true;
        return;
    }
    blind[jack] = false;
    if (!is || !setup_verify())                     /* a gap in the supply takes the ADC's reference as well, and that looks like DC */
        return;
    setup_park(jack);
    err(E_DC, "%s went from %s to %s V and was disconnected; FORCE leaves it", jack_name[jack], fmt_fixed(a, first[jack], 2), fmt_fixed(b, level, 2));
    if (list_running()) {
        list_stop();
        err(E_LIST_STOPPED, "by the DC at %s", jack_name[jack]);
    }
}

void watch_task(void)
{
    static uint64_t next;
    static int k;
    if (hal_us() < next)
        return;
    next = hal_us() + WATCH_US;
    for (int n = 0; n < N_PORT + N_INST; n++) {
        k = k % (N_PORT + N_INST) + 1;
        int jack = k <= N_PORT ? jack_of_port[k] : jack_of_end[k - N_PORT];
        if (setup_uses(jack) && !alone[jack]) {
            look(jack);
            return;
        }
    }
}
