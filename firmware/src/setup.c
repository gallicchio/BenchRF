#include "setup.h"
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "adc.h"
#include "atten.h"
#include "errors.h"
#include "meter.h"
#include "switches.h"
#include "util.h"
#include "watch.h"

const char *const dest_name[N_DEST] = {"NONE", "B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8", "AUX1", "AUX2",
                                       "EXPA", "EXPB", "SHORT", "OPEN", "LOAD", "R100"};
const char *const end_name[N_ENDS] = {"", "I1", "I2", "I3", "I4", "AUX1", "AUX2"};

float limit_dc_v, limit_meter_dbm;

static setup now;
const setup *setup_now(void) { return &now; }

void setup_default(setup *s)
{
    memset(s, 0, sizeof *s);
    for (int j = 1; j <= N_PORT; j++)
        s->end[j] = U_JACK;
    s->att_q = ATT_MAX_Q;
}

int trunk_of(int end) { return end == INST_AUX1 ? 1 : end == INST_AUX2 ? 4 : end; }

/* ---- which throw every switch needs: each part of the setup claims its switches, and a second claim to one is a conflict */

typedef struct { uint8_t *sw; const char *by[N_SWITCH]; bool ok; } claims;

static bool quiet;                                  /* only asking: no error is queued */
#define conflict(...) (quiet ? false : err(E_CONFLICT, __VA_ARGS__))

static int throw_for(int sw, int use)
{
    for (int rf = 1; rf <= 8; rf++)
        if (throw_use[sw][rf] == use)
            return rf;
    return 0;                                       /* the tables' generator has checked every one that is asked for */
}

static void claim(claims *c, int sw, int rf, const char *who)
{
    if (!c->ok)
        return;
    if (c->by[sw] && c->sw[sw] != rf) {
        c->ok = conflict("%s and %s both need switch %s", c->by[sw], who, switch_name[sw]);
        return;
    }
    c->by[sw] = who;
    c->sw[sw] = (uint8_t)rf;
}

/* The trunk is one user's alone, even if a second one asks for the same throws. The claims are made in the order of setup_compile(), not
 * in the order in which the user asked: so the words name the two and do not say which was there first. */
static void claim_trunk(claims *c, int trunk, const char *who, int mode)
{
    int t = sw_T[trunk], m = sw_M[trunk];
    if (c->ok && c->by[t])
        c->ok = conflict("%s and %s both need trunk %d", c->by[t], who, trunk);
    if (m != SW_NONE)
        claim(c, m, throw_for(m, mode), who);
}

static void claim_port(claims *c, int trunk, int port, const char *who)
{
    const trunk_path *p = &trunk_to_port[trunk][port];
    if (c->ok && c->by[sw_P[port]])
        c->ok = conflict("%s and %s both need port %d", c->by[sw_P[port]], who, port);
    for (int k = 0; k < p->n; k++)
        claim(c, p->at[k].sw, p->at[k].rf, who);
}

static void claim_end(claims *c, const setup *s, int port, const char *who)
{
    if (s->end[port] == U_JACK)                     /* otherwise it has been claimed already, below */
        claim(c, sw_E[port], throw_for(sw_E[port], U_JACK), who);
}

