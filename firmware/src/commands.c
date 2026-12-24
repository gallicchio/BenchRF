#include "commands.h"
#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "adc.h"
#include "atten.h"
#include "board.h"
#include "dczero.h"
#include "detector.h"
#include "errors.h"
#include "hal.h"
#include "lists.h"
#include "meter.h"
#include "panel.h"
#include "selftest.h"
#include "setup.h"
#include "source.h"
#include "store.h"
#include "switches.h"
#include "synth.h"
#include "util.h"
#include "version.h"

/* ---- replies. Several queries in a line answer in one line, with ";" between them */

static bool began, answered;            /* in this line; by this command */
static bool cut;                        /* the host has stopped reading: nothing more of this line's reply is sent */
static bool torn;                       /* what it did get of one stands in front of the next reply, which starts on a line of its own */

static void out(const char *s)
{
    if (cut || hal_write(s, strlen(s)))
        return;
    cut = torn = true;
    err(E_TIMEOUT, "the host stopped reading: the rest of the reply is lost");
}

static void put(const char *s)
{
    if (!answered) {
        if (began) {
            out(";");
        } else if (torn) {
            torn = false;
            out("\n");
        }
        answered = began = true;
    }
    out(s);
}

static void item(const char *s, bool first)
{
    if (!first)
        put(",");
    put(s);
}

static void put_int(long v)
{
    char t[24];
    snprintf(t, sizeof t, "%ld", v);
    put(t);
}

static void put_fixed(double v, int decimals)
{
    char t[24];
    put(fmt_fixed(t, v, decimals));
}

/* ---- parameters */

#define MOST 14
typedef struct { int n; char *v[MOST]; char *rest; } args;

static bool bad(const char *what, const char *got) { return err(E_ILLEGAL, "%s, not %s", what, got); }

static bool get_num(const char *s, const char *unit, double lo, double hi, double *v)
{
    char a[32], b[32];
    if (!parse_number(s, unit, v))
        return err(E_DATA_TYPE, "%s is not a number%s%s", s, *unit ? " or one in " : "", unit);
    if (*v < lo || *v > hi)
        return err(E_RANGE, "%s to %s %s", fmt_sig(a, lo, 6), fmt_sig(b, hi, 6), unit);
    return true;
}

static bool get_int(const char *s, int lo, int hi, int *v)
{
    double x;
    *v = lo;
    if (!parse_number(s, "", &x) || x != floor(x))
        return err(E_DATA_TYPE, "%s is not a whole number", s);
    if (x < lo || x > hi)
        return err(E_RANGE, "%d to %d", lo, hi);
    *v = (int)x;
    return true;
}

static bool get_hz(const char *s, double *hz) { return get_num(s, "Hz", BAND_LEAST_HZ, BAND_MOST_HZ, hz); }

static bool get_port(const char *s, int *port)
{
    if (!parse_int(s + (*s == 'B' || *s == 'b'), 1, N_PORT, port))
        return bad("a board port is B1 to B8 or 1 to 8", s);
    return true;
}

static bool get_end(const char *s, int *e)
{
    for (*e = 1; *e < N_ENDS; ++*e)
        if (same_word(s, end_name[*e]) || (*e <= 4 && same_word(s, end_name[*e] + 1)))
            return true;
    return bad("an instrument is I1 to I4, 1 to 4, AUX1 or AUX2", s);
}

static bool get_word(const char *s, const char *const *words, int n, int *k, const char *what)
{
    for (*k = 0; *k < n; ++*k)
        if (same_word(s, words[*k]))
            return true;
    return bad(what, s);
}

static bool get_on(const char *s, bool *on)
{
    static const char *const w[] = {"OFF", "ON", "0", "1"};
    int k;
    if (!get_word(s, w, 4, &k, "ON or OFF"))
        return false;
    *on = k & 1;
    return true;
}

/* FORCE as the last parameter: taken off the list. */
static bool take_force(args *a)
{
    if (!a->n || !same_word(a->v[a->n - 1], "FORCE"))
        return false;
    a->n--;
    return true;
}

static bool need(const args *a, int least, int most)
{
    return a->n < least ? err(E_MISSING, "at least %d", least) : a->n > most ? err(E_TOO_MANY, "%d at the most", most) : true;
}

static bool free_to_change(void)
{
    return !list_running() || err(E_CONFLICT, "a list is running: :LIST:STOP first");
}

/* ---- routes */

/* B3, 3, AUX1, AUX1/B3, EXPA .. R100, NONE */
static bool get_dest(char *s, int *dest, int *via)
{
    char *slash = strchr(s, '/');
    *via = 0;
    if (isdigit((unsigned char)*s))
        return get_port(s, dest);                   /* D_B1 is 1 */
    if (slash) {
        *slash = 0;
        if (!get_port(slash + 1, via))
            return false;
    }
    if (!get_word(s, dest_name, N_DEST, dest, "a destination is B1 to B8, AUX1, AUX2, EXPA, EXPB, SHORT, OPEN, LOAD, R100 or NONE"))
        return false;
    if (*via && *dest != D_AUX1 && *dest != D_AUX2)
        return bad("only AUX1 and AUX2 are reached by way of a port", dest_name[*dest]);
    return true;
}

