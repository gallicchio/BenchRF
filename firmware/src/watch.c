#include "watch.h"
#include "adc.h"
#include "board_tables.h"
#include "errors.h"
#include "hal.h"
#include "lists.h"
#include "setup.h"
#include "util.h"

#define WATCH_US 1000

/* A jack that loses its cable does not jump to what an empty one reads: the tap's 1.1 M charges its blocking capacitor, with DC_JACK_US time and again, and
 * ten times as slowly when something with a capacitor of its own hangs on it. Until it is there nothing tells it from a supply that comes up as slowly, or that
 * stops on the way. So what lies between the level at connection and an empty jack's has this long to go on. It is safe to wait: up to there it is less than
 * 1.4 V, and sim/spice puts up to 5 V on a connected jack without harm to a switch. Everything beyond, or the other way, is DC at once. est: enough for 0.3 uF */
#define DRIFT_US 1000000

static bool alone[N_JACK];          /* connected with FORCE */
static float first[N_JACK];
static bool blind[N_JACK];          /* its ADC does not answer, and that has been said */
static uint64_t since[N_JACK];      /* when it was first seen on the way to an empty jack's level; 0: it is not on it */

float dc_level(float v, int what) { return what == DC_OPEN ? 0 : v; }

void watch_begin(int jack, bool watched, float level)
{
    alone[jack] = !watched;
    first[jack] = level;
    blind[jack] = false;
    since[jack] = 0;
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
    if (what == DC_OPEN && first[jack] > 0 && first[jack] < DC_OPEN_V)
        first[jack] = 0;                            /* it was on its way when it was connected, or as good as that */
    float most = limit_dc_v + 2 * DC_STEP_V;        /* one conversion is off by a step now and then, and so is the one it is held against */
    if (fabsf(*level - first[jack]) <= most) {
        since[jack] = 0;
        return 0;
    }
    bool may_be_empty = first[jack] >= -most && first[jack] <= fmaxf(most, DC_OPEN_V);
    if (!may_be_empty || *level < first[jack] || *level > DC_OPEN_V + DC_OPEN_BAND_V)
        return 1;
    if (!since[jack])
        since[jack] = hal_us();
    return hal_us() - since[jack] > DRIFT_US;
}

static void look(int jack)
{
    float level = 0;
    char a[24], b[24];
    int is = moved(jack, &level);
    if (is)                                         /* a second look, for one bad conversion */
        is = moved(jack, &level);
    if (is < 0) {                                   /* the supply first, and what a gap in it has left: after one the ADCs are the last to answer */
        bool said = blind[jack];
        blind[jack] = true;
        if ((!said || !rf_rail()) && !setup_verify())
            return;                                 /* which has said so, and has let everything go */
        if (!said)
            err(E_HARDWARE, "the ADC does not answer: the DC at %s is not watched", jack_name[jack]);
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
        if (setup_uses(jack) && !alone[jack] && dc_settled(jack)) {
            look(jack);
            return;
        }
    }
}