bool setup_compile(const setup *s, uint8_t sw[N_SWITCH])
{
    static const char *const port_name[9] = {"", "port 1's end", "port 2's end", "port 3's end", "port 4's end",
                                             "port 5's end", "port 6's end", "port 7's end", "port 8's end"};
    static const char *const board_name[9] = {"", "port 1's standard", "port 2's standard", "port 3's standard", "port 4's standard",
                                              "port 5's standard", "port 6's standard", "port 7's standard", "port 8's standard"};
    claims c = {.sw = sw, .ok = true};
    memset(sw, 0, N_SWITCH);
    for (int j = 1; j <= N_PORT; j++)
        if (s->end[j] != U_JACK) {
            claim(&c, sw_E[j], throw_for(sw_E[j], s->end[j]), port_name[j]);
            if (s->end[j] == U_THRU)
                claim(&c, sw_E[partner_of[j]], throw_for(sw_E[partner_of[j]], U_THRU), port_name[j]);
        }
    for (int j = 1; j <= N_PORT; j++)
        if (s->board[j]) {
            claim(&c, sw_P[j], throw_for(sw_P[j], s->board[j]), board_name[j]);
            claim(&c, sw_E[j], throw_for(sw_E[j], U_JACK), board_name[j]);
        }
    for (int e = 1; e < N_ENDS; e++) {
        int d = s->dest[e], t = trunk_of(e);
        if (!d)
            continue;
        claim_trunk(&c, t, end_name[e], e >= INST_AUX1 ? U_AUX : U_JACK);
        if (d <= D_B8) {
            claim_port(&c, t, d, end_name[e]);
            claim_end(&c, s, d, end_name[e]);
        } else if (d == D_AUX1 || d == D_AUX2) {    /* in by one port of a pair, through their thru, out by the other's trunk */
            int p = s->via[e], q = partner_of[p], t2 = d == D_AUX1 ? 1 : 4;
            if (t2 == t)
                return conflict("%s and %s are throws of one switch", end_name[e], dest_name[d]);
            claim_port(&c, t, p, end_name[e]);
            claim(&c, sw_E[p], throw_for(sw_E[p], U_THRU), end_name[e]);
            claim(&c, sw_E[q], throw_for(sw_E[q], U_THRU), end_name[e]);
            claim_trunk(&c, t2, end_name[e], U_AUX);
            claim_port(&c, t2, q, end_name[e]);
        } else {
            static const uint8_t use[N_DEST] = {[D_EXPA] = U_EXPA, [D_EXPB] = U_EXPB, [D_SHORT] = U_SHORT, [D_OPEN] = U_OPEN,
                                                [D_LOAD] = U_LOAD, [D_R100] = U_R100};
            claim(&c, sw_T[t], throw_for(sw_T[t], U_X), end_name[e]);
            claim(&c, sw_X[t], throw_for(sw_X[t], use[d]), end_name[e]);
        }
    }
    if (s->link[0]) {
        claim_trunk(&c, 1, "the link", U_LINK);
        claim_trunk(&c, 4, "the link", U_LINK);
        claim_port(&c, 1, s->link[0], "the link");
        claim_port(&c, 4, s->link[1], "the link");
        claim_end(&c, s, s->link[0], "the link");
        claim_end(&c, s, s->link[1], "the link");
    }
    if (s->meter) {
        claim_trunk(&c, 1, "the meter", U_METER);
        claim_port(&c, 1, s->meter, "the meter");
        claim_end(&c, s, s->meter, "the meter");
    }
    if (s->source) {
        claim_trunk(&c, 4, "the source", U_SOURCE);
        claim_port(&c, 4, s->source, "the source");
        claim_end(&c, s, s->source, "the source");
    }
    /* I2 and I3 come in at their trunk switch's common pin, which nothing terminates when all its throws are off (I1, I4 and
     * every other jack come in at a throw, and the switch terminates those). An idle one is parked on its load. */
    for (int t = 2; t <= 3; t++)
        if (!sw[sw_T[t]] && !sw[sw_X[t]]) {
            sw[sw_T[t]] = throw_for(sw_T[t], U_X);
            sw[sw_X[t]] = throw_for(sw_X[t], U_LOAD);
        }
    return c.ok;
}

bool setup_fits(const setup *s)
{
    uint8_t sw[N_SWITCH];
    quiet = true;
    bool ok = setup_compile(s, sw);
    quiet = false;
    return ok;
}

/* ---- making it so */

int setup_user(const setup *s, int port)
{
    for (int e = 1; e < N_ENDS; e++) {
        int d = s->dest[e];
        if (d == port || ((d == D_AUX1 || d == D_AUX2) && (s->via[e] == port || partner_of[s->via[e]] == port)))
            return e;
    }
    return s->link[0] && (s->link[0] == port || s->link[1] == port) ? 7 : s->meter == port ? 8 : s->source == port ? 9 : 0;
}

bool setup_connected(const setup *s)
{
    for (int e = 1; e < N_ENDS; e++)
        if (s->dest[e])
            return true;
    return s->link[0] || s->meter || s->source;
}