static bool to_routes(args *a, setup *s)
{
    int named = 0;
    if (a->n < 2 || a->n % 2)
        return err(E_MISSING, "instrument and destination, in pairs");
    for (int k = 0; k < a->n; k += 2) {
        int e, d, via;
        if (!get_end(a->v[k], &e) || !get_dest(a->v[k + 1], &d, &via))
            return false;
        if (named >> e & 1)
            return err(E_CONFLICT, "%s is given twice", end_name[e]);
        named |= 1 << e;
        s->dest[e] = (uint8_t)d;
        s->via[e] = (uint8_t)via;
    }
    for (int e = 1; e < N_ENDS; e++) {              /* to an AUX jack by no port in particular: the first pair that is free */
        if (!(named >> e & 1) || (s->dest[e] != D_AUX1 && s->dest[e] != D_AUX2) || s->via[e])
            continue;
        for (s->via[e] = 1; s->via[e] < N_PORT && !setup_fits(s); s->via[e]++)
            ;                                       /* if none fits, the last one's conflict is what setup_apply() tells */
    }
    return true;
}

static void route(args *a)
{
    bool force = take_force(a);
    setup s = *setup_now();
    if (free_to_change() && to_routes(a, &s))
        setup_apply(&s, force);
}

static void put_dest(const setup *s, int e)
{
    put(dest_name[s->dest[e]]);
    if (s->via[e]) {
        put("/B");
        put_int(s->via[e]);
    }
}

static void put_routes(const setup *s)
{
    for (int e = 1; e < N_ENDS; e++) {
        if (e > 1)
            put(",");
        put_dest(s, e);
    }
}

static void route_q(args *a)
{
    int e;
    if (!a->n)
        put_routes(setup_now());
    else if (get_end(a->v[0], &e))
        put_dest(setup_now(), e);
}

static void route_clear(args *a)
{
    setup s = *setup_now();
    int e;
    if (!free_to_change())
        return;
    if (a->n) {
        if (!get_end(a->v[0], &e))
            return;
        s.dest[e] = s.via[e] = 0;
    } else {
        memset(s.dest, 0, sizeof s.dest);
        memset(s.via, 0, sizeof s.via);
        s.link[0] = s.link[1] = s.meter = s.source = 0;
        s.att_q = ATT_MAX_Q;
    }
    setup_apply(&s, false);
}

/* ---- ports */

static void ports_q(args *a) { (void)a; put_int(N_PORT); }

static void port(args *a)
{
    static const char *const w[] = {"JACK", "SHORT", "OPEN", "LOAD", "R100", "R25", "THRU"};
    static const uint8_t use[] = {U_JACK, U_SHORT, U_OPEN, U_LOAD, U_R100, U_R25, U_THRU};
    bool force = take_force(a);
    setup s = *setup_now();
    int j, k;
    if (!need(a, 2, 2) || !free_to_change() || !get_port(a->v[0], &j)
        || !get_word(a->v[1], w, 7, &k, "JACK, SHORT, OPEN, LOAD, R100, R25 or THRU"))
        return;
    if (use[k] == U_THRU)
        s.end[partner_of[j]] = U_THRU;
    else if (s.end[j] == U_THRU)
        s.end[partner_of[j]] = U_JACK;
    s.end[j] = use[k];
    setup_apply(&s, force);
}

static void port_q(args *a)
{
    int j;
    if (get_port(a->v[0], &j))
        put(use_name[setup_now()->end[j]]);
}

static void board(args *a)
{
    static const char *const w[] = {"TERM", "SHORT", "OPEN", "LOAD"};
    static const uint8_t use[] = {U_OFF, U_SHORT, U_OPEN, U_LOAD};
    setup s = *setup_now();
    int j, k;
    if (!free_to_change() || !get_port(a->v[0], &j) || !get_word(a->v[1], w, 4, &k, "TERM, SHORT, OPEN or LOAD"))
        return;
    s.board[j] = use[k];
    setup_apply(&s, false);
}

static void board_q(args *a)
{
    int j;
    if (get_port(a->v[0], &j))
        put(setup_now()->board[j] ? use_name[setup_now()->board[j]] : "TERM");
}

/* ---- the link */

static bool get_att(const char *t, uint8_t *q)
{
    double db;
    if (!get_num(t, "dB", 0, ATT_MAX_Q / 4.0, &db))
        return false;
    if (db * 4 != floor(db * 4))
        return err(E_ILLEGAL, "the link goes in steps of 0.25 dB");
    *q = (uint8_t)(db * 4);
    return true;
}

static void link_set(args *a)
{
    bool force = take_force(a);
    setup s = *setup_now();
    int p, q;
    if (!need(a, 3, 3) || !free_to_change() || !get_port(a->v[0], &p) || !get_port(a->v[1], &q) || !get_att(a->v[2], &s.att_q))
        return;
    if (p == q) {
        err(E_CONFLICT, "the link's two ends are one port");
        return;
    }
    s.link[0] = (uint8_t)p;
    s.link[1] = (uint8_t)q;
    setup_apply(&s, force);
}

static void link_q(args *a)
{
    const setup *s = setup_now();
    (void)a;
    if (!s->link[0]) {
        put("NONE");
        return;
    }
    put("B");
    put_int(s->link[0]);
    put(",B");
    put_int(s->link[1]);
    put(",");
    put_fixed(s->att_q / 4.0, 2);
}

static void link_att(args *a)
{
    setup s = *setup_now();
    if (!free_to_change())
        return;
    if (!s.link[0])
        err(E_CONFLICT, "there is no link");
    else if (get_att(a->v[0], &s.att_q))
        setup_apply(&s, false);
}

static void link_att_q(args *a) { (void)a; put_fixed(atten_now() / 4.0, 2); }

static void link_clear(args *a)
{
    setup s = *setup_now();
    (void)a;
    s.link[0] = s.link[1] = 0;
    s.att_q = ATT_MAX_Q;
    if (free_to_change())
        setup_apply(&s, false);
}

