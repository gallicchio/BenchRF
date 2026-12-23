/* copro.h: the RP2350's coprocessors, part of cpu.c.
 * p0, GPIOC: data sheet 3.6.1. p4/p5, DCP: 3.6.2. p7, RCP: 3.6.3 and the SDK's hardware/rcp.h.
 * The DCP is modelled by what each of its canned sequences returns, correctly rounded, which is what the data sheet promises of them; its
 * lookup tables are not published, so the numbers it hands to the CPU in the middle of a division are not the chip's. */
typedef struct { u32 x[2], y[2], status; } dcp_t;     /* status: bit 0 engaged, 1-3 the operation, 4 rounding to integer, 5 less, 6 equal, 7 unordered */
static dcp_t dcp[2];
static struct { u64 salt; bool valid; u32 count, random; } rcp;

static inline double dget(const u32 *p) { double d; memcpy(&d, p, 8); return d; }
static inline void dput(u32 *p, double d) { memcpy(p, &d, 8); if (d != d) { p[0] = 0; p[1] = 0x7ff80000u; } }

static u64 mantissa(const u32 *p)
{
    u64 m = ((u64)p[1] << 32 | p[0]) & 0xfffffffffffffull;
    return ((p[1] >> 20 & 2047) ? 1ull << 62 : 0) | m << 10;
}
static double dcp_result(const dcp_t *d)
{
    double x = dget(d->x), y = dget(d->y);
    int op = d->status >> 1 & 7;
    return op == 1 ? x + y : op == 2 ? x - y : x;
}
static void dcp_op(u32 pc, u32 a, u32 b, bool peek, dcp_t *d)
{
    u32 rt = b >> 12 & 15, crm = b & 15;
    (void)peek;
    if ((a & 0xff00) == 0xec00 || (a & 0xff00) == 0xfc00) {
        u32 o = b >> 4 & 15, rt2 = a & 15, v[2] = {R[rt], R[rt2]};
        if (!(a & 0x10)) {                                      /* MCRR */
            if (o == 0 && crm == 0) { d->x[0] = v[0]; d->x[1] = v[1]; return; }
            if (o == 0 && crm == 1) { d->y[0] = v[0]; d->y[1] = v[1]; return; }
            if (o == 0 && crm == 2) { d->status = v[0]; return; }
            d->status |= 1;
            if (o == 1 && crm == 0) { d->x[0] = v[0]; d->x[1] = v[1]; d->status &= ~14u; return; }
            if (o == 1 && crm == 1) { d->y[0] = v[0]; d->y[1] = v[1]; return; }
            if (o == 1 && crm == 2) { dput(d->x, f32(v[0])); dput(d->y, f32(v[1])); d->status &= ~14u; return; }
            const double big = 0x1p52 + 0x1p32;
            if (o == 2 || o == 3 || o == 4 || o == 5) return;                       /* the CPU's part of dmul, ddiv, dsqrt */
            if (o == 6) { dput(d->x, (double)v[0] + big); dput(d->y, big); return; }
            if (o == 7) { dput(d->x, (double)(s32)v[0] + big); dput(d->y, big); return; }
            if (o == 8) { d->x[0] = v[0]; d->x[1] = v[1]; dput(d->y, big); return; }
            if (o == 9) { dput(d->x, f32(v[0])); dput(d->y, big); return; }
        } else {                                                /* MRRC */
            u64 r;
            if (o == 0 && crm == 8) { R[rt] = d->x[0]; R[rt2] = d->x[1]; return; }
            if (o == 0 && crm == 9) { R[rt] = d->y[0]; R[rt2] = d->y[1]; if (!peek) d->status &= ~1u; return; }
            if (o == 0 && crm == 10) { R[rt] = d->status; R[rt2] = 0; d->status &= ~1u; return; }
            if (crm == 4) { r = mantissa(d->x) >> o; R[rt] = (u32)r; R[rt2] = (u32)(r >> 32); return; }
            if (crm == 5) { r = mantissa(d->y) >> o; R[rt] = (u32)r; R[rt2] = (u32)(r >> 32); return; }
            if (crm == 1) {
                double m = (double)mantissa(o == 4 ? d->x : d->y) * 0x1p-62;
                R[rt] = m > 0 ? (u32)((o == 4 ? 1 / sqrt(m) : 1 / m) * 0x1p30) : 0;
                R[rt2] = (u32)(mantissa(o == 4 ? d->x : d->y) >> 32);
                return;
            }
            if (crm == 0) {
                double x = dget(d->x), y = dget(d->y), z;
                switch (o) {
                case 1: case 3: case 11: z = dcp_result(d); break;
                case 5: z = x * y; break;
                case 7: z = x / y; break;
                case 9: z = sqrt(x); break;
                default: undefined(pc, a, b); return;
                }
                if (fabs(z) < 0x1p-1022) z = copysign(0, z);     /* the DCP has no denormals */
                u32 w[2];
                dput(w, z);
                R[rt] = w[0]; R[rt2] = w[1];
                if (!peek) d->status &= ~1u;
                return;
            }
        }
        undefined(pc, a, b);
        return;
    }
    u32 o1 = a >> 4 & 15, o2 = b >> 5 & 7;
    if (!(b & 0x10)) {                                          /* CDP */
        d->status |= 1;
        if (o1 == 0 && crm == 0) { memset(d, 0, sizeof *d); return; }
        if (o1 == 0) {
            double x = dget(d->x), y = dget(d->y);
            d->status = (d->status & ~0xe0u) | (x < y ? 0x20 : 0) | (x == y ? 0x40 : 0) | (x != x || y != y ? 0x80 : 0);
            return;
        }
        if (o1 == 1) { d->status = (d->status & ~14u) | (o2 & 1 ? 4 : 2); return; }
        if (o1 == 2) return;
        if (o1 == 8) { d->status = (d->status & ~16u) | (o2 == 3 && crm == 0 ? 16 : 0); if (crm == 0 && o2 >= 2) d->status &= ~14u; return; }
        undefined(pc, a, b);
        return;
    }
    if (!(a & 0x10) || o1 >> 1) { undefined(pc, a, b); return; }
    u32 v = 0;
    double z = dcp_result(d);
    if (crm == 0 && o2 == 0) { u32 h = d->x[1]; v = h & 0x80000000u; double x = dget(d->x); if (x == 0) v |= 0x40000000; if (isinf(x)) v |= 0x20000000; if (x != x) v |= 0x10000000; }
    else if (crm == 0) v = (d->status & 1) << 31 | (d->status >> 6 & 1) << 30 | (u32)!(d->status & 0xa0) << 29 | (d->status >> 7 & 1) << 28;
    else if (crm == 2) {
        double x = dget(d->x), y = dget(d->y);
        v = u32f(o2 == 2 ? (float)(x * y) : o2 == 3 ? (float)(x / y) : o2 == 4 ? (float)sqrt(x) : (float)z);
        if (fnan(v)) v = 0x7fc00000;
        if (!(v & 0x7f800000)) v &= 0x80000000u;
    } else if (crm == 3) v = to_int(dget(d->x), o2 & 1, d->status & 16 ? 0 : 3);
    else { undefined(pc, a, b); return; }
    if (rt == 15) set_flags(v | cpu.q << 27); else R[rt] = v;
    if (!peek) d->status &= ~1u;
}

