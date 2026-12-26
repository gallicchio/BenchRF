/* board.c: the nets of KiCad's netlist as circuits. Every driver is a voltage behind a resistance; nets that resistors join are solved
 * together, so that a level is what the resistors make it. Supplies are stiff. A net with a real capacitor (10 nF and up) is integrated in
 * time; any other rises and falls with its pins' and its track's capacitance behind what drives it. */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "board.h"

#define STEP_US 100

typedef struct { char name[40]; double v, to, v0, tau, cap, cpar; u64 t0, float_since, bad_since; bool stiff, floating, moving; int cl, lis, res; event ev; } net_t;
typedef struct { int a, b; double g; int next_a, next_b; } res_t;
typedef struct { int net, next; double v, g; part *p; int pin; bool follows; } drv_t;     /* follows: its level is its part's supply */
/* what moves on the nets that are watched: time, net, level, for emu.py's wave() */
typedef struct { u64 t; int net; float v; } move_t;
static move_t moves[1 << 16];
static u32 n_moves;
static bool watched[MAX_NET];
void emu_watch(int net, int on) { watched[net] = on; if (!on) n_moves = 0; }
int emu_moves(move_t *out, int most) { int n = (int)n_moves < most ? (int)n_moves : most; memcpy(out, moves, (size_t)n * sizeof *out); n_moves = 0; return n; }

typedef struct { int net, next; part *p; int pin; double il, ih; pin_fn fn; int level; } lis_t;
typedef struct { int n, node[48]; bool dyn, dirty; } cl_t;

static net_t N[MAX_NET];
static res_t Rs[1024];
static drv_t D[2048];
static lis_t L[2048];
static cl_t C[MAX_NET];
static int nN, nR, nD, nL, nC, drv_of[MAX_NET];
static int *touch[MAX_NET], n_touch[MAX_NET];
part *parts[600];
int n_parts;
double corner_pull = 50e3;
static event step_ev;
static bool built;

int emu_net(const char *name, double cpar)
{
    net_t *n = &N[nN];
    memset(n, 0, sizeof *n);
    snprintf(n->name, sizeof n->name, "%s", name);
    n->cpar = cpar * 1e-12;
    n->lis = n->res = -1;
    n->cl = -1;
    drv_of[nN] = -1;
    return nN++;
}
void emu_res(int a, int b, double ohm)
{
    if (a == b) return;
    Rs[nR] = (res_t){a, b, 1 / (ohm > 1e-3 ? ohm : 1e-3), N[a].res, N[b].res};
    N[a].res = N[b].res = nR++;
}
/* emu_res_set() is below solve() */
static struct { int a, b; double f; } Cs[1024];
static int nCs;
void emu_cap(int a, int b, double f) { Cs[nCs].a = a; Cs[nCs].b = b; Cs[nCs++].f = f; N[a].cap += f; if (a != b) N[b].cap += f; }     /* the other end as good as ground, for what is slow */
const char *net_name(int n) { return n < 0 ? "(none)" : N[n].name; }

static res_t *next_res(int net, int *k)     /* each resistor at a net; k begins with N[net].res */
{
    if (*k < 0) return NULL;
    res_t *r = &Rs[*k];
    *k = r->a == net ? r->next_a : r->next_b;
    return r;
}