/* ---- the meter */

static void put_power(float dbm, int range, bool corrected)
{
    put_fixed(dbm, 2);
    put(range == P_UNDER ? ",UNDER" : range == P_OVER ? ",OVER" : corrected ? ",CORR" : ",UNCAL");
}

/* A reading is for the jack, and the correction too: with the port's end at a standard or a THRU the meter hears something else */
static bool power_port(int j)
{
    int end = setup_now()->end[j];
    return end == U_JACK || err(E_CONFLICT, "port %d is at %s: power is read at its JACK", j, use_name[end]);
}

static void measure_power_q(args *a)
{
    int j, range;
    double hz;
    float dbm;
    if (free_to_change() && get_port(a->v[0], &j) && get_hz(a->v[1], &hz) && power_port(j) && meter_visit(j, hz, &dbm, &range))
        put_power(dbm, range, meter_correction[j] != 0);
}

static void meter_power_q(args *a)
{
    double hz = meter_hz;
    float dbm;
    int range;
    if (a->n && !get_hz(a->v[0], &hz))
        return;
    if (hz == 0) {
        err(E_MISSING, "the signal's frequency, here or by :METer:FREQuency");
        return;
    }
    if ((!setup_now()->meter || power_port(setup_now()->meter)) && meter_read(hz, &dbm, &range))
        put_power(dbm, range, meter_correction[setup_now()->meter] != 0);
}

static void meter_port(args *a)
{
    setup s = *setup_now();
    int j = 0;
    if (!free_to_change() || !(same_word(a->v[0], "NONE") || get_port(a->v[0], &j)))
        return;
    s.meter = (uint8_t)j;
    setup_apply(&s, false);
}

static void put_port(int j)
{
    if (!j) {
        put("NONE");
        return;
    }
    put("B");
    put_int(j);
}

static void meter_port_q(args *a) { (void)a; put_port(setup_now()->meter); }

static void meter_freq(args *a)
{
    double hz = 0;
    if (same_word(a->v[0], "UNKNOWN") || get_hz(a->v[0], &hz))
        meter_hz = hz;
}

static void meter_freq_q(args *a)
{
    char t[32];
    (void)a;
    put(meter_hz == 0 ? "UNKNOWN" : fmt_sig(t, meter_hz, 12));
}

static void meter_corr(args *a)
{
    int j;
    double db;
    if (get_port(a->v[0], &j) && get_num(a->v[1], "dB", -30, 30, &db))
        meter_correction[j] = (float)db;
}

static void meter_corr_q(args *a)
{
    int j;
    if (get_port(a->v[0], &j))
        put_fixed(meter_correction[j], 2);
}

/* ---- DC and the limits */

static void voltage_q(args *a)
{
    static const char *const flag[] = {[DC_THERE] = ",DC", [DC_OPEN] = ",OPEN", [DC_OVER] = ",OVER"};
    float v;
    int what;
    for (int k = 1; k <= N_PORT + N_INST; k++) {
        int jack = k <= N_PORT ? jack_of_port[k] : jack_of_end[k - N_PORT];
        if (!same_word(a->v[0], jack_name[jack]))
            continue;
        if (!setup_no_gap())
            return;
        if (!dc_read(jack, 4, &v, &what)) {
            err(E_HARDWARE, "the ADC does not answer");
            return;
        }
        put_fixed(v, 3);
        put(flag[what]);
        return;
    }
    bad("DC is read at B1 to B8 and I1 to I4", a->v[0]);
}

static void zero_c(args *a) { (void)a; dczero_store(); }
static void zero_clear(args *a) { (void)a; dczero_clear(); }

static void zero_q(args *a)
{
    (void)a;
    for (int k = 1; k <= N_PORT + N_INST; k++) {
        if (k > 1)
            put(",");
        put_fixed(dc_zero[k <= N_PORT ? jack_of_port[k] : jack_of_end[k - N_PORT]], 3);
    }
}

static void limit_dc(args *a)
{
    double v;
    if (get_num(a->v[0], "V", 0, 25, &v))
        limit_dc_v = (float)v;
}
static void limit_dc_q(args *a) { (void)a; put_fixed(limit_dc_v, 3); }

static void limit_power(args *a)
{
    double v;
    if (get_num(a->v[0], "dBm", METER_LIMIT_LEAST, METER_MAX_DBM, &v))
        limit_meter_dbm = (float)v;
}
static void limit_power_q(args *a) { (void)a; put_fixed(limit_meter_dbm, 2); }

/* ---- the source */

static void source_freq(args *a)
{
    double hz;
    if (get_num(a->v[0], "Hz", SYNTH_MIN_HZ, SYNTH_MAX_HZ, &hz))
        source_set(hz, source_power());
}
static void source_freq_q(args *a) { char t[32]; (void)a; put(fmt_sig(t, source_hz(), 12)); }

static void source_power_set(args *a)
{
    double dbm;
    if (!get_num(a->v[0], "dBm", SOURCE_DBM(0), SOURCE_DBM(3), &dbm))
        return;
    for (int p = 0; p < 4; p++)
        if (dbm == SOURCE_DBM(p)) {
            source_set(source_hz(), p);
            return;
        }
    err(E_ILLEGAL, "the source gives -4, -1, 2 or 5 dBm");
}
static void source_power_q(args *a) { (void)a; put_int(SOURCE_DBM(source_power())); }

static void source_state_set(args *a)
{
    bool on, force = take_force(a);
    if (need(a, 1, 1) && get_on(a->v[0], &on))
        source_state(on, force);
}
static void source_state_q(args *a) { (void)a; put(synth_is_on() ? "ON" : "OFF"); }

