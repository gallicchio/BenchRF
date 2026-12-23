#include "judge.h"
#include <math.h>
#include <string.h>
#include "board.h"
#include "selftest.h"

/* ---- the reflection a step ought to show. In here a reading is a power ratio less 1: with r coming back, 2 r cos + r^2, which
 * needs no logarithm and is nearly proportional to r */

static float loss_at(const st_step *s, int f)
{
    return s->db[0] + (s->db[1] - s->db[0]) * (st_freq_mhz[f] / 1000 - LOSS_F1_GHZ) / (LOSS_F2_GHZ - LOSS_F1_GHZ);
}

static void expected(const st_step *s, const board_fit *b, float ns, float *m)
{
    for (int f = 0; f < ST_NF; f++) {
        float ghz = st_freq_mhz[f] / 1000;
        float r = 0.5f * (float)s->gamma / 100 * expf(-0.230259f * b->loss * loss_at(s, f));     /* there and back; the splitter's half */
        m[f] = r * (2 * cosf(4 * (float)M_PI * ghz * (b->delay * s->ns + b->switch_ns * (float)s->n + ns)) + r);
    }
}

static float dot(const float *a, const float *b)
{
    float s = 0;
    for (int f = 0; f < ST_NF; f++)
        s += a[f] * b[f];
    return s;
}

static void ratio(const int16_t *y, float *v)
{
    for (int f = 0; f < ST_NF; f++)
        v[f] = expf((float)y[f] * 2.30259e-4f) - 1;
}

/* What comes back from this step's end, as a reflection there: v taken apart into a part in step with a full reflection and one a quarter turn
 * off it. Its phase does not matter, so that it serves for what is not known beforehand */
static float reflection(const st_step *s, const board_fit *b, const float *v)
{
    float cc = 0, ss = 0, cs = 0, vc = 0, vs = 0;
    for (int f = 0; f < ST_NF; f++) {
        float ghz = st_freq_mhz[f] / 1000, r = expf(-0.230259f * b->loss * loss_at(s, f));      /* 2 * the splitter's half */
        float p = 4 * (float)M_PI * ghz * (b->delay * s->ns + b->switch_ns * (float)s->n), c = r * cosf(p), q = r * sinf(p);
        cc += c * c;
        ss += q * q;
        cs += c * q;
        vc += v[f] * c;
        vs += v[f] * q;
    }
    float det = cc * ss - cs * cs;
    return hypotf(vc * ss - vs * cs, vs * cc - vc * cs) / fmaxf(det, 1e-12f);
}

/* ---- the readings, and what each group of them is measured against.
 *
 * A group shares its base line: the way there with its last switch off. A switch that is off returns more than one that is closed (PE42482:
 * 15 dB, against 23 dB), 0.2 or so of a full reflection with a phase that nobody knows, and all of the group's readings have it in them. What
 * the group's LOAD shows is just that. So it is taken off the others, unless the LOAD is bad: then half of what a SHORT and
 * an OPEN come to together, which ought to be nothing. The groups without a LOAD are one JACK each: 1, give or take 0.2, will do */

#define LOAD_MOST 0.5f

static float heard[ST_STEPS][ST_NF];

static bool ends_in(int i, int base, int use)
{
    const throw_set *t = &st_steps[i].path[st_steps[i].n - 1];
    return st_steps[i].base == base && throw_use[t->sw][t->rf] == use;
}

static int find(int base, int use)
{
    for (int i = 0; i < ST_STEPS; i++)
        if (ends_in(i, base, use))
            return i;
    return -1;
}

static void hear(const int16_t (*y)[ST_NF], const board_fit *b)
{
    for (int i = 0; i < ST_STEPS; i++)
        ratio(y[i], heard[i]);
    for (int g = 0; g < ST_STEPS; g++) {
        int load, at_short, at_open;
        float off[ST_NF];
        if (st_steps[g].kind != ST_BASE || (load = find(g, U_LOAD)) < 0)
            continue;
        memcpy(off, heard[load], sizeof off);
        if (reflection(&st_steps[load], b, off) > LOAD_MOST) {
            if ((at_short = find(g, U_SHORT)) < 0 || (at_open = find(g, U_OPEN)) < 0)
                continue;
            for (int f = 0; f < ST_NF; f++)
                off[f] = (heard[at_short][f] + heard[at_open][f]) / 2;
            if (reflection(&st_steps[load], b, off) > LOAD_MOST)
                continue;
        }
        for (int i = 0; i < ST_STEPS; i++)
            for (int f = 0; f < ST_NF && st_steps[i].base == g && st_steps[i].kind == ST_REFLECT; f++)
                heard[i][f] -= off[f];
    }
}