/* ---- levels */
static void tell(int net)
{
    net_t *n = &N[net];
    if (watched[net] && n_moves < 1 << 16) moves[n_moves++] = (move_t){now, net, (float)n->v};
    for (int i = n->lis; i >= 0; i = L[i].next) {
        lis_t *l = &L[i];
        double vc = vcc_of(l->p), il = l->il > 1 ? l->il : l->il * vc, ih = l->ih > 1 ? l->ih : l->ih * vc;
        int now_is = n->v >= ih ? 1 : n->v <= il ? 0 : l->level;
        if (now_is == l->level) continue;
        l->level = now_is;
        if (l->fn) l->fn(l->p, l->pin, now_is);
    }
}
static double at_now(net_t *n) { return n->moving ? n->to + (n->v0 - n->to) * exp(-(double)(now - n->t0) / 12e9 / n->tau) : n->v; }
static void arrived(void *x)
{
    net_t *n = x;
    n->moving = false;
    n->v = n->to;
    tell((int)(n - N));
}
static void go_to(int net, double v, double g)
{
    net_t *n = &N[net];
    double was = at_now(n);
    if (fabs(v - was) < 1e-6) { if (n->moving) { event_off(&n->ev); n->moving = false; } n->v = n->to = v; return; }
    if (n->moving && fabs(v - n->to) < 1e-6) return;
    double tau = g > 0 ? n->cpar / g : 0, dly = 0;
    if (tau > 0.4e-9 && !n->stiff) {
        double th = v > was ? 0 : 1e9;      /* the last threshold on the way */
        for (int i = n->lis; i >= 0; i = L[i].next) {
            double vc = vcc_of(L[i].p), il = L[i].il > 1 ? L[i].il : L[i].il * vc, ih = L[i].ih > 1 ? L[i].ih : L[i].ih * vc;
            if (v > was) th = fmax(th, ih); else th = fmin(th, il);
        }
        if (v > was ? th > was && th < v : th < was && th > v) dly = tau * log((v - was) / (v - th));
        else dly = tau;
    }
    n->to = v;
    if (dly > 1e-9) {
        n->v0 = was; n->t0 = now; n->tau = tau; n->moving = true;
        event_at(&n->ev, now + (u64)(dly * 12e9), arrived, n);
    } else {
        if (n->moving) { event_off(&n->ev); n->moving = false; }
        n->v = v;
        tell(net);
    }
}

/* ---- a cluster: the nets that resistors join */
static void eliminate(int n, double A[48][48], double *b, bool *fl)
{
    for (int i = 0; i < n; i++) {
        fl[i] = false;
        if (A[i][i] < 1e-11) { fl[i] = true; continue; }
        for (int j = i + 1; j < n; j++) {
            double f = A[j][i] / A[i][i];
            if (f == 0) continue;
            for (int k = i; k < n; k++) A[j][k] -= f * A[i][k];
            b[j] -= f * b[i];
        }
    }
    for (int i = n - 1; i >= 0; i--) {
        if (fl[i]) continue;
        for (int k = i + 1; k < n; k++) if (!fl[k]) b[i] -= A[i][k] * b[k]; else fl[i] |= fabs(A[i][k]) > 1e-9 * A[i][i];
        b[i] /= A[i][i];
    }
}
static int slot[MAX_NET];
static void solve(int c, double dt)                     /* dt > 0: with the capacitors, implicit Euler */
{
    static double A[48][48];
    double b[48], g[48];
    bool fl[48];
    cl_t *k = &C[c];
    int u = 0, idx[48];
    k->dirty = false;
    for (int i = 0; i < k->n; i++) {
        int e = k->node[i];
        if (N[e].stiff || (N[e].cap >= 9e-9 && dt <= 0)) slot[e] = -1;
        else { slot[e] = u; idx[u++] = e; }
    }
    for (int i = 0; i < u; i++) { memset(A[i], 0, sizeof(double) * (size_t)u); b[i] = 0; }
    for (int i = 0; i < u; i++) {
        int e = idx[i];
        double gi = 0, first = 0, second = 0;
        int nd = 0;
        for (int d = drv_of[e]; d >= 0; d = D[d].next)
            if (D[d].g > 0) { gi += D[d].g; b[i] += D[d].g * D[d].v; if (D[d].g > 1.0 / 300) { if (nd++) second = D[d].v; else first = D[d].v; } }
        if (nd > 1 && fabs(first - second) > 0.5) finding("two drivers", "net %s is driven to %.1f V and to %.1f V at once", N[e].name, first, second);
        for (int j = N[e].res; j >= 0;) {
            res_t *r = next_res(e, &j);
            int o = r->a == e ? r->b : r->a;
            gi += r->g;
            if (slot[o] >= 0 && N[o].cl == c && !N[o].stiff) A[i][slot[o]] -= r->g; else b[i] += r->g * N[o].v;
        }
        g[i] = gi;
        if (dt > 0 && N[e].cap > 0) { gi += N[e].cap / dt; b[i] += N[e].cap / dt * N[e].v; }
        A[i][i] = gi;
    }
    eliminate(u, A, b, fl);
    for (int i = 0; i < u; i++) {
        net_t *n = &N[idx[i]];
        if (fl[i]) { if (!n->floating) { n->floating = true; n->float_since = now; } continue; }
        n->floating = false;
    }
    for (int i = 0; i < u; i++) if (!fl[i]) {
        net_t *n = &N[idx[i]];
        if (n->cap >= 9e-9 && dt > 0) { n->v = n->to = b[i]; if (n->lis >= 0) tell(idx[i]); }
        else go_to(idx[i], b[i], g[i]);
    }
}