static void source_port(args *a)
{
    bool force = take_force(a);
    setup s = *setup_now();
    int j = 0;
    if (!need(a, 1, 1) || !free_to_change() || !(same_word(a->v[0], "NONE") || get_port(a->v[0], &j)))
        return;
    s.source = (uint8_t)j;
    setup_apply(&s, force);
}
static void source_port_q(args *a) { (void)a; put_port(setup_now()->source); }
static void source_locked_q(args *a) { (void)a; put(synth_locked() ? "TRUE" : "FALSE"); }

static void source_refl_q(args *a)
{
    float dbm;
    int range;
    (void)a;
    if (source_reflectometer(&dbm, &range))
        put_power(dbm, range, false);
}

/* ---- temperature */

static void temp_q(args *a)
{
    float t;
    (void)a;
    if (temp_read(&t))
        put_fixed(t, 3);
    else
        err(E_HARDWARE, "the temperature sensor has no reading");
}
static void temp_stable_q(args *a) { (void)a; put(temp_stable() ? "TRUE" : "FALSE"); }

/* ---- lists */

/* The routes, and whatever else the setup has: ",LINK B2 B3 12.50,PORT B7 SHORT" */
static void put_setup(const setup *s)
{
    char t[40], db[24];
    put_routes(s);
    if (s->link[0]) {
        snprintf(t, sizeof t, ",LINK B%d B%d %s", s->link[0], s->link[1], fmt_fixed(db, s->att_q / 4.0, 2));
        put(t);
    }
    if (s->meter || s->source) {
        snprintf(t, sizeof t, ",%s B%d", s->meter ? "METER" : "SOURCE", s->meter ? s->meter : s->source);
        put(t);
    }
    if (s->meter && s->source) {
        snprintf(t, sizeof t, ",SOURCE B%d", s->source);
        put(t);
    }
    for (int j = 1; j <= N_PORT; j++) {
        if (s->end[j] != U_JACK) {
            snprintf(t, sizeof t, ",PORT B%d %s", j, use_name[s->end[j]]);
            put(t);
        }
        if (s->board[j]) {
            snprintf(t, sizeof t, ",BOARD B%d %s", j, use_name[s->board[j]]);
            put(t);
        }
    }
}

static const char *const list_sources[N_LIST_SOURCE] = {"TIMER", "COMMAND", "TRIGGER"};

static void list_clear_c(args *a) { (void)a; list_clear(); }

static void list_add_c(args *a)
{
    setup s = *setup_now();
    if (a->n) {                                     /* these routes and no others; the ports' ends and standards as they are now */
        memset(s.dest, 0, sizeof s.dest);
        memset(s.via, 0, sizeof s.via);
        s.link[0] = s.link[1] = s.meter = s.source = 0;
        s.att_q = ATT_MAX_Q;
        if (!to_routes(a, &s))
            return;
    }
    list_add(&s);
}

static void list_count_q(args *a) { (void)a; put_int(list_count()); }

static void list_step_q(args *a)
{
    int n;
    if (!list_count())
        err(E_CONFLICT, "the list is empty");
    else if (get_int(a->v[0], 1, list_count(), &n))
        put_setup(list_step(n));
}

static void list_source_c(args *a)
{
    int k;
    if (free_to_change() && get_word(a->v[0], list_sources, N_LIST_SOURCE, &k, "TIMER, COMMAND or TRIGGER"))
        list_source = k;
}
static void list_source_q(args *a) { (void)a; put(list_sources[list_source]); }

static void list_interval(args *a)
{
    double s;
    if (free_to_change() && get_num(a->v[0], "s", LIST_LEAST_S, LIST_MOST_S, &s))
        list_interval_s = s;
}
static void list_interval_q(args *a) { char t[32]; (void)a; put(fmt_sig(t, list_interval_s, 7)); }

static void list_repeat_c(args *a)
{
    int n;
    if (free_to_change() && get_int(a->v[0], 0, 1000000, &n))
        list_repeat = n;
}
static void list_repeat_q(args *a) { (void)a; put_int(list_repeat); }

static void list_start_c(args *a)
{
    bool force = take_force(a);
    if (need(a, 0, 0))
        list_start(force);
}
static void list_stop_c(args *a) { (void)a; list_stop(); }
static void list_next_c(args *a) { (void)a; list_next(); }

static void list_state_q(args *a)
{
    static const char *const w[] = {"IDLE", "RUN", "DONE"};
    int state, step, pass;
    unsigned missed;
    (void)a;
    list_where(&state, &step, &pass, &missed);
    put(w[state]);
    put(",");
    put_int(step);
    put(",");
    put_int(pass);
    put(",");
    put_int((long)missed);
}

/* ---- LEDs */

static const char *const led_modes[N_LED_MODE] = {"ON", "OFF", "DIM"};

static void led(args *a)
{
    int k;
    if (get_word(a->v[0], led_modes, N_LED_MODE, &k, "ON, OFF or DIM"))
        led_mode = k;
}
static void led_q(args *a) { (void)a; put(led_modes[led_mode]); }
static void led_blank_c(args *a) { get_on(a->v[0], &led_blank); }
static void led_blank_q(args *a) { (void)a; put(led_blank ? "ON" : "OFF"); }

/* ---- calibration files: a point is its frequency in GHz, a double, and then real and imaginary parts, floats: S11, or S11, S21,
 * S12, S22 */

static double last_ghz;