/* ---- the fit */

#define FAR 0.8f                    /* a step further off than this counts as this: nothing at all is at infinity, turned over is at 4 */
#define PRIOR 0.05f                 /* as much as one step that is 13 degrees off, for each unknown that is off by what is likely */
#define NOTHING 1e-5f               /* 0.02 dB rms */

static float size2[ST_STEPS];       /* the readings' squares; 0: not for the fit */

/* How far each reading is from what this board would give, summed: |v - m|^2 / (|v| |m|), which favours neither larger nor smaller
 * reflections. And a little for being far from what was computed, which only counts when few readings are left */
static float misfit(const board_fit *b, int *used)
{
    float a = (b->delay - 1) / 0.07f, c = (b->loss - 1) / 0.25f, d = (b->switch_ns - ST_SWITCH_NS) / 0.02f;
    float sum = PRIOR * (a * a + c * c + d * d), m[ST_NF];
    *used = 0;
    board_poll();
    for (int i = 0; i < ST_STEPS; i++) {
        if (size2[i] == 0)
            continue;
        expected(&st_steps[i], b, 0, m);
        float mm = dot(m, m), far = (size2[i] + mm - 2 * dot(heard[i], m)) / sqrtf(size2[i] * mm);
        sum += fminf(far, FAR);
        *used += far < FAR;
    }
    return sum;
}

static void take(const int16_t (*y)[ST_NF], const uint8_t *outcome, const board_fit *b)
{
    hear(y, b);
    for (int i = 0; i < ST_STEPS; i++) {
        size2[i] = st_steps[i].kind == ST_REFLECT && outcome[i] != S_SKIPPED ? dot(heard[i], heard[i]) : 0;
        if (size2[i] < NOTHING * ST_NF)
            size2[i] = 0;
    }
}

void judge_fit(const int16_t (*y)[ST_NF], const uint8_t *outcome, board_fit *b)
{
    int of = 0;
    float lines = 0, switches = 0;
    for (int i = 0; i < ST_STEPS; i++)
        if (st_steps[i].kind == ST_REFLECT && outcome[i] != S_SKIPPED) {
            of++;
            lines += st_steps[i].ns;
            switches += (float)st_steps[i].n;
        }
    *b = (board_fit){1, 1, ST_SWITCH_NS, 0, of};
    take(y, outcome, b);
    /* everywhere first, because the ripple has more than one place where it nearly fits; then in ever smaller steps from the best */
    float best = INFINITY;
    for (float delay = 0.85f; delay < 1.16f; delay += 0.025f)
        for (float loss = 0.7f; loss < 1.45f; loss *= 1.2f)
            for (float ns = 0.02f; ns < 0.085f; ns += 0.02f) {
                board_fit t = {delay, loss, ns, 0, of};
                float x = misfit(&t, &t.used);
                if (x < best) {
                    best = x;
                    *b = t;
                }
            }
    take(y, outcome, b);                            /* which LOADs are good is known better now */
    best = misfit(b, &b->used);
    /* A longer delay in the lines and a shorter one in the switches is nearly the same: the third direction goes along that valley */
    const board_fit way[4] = {{.delay = 0.0125f}, {.switch_ns = 0.01f}, {.delay = 0.0125f, .switch_ns = -0.0125f * lines / fmaxf(switches, 1)}, {.loss = 0.05f}};
    for (float step = 1; step > 0.01f;) {
        bool better = false;
        for (int k = 0; k < 8; k++) {
            float by = k & 1 ? -step : step;
            board_fit t = {b->delay + by * way[k / 2].delay, b->loss + by * way[k / 2].loss, b->switch_ns + by * way[k / 2].switch_ns, 0, of};
            float x = misfit(&t, &t.used);
            if (x < best) {
                best = x;
                *b = t;
                better = true;
            }
        }
        if (!better)
            step /= 2;
    }
}

/* ---- judging one step */

#define OWN_NS 0.06f                /* what one step's lines may be longer or shorter than the fit says: 10 mm */

step_look judge_look(int step, const board_fit *b)
{
    step_look best = {0, -2, 0};
    float m[ST_NF];
    const float *v = heard[step];
    float vv = dot(v, v);
    for (int k = -5; k <= 5; k++) {
        float ns = OWN_NS / 5 * (float)k;
        expected(&st_steps[step], b, ns, m);
        float mm = dot(m, m), shape = dot(v, m) / sqrtf(vv * mm + 1e-12f);
        if (shape > best.shape)
            best = (step_look){sqrtf(vv / mm), shape, ns};
    }
    return best;
}