bool port_dc_ok(int port, bool say, float *level)
{
    float v;
    int what;
    char t[24];
    if (!dc_read(jack_of_port[port], 4, &v, &what))
        return say ? err(E_HARDWARE, "the DC at port %d cannot be read; FORCE connects without", port) : false;
    *level = dc_level(v, what);
    if (what == DC_OPEN || (what == DC_THERE && fabsf(v) <= limit_dc_v))
        return true;
    if (say && !setup_no_gap())
        return false;
    return say ? err(E_DC, "port %d is at %s V; FORCE connects anyway", port, fmt_fixed(t, v, 2)) : false;
}

/* Where the source comes out of the board: at the jack of its port (the port's number); through a THRU at whoever is at the partner port (a
 * number for each); or nowhere, 0: at a standard, at a THRU that ends terminated or at the meter. */
static int source_end(const setup *s)
{
    int j = s->source, u;
    if (!j || s->end[j] == U_JACK)
        return j;
    if (s->end[j] != U_THRU)
        return 0;
    u = setup_user(s, partner_of[j]);
    return u == 7 ? 100 + 10 * s->link[0] + s->link[1] : u && u != 8 ? 20 + u : 0;
}

/* What two setups have in common: every user whose way is the same in both, and no one else. */
static void common(const setup *a, const setup *b, setup *s)
{
    setup_default(s);
    for (int j = 1; j <= N_PORT; j++) {
        s->end[j] = a->end[j] == b->end[j] ? a->end[j] : U_JACK;        /* those that differ have no user in here */
        s->board[j] = a->board[j] == b->board[j] ? a->board[j] : 0;
    }
    for (int e = 1; e < N_ENDS; e++) {
        int d = a->dest[e];
        if (d == b->dest[e] && a->via[e] == b->via[e] && (d > D_B8 || a->end[d] == b->end[d])) {
            s->dest[e] = a->dest[e];
            s->via[e] = a->via[e];
        }
    }
    int p = a->link[0], q = a->link[1];
    if (p == b->link[0] && q == b->link[1] && a->end[p] == b->end[p] && a->end[q] == b->end[q]) {
        s->link[0] = a->link[0];
        s->link[1] = a->link[1];
        s->att_q = a->att_q > b->att_q ? a->att_q : b->att_q;
    }
}

/* The meter at a port's jack for a moment, before the source goes there. What is connected now stays so if it can; what is in the meter's way goes for that
 * moment, unless it is to stay: then it cannot be done. Nothing of the new setup is connected for it. */
static int listen(const setup *s, int port, float *dbm)
{
    setup l = now;
    int q = partner_of[port];
    if (l.end[port] == U_THRU && setup_user(&l, q))
        common(&now, s, &l);                        /* the partner's user would come to its own jack */
    for (int go = 0;; go++) {
        l.source = 0;
        l.meter = (uint8_t)port;
        if (l.end[port] == U_THRU)
            l.end[q] = U_JACK;
        l.end[port] = U_JACK;
        l.board[port] = 0;
        if (go || setup_fits(&l))
            return meter_listen(&l, dbm);
        common(&now, s, &l);
    }
}

/* A board that transmits into the source's chip can destroy it: what cannot be heard is not taken for silence. */
static bool source_rf_ok(const setup *s)
{
    float dbm;
    char t[24];
    int port = source_end(s);
    if (port > N_PORT)
        return err(E_RF, "the source at port %d goes on through the THRU to what is at port %d; FORCE connects anyway", s->source, partner_of[s->source]);
    switch (listen(s, port, &dbm)) {
    case RF_NOT_FREE:
        return err(E_RF, "the meter cannot listen at port %d while its place is in use; FORCE connects the source unheard", port);
    case RF_HEARD:
        return err(E_RF, "about %s dBm comes in at port %d; FORCE connects the source anyway", fmt_fixed(t, dbm, 0), port);
    case RF_FAILED:
        return err(E_HARDWARE, "port %d could not be listened to; FORCE connects without", port);
    default:
        return true;
    }
}

/* An instrument, the link or the source at a port's jack, as sw has it. The meter is behind the port's blocking capacitor
 * and has nothing to lose: it is let through. */