static const file *get_file(const char *set, const char *name)
{
    if (!store_present()) {
        err(E_STORAGE, "the calibration flash does not answer");
        return NULL;
    }
    const file *f = store_find(set, name);
    if (!f) {
        err(E_NO_FILE, "%s %s", set, name);
        return NULL;
    }
    if (f->kind != K_S1P && f->kind != K_S2P) {
        err(E_NO_FILE, "%s %s is not a set of coefficients", set, name);
        return NULL;
    }
    return store_check(f) ? f : NULL;
}

static void coeff_list_q(args *a)
{
    bool first = true;
    for (int i = 0; i < store_count(); i++) {
        const file *f = store_file(i);
        if (a->n ? strcmp(f->set, a->v[0]) != 0 : i && !strcmp(f->set, store_file(i - 1)->set))
            continue;
        item(a->n ? f->name : f->set, first);
        first = false;
    }
    if (first)
        put("NONE");
}

/* A file of the user's in one of the board's own sets could take the name of the DC zeros or of the self-test's readings, and
 * replace them without a word: so none is written there. Deleting stays: it is how what was learned is forgotten. */
static void coeff_create(args *a)
{
    if (same_word(a->v[0], SET_BOARD) || same_word(a->v[0], SET_SELFTEST)) {
        err(E_PROTECTED, "%s is the board's own set", a->v[0]);
        return;
    }
    if (store_begin(a->v[0], a->v[1]))
        last_ghz = -1;
}

static bool writing(void)
{
    char set[NAME_MAX_LEN + 1], name[NAME_MAX_LEN + 1];
    int kind;
    unsigned points;
    return store_writing(set, name, &kind, &points) || err(E_CONFLICT, "no file is being written: :COEFFicient:CREATE first");
}

static void coeff_comment(args *a) { if (writing()) store_comment(a->rest); }

static void coeff_add(args *a)
{
    double f, x;
    float y[8];
    uint8_t point[8 + sizeof y];
    char set[NAME_MAX_LEN + 1], name[NAME_MAX_LEN + 1];
    int kind = 0, now = a->n == 3 ? K_S1P : a->n == 9 ? K_S2P : 0;
    unsigned points = 0;
    if (!writing())
        return;
    store_writing(set, name, &kind, &points);
    if (!now) {
        err(E_MISSING, "the frequency in GHz and 2 or 8 numbers");
        return;
    }
    if (points && now != kind) {
        err(E_CONFLICT, "this file's points have %d numbers after the frequency", kind == K_S1P ? 2 : 8);
        return;
    }
    if (!get_num(a->v[0], "", 0, 1000, &f))
        return;
    if (f <= last_ghz) {
        err(E_RANGE, "frequencies must rise");
        return;
    }
    for (int k = 1; k < a->n; k++) {
        if (!get_num(a->v[k], "", -1e6, 1e6, &x))
            return;
        y[k - 1] = (float)x;
    }
    memcpy(point, &f, 8);
    memcpy(point + 8, y, (size_t)(a->n - 1) * 4);
    store_kind(now);
    if (store_data(point, 8 + (size_t)(a->n - 1) * 4, 1))
        last_ghz = f;
}

static void coeff_finish(args *a) { (void)a; if (writing()) store_finish(); }
static void coeff_abort(args *a) { (void)a; store_abort(); }
static void coeff_delete(args *a)
{
    if (store_delete(a->v[0], a->v[1]))
        dczero_load();                              /* it may have been that file: BOARD,DCZERO */
}
static void coeff_free_q(args *a) { (void)a; put_int((long)store_free()); }

static void coeff_number_q(args *a)
{
    const file *f = get_file(a->v[0], a->v[1]);
    if (f)
        put_int((long)f->points);
}

static int numbers(const file *f) { return f->kind == K_S1P ? 2 : 8; }

static void read_point(const file *f, uint32_t i, double *ghz, float y[8])
{
    uint8_t p[40];
    size_t n = 8 + 4 * (size_t)numbers(f);
    store_read(f, f->comment_len + (uint32_t)(i * n), p, n);
    memcpy(ghz, p, 8);
    memcpy(y, p + 8, n - 8);
}

static void coeff_get_q(args *a)
{
    const file *f = get_file(a->v[0], a->v[1]);
    int i;
    double ghz;
    float y[8];
    char t[32];
    if (!f || !get_int(a->v[2], 0, (int)f->points - 1, &i))
        return;
    read_point(f, (uint32_t)i, &ghz, y);
    put(fmt_sig(t, ghz, 12));
    for (int k = 0; k < numbers(f); k++)
        item(fmt_float(t, y[k]), false);
}

/* A Touchstone file, twice: once to know its length, once to send it. */
static size_t line_out(bool send, const char *s)
{
    if (send)
        put(s);                                     /* does nothing once the host has stopped reading */
    return strlen(s);
}

static size_t touchstone(const file *f, bool send)
{
    char text[COMMENT_MAX_LEN + 1], t[32];
    size_t n = 0;
    uint32_t at = 0;
    for (int k = 0; k < f->comments; k++) {
        uint32_t most = f->comment_len - at;
        store_read(f, at, text, most < sizeof text ? most : sizeof text);
        text[COMMENT_MAX_LEN] = 0;
        n += line_out(send, "! ") + line_out(send, text) + line_out(send, "\n");
        at += (uint32_t)strlen(text) + 1;
    }
    n += line_out(send, "# GHz S RI R 50\n");
    for (uint32_t i = 0; i < f->points && !(send && cut); i++) {
        double ghz;
        float y[8];
        read_point(f, i, &ghz, y);
        n += line_out(send, fmt_sig(t, ghz, 12));
        for (int k = 0; k < numbers(f); k++)
            n += line_out(send, " ") + line_out(send, fmt_float(t, y[k]));
        n += line_out(send, "\n");
        board_poll();
    }
    return n;
}