/* The computed limits are in the middle of gaps, and come from no one board's readings. Over the boards of test/test_judge.c (delay 0.93 to
 * 1.07, loss 0.8 to 1.25, 0.03 to 0.07 ns a switch, every line off by up to 3 mm, the switches' own reflections 0.07 closed and 0.18 off, at any
 * phase) and every fault of one switch or one standard:
 *                        good            wrong
 *   a full reflection    0.6 to 1.4      under 0.2, or turned over (shape under -0.3)
 *   25 and 100 ohm       0.3 to 1.8      under 0.1, over 2.1, or turned over
 *   a LOAD               under 0.45      over 0.6
 * So a standard that is only somewhat off passes: a SHORT of 12 ohm, a LOAD of 100. Learned readings find those.
 *
 * And a throw that does not close at all reads as its base line does. Less what the LOAD shows, that is up to 0.47 of a full reflection and may have any
 * phase, so a full one must be there before anything is taken off it: on those boards it is 0.21 dB rms or more, and noise alone 0.06 or less. The small
 * ones may come to as little as noise when they are good: half of those that never close pass, and 4 % against learned readings. Of the LOADs nearly
 * all and 38 %: a switch that is off is 50 ohm itself */
#define SILENT_DB 0.12f

static bool silent(const int16_t *y)
{
    float s = 0;
    for (int f = 0; f < ST_NF; f++)
        s += (float)y[f] * (float)y[f] * 1e-6f;
    return s < SILENT_DB * SILENT_DB * ST_NF;
}

static bool small(int i) { return st_steps[i].gamma > -50 && st_steps[i].gamma < 50; }

static int look(int i, const int16_t *y, const int16_t *want, const board_fit *b)
{
    const st_step *s = &st_steps[i];
    if (s->kind == ST_THROUGH) {
        /* Against readings 1.5 dB. Computed: 6 dB, for two detectors that are known to 3 dB each. A switch that is not where it
         * should be takes 20 dB or more */
        float most = 0;
        for (int f = 0; f < ST_NF; f++)
            most = fmaxf(most, fabsf((float)y[f] / 1000 - (want ? (float)want[f] / 1000 : -b->loss * loss_at(s, f))));
        return most < (want ? 1.5f : 6.0f) ? S_PASS : S_FAIL;
    }
    if (s->kind == ST_MATCH || want) {
        /* What there is where nothing should be; or what has changed since the readings were learned: 0.2 for a LOAD, and 0.3 of what a
         * standard reflects. A link's match is beyond its line, but what comes back does so at the switch, where the LOAD is */
        float v[ST_NF], v0[ST_NF];
        int load = s->kind == ST_MATCH ? find(s->base, U_LOAD) : -1;
        ratio(y, v);
        if (want) {
            ratio(want, v0);
            for (int f = 0; f < ST_NF; f++)
                v[f] -= v0[f];
        }
        float most = !want ? LOAD_MOST : s->kind == ST_MATCH ? 0.2f : 0.3f * fabsf((float)s->gamma) / 100;
        return reflection(load < 0 ? s : &st_steps[load], b, v) < most ? S_PASS : S_FAIL;
    }
    if (!small(i) && silent(y))
        return S_FAIL;
    step_look l = judge_look(i, b);
    return l.size > 0.25f && l.size < 2 && l.shape > 0.4f ? S_PASS : S_FAIL;
}

/* ---- from steps to switches: the fewest faults that explain every step that failed */

static const uint8_t *result;               /* the steps' outcomes */

static bool passes(int sw, int rf)          /* does a good reading go through this throw? A match proves nothing on the way */
{
    for (int i = 0; i < ST_STEPS; i++)
        if (result[i] == S_PASS && st_steps[i].kind >= ST_REFLECT && st_steps[i].kind != ST_MATCH)
            for (int k = 0; k < st_steps[i].n; k++)
                if (st_steps[i].path[k].sw == sw && st_steps[i].path[k].rf == rf)
                    return true;
    return false;
}

static int on_path(const st_step *s, int sw)
{
    for (int k = 0; k < s->n; k++)
        if (s->path[k].sw == sw)
            return s->path[k].rf;
    return 0;
}

static uint8_t left_open[ST_STEPS];             /* failed, and not explained yet */
static uint8_t ok[N_SWITCH][9];             /* throws that a good reading goes through */

/* Would this fault explain this step? rf 0: the switch does not move, except that it may sit at the one throw that works. */
static bool accounts(int sw, int rf, int i)
{
    int t = on_path(&st_steps[i], sw);
    return left_open[i] && t && (rf ? t == rf : !ok[sw][t]);
}