static bool at_jack(const setup *s, const uint8_t sw[N_SWITCH], int port)
{
    int u = setup_user(s, port);
    return u && u != 8 && throw_use[sw_E[port]][sw[sw_E[port]]] == U_JACK;
}

/* Connected there already, and by the same way. */
static bool stays(const setup *s, const uint8_t sw[N_SWITCH], int port)
{
    int u = setup_user(s, port);
    return at_jack(&now, switches_now(), port) && u == setup_user(&now, port) && at_jack(s, sw, port)
           && (u != 7 || (s->link[0] == port) == (now.link[0] == port));   /* a link's two ends are two ways */
}

static void all_off(void)                           /* the chain has failed, and everything is terminated */
{
    setup_default(&now);
    atten_set(ATT_MAX_Q);
}

void setup_off(void)
{
    switches_off();
    all_off();
}

bool setup_verify(void)
{
    if (switches_verify())
        return true;
    all_off();
    return false;
}

bool setup_no_gap(void) { return switches_fault() || setup_verify(); }

static bool commit(const setup *s, const uint8_t sw[N_SWITCH])
{
    if (s->att_q > now.att_q)                       /* more attenuation goes in before the switches move, less after */
        atten_set(s->att_q);
    if (!switches_set(sw)) {
        if (switches_fault())
            all_off();
        else
            atten_set(now.att_q);
        return false;
    }
    if (s->att_q != atten_now() || !atten_sent())
        atten_set(s->att_q);
    now = *s;
    return true;
}

bool setup_apply_internal(const setup *s)
{
    uint8_t sw[N_SWITCH];
    return setup_compile(s, sw) && commit(s, sw);
}

bool setup_uses(int jack)
{
    for (int j = 1; j <= N_PORT; j++)
        if (jack_of_port[j] == jack)
            return at_jack(&now, switches_now(), j);
    for (int i = 1; i <= N_INST; i++)
        if (jack_of_end[i] == jack)
            return now.dest[i];
    return false;
}

void setup_park(int jack)
{
    setup s = now;
    for (int i = 1; i <= N_INST; i++)
        if (jack_of_end[i] == jack)
            s.dest[i] = D_NONE;
    for (int j = 1; j <= N_PORT; j++) {
        int u = jack_of_port[j] == jack ? setup_user(&s, j) : 0;
        if (u == 7) {
            s.link[0] = s.link[1] = 0;
            s.att_q = ATT_MAX_Q;
        } else if (u == 9) {
            s.source = 0;
        } else if (u && u < N_ENDS) {
            s.dest[u] = D_NONE;
        }
    }
    if (!setup_apply_internal(&s))
        setup_off();
}

bool setup_apply(const setup *s, bool force)
{
    uint8_t sw[N_SWITCH];
    bool fresh[N_PORT + 1], moves[N_INST + 1], begins[N_INST + 1];
    float level[N_PORT + 1];
    if (!setup_compile(s, sw))
        return false;
    for (int j = 1; j <= N_PORT; j++) {
        level[j] = NAN;
        fresh[j] = at_jack(s, sw, j) && !stays(s, sw, j);
        if (fresh[j] && !force && !port_dc_ok(j, true, &level[j]))
            return false;
    }
    for (int i = 1; i <= N_INST; i++) {             /* an instrument's own DC is nobody's business until it changes */
        moves[i] = s->dest[i] && (s->dest[i] != now.dest[i] || s->via[i] != now.via[i]);
        begins[i] = moves[i] && !now.dest[i];
    }
    int end = source_end(s);
    if (end && !force && !(end == source_end(&now) && s->source == now.source) && !source_rf_ok(s))
        return false;
    if (!commit(s, sw))
        return false;
    for (int j = 1; j <= N_PORT; j++)
        if (fresh[j])
            watch_begin(jack_of_port[j], !force, level[j]);
    for (int i = 1; i <= N_INST; i++)
        if (begins[i] || (moves[i] && (force || !watch_on(jack_of_end[i]))))
            watch_begin(jack_of_end[i], !force, NAN);
    return true;
}

bool setup_source_ok(void)
{
    int end = source_end(&now);
    float level;
    return !end || ((end > N_PORT || port_dc_ok(end, true, &level)) && source_rf_ok(&now));
}