static void coeff_touchstone_q(args *a)
{
    const file *f = get_file(a->v[0], a->v[1]);
    char t[24], h[28];
    if (!f)
        return;
    snprintf(t, sizeof t, "%lu", (unsigned long)touchstone(f, false));
    snprintf(h, sizeof h, "#%u%s", (unsigned)strlen(t), t);
    put(h);
    touchstone(f, true);
}

static void factory_enable(args *a)
{
    if (strcmp(a->v[0], "I_AM_SURE"))
        bad("I_AM_SURE", a->v[0]);
    else
        store_factory_unlock();
}

/* ---- the self-test */

static bool tested(void) { return selftest_done() || err(E_STALE, "no self-test since power-up: *TST? first"); }

static void tst_q(args *a)
{
    (void)a;
    if (!free_to_change())
        return;
    put_int(selftest_run());
}

static void selftest_learn_c(args *a)
{
    bool force = take_force(a);
    if (need(a, 0, 0) && free_to_change())
        selftest_learn(force);
}

static void selftest_reference_q(args *a) { (void)a; put(selftest_learned() ? "LEARNED" : "COMPUTED"); }

/* How this board differs from the computed one: the lines' delay and the loss as factors, ns a switch; how many reflections agree */
static void selftest_fit_q(args *a)
{
    const board_fit *b = &selftest_fit;
    (void)a;
    if (!tested())
        return;
    if (!b->of) {
        err(E_STALE, "the last self-test came to no reflections: :SELFtest:FAILures?");
        return;
    }
    put_fixed(b->delay, 3);
    put(",");
    put_fixed(b->loss, 2);
    put(",");
    put_fixed(b->switch_ns, 3);
    put(",");
    put_int(b->used);
    put(",");
    put_int(b->of);
}

static void selftest_summary_q(args *a)
{
    int n[N_RESULT] = {0}, others = 0;
    (void)a;
    if (!tested())
        return;
    for (int s = 0; s < N_SWITCH; s++)
        for (int rf = 1; rf <= 8; rf++)
            n[selftest_result[s][rf]]++;
    for (int p = 0; p < N_PART; p++)
        others += selftest_part[p] != R_PASS;
    for (int i = 0; i < ST_STEPS; i++)
        others += selftest_unclear(i);
    put(n[R_FAIL] + n[R_SUSPECT] + others ? "FAIL" : "PASS");
    static const uint8_t order[] = {R_PASS, R_FAIL, R_SUSPECT, R_UNTESTED, R_UNREACHABLE};
    for (unsigned k = 0; k < sizeof order; k++) {
        put(",");
        put_int(n[order[k]]);
    }
}

/* Every throw with one of two results, as "P3 SHORT". */
static void put_throws(int r1, int r2, bool *first)
{
    char t[24];
    for (int s = 0; s < N_SWITCH; s++) {
        if (r1 == R_FAIL && selftest_still(s)) {
            snprintf(t, sizeof t, "%s STILL%s", switch_name[s], selftest_still(s) == R_SUSPECT ? "?" : "");
            item(t, *first);
            *first = false;
            continue;
        }
        for (int rf = 1; rf <= 8; rf++) {
            int r = selftest_result[s][rf];
            if (r != r1 && r != r2)
                continue;
            snprintf(t, sizeof t, "%s %s%s", switch_name[s], use_name[throw_use[s][rf]], r == R_SUSPECT ? "?" : "");
            item(t, *first);
            *first = false;
        }
    }
}

static void selftest_failures_q(args *a)
{
    bool first = true;
    (void)a;
    if (!tested())
        return;
    for (int p = 0; p < N_PART; p++)
        if (selftest_part[p] == R_FAIL) {
            item(part_name[p], first);
            first = false;
        }
    put_throws(R_FAIL, R_SUSPECT, &first);
    for (int i = 0; i < ST_STEPS; i++)
        if (selftest_unclear(i)) {
            char t[16];
            snprintf(t, sizeof t, "STEP %d", i);
            item(t, first);
            first = false;
        }
    if (first)
        put("NONE");
}

static void selftest_untested_q(args *a)
{
    bool first = true;
    (void)a;
    if (!tested())
        return;
    put_throws(R_UNTESTED, R_UNTESTED, &first);
    if (first)
        put("NONE");
}

static void selftest_unreachable_q(args *a)
{
    bool first = true;
    char t[24];
    (void)a;
    for (int s = 0; s < N_SWITCH; s++)
        for (int rf = 1; rf <= 8; rf++)
            if (!st_reach[s][rf]) {
                snprintf(t, sizeof t, "%s %s", switch_name[s], use_name[throw_use[s][rf]]);
                item(t, first);
                first = false;
            }
}

static void selftest_result_q(args *a)
{
    int s;
    if (!tested() || !get_word(a->v[0], switch_name, N_SWITCH, &s, "a switch is P1 to P8, E1 to E8, T1 to T4, X1 to X4, M1 or M4"))
        return;
    for (int rf = 1; rf <= 8; rf++) {
        item(use_name[throw_use[s][rf]], rf == 1);
        put(" ");
        put(result_name[selftest_result[s][rf]]);
    }
}

/* ---- the system */

static void idn_q(args *a) { (void)a; put(FW_MAKER "," FW_MODEL ","); put(hal_serial()); put("," FW_VERSION); }
static void rst(args *a) { (void)a; board_reset(); }
static void cls(args *a) { (void)a; err_clear(); }
static void opc_q(args *a) { (void)a; put("1"); }
static void firmware_q(args *a) { (void)a; put(FW_VERSION); }
static void error_q(args *a) { char t[160]; (void)a; err_next(t, sizeof t); put(t); }
static void error_count_q(args *a) { (void)a; put_int((long)err_count()); }