static void rcp_bad(u32 pc, const char *what) { stop("the redundancy coprocessor's check failed (%s) at %08x", what, pc); }
static void rcp_op(u32 pc, u32 a, u32 b)
{
    static const u32 T = 0xa500a500u, F = 0x00c300c3u;
    u32 rt = b >> 12 & 15;
    if (!(a >> 9 & 1)) {                                        /* MCRR */
        u32 o = b >> 4 & 15, x = R[rt], y = R[a & 15];
#define VALID(q) ((q) == T || (q) == F)
        bool ok = true;
        switch (o) {
        case 0: ok = VALID(x) && VALID(y); break;
        case 1: ok = x == T && y == T; break;
        case 2: ok = VALID(x) && VALID(y) && (x == T || y == T); break;
        case 3: ok = VALID(x ^ y); break;
        case 4: ok = (x ^ y) == T; break;
        case 5: ok = (x ^ y) == F; break;
        case 6: ok = (x ^ y) == 0x96009600u; break;
        case 7: ok = x == y; break;
        case 8: if (!(b & 15)) { rcp.salt = (u64)y << 32 | x; rcp.valid = true; } break;
        default: undefined(pc, a, b); return;
        }
        if (!ok) rcp_bad(pc, "a pair");
        return;
    }
    u32 o1 = a >> 5 & 7, o2 = b >> 5 & 7, tag = (a & 15) << 4 | (b & 15);
    if (!(b & 0x10)) { rcp_bad(pc, "panic"); return; }
    u32 canary = (u32)(rcp.salt >> 8) * 0x9e3779b1u ^ (tag * 0x01010101u) ^ (u32)(rcp.salt >> 40);      /* the real mixing is not published */
    if (a & 0x10) {
        u32 v;
        if (o1 == 0) v = canary;
        else if (o1 == 1) v = rcp.valid ? T : F;
        else { rcp.random = rcp.random * 1664525u + 1013904223u; v = rcp.random >> 24; }
        if (rt == 15) set_flags(v | cpu.q << 27); else R[rt] = v;
        return;
    }
    u32 x = R[rt];
    switch (o1 << 4 | o2) {
    case 0x01: if (x != canary) rcp_bad(pc, "canary"); return;
    case 0x10: if (!VALID(x)) rcp_bad(pc, "bvalid"); return;
    case 0x20: if (x != T) rcp_bad(pc, "btrue"); return;
    case 0x31: if (x != F) rcp_bad(pc, "bfalse"); return;
    case 0x40: rcp.count = tag; return;
    case 0x51: if ((rcp.count & 255) != tag) rcp_bad(pc, "count"); rcp.count++; return;
    }
    undefined(pc, a, b);
}