void emu_res_set(int i, double ohm)     /* the i-th that was given, at once: something is held against a wire, or taken away */
{
    res_t *r = &Rs[i];
    r->g = 1 / (ohm > 1e-3 ? ohm : 1e-3);
    int c = N[r->a].stiff ? N[r->b].cl : N[r->a].cl;
    if (built && c >= 0) solve(c, 0);
}
void pin_drive(part *p, int pin, double v, double r)
{
    int net = p->net[pin];
    if (net < 0) return;
    if (p->drv[pin] < 0) {
        if (r <= 0) return;
        p->drv[pin] = nD;
        D[nD] = (drv_t){net, drv_of[net], 0, 0, p, pin, false};
        drv_of[net] = nD++;
    }
    drv_t *d = &D[p->drv[pin]];
    double g = r > 0 ? 1 / r : 0;
    if (d->g == g && (d->v == v || g == 0)) return;
    d->g = g; d->v = v;
    d->follows = p->vcc && v > 0.5 && fabs(v - vcc_of(p)) < 1e-6;
    if (N[net].stiff) {
        if (g > 1.0 / 300 && fabs(v - N[net].v) > 0.5) finding("two drivers", "%s pin %d drives %s to %.1f V; that is a supply at %.1f V", p->ref, pin, N[net].name, v, N[net].v);
        return;
    }
    if (built) solve(N[net].cl, 0);
}
void pin_listen(part *p, int pin, double il, double ih, pin_fn fn)
{
    int net = p->net[pin];
    p->lis[pin] = nL;
    L[nL] = (lis_t){net < 0 ? 0 : net, -1, p, pin, il, ih, fn, 0};
    if (net >= 0) { L[nL].next = N[net].lis; N[net].lis = nL; }
    nL++;
}
int pin_level(part *p, int pin) { return p->lis[pin] < 0 ? -1 : L[p->lis[pin]].level; }
double pin_volts(part *p, int pin) { return p->net[pin] < 0 ? 0 : at_now(&N[p->net[pin]]); }
double vcc_of(part *p) { return p->vcc && p->net[p->vcc] >= 0 ? N[p->net[p->vcc]].v : 3.3; }
double pin_ohms(part *p, int pin)
{
    int e = p->net[pin];
    if (e < 0) return 1e12;
    double g = 1e-12;
    for (int d = drv_of[e]; d >= 0; d = D[d].next) if (D[d].p != p || D[d].pin != pin) g += D[d].g;
    for (int j = N[e].res; j >= 0;) { res_t *r = next_res(e, &j); g += r->g; }
    return 1 / g;
}