static void bootloader(args *a)
{
    (void)a;
    board_park();
    hal_bootloader();
}

static void rails_q(args *a)
{
    float usb, syn;
    (void)a;
    if (!setup_no_gap())
        return;
    if (!adc_read(ADC_RAIL_USB, 0, 8, &usb) || !adc_read(ADC_RAIL_SYN, 0, 8, &syn)) {
        err(E_HARDWARE, "the ADC does not answer");
        return;
    }
    put_fixed(usb, 2);
    put(",");
    put_fixed(syn, 2);
}

static void switches_q(args *a)
{
    char t[24];
    (void)a;
    if (!setup_verify())
        return;
    for (int s = 0; s < N_SWITCH; s++) {
        snprintf(t, sizeof t, "%s %s", switch_name[s], use_name[throw_use[s][switches_now()[s]]]);
        item(t, s == 0);
    }
}

static void lst_q(args *a);

/* ---- the table: capitals are the short form; least and most parameters, or RAW for the rest of the line as it is */

#define RAW 255
typedef struct { const char *name; void (*run)(args *a); uint8_t least, most; } command;

static const command commands[] = {
    {"*IDN?", idn_q, 0, 0},
    {"*RST", rst, 0, 0},
    {"*TST?", tst_q, 0, 0},
    {"*CLS", cls, 0, 0},
    {"*OPC?", opc_q, 0, 0},
    {"*LST?", lst_q, 0, 0},
    {"*TRG", list_next_c, 0, 0},
    {":SYSTem:ERRor?", error_q, 0, 0},
    {":SYSTem:ERRor:COUNt?", error_count_q, 0, 0},
    {":SYSTem:SWITches?", switches_q, 0, 0},
    {":SYSTem:VOLTage?", rails_q, 0, 0},
    {":FIRMWARE?", firmware_q, 0, 0},
    {":BOOTloader", bootloader, 0, 0},
    {":ROUTe", route, 2, 13},
    {":ROUTe?", route_q, 0, 1},
    {":ROUTe:CLEar", route_clear, 0, 1},
    {":PORTS?", ports_q, 0, 0},
    {":PORT", port, 2, 3},
    {":PORT?", port_q, 1, 1},
    {":BOARd", board, 2, 2},
    {":BOARd?", board_q, 1, 1},
    {":LINK", link_set, 3, 4},
    {":LINK?", link_q, 0, 0},
    {":LINK:ATTenuation", link_att, 1, 1},
    {":LINK:ATTenuation?", link_att_q, 0, 0},
    {":LINK:CLEar", link_clear, 0, 0},
    {":MEASure:POWer?", measure_power_q, 2, 2},
    {":MEASure:VOLTage?", voltage_q, 1, 1},
    {":MEASure:VOLTage:ZERO", zero_c, 0, 0},
    {":MEASure:VOLTage:ZERO?", zero_q, 0, 0},
    {":MEASure:VOLTage:ZERO:CLEar", zero_clear, 0, 0},
    {":METer:PORT", meter_port, 1, 1},
    {":METer:PORT?", meter_port_q, 0, 0},
    {":METer:FREQuency", meter_freq, 1, 1},
    {":METer:FREQuency?", meter_freq_q, 0, 0},
    {":METer:POWer?", meter_power_q, 0, 1},
    {":METer:CORRection", meter_corr, 2, 2},
    {":METer:CORRection?", meter_corr_q, 1, 1},
    {":LIMit:DC", limit_dc, 1, 1},
    {":LIMit:DC?", limit_dc_q, 0, 0},
    {":LIMit:POWer", limit_power, 1, 1},
    {":LIMit:POWer?", limit_power_q, 0, 0},
    {":SOURce:FREQuency", source_freq, 1, 1},
    {":SOURce:FREQuency?", source_freq_q, 0, 0},
    {":SOURce:POWer", source_power_set, 1, 1},
    {":SOURce:POWer?", source_power_q, 0, 0},
    {":SOURce:STATe", source_state_set, 1, 2},
    {":SOURce:STATe?", source_state_q, 0, 0},
    {":SOURce:PORT", source_port, 1, 2},
    {":SOURce:PORT?", source_port_q, 0, 0},
    {":SOURce:LOCKed?", source_locked_q, 0, 0},
    {":SOURce:REFLectometer?", source_refl_q, 0, 0},
    {":TEMPerature?", temp_q, 0, 0},
    {":TEMPerature:STABLE?", temp_stable_q, 0, 0},
    {":LIST:CLEar", list_clear_c, 0, 0},
    {":LIST:ADD", list_add_c, 0, 12},
    {":LIST:COUNt?", list_count_q, 0, 0},
    {":LIST:STEP?", list_step_q, 1, 1},
    {":LIST:SOURce", list_source_c, 1, 1},
    {":LIST:SOURce?", list_source_q, 0, 0},
    {":LIST:INTerval", list_interval, 1, 1},
    {":LIST:INTerval?", list_interval_q, 0, 0},
    {":LIST:REPeat", list_repeat_c, 1, 1},
    {":LIST:REPeat?", list_repeat_q, 0, 0},
    {":LIST:STARt", list_start_c, 0, 1},
    {":LIST:STOP", list_stop_c, 0, 0},
    {":LIST:NEXT", list_next_c, 0, 0},
    {":LIST:STATe?", list_state_q, 0, 0},
    {":LED", led, 1, 1},
    {":LED?", led_q, 0, 0},
    {":LED:BLANk", led_blank_c, 1, 1},
    {":LED:BLANk?", led_blank_q, 0, 0},
    {":COEFFicient:LIST?", coeff_list_q, 0, 1},
    {":COEFFicient:CREATE", coeff_create, 2, 2},
    {":COEFFicient:ADD_COMMENT", coeff_comment, 1, RAW},
    {":COEFFicient:ADD", coeff_add, 3, 9},
    {":COEFFicient:FINish", coeff_finish, 0, 0},
    {":COEFFicient:ABORt", coeff_abort, 0, 0},
    {":COEFFicient:DELete", coeff_delete, 2, 2},
    {":COEFFicient:NUMber?", coeff_number_q, 2, 2},
    {":COEFFicient:GET?", coeff_get_q, 3, 3},
    {":COEFFicient:TOUCHstone?", coeff_touchstone_q, 2, 2},
    {":COEFFicient:FREE?", coeff_free_q, 0, 0},
    {":FACTory:ENABLEWRITE", factory_enable, 1, 1},
    {":SELFtest:SUMMary?", selftest_summary_q, 0, 0},
    {":SELFtest:FAILures?", selftest_failures_q, 0, 0},
    {":SELFtest:RESult?", selftest_result_q, 1, 1},
    {":SELFtest:UNTESTED?", selftest_untested_q, 0, 0},
    {":SELFtest:UNREACHable?", selftest_unreachable_q, 0, 0},
    {":SELFtest:FIT?", selftest_fit_q, 0, 0},
    {":SELFtest:LEARn", selftest_learn_c, 0, 1},
    {":SELFtest:REFerence?", selftest_reference_q, 0, 0},
};
#define N_COMMAND (sizeof commands / sizeof *commands)

