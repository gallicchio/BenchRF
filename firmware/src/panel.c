#include "panel.h"
#include <string.h>
#include "board_pins.h"
#include "board_tables.h"
#include "errors.h"
#include "hal.h"
#include "lists.h"
#include "setup.h"
#include "switches.h"

int led_mode;
bool led_blank;

static int chosen;                  /* the port the buttons are at; 0: none yet */
static uint64_t chosen_until;       /* its LED blinks until then */

/* What each user of a port is shown as, 0xRRGGBB, at full scale: instruments 1 to 4, AUX1, AUX2, link, meter, source */
static const uint32_t colour[10] = {0x000000, 0xff0000, 0x00ff00, 0x0000ff, 0xffb000, 0xff0060, 0xff4000, 0xa0a0a0, 0x00c0c0, 0x8000ff};

void panel_reset(void)
{
    led_mode = LED_ON;
    led_blank = false;
    chosen = 0;
    chosen_until = 0;
}

void panel_init(void)
{
    hal_pin_in(PIN_BTN_PORT, PULL_UP);
    hal_pin_in(PIN_BTN_STATE, PULL_UP);
    panel_reset();
}

static uint32_t jack_colour(const setup *s, int jack)
{
    for (int port = 1; port <= N_PORT; port++) {
        if (jack != jack_of_port[port])
            continue;
        if (port == chosen && hal_us() < chosen_until && hal_us() / 250000 % 2)
            return 0xffffff;
        return colour[setup_user(s, port)];
    }
    if (jack == J_STATUS)
        return switches_fault() ? 0xff0000 : err_count() ? 0xff8000 : 0x00ff00;
    for (int e = 1; e < N_ENDS; e++) {
        int d = s->dest[e];
        const uint8_t *x = jack_of_exp[trunk_of(e)];
        if (d && (jack == jack_of_end[e] || (d == D_AUX1 && jack == jack_of_end[INST_AUX1]) || (d == D_AUX2 && jack == jack_of_end[INST_AUX2])
                  || (d == D_EXPA && jack == x[0]) || (d == D_EXPB && jack == x[1])))
            return colour[e];
    }
    return 0;
}

static void leds_task(void)
{
    static uint32_t sent[N_LED];
    static uint64_t next;
    static bool once;
    uint32_t want[N_LED];
    if (hal_us() < next)
        return;
    next = hal_us() + 20000;
    const setup *s = setup_now();
    int level = led_mode == LED_OFF || (led_blank && setup_connected(s)) ? 0 : led_mode == LED_DIM ? 3 : 24;
    for (int i = 0; i < N_LED; i++) {
        uint32_t c = jack_colour(s, led_order[i]);
        want[i] = ((c >> 8 & 255) * (unsigned)level / 255) << 16 | ((c >> 16 & 255) * (unsigned)level / 255) << 8
                  | (c & 255) * (unsigned)level / 255;
    }
    if (once && !memcmp(want, sent, sizeof want))
        return;                                     /* nothing is sent while nothing changes: the wire is quiet */
    hal_leds(want, N_LED);
    memcpy(sent, want, sizeof sent);
    once = true;
}

/* A press, once, 20 ms after the contacts have come to rest. */
static bool pressed(int which, unsigned pin)
{
    static bool down[2], last[2];
    static uint64_t since[2];
    bool d = !hal_get(pin);
    if (d != last[which]) {
        last[which] = d;
        since[which] = hal_us();
    }
    if (d == down[which] || hal_us() - since[which] < 20000)
        return false;
    down[which] = d;
    return d;
}

/* The chosen port's next state: nothing, instrument 1, 2, 3, 4, and round again, passing over what is refused. A button never
 * forces, and never takes an instrument away from another port. */
static void next_state(void)
{
    const setup *s = setup_now();
    int user = setup_user(s, chosen);
    if (user > 4)                                   /* the link, the meter and the source belong to whoever set them */
        return;
    for (int e = user + 1; e <= 5; e++) {
        setup n = *s;
        if (user)
            n.dest[user] = D_NONE;
        if (e == 5) {
            setup_apply(&n, false);
            return;
        }
        if (n.dest[e] || !port_dc_ok(chosen, false, &(float){0}))
            continue;
        n.dest[e] = (uint8_t)(D_B1 + chosen - 1);
        if (setup_fits(&n) && setup_apply(&n, false))
            return;
    }
}

static void buttons_task(void)
{
    bool port = pressed(0, PIN_BTN_PORT), state = pressed(1, PIN_BTN_STATE);
    if (!(port || state) || list_running())
        return;
    if (port || !chosen)
        chosen = chosen % N_PORT + 1;
    else
        next_state();
    chosen_until = hal_us() + 5000000;
}

void panel_task(void)
{
    buttons_task();
    leds_task();
}