static void gpioc_op(u32 pc, u32 a, u32 b)
{
    u32 rt = b >> 12 & 15, group = b >> 2 & 3, hi = b & 1;
    if (!(a >> 9 & 1)) {
        u32 o = b >> 4 & 15, rt2 = a & 15;
        if (a & 0x10) { R[rt] = group == 0 ? sio_out : group == 1 ? sio_oe : sio_in(); R[rt2] = 0; return; }
        u32 cur = group ? sio_oe : sio_out;
        u64 bit = R[rt] < 32 ? 1u << R[rt] : 0;
        u32 on = R[rt2] & 1;
        switch (o) {
        case 0: gpio_out_op((int)group, 0xffffffffu, R[rt]); return;
        case 1: gpio_out_op((int)group, R[rt], ~cur); return;
        case 2: gpio_out_op((int)group, R[rt], R[rt]); return;
        case 3: gpio_out_op((int)group, R[rt], 0); return;
        case 4: gpio_out_op((int)group, bit, on ? bit : 0); return;
        case 5: if (on) gpio_out_op((int)group, bit, ~cur); return;
        case 6: if (on) gpio_out_op((int)group, bit, bit); return;
        case 7: if (on) gpio_out_op((int)group, bit, 0); return;
        }
        undefined(pc, a, b);
        return;
    }
    u32 o = a >> 5 & 7;
    if (a & 0x10) { R[rt] = hi ? 0 : group == 0 ? sio_out : group == 1 ? sio_oe : sio_in(); return; }
    if (hi) return;
    u32 cur = group ? sio_oe : sio_out, x = R[rt], bit = x < 32 ? 1u << x : 0;
    if (o < 4) gpio_out_op((int)group, o ? x : 0xffffffffu, o == 0 ? x : o == 1 ? ~cur : o == 2 ? x : 0);
    else if (o > 4) gpio_out_op((int)group, bit, o == 5 ? ~cur : o == 6 ? bit : 0);
    else undefined(pc, a, b);
}

static void copro(u32 pc, u32 a, u32 b, int cp)
{
    if (cp < 8 && (cpu.cpacr >> 2 * cp & 3) == 0) { stop("coprocessor %d is used before it is enabled, at %08x", cp, pc); return; }
    if (cp == 0) gpioc_op(pc, a, b);
    else if (cp == 4 || cp == 5) dcp_op(pc, a, b, a >> 12 & 1, &dcp[cp == 5 ? 0 : cpu.secure]);
    else if (cp == 7) rcp_op(pc, a, b);
    else undefined(pc, a, b);
}
static void copro_reset(void) { memset(dcp, 0, sizeof dcp); memset(&rcp, 0, sizeof rcp); }