/* ---- supplies */
static bool in_stiff;
static int source_of[MAX_NET];      /* the net whose source feeds this one, plus 1 */
static void stiff_from(int net, double v, int source)
{
    net_t *n = &N[net];
    if (net < 0) return;
    source_of[net] = source + 1;
    if (n->stiff && n->v == v) return;
    if (!strcmp(n->name, "GND")) { if (v > 0.2) finding("supply", "a supply of %.1f V is shorted to GND", v); return; }
    n->stiff = true;
    n->v = n->to = v;
    for (int j = n->res; j >= 0;) {                     /* what hangs on it by less than 2 ohm, or by a coil, is the same supply */
        res_t *r = next_res(net, &j);
        int o = r->a == net ? r->b : r->a;
        if (r->g > 0.5) {
            if (!strcmp(N[o].name, "GND")) { finding("supply", "supply %s is shorted to GND", n->name); n->v = n->to = 0; }
            else if (N[o].stiff && fabs(N[o].v - v) > 0.3 && N[o].v > 0.5 && source_of[o] != source + 1) finding("supply", "supplies %s (%.1f V) and %s (%.1f V) are shorted", n->name, v, N[o].name, N[o].v);
            else if (fabs(N[o].v - n->v) > 1e-9 || !N[o].stiff) stiff_from(o, n->v, source);
        }
    }
}
void stiff_set(int net, double v)
{
    if (net < 0 || (N[net].stiff && N[net].v == v)) return;
    stiff_from(net, v, net);
    if (in_stiff || !built) return;
    in_stiff = true;
    for (int i = 0; i < n_parts; i++) {
        part *p = parts[i];
        if (!p->vcc || p->net[p->vcc] < 0) continue;
        bool on = N[p->net[p->vcc]].v >= p->vmin;
        if (on != p->on) { p->on = on; if (p->power) p->power(p, on); }
    }
    in_stiff = false;
    for (int d = 0; d < nD; d++) if (D[d].follows && D[d].v != vcc_of(D[d].p)) { D[d].v = vcc_of(D[d].p); if (D[d].g > 0 && N[D[d].net].cl >= 0) C[N[D[d].net].cl].dirty = true; }
    for (int e = 0; e < nN; e++) if (N[e].stiff) {
        for (int i = 0; i < n_touch[e]; i++) if (!C[touch[e][i]].dirty) { C[touch[e][i]].dirty = true; }
        tell(e);
    }
    for (int c = 0; c < nC; c++) if (C[c].dirty) solve(c, 0);
}

/* ---- what is looked at every 100 us */
static void audit(void)
{
    for (int i = 0; i < nL; i++) {
        lis_t *l = &L[i];
        part *p = l->p;
        net_t *n = &N[l->net];
        if (p->net[l->pin] < 0) continue;
        double vc = vcc_of(p);
        if (!p->on) {
            if (n->v > vc + 0.5 && l->pin && p->vcc && pin_ohms(p, l->pin) < 1e8) finding("dead part driven", "%s pin %d (%s) is at %.2f V while its supply is at %.2f V, behind %.0f ohm", p->ref, l->pin, n->name, n->v, vc, pin_ohms(p, l->pin));
            continue;
        }
        if (p->type == T_CHIP && !chip_listens(l->pin)) continue;
        if (n->floating) { if (now - n->float_since > US(250)) finding("no driver", "%s pin %d (%s): nothing drives this input", p->ref, l->pin, n->name); continue; }
        double il = l->il > 1 ? l->il : l->il * vc, ih = l->ih > 1 ? l->ih : l->ih * vc;
        if (!n->moving && n->v > il + 1e-3 && n->v < ih - 1e-3) {
            if (!n->bad_since) n->bad_since = now;
            else if (now - n->bad_since > US(250)) finding("undefined level", "%s pin %d (%s) stands at %.2f V, between %.2f and %.2f", p->ref, l->pin, n->name, n->v, il, ih);
        } else n->bad_since = 0;
        if (n->v > vc + 0.35 && !(l->ih == 2.0 && n->v < 5.6)) finding("above the supply", "%s pin %d (%s) is at %.2f V, its supply at %.2f V", p->ref, l->pin, n->name, n->v, vc);
    }
}
static u64 last_step;
void analog_now(void)
{
    if (now == last_step) return;
    double dt = (double)(now - last_step) / 12e9;
    last_step = now;
    for (int c = 0; c < nC; c++) if (C[c].dyn) solve(c, dt);
}
static void step(void *x)
{
    static int k;
    (void)x;
    parts_tick();
    analog_now();
    if (++k % 8 == 0) audit();
    event_at(&step_ev, now + US(STEP_US), step, NULL);
}