static int explains(int sw, int rf)
{
    int n = 0;
    for (int i = 0; i < ST_STEPS; i++)
        n += accounts(sw, rf, i);
    return n;
}

static void blame(uint8_t *still)
{
    bool moves[N_SWITCH];
    int left = 0;
    for (int i = 0; i < ST_STEPS; i++)
        left += left_open[i] = result[i] == S_FAIL;
    for (int s = 0; s < N_SWITCH; s++) {
        int seen = 0, bad = 0;
        for (int rf = 1; rf <= 8; rf++) {
            ok[s][rf] = passes(s, rf);
            seen += ok[s][rf];
            bad += !ok[s][rf] && explains(s, rf);
        }
        moves[s] = seen > 1 || bad < 2;
    }
    while (left) {
        int best = 0;
        for (int s = 0; s < N_SWITCH; s++)
            for (int rf = moves[s]; rf <= 8; rf++)
                if ((!rf || !ok[s][rf]) && explains(s, rf) > best)
                    best = explains(s, rf);
        if (!best)
            break;                                  /* what is left has only throws that another step has proved */
        static bool pick[N_SWITCH][9], doubt[N_SWITCH][9];
        for (int s = 0; s < N_SWITCH; s++)
            for (int rf = 0; rf <= 8; rf++) {
                pick[s][rf] = (rf || !moves[s]) && (!rf || (!ok[s][rf] && moves[s])) && explains(s, rf) == best;
                doubt[s][rf] = false;
            }
        for (int i = 0; i < ST_STEPS; i++) {        /* two that explain the same step: either. Two that do not: both */
            int n = 0;
            for (int s = 0; s < N_SWITCH; s++)
                for (int rf = 0; rf <= 8; rf++)
                    n += pick[s][rf] && accounts(s, rf, i);
            for (int s = 0; s < N_SWITCH && n > 1; s++)
                for (int rf = 0; rf <= 8; rf++)
                    doubt[s][rf] |= pick[s][rf] && accounts(s, rf, i);
        }
        for (int s = 0; s < N_SWITCH; s++)
            for (int rf = 0; rf <= 8; rf++) {
                if (!pick[s][rf])
                    continue;
                uint8_t r1 = doubt[s][rf] ? R_SUSPECT : R_FAIL;
                for (int r = rf ? rf : 1; r <= (rf ? rf : 8); r++)
                    if (st_reach[s][r] && !ok[s][r])
                        selftest_result[s][r] = r1;
                if (!rf)
                    still[s] = r1;
            }
        for (int i = 0; i < ST_STEPS; i++)
            for (int s = 0; s < N_SWITCH; s++)
                for (int rf = 0; rf <= 8; rf++)
                    if (pick[s][rf] && accounts(s, rf, i)) {
                        left_open[i] = 0;
                        left--;
                    }
    }
}

void judge(const int16_t (*y)[ST_NF], const int16_t (*ref)[ST_NF], const board_fit *b, uint8_t *outcome, uint8_t *still)
{
    static uint8_t all[ST_STEPS];
    board_fit own;
    if (ref) {                                      /* a good board's: it says what this one is like even if nothing comes back now */
        memset(all, S_PASS, sizeof all);
        judge_fit(ref, all, &own);
        b = &own;
    }
    result = outcome;
    hear(y, b);
    for (int i = 0; i < ST_STEPS; i++)
        if (st_steps[i].kind == ST_BASE)
            outcome[i] = S_SKIPPED;
        else if (outcome[i] != S_SKIPPED)
            outcome[i] = (uint8_t)look(i, y[i], ref ? ref[i] : NULL, b);
    /* What a small standard reflects, and the switch itself, may come to nothing together: and nothing is what a dead way shows. So
     * it needs one of its group's shorts, opens or jacks to be there */
    for (int i = 0; i < ST_STEPS; i++)
        if (outcome[i] == S_PASS && st_steps[i].kind == ST_REFLECT && small(i)) {
            bool alive = false;
            for (int k = 0; k < ST_STEPS; k++)
                alive |= st_steps[k].base == st_steps[i].base && st_steps[k].kind == ST_REFLECT && !small(k) && outcome[k] == S_PASS;
            if (!alive)
                outcome[i] = S_FAIL;
        }
    for (int i = 0; i < ST_STEPS; i++) {
        const st_step *s = &st_steps[i];
        if (outcome[i] == S_PASS)
            for (int k = s->kind == ST_MATCH ? s->n - 1 : 0; k < s->n; k++)
                selftest_result[s->path[k].sw][s->path[k].rf] = R_PASS;
    }
    blame(still);
    for (int i = 0; i < ST_STEPS; i++)
        if (left_open[i])
            outcome[i] = S_UNCLEAR;
}
