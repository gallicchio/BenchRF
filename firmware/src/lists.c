#include "lists.h"
#include "board_pins.h"
#include "errors.h"
#include "hal.h"

static setup steps[LIST_MAX];
static int count, state, at, pass;
static unsigned missed;
static bool forced;
static uint64_t next_us;
static uint32_t edges;

int list_source, list_repeat;
double list_interval_s;

void list_reset(void)
{
    count = at = pass = 0;
    missed = 0;
    state = LIST_IDLE;
    list_source = LIST_TIMER;
    list_repeat = 1;
    list_interval_s = 1;
}

bool list_running(void) { return state == LIST_RUN; }
int list_count(void) { return count; }
const setup *list_step(int n) { return &steps[n - 1]; }

bool list_clear(void)
{
    if (list_running())
        return err(E_CONFLICT, "a list is running");
    count = at = pass = 0;
    missed = 0;
    state = LIST_IDLE;
    return true;
}

bool list_add(const setup *s)
{
    uint8_t sw[N_SWITCH];
    if (list_running())
        return err(E_CONFLICT, "a list is running");
    if (count == LIST_MAX)
        return err(E_TOO_MUCH, "a list has %d steps at the most", LIST_MAX);
    if (!setup_compile(s, sw))
        return false;
    steps[count++] = *s;
    state = LIST_IDLE;
    return true;
}

static bool set_step(int n)
{
    uint32_t before = hal_trigger_edges();
    if (!setup_apply(&steps[n - 1], forced)) {
        state = LIST_IDLE;
        return err(E_LIST_STOPPED, "at step %d", n);
    }
    at = n;
    hal_put(PIN_TRIG_OUT, true);                    /* the switches have settled: whoever measures may start */
    hal_delay_us(10);
    hal_put(PIN_TRIG_OUT, false);
    uint32_t came = hal_trigger_edges() - before;   /* too soon, and no step of its own. With the pulse: should that come back at TRIG IN, no list runs away */
    edges += came;
    if (list_source == LIST_TRIGGER)
        missed += came;
    return true;
}

bool list_start(bool force)
{
    if (list_running())
        return err(E_CONFLICT, "a list is running");
    if (!count)
        return err(E_CONFLICT, "the list is empty");
    forced = force;
    pass = 1;
    missed = 0;
    edges = hal_trigger_edges();
    if (!set_step(1))
        return false;
    state = LIST_RUN;
    next_us = hal_us() + (uint64_t)(list_interval_s * 1e6);
    return true;
}

void list_stop(void)
{
    if (list_running())
        state = LIST_IDLE;
}

static void step(void)
{
    if (at < count) {
        set_step(at + 1);
    } else if (list_repeat && pass >= list_repeat) {
        state = LIST_DONE;                          /* the last step stays */
    } else {
        pass++;
        set_step(1);
    }
}

bool list_next(void)
{
    if (!list_running())
        return err(E_CONFLICT, "no list is running");
    unsigned before = err_total();
    step();
    return err_total() == before;
}

void list_task(void)
{
    if (!list_running())
        return;
    if (list_source == LIST_TIMER && hal_us() >= next_us) {
        step();
        next_us += (uint64_t)(list_interval_s * 1e6);
        if (hal_us() > next_us)                     /* held up by something long: no burst of steps to catch up */
            next_us = hal_us() + (uint64_t)(list_interval_s * 1e6);
    } else if (list_source == LIST_TRIGGER) {
        uint32_t e = hal_trigger_edges();
        if (e != edges) {
            missed += e - edges - 1;
            edges = e;
            step();
        }
    }
}

void list_where(int *st, int *step_, int *pass_, unsigned *missed_)
{
    *st = state;
    *step_ = at;
    *pass_ = pass;
    *missed_ = missed;
}