void emu_part(int type, const char *ref, const int *nets, int n)
{
    part *p = calloc(1, sizeof *p);
    p->type = type;
    snprintf(p->ref, sizeof p->ref, "%s", ref);
    for (int i = 0; i <= MAX_PIN; i++) { p->net[i] = i < n ? nets[i] : -1; p->drv[i] = p->lis[i] = -1; }
    for (int i = 0; i < n_parts; i++) p->index += parts[i]->type == type;
    parts[n_parts++] = p;
    parts_make(p);
}
void emu_build(void)
{
    for (int i = 0; i < nN; i++) if (N[i].cap < 9e-9) { N[i].cpar += N[i].cap; N[i].cap = 0; }
    for (int i = 0; i < nN; i++) if (!strcmp(N[i].name, "GND")) { N[i].stiff = true; N[i].v = N[i].to = 0; }
    for (int i = 0; i < nN; i++) {
        if (N[i].cl >= 0 || N[i].stiff) continue;
        cl_t *c = &C[nC];
        c->node[c->n++] = i;
        N[i].cl = nC;
        for (int j = 0; j < c->n; j++) {
            for (int k = N[c->node[j]].res; k >= 0;) {
                int e = c->node[j];
                res_t *r = next_res(e, &k);
                int o = r->a == e ? r->b : r->a;
                if (N[o].stiff) continue;
                if (N[o].cl < 0) {
                    if (c->n == 48) { stop("net %s: too many nets joined by resistors", N[i].name); return; }
                    N[o].cl = nC;
                    c->node[c->n++] = o;
                }
            }
            if (N[c->node[j]].cap >= 9e-9) c->dyn = true;
        }
        nC++;
    }
    for (int i = 0; i < nN; i++) if (N[i].stiff) {      /* which clusters a supply touches */
        for (int k = N[i].res; k >= 0;) {
            res_t *r = next_res(i, &k);
            int o = r->a == i ? r->b : r->a;
            if (N[o].cl < 0 || N[o].stiff) continue;
            touch[i] = realloc(touch[i], sizeof(int) * (size_t)(n_touch[i] + 1));
            touch[i][n_touch[i]++] = N[o].cl;
        }
    }
    built = true;
    for (int c = 0; c < nC; c++) solve(c, 0);
    event_at(&step_ev, now + US(STEP_US), step, NULL);
}
void emu_stiff(int net) { N[net].stiff = true; }        /* before emu_build(): this is a supply */
double emu_volts(int net) { return at_now(&N[net]); }
int emu_find_net(const char *name) { for (int i = 0; i < nN; i++) if (!strcmp(N[i].name, name)) return i; return -1; }
int emu_n_nets(void) { return nN; }
double net_goal(int n) { return n < 0 ? 0 : N[n].moving ? N[n].to : N[n].v; }
int net_joined(int a, int b)        /* the same net, or one resistor between them */
{
    if (a < 0 || b < 0) return 0;
    if (a == b) return 1;
    for (int j = N[a].res; j >= 0;) { res_t *r = next_res(a, &j); if ((r->a == a ? r->b : r->a) == b && r->g > 1e-4) return 1; }
    return 0;
}
int net_coupled(int from, int to, int hops)     /* a fast signal gets from one net to the other: resistors up to 1 k and capacitors of 100 pF and more in series */
{
    if (from < 0 || to < 0) return 0;
    if (from == to) return 1;
    if (!hops || N[from].stiff) return 0;
    for (int j = N[from].res; j >= 0;) { res_t *r = next_res(from, &j); if (r->g >= 1e-3 && net_coupled(r->a == from ? r->b : r->a, to, hops - 1)) return 1; }
    for (int i = 0; i < nCs; i++) if (Cs[i].f >= 100e-12 && (Cs[i].a == from || Cs[i].b == from) && net_coupled(Cs[i].a == from ? Cs[i].b : Cs[i].a, to, hops - 1)) return 1;
    return 0;
}