static void lst_q(args *a)
{
    (void)a;
    for (size_t i = 0; i < N_COMMAND; i++)
        item(commands[i].name, i == 0);
}

/* ---- reading a line */

/* One word of a header against one of a name: whole, or its capitals. */
static bool word_fits(const char *name, size_t n, const char *in, size_t len)
{
    size_t caps = 0;
    while (caps < n && !islower((unsigned char)name[caps]))
        caps++;
    if (len != n && len != caps)
        return false;
    for (size_t k = 0; k < len; k++)
        if (toupper((unsigned char)name[k]) != toupper((unsigned char)in[k]))
            return false;
    return true;
}

static bool fits(const char *name, const char *in)
{
    if (*name == ':' && *in != ':' && *in != '*')   /* the first colon may be left out */
        name++;
    for (;;) {
        size_t n = strcspn(name, ":?"), k = strcspn(in, ":?");
        if (!word_fits(name, n, in, k) || name[n] != in[k])
            return false;
        name += n;
        in += k;
        if (*name == ':')
            name++, in++;
        else
            return !name[*name == '?'] && !in[*in == '?'];
    }
}

static const command *find(const char *header)
{
    for (size_t i = 0; i < N_COMMAND; i++)
        if (fits(commands[i].name, header))
            return &commands[i];
    return NULL;
}

/* One command, taken apart in place. False if it has failed. */
static bool run_one(char *s)
{
    args a = {.n = 0};
    unsigned before = err_total();
    char *p = s + strcspn(s, " \t");
    if (*p)
        *p++ = 0;
    p += strspn(p, " \t");
    a.rest = p;
    const command *c = find(s);
    if (!c)
        return err(E_UNDEFINED, "%s", s);
    if (c->most == RAW) {
        if (!*p)
            return err(E_MISSING, "%s", c->name);
    } else {
        while (*p) {                                /* commas, blanks, or both, between parameters */
            if (a.n == MOST)
                return err(E_TOO_MANY, "%s", c->name);
            if (*p == ',')
                return err(E_SYNTAX, "a parameter of %s is empty", c->name);
            a.v[a.n++] = p;
            p += strcspn(p, ", \t");
            char *gap = p;
            p += strspn(p, " \t");
            if (*p == ',') {
                p++;
                p += strspn(p, " \t");
                if (!*p)
                    return err(E_SYNTAX, "a parameter of %s is empty", c->name);
            }
            *gap = 0;
        }
        if (a.n < c->least)
            return err(E_MISSING, "%s takes %d", c->name, c->least);
        if (a.n > c->most)
            return err(E_TOO_MANY, "%s takes %d at the most", c->name, c->most);
    }
    answered = false;
    c->run(&a);
    return err_total() == before;
}

void commands_run(char *line)
{
    began = cut = false;
    while (line) {
        line += strspn(line, " \t;");
        if (!*line)
            break;
        char *next = strchr(line, ';'), *end = line + strcspn(line, " \t;");
        char was = *end;
        *end = 0;
        const command *c = find(line);
        *end = was;
        if (c && c->most == RAW)                    /* a comment may have semicolons */
            next = NULL;
        if (next)
            *next++ = 0;
        if (!run_one(line))
            break;                                  /* what follows a command that failed is not done */
        line = next;
    }
    if (began)
        out("\n");
}

void commands_char(char c)
{
    static char line[512];
    static unsigned n;
    static bool too_long;
    if (c != '\n' && c != '\r') {
        if (n < sizeof line - 1)
            line[n++] = c;
        else
            too_long = true;
        return;
    }
    line[n] = 0;
    n = 0;
    if (too_long)
        err(E_OVERRUN, "%d characters at the most: the line was not done", (int)sizeof line - 1);
    else
        commands_run(line);
    too_long = false;
}
