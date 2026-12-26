/* cpu.c: one Cortex-M33 (Armv8-M mainline, DSP, single-precision FPU, security extension as far as the boot ROM needs it) with the
 * RP2350's three coprocessors. Written from the Armv8-M Architecture Reference Manual; fuzz.py compares it with Unicorn's Cortex-M33.
 * Cycles are the fewest the core can take, no wait states: the pins' timing checks then see the fastest the firmware can be. emu_stall
 * adds cycles to every fetch from flash for the other end. */
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "emu.h"

cpu_state cpu;
u32 cpu_tick = 1000;
int emu_stall;
static bool irq_line[64], irq_dirty;

#define R cpu.r
#define PC cpu.r[15]
#define SP cpu.r[13]
#define LR cpu.r[14]

/* ---- memory */
static u32 fault_at;
static inline u32 rd32(u32 a)
{
    u32 o = a - 0x20000000u;
    if (o <= SRAM_SIZE - 4) { u32 v; memcpy(&v, sram + o, 4); return v; }
    o = a - 0x10000000u;
    if (o <= FLASH_SIZE - 4) { u32 v; memcpy(&v, flash + o, 4); return v; }
    return io_read(a, 4);
}
static inline u32 rd16(u32 a)
{
    u32 o = a - 0x20000000u;
    if (o <= SRAM_SIZE - 2) { u16 v; memcpy(&v, sram + o, 2); return v; }
    o = a - 0x10000000u;
    if (o <= FLASH_SIZE - 2) { u16 v; memcpy(&v, flash + o, 2); return v; }
    return io_read(a, 2) & 0xffff;
}
static inline u32 rd8(u32 a)
{
    u32 o = a - 0x20000000u;
    if (o < SRAM_SIZE) return sram[o];
    o = a - 0x10000000u;
    if (o < FLASH_SIZE) return flash[o];
    return io_read(a, 1) & 0xff;
}
static inline void wr32(u32 a, u32 v)
{
    u32 o = a - 0x20000000u;
    if (o <= SRAM_SIZE - 4) memcpy(sram + o, &v, 4); else io_write(a, v, 4);
}
static inline void wr16(u32 a, u32 v)
{
    u32 o = a - 0x20000000u;
    if (o <= SRAM_SIZE - 2) { u16 w = (u16)v; memcpy(sram + o, &w, 2); } else io_write(a, v & 0xffff, 2);
}
static inline void wr8(u32 a, u32 v)
{
    u32 o = a - 0x20000000u;
    if (o < SRAM_SIZE) sram[o] = (u8)v; else io_write(a, v & 0xff, 1);
}
u32 emu_rd32(u32 a) { return rd32(a); }
void emu_wr32(u32 a, u32 v) { wr32(a, v); }
static inline u32 fetch16(u32 a)
{
    u32 o = a - 0x10000000u;
    if (o <= FLASH_SIZE - 2) { u16 v; memcpy(&v, flash + o, 2); return v; }
    o = a - 0x20000000u;
    if (o <= SRAM_SIZE - 2) { u16 v; memcpy(&v, sram + o, 2); return v; }
    if (a <= ROM_SIZE - 2) { u16 v; memcpy(&v, rom + a, 2); return v; }
    fault_at = a;
    stop("an instruction is fetched from %08x (lr %08x)", a, LR);
    return 0xbe00;
}

/* ---- the stack pointers and the state register */
static inline int spsel(void) { return !cpu.handler && (cpu.control[cpu.secure] & 2); }
static void bank_out(void) { cpu.sp[cpu.secure][spsel()] = SP; }
static void bank_in(void) { SP = cpu.sp[cpu.secure][spsel()]; }

static u32 xpsr(void)
{
    return cpu.n << 31 | cpu.z << 30 | cpu.c << 29 | cpu.v << 28 | cpu.q << 27 | (cpu.it & 3) << 25 | 1u << 24 | cpu.ge << 16
           | (cpu.it >> 2) << 10 | cpu.ipsr;
}
static void set_flags(u32 x)
{
    cpu.n = x >> 31; cpu.z = x >> 30 & 1; cpu.c = x >> 29 & 1; cpu.v = x >> 28 & 1; cpu.q = x >> 27 & 1;
}

/* ---- exceptions */
static int raw_pri(int e) { return e == 1 ? -4 : e == 2 ? -2 : e == 3 ? -1 : cpu.pri[e]; }
static int run_pri(void)
{
    int p = 256;
    for (int e = 2; e < 80; e++)
        if (cpu.active[e] && raw_pri(e) < p) p = raw_pri(e);
    for (int s = 0; s < 2; s++) {
        if (cpu.basepri[s] && (int)cpu.basepri[s] < p) p = (int)cpu.basepri[s];
        if (cpu.primask[s] && p > 0) p = 0;
        if (cpu.faultmask[s] && p > -1) p = -1;
    }
    return p;
}
void cpu_irq(int irq, bool level)
{
    if (irq_line[irq] != level) { irq_line[irq] = level; irq_dirty = true; }
}
static int best_pending(void)
{
    int best = 0, bp = 256;
    if (cpu.pend_nmi) return 2;
    if (cpu.pend_svc) { best = 11; bp = raw_pri(11); }
    if (cpu.pend_sv && raw_pri(14) < bp) { best = 14; bp = raw_pri(14); }
    if (cpu.pend_st && raw_pri(15) < bp) { best = 15; bp = raw_pri(15); }
    for (int i = 0; i < 64; i++) {
        int e = 16 + i;
        if (irq_line[i] && !cpu.active[e]) cpu.pending[e] = true;
        if (cpu.pending[e] && cpu.enabled[e] && raw_pri(e) < bp) { best = e; bp = raw_pri(e); }
    }
    return best;
}

static void enter(int e, u32 ret)
{
    bool fp = cpu.control[cpu.secure] & 4;
    bool was_secure = cpu.secure;
    u32 sp = SP, frame = fp ? 0x68 : 0x20, align = sp >> 2 & 1;
    sp = (sp - frame) & ~7u;
    if (sp < cpu.splim[cpu.secure][spsel()]) stop("stack overflow on an interrupt: sp %08x", sp);
    u32 x = xpsr() | align << 9;
    wr32(sp, R[0]); wr32(sp + 4, R[1]); wr32(sp + 8, R[2]); wr32(sp + 12, R[3]); wr32(sp + 16, R[12]); wr32(sp + 20, LR);
    wr32(sp + 24, ret); wr32(sp + 28, x);
    if (fp) {
        for (int i = 0; i < 16; i++) wr32(sp + 32 + 4 * (u32)i, cpu.s[i]);
        wr32(sp + 96, cpu.fpscr);
        cpu.fpscr = cpu.fpdscr;
    }
    u32 exc = 0xffffff80u | (u32)was_secure << 6 | 1u << 5 | (fp ? 0 : 1u << 4) | (cpu.handler ? 0 : 1u << 3) | (u32)spsel() << 2;
    bool to_secure = !(e >= 16 && cpu.to_ns[e]) && !(e < 16 && !was_secure);
    if (was_secure && !to_secure) {                 /* the callee's registers are not for the other side to see */
        sp -= 40;
        wr32(sp, 0xfefa125b);
        for (int i = 4; i < 12; i++) wr32(sp + 8 + 4 * (u32)(i - 4), R[i]);
        exc &= ~(1u << 5);
        for (int i = 0; i < 13; i++) R[i] = 0;
    }
    SP = sp;
    bank_out();
    exc |= to_secure;
    cpu.handler = true;
    cpu.secure = to_secure;
    cpu.control[to_secure] &= ~4u;
    bank_in();
    LR = exc;
    cpu.ipsr = (u32)e;
    cpu.it = 0;
    cpu.active[e] = true;
    cpu.exclusive = false;
    cpu.event_flag = true;
    if (e >= 16) cpu.pending[e] = false;
    else if (e == 2) cpu.pend_nmi = false;
    else if (e == 11) cpu.pend_svc = false;
    else if (e == 14) cpu.pend_sv = false;
    else if (e == 15) cpu.pend_st = false;
    PC = rd32(cpu.vtor[to_secure] + 4 * (u32)e) & ~1u;
    now += 12 * cpu_tick;
}

static void leave(u32 exc)
{
    bool was = cpu.secure, to = exc >> 6 & 1;
    cpu.active[cpu.ipsr] = false;
    bank_out();
    cpu.handler = !(exc >> 3 & 1);
    cpu.secure = to;
    if (exc >> 3 & 1) cpu.control[to] = (cpu.control[to] & ~2u) | (exc >> 1 & 2);
    bank_in();
    u32 sp = SP;
    if (to && !was && !(exc >> 5 & 1)) {
        for (int i = 4; i < 12; i++) R[i] = rd32(sp + 8 + 4 * (u32)(i - 4));
        sp += 40;
    }
    R[0] = rd32(sp); R[1] = rd32(sp + 4); R[2] = rd32(sp + 8); R[3] = rd32(sp + 12); R[12] = rd32(sp + 16); LR = rd32(sp + 20);
    PC = rd32(sp + 24) & ~1u;
    u32 x = rd32(sp + 28);
    bool fp = !(exc >> 4 & 1);
    if (fp) {
        for (int i = 0; i < 16; i++) cpu.s[i] = rd32(sp + 32 + 4 * (u32)i);
        cpu.fpscr = rd32(sp + 96);
    }
    cpu.control[to] = (cpu.control[to] & ~4u) | (fp ? 4 : 0);
    SP = (sp + (fp ? 0x68 : 0x20)) | (x >> 9 & 1) << 2;
    set_flags(x);
    cpu.ge = x >> 16 & 15;
    cpu.it = (x >> 25 & 3) | (x >> 10 & 63) << 2;
    cpu.ipsr = x & 511;
    cpu.exclusive = false;
    cpu.event_flag = true;
    irq_dirty = true;
    now += 10 * cpu_tick;
    if (cpu.ipsr == 0 && cpu.handler) stop("an interrupt returns to a handler that is none");
}

static void bx(u32 to)
{
    if (cpu.handler && to >= 0xffffff00u) { leave(to); return; }
    if ((to & 0xfffffffeu) == 0xfeffffffu - 1 + 0 || to == 0xfeffffffu) {           /* FNC_RETURN: back to the secure caller */
        bank_out();
        cpu.secure = true;
        bank_in();
        PC = rd32(SP) & ~1u;
        cpu.ipsr = rd32(SP + 4) & 511;
        SP += 8;
        return;
    }
    if (!(to & 1)) stop("a branch to %08x, which is not Thumb (from %08x)", to, PC);
    PC = to & ~1u;
}
static void bxns(u32 to, bool link, u32 next)
{
    if (to & 1) { if (link) LR = next | 1; PC = to & ~1u; return; }
    if (link) {
        SP -= 8;
        wr32(SP, next | 1);
        wr32(SP + 4, cpu.ipsr);
        LR = 0xfeffffffu;
    }
    bank_out();
    cpu.secure = false;
    bank_in();
    PC = to;
}

/* ---- arithmetic */
static inline u32 addc(u32 a, u32 b, u32 c, bool f)
{
    u64 u = (u64)a + b + c;
    u32 r = (u32)u;
    if (f) { cpu.n = r >> 31; cpu.z = !r; cpu.c = (u32)(u >> 32); cpu.v = (~(a ^ b) & (a ^ r)) >> 31; }
    return r;
}
static inline void nz(u32 r) { cpu.n = r >> 31; cpu.z = !r; }
static inline u32 ror(u32 x, u32 n) { n &= 31; return n ? x >> n | x << (32 - n) : x; }
static u32 shift(int type, u32 x, u32 n, u32 *c)    /* n as decoded; type 4: RRX */
{
    switch (type) {
    case 0: if (!n) return x; *c = n <= 32 ? x >> (32 - n) & 1 : 0; return n < 32 ? x << n : 0;
    case 1: if (!n) return x; *c = n <= 32 ? x >> (n - 1) & 1 : 0; return n < 32 ? x >> n : 0;
    case 2: if (!n) return x; if (n > 31) { *c = x >> 31; return (u32)((s32)x >> 31); } *c = x >> (n - 1) & 1; return (u32)((s32)x >> n);
    case 3: if (!n) return x; x = ror(x, n); *c = x >> 31; return x;
    default: { u32 r = *c << 31 | x >> 1; *c = x & 1; return r; }
    }
}
static u32 shift_imm(int type, u32 imm, u32 x, u32 *c)
{
    if (!imm && type) { if (type == 3) type = 4; else imm = 32; }
    return shift(type, x, imm, c);
}
static bool cond(u32 k)
{
    bool r;
    switch (k >> 1) {
    case 0: r = cpu.z; break;
    case 1: r = cpu.c; break;
    case 2: r = cpu.n; break;
    case 3: r = cpu.v; break;
    case 4: r = cpu.c && !cpu.z; break;
    case 5: r = cpu.n == cpu.v; break;
    case 6: r = cpu.n == cpu.v && !cpu.z; break;
    default: return true;
    }
    return k & 1 ? !r : r;
}
static u32 expand(u32 i12, u32 *c)
{
    u32 b = i12 & 255;
    if (i12 >> 10 == 0)
        switch (i12 >> 8 & 3) {
        case 0: return b;
        case 1: return b << 16 | b;
        case 2: return b << 24 | b << 8;
        default: return b * 0x01010101u;
        }
    u32 r = ror(0x80 | (i12 & 127), i12 >> 7);
    *c = r >> 31;
    return r;
}
static s32 ssat(s64 x, int bits) { s64 m = ((s64)1 << (bits - 1)) - 1; if (x > m) { cpu.q = 1; return (s32)m; } if (x < -m - 1) { cpu.q = 1; return (s32)(-m - 1); } return (s32)x; }
static u32 usat(s64 x, int bits) { s64 m = ((s64)1 << bits) - 1; if (x > m) { cpu.q = 1; return (u32)m; } if (x < 0) { cpu.q = 1; return 0; } return (u32)x; }

static void undefined(u32 pc, u32 a, u32 b) { stop("an instruction this emulator does not know, %04x %04x at %08x", a, b, pc); }

/* ---- the FPU */
static inline float f32(u32 x) { float f; memcpy(&f, &x, 4); return f; }
static inline u32 u32f(float f) { u32 x; memcpy(&x, &f, 4); if ((x & 0x7fffffff) > 0x7f800000 && cpu.fpscr >> 25 & 1) return 0x7fc00000; return x; }
static inline bool fnan(u32 x) { return (x & 0x7fffffff) > 0x7f800000; }
static u32 nan2(u32 a, u32 b) { u32 x = fnan(a) && !(a & 0x400000) ? a : fnan(b) && !(b & 0x400000) ? b : fnan(a) ? a : b; return cpu.fpscr >> 25 & 1 ? 0x7fc00000 : x | 0x400000; }
static u32 res(float f) { u32 x; memcpy(&x, &f, 4); return fnan(x) ? 0x7fc00000 : x; }
#define FOP2(a, b, expr) (fnan(a) || fnan(b) ? nan2(a, b) : res(expr))
static void fcmp(u32 a, u32 b)
{
    float x = f32(a), y = f32(b);
    u32 f = fnan(a) || fnan(b) ? 3 : x == y ? 6 : x < y ? 8 : 2;
    cpu.fpscr = (cpu.fpscr & 0x0fffffff) | f << 28;
}
static double rint_mode(double x, int mode)         /* 0 nearest even, 1 up, 2 down, 3 to zero, 4 away from zero */
{
    switch (mode) {
    case 0: { double f = floor(x), d = x - f; return d < 0.5 ? f : d > 0.5 ? f + 1 : fmod(f, 2) ? f + 1 : f; }
    case 1: return ceil(x);
    case 2: return floor(x);
    case 3: return trunc(x);
    default: return x < 0 ? -floor(-x + 0.5) : floor(x + 0.5);
    }
}
static u32 to_int(double x, bool uns, int mode)
{
    if (x != x) return 0;
    double r = rint_mode(x, mode);
    if (uns) return r <= 0 ? 0 : r >= 4294967295.0 ? 0xffffffffu : (u32)r;
    return r <= -2147483648.0 ? 0x80000000u : r >= 2147483647.0 ? 0x7fffffffu : (u32)(s32)r;
}
static u32 fp_imm(u32 i) { return (i & 0x80) << 24 | (i & 0x40 ? 0x3e000000u : 0x40000000u) | (i & 0x3f) << 19; }

static u32 half_to_single(u32 h)
{
    u32 s = (h & 0x8000) << 16, e = h >> 10 & 31, m = h & 1023;
    if (e == 31) return m ? (cpu.fpscr >> 25 & 1 ? 0x7fc00000 : s | 0x7fc00000 | m << 13) : s | 0x7f800000;
    if (!e) return u32f((s ? -1.0f : 1.0f) * (float)m * 0x1p-24f);
    return s | (e + 112) << 23 | m << 13;
}
static u32 single_to_half(u32 x)
{
    u32 s = x >> 16 & 0x8000;
    if (fnan(x)) return cpu.fpscr >> 25 & 1 ? 0x7e00 : s | 0x7e00 | (x >> 13 & 0x1ff);
    double a = fabs((double)f32(x));
    if (a >= 65520) return s | 0x7c00;
    if (a < 0x1p-14) return s | (u32)rint_mode(a * 0x1p24, 0);
    int e; double m = frexp(a, &e);
    u32 r = (u32)rint_mode(m * 2048, 0);
    return s | (((u32)(e + 14) << 10) + r - 1024);
}

/* ---- the coprocessors */
#include "copro.h"

static void vfp(u32 pc, u32 a, u32 b)
{
    if ((cpu.cpacr >> 20 & 3) == 0) { stop("the FPU is used before it is enabled, at %08x", pc); return; }
    cpu.control[cpu.secure] |= 4;
    if (cpu.secure) cpu.control[1] |= 8;
    u32 *S = cpu.s;
    bool dbl = b >> 8 & 1;
    u32 vd = (b >> 12 & 15) << 1 | (a >> 6 & 1), vn = (a & 15) << 1 | (b >> 7 & 1), vm = (b & 15) << 1 | (b >> 5 & 1);
    if ((a & 0xfe00) == 0xfe00 && (b & 0x0e00) == 0x0a00) {     /* FPv5 */
        if (dbl) { undefined(pc, a, b); return; }
        if (!(a & 0x80)) {
            static const u8 k[4] = {0, 6, 10, 12};
            S[vd] = cond(k[a >> 4 & 3]) ? S[vn] : S[vm];
        } else if ((a & 0xb0) == 0x80) {
            u32 x = S[vn], y = S[vm];
            bool min = b >> 6 & 1;
            if (fnan(x) && fnan(y)) S[vd] = nan2(x, y);
            else if ((fnan(x) && !(x & 0x400000)) || (fnan(y) && !(y & 0x400000))) S[vd] = nan2(x, y);
            else if (fnan(x)) S[vd] = y;
            else if (fnan(y)) S[vd] = x;
            else if (f32(x) == f32(y)) S[vd] = min ? x | y : x & y;
            else S[vd] = (f32(x) < f32(y)) == min ? x : y;
        } else if ((a & 0xbf) >= 0xb8 && (b & 0x40)) {
            static const int mode[4] = {4, 0, 1, 2};
            int m = mode[a & 3];
            if (a & 4) S[vd] = to_int(f32(S[vm]), !(b & 0x80), m);
            else S[vd] = fnan(S[vm]) ? nan2(S[vm], S[vm]) : (res((float)rint_mode(f32(S[vm]), m)) & 0x7fffffff) | (S[vm] & 0x80000000);
        } else undefined(pc, a, b);
        return;
    }
    if ((a & 0x0f00) == 0x0e00 && !(b & 0x10)) {                /* data processing */
        u32 op = (a >> 4 & 11), T = b >> 6 & 1;
        if (dbl) { undefined(pc, a, b); return; }
        u32 x = S[vn], y = S[vm], d = S[vd];
        switch (op) {
        case 0: { u32 p = FOP2(x, y, f32(x) * f32(y)); if (T) p ^= 0x80000000; S[vd] = FOP2(d, p, f32(d) + f32(p)); break; }
        case 1: { u32 p = FOP2(x, y, f32(x) * f32(y)); if (T) p ^= 0x80000000; u32 e = d ^ 0x80000000; S[vd] = FOP2(e, p, f32(e) + f32(p)); break; }
        case 2: { u32 p = FOP2(x, y, f32(x) * f32(y)); S[vd] = T ? p ^ 0x80000000 : p; break; }
        case 3: S[vd] = T ? FOP2(x, y, f32(x) - f32(y)) : FOP2(x, y, f32(x) + f32(y)); break;
        case 8: S[vd] = FOP2(x, y, f32(x) / f32(y)); now += 12 * cpu_tick; break;
        case 9: case 10: {                                      /* VFNMA/S, VFMA/S */
            if (op == 9) d ^= 0x80000000;
            if (T) x ^= 0x80000000;
            if (fnan(d) || fnan(x) || fnan(y)) S[vd] = fnan(d) && !(d & 0x400000) ? nan2(d, d) : fnan(x) || fnan(y) ? (fnan(d) && !((fnan(x) && !(x & 0x400000)) || (fnan(y) && !(y & 0x400000))) ? nan2(d, d) : nan2(x, y)) : nan2(d, d);
            else S[vd] = res(fmaf(f32(x), f32(y), f32(d)));
            break; }
        case 11: {
            u32 o2 = a & 15, N = b >> 7 & 1;
            if (!T) { S[vd] = fp_imm((a & 15) << 4 | (b & 15)); break; }
            switch (o2) {
            case 0: S[vd] = N ? y & 0x7fffffff : y; break;
            case 1: if (!N) S[vd] = y ^ 0x80000000; else { S[vd] = fnan(y) ? nan2(y, y) : res(sqrtf(f32(y))); now += 12 * cpu_tick; } break;
            case 2: S[vd] = half_to_single(N ? y >> 16 : y & 0xffff); break;
            case 3: { u32 h = single_to_half(y); S[vd] = N ? (d & 0xffff) | h << 16 : (d & 0xffff0000) | h; break; }
            case 4: fcmp(d, y); break;
            case 5: fcmp(d, 0); break;
            case 6: case 7: {
                int m = o2 == 6 && N ? 3 : (int)(cpu.fpscr >> 22 & 3);
                S[vd] = fnan(y) ? nan2(y, y) : (res((float)rint_mode(f32(y), m)) & 0x7fffffff) | (y & 0x80000000);
                break; }
            case 8: S[vd] = N ? u32f((float)(s32)y) : u32f((float)y); break;
            case 10: case 11: case 14: case 15: {               /* fixed point, in place */
                bool uns = o2 & 1, wide = N;
                int frac = (wide ? 32 : 16) - (int)((b & 15) << 1 | (b >> 5 & 1));
                if (o2 < 12) {
                    double v = wide ? (uns ? (double)d : (double)(s32)d) : (uns ? (double)(u16)d : (double)(int16_t)d);
                    S[vd] = u32f((float)ldexp(v, -frac));
                } else {
                    double v = fnan(d) ? 0 : trunc(ldexp(f32(d), frac));
                    if (wide) S[vd] = to_int(v, uns, 3);
                    else if (uns) S[vd] = v <= 0 ? 0 : v >= 65535 ? 65535 : (u32)v;
                    else S[vd] = (u32)(s32)(v <= -32768 ? -32768 : v >= 32767 ? 32767 : v);
                }
                break; }
            case 12: S[vd] = to_int(f32(y), true, N ? 3 : (int)(cpu.fpscr >> 22 & 3)); break;
            case 13: S[vd] = to_int(f32(y), false, N ? 3 : (int)(cpu.fpscr >> 22 & 3)); break;
            default: undefined(pc, a, b);
            }
            break; }
        default: undefined(pc, a, b);
        }
        return;
    }
    if ((a & 0x0f00) == 0x0e00) {                               /* one core register */
        u32 rt = b >> 12 & 15;
        if ((a & 0xe0) == 0xe0) {
            u32 reg = a & 15;
            if (a & 0x10) {
                if (reg == 1) { if (rt == 15) set_flags((cpu.fpscr & 0xf0000000) | cpu.q << 27); else R[rt] = cpu.fpscr; }
                else R[rt] = reg == 0 ? 0x410fd213 : reg == 7 ? 0x10110021 : reg == 6 ? 0x11000011 : reg == 5 ? 0x40 : 0;
            } else if (reg == 1) cpu.fpscr = R[rt] & 0xf7c0009f;
            return;
        }
        if (dbl) {                                              /* half a double register */
            u32 i = ((a & 15) | (b >> 3 & 16)) * 2 + (a >> 5 & 1);
            if (a & 0x10) R[rt] = S[i & 31]; else S[i & 31] = R[rt];
        } else if (a & 0x10) R[rt] = S[vn]; else S[vn] = R[rt];
        return;
    }
    if ((a & 0x0fe0) == 0x0c40) {                               /* two core registers */
        u32 rt = b >> 12 & 15, rt2 = a & 15, m = dbl ? ((b & 15) | (b >> 1 & 16)) * 2 : vm;
        if (a & 0x10) { R[rt] = S[m & 31]; R[rt2] = S[(m + 1) & 31]; } else { S[m & 31] = R[rt]; S[(m + 1) & 31] = R[rt2]; }
        return;
    }
    if ((a & 0x0e00) == 0x0c00) {                               /* loads and stores */
        u32 rn = a & 15, imm = (b & 255) * 4, base = rn == 15 ? (pc + 4) & ~3u : R[rn];
        u32 d = dbl ? ((b >> 12 & 15) | (a >> 2 & 16)) * 2 : vd;
        if ((a & 0x120) == 0x100) {                             /* VLDR, VSTR */
            u32 at = a & 0x80 ? base + imm : base - imm;
            for (int i = 0; i <= dbl; i++, at += 4)
                if (a & 0x10) S[(d + (u32)i) & 31] = rd32(at); else wr32(at, S[(d + (u32)i) & 31]);
            now += (1 + dbl) * cpu_tick;
            return;
        }
        u32 n = b & 255, at = a & 0x100 ? base - imm : base;
        if (dbl) n &= ~1u;
        for (u32 i = 0; i < n; i++, at += 4)
            if (a & 0x10) S[(d + i) & 31] = rd32(at); else wr32(at, S[(d + i) & 31]);
        if (a & 0x20) R[rn] = a & 0x100 ? base - imm : base + imm;
        now += n * cpu_tick;
        return;
    }
    undefined(pc, a, b);
}

/* ---- MRS, MSR */
static u32 mrs(u32 y)
{
    int s = cpu.secure;
    if (y >= 0x88) { s = 0; y -= 0x80; }
    switch (y) {
    case 0: case 1: case 2: case 3: return (y & 1 ? cpu.ipsr : 0) | (y < 4 && !(y & 4) ? xpsr() & 0xf80f0000 : 0);
    case 5: case 6: case 7: return y & 1 ? cpu.ipsr : 0;
    case 8: return s == cpu.secure && !spsel() ? SP : cpu.sp[s][0];
    case 9: return s == cpu.secure && spsel() ? SP : cpu.sp[s][1];
    case 10: return cpu.splim[s][0];
    case 11: return cpu.splim[s][1];
    case 16: return cpu.primask[s];
    case 17: case 18: return cpu.basepri[s];
    case 19: return cpu.faultmask[s];
    case 20: return cpu.control[s] & (s ? 15 : 7);
    }
    return 0;
}
static void msr(u32 y, u32 mask, u32 v)
{
    int s = cpu.secure;
    if (y >= 0x88) { s = 0; y -= 0x80; }
    switch (y) {
    case 0: case 1: case 2: case 3:
        if (mask & 2) set_flags(v);
        if (mask & 1) cpu.ge = v >> 16 & 15;
        break;
    case 8: if (s == cpu.secure && !spsel()) SP = v & ~3u; else cpu.sp[s][0] = v & ~3u; break;
    case 9: if (s == cpu.secure && spsel()) SP = v & ~3u; else cpu.sp[s][1] = v & ~3u; break;
    case 10: cpu.splim[s][0] = v & ~7u; break;
    case 11: cpu.splim[s][1] = v & ~7u; break;
    case 16: cpu.primask[s] = v & 1; irq_dirty = true; break;
    case 17: cpu.basepri[s] = v & 0xf0; irq_dirty = true; break;
    case 18: if ((v & 0xf0) && (!cpu.basepri[s] || (v & 0xf0) < cpu.basepri[s])) cpu.basepri[s] = v & 0xf0; irq_dirty = true; break;
    case 19: cpu.faultmask[s] = v & 1; irq_dirty = true; break;
    case 20:
        if (s == cpu.secure) bank_out();
        cpu.control[s] = v & (s ? 15 : 7);
        if (s == cpu.secure) bank_in();
        break;
    }
}

/* The MPU's registers, one set a side. It is not enforced: nothing here relies on a fault */
static struct { u32 ctrl, rnr, rbar[8], rlar[8], mair[2]; } mpu[2];
static u32 *mpu_reg(int s, u32 a)
{
    if (a == 0xe000ed94) return &mpu[s].ctrl;
    if (a == 0xe000ed98) return &mpu[s].rnr;
    if (a >= 0xe000ed9c && a < 0xe000edbc) { u32 k = (a - 0xe000ed9c) / 8, r = k ? (mpu[s].rnr & 4) + k : mpu[s].rnr & 7; return (a - 0xe000ed9c) & 4 ? &mpu[s].rlar[r] : &mpu[s].rbar[r]; }
    if (a == 0xe000edc0 || a == 0xe000edc4) return &mpu[s].mair[a >> 2 & 1];
    return NULL;
}
/* What the security units say of an address: for TT and for a branch that changes sides */
static u32 tt(u32 a, int side)
{
    u32 region = 0, rv = 0, ns = 0, nsc = 0;
    if (cpu.sau_ctrl & 1) {
        for (u32 i = 0; i < 8; i++)
            if ((cpu.sau_rlar[i] & 1) && a >= (cpu.sau_rbar[i] & ~31u) && a <= (cpu.sau_rlar[i] | 31)) {
                region = i; rv = 1; ns = !(cpu.sau_rlar[i] & 2); nsc = !!(cpu.sau_rlar[i] & 2);
            }
    } else ns = cpu.sau_ctrl >> 1 & 1;
    (void)nsc;
    /* the IDAU, data sheet 10.2.2: the ROM's gateways are secure whatever the SAU says, its first part and the peripherals are of the asking side */
    u32 ir = 0;
    if (a >= 0x7e00 && a < 0x8000) { ns = 0; ir = 1u << 23 | 2u << 24; }
    else if (a < 0x7e00 || a >> 28 == 4 || a >> 28 == 5 || a >> 28 == 0xd) ns = !cpu.secure;
    u32 mr = 0, may = 3;                            /* and the MPU of this side */
    if (mpu[side].ctrl & 1)
        for (u32 i = 0; i < 8; i++)
            if ((mpu[side].rlar[i] & 1) && a >= (mpu[side].rbar[i] & ~31u) && a <= (mpu[side].rlar[i] | 31)) { mr = i | 1u << 16; may = mpu[side].rbar[i] & 4 ? 1 : 3; }
    return mr | region << 8 | rv << 17 | may << 18 | (ns ? 3u << 20 : 0) | (ns ? 0 : 1u << 22) | ir;
}

/* ---- the 32-bit instructions */
static u32 dp(u32 pc, u32 op, u32 rn, u32 rd, u32 x, bool f, u32 sc)
{
    u32 n = rn == 15 && (op == 2 || op == 3) ? 0 : R[rn], r;
    switch (op) {
    case 0: r = n & x; break;
    case 1: r = n & ~x; break;
    case 2: r = rn == 15 ? x : n | x; break;
    case 3: r = rn == 15 ? ~x : n | ~x; break;
    case 4: r = n ^ x; break;
    case 8: r = addc(n, x, 0, f); if (!(rd == 15 && f)) R[rd] = r; return 0;
    case 10: r = addc(n, x, cpu.c, f); R[rd] = r; return 0;
    case 11: r = addc(n, ~x, cpu.c, f); R[rd] = r; return 0;
    case 13: r = addc(n, ~x, 1, f); if (!(rd == 15 && f)) R[rd] = r; return 0;
    case 14: r = addc(~n, x, 1, f); R[rd] = r; return 0;
    default: undefined(pc, op, rn); return 0;
    }
    if (f) { nz(r); cpu.c = sc; }
    if (!(rd == 15 && f)) R[rd] = r;
    return 0;
}

static void ls_check(u32 rn)                                    /* a stack pointer that a store has moved */
{
    if (rn == 13 && SP < cpu.splim[cpu.secure][spsel()]) stop("stack overflow: sp %08x under its limit, near %08x", SP, PC);
}

static void ldst(u32 pc, u32 a, u32 b)
{
    u32 rn = a & 15, rt = b >> 12 & 15, size = a >> 5 & 3, load = a >> 4 & 1, sgn = a >> 8 & 1, at, wb = 0, wba = 0;
    if (rn == 15 && load) { u32 p = (pc + 4) & ~3u; at = a & 0x80 ? p + (b & 4095) : p - (b & 4095); }
    else if (a & 0x80) at = R[rn] + (b & 4095);
    else if (!(b & 0x800)) at = R[rn] + (R[b & 15] << (b >> 4 & 3));
    else {
        u32 imm = b & 255, off = b & 0x200 ? R[rn] + imm : R[rn] - imm;
        at = b & 0x400 ? off : R[rn];
        if (b & 0x100) { wb = 1; wba = off; }
        if ((b & 0x700) == 0x600) at = R[rn] + imm;             /* LDRT and friends */
    }
    now += cpu_tick;
    if (!load) {
        u32 v = R[rt];
        if (wb) { R[rn] = wba; ls_check(rn); }
        if (size == 0) wr8(at, v); else if (size == 1) wr16(at, v); else wr32(at, v);
        return;
    }
    if (rt == 15 && size < 2) return;                           /* PLD, PLI */
    u32 v = size == 0 ? rd8(at) : size == 1 ? rd16(at) : rd32(at);
    if (sgn) v = size == 0 ? (u32)(int8_t)v : (u32)(int16_t)v;
    if (wb) R[rn] = wba;
    if (rt == 15) bx(v); else R[rt] = v;
}

static u32 par(u32 a, u32 b, u32 x, u32 y)                      /* the parallel additions: a: op, b: S, Q, SH, U, UQ, UH */
{
    int uns = b >> 2 & 1, kind = b & 3;
    u32 r = 0, ge = 0;
    if (a == 0 || a == 4)
        for (int i = 0; i < 4; i++) {
            int p = uns ? (int)(x >> 8 * i & 255) : (int8_t)(x >> 8 * i), q = uns ? (int)(y >> 8 * i & 255) : (int8_t)(y >> 8 * i);
            int s = a == 0 ? p + q : p - q;
            if (uns ? (a == 0 ? s >= 256 : s >= 0) : s >= 0) ge |= 1u << i;
            if (kind == 1) s = uns ? (s > 255 ? 255 : s < 0 ? 0 : s) : (s > 127 ? 127 : s < -128 ? -128 : s);
            if (kind == 2) s >>= 1;
            r |= (u32)(s & 255) << 8 * i;
        }
    else
        for (int i = 0; i < 2; i++) {
            int j = a == 2 || a == 6 ? !i : i;                  /* ASX, SAX: crossed */
            int p = uns ? (int)(x >> 16 * i & 65535) : (int16_t)(x >> 16 * i), q = uns ? (int)(y >> 16 * j & 65535) : (int16_t)(y >> 16 * j);
            bool add = a == 1 || (a == 2 && i) || (a == 6 && !i);
            int s = add ? p + q : p - q;
            if (uns ? (add ? s >= 65536 : s >= 0) : s >= 0) ge |= 3u << 2 * i;
            if (kind == 1) s = uns ? (s > 65535 ? 65535 : s < 0 ? 0 : s) : (s > 32767 ? 32767 : s < -32768 ? -32768 : s);
            if (kind == 2) s >>= 1;
            r |= (u32)(s & 65535) << 16 * i;
        }
    if (kind == 0) cpu.ge = ge;
    return r;
}

static void mul32(u32 pc, u32 a, u32 b)
{
    u32 rn = R[a & 15], rm = R[b & 15], ra = b >> 12 & 15, rd = b >> 8 & 15, o1 = a >> 4 & 7, o2 = b >> 4 & 15;
    u32 A = ra == 15 ? 0 : R[ra];
    switch (o1) {
    case 0: if (o2 == 0) R[rd] = rn * rm + A; else if (o2 == 1) R[rd] = A - rn * rm; else goto bad; return;
    case 1: {
        s32 p = (int16_t)(o2 & 2 ? rn >> 16 : rn) * (int16_t)(o2 & 1 ? rm >> 16 : rm);
        if (o2 & 12) goto bad;
        s64 s = (s64)p + (s32)A; if (s != (s32)s) cpu.q = 1; R[rd] = (u32)s; return; }
    case 2: case 4: {
        if (o2 & 14) goto bad;
        u32 m = o2 & 1 ? ror(rm, 16) : rm;
        s64 p = (s64)((int16_t)rn * (int16_t)m), q = (s64)((int16_t)(rn >> 16) * (int16_t)(m >> 16));
        s64 s = (o1 == 2 ? p + q : p - q) + (s32)A; if (s != (s32)s) cpu.q = 1; R[rd] = (u32)s; return; }
    case 3: {
        if (o2 & 14) goto bad;
        s64 s = (((s64)(s32)rn * (int16_t)(o2 & 1 ? rm >> 16 : rm)) >> 16) + (s32)A; if (s != (s32)s) cpu.q = 1; R[rd] = (u32)s; return; }
    case 5: case 6: {
        if (o2 & 14) goto bad;
        s64 p = (s64)(s32)rn * (s32)rm, x = (s64)((u64)A << 32);
        s64 s = o1 == 5 ? (s64)((u64)x + (u64)p) : (s64)((u64)x - (u64)p);
        if (o2 & 1) s = (s64)((u64)s + 0x80000000u);
        R[rd] = (u32)((u64)s >> 32); return; }
    case 7: {
        u32 s = A; if (o2) goto bad;
        for (int i = 0; i < 4; i++) { int d = (int)(rn >> 8 * i & 255) - (int)(rm >> 8 * i & 255); s += (u32)(d < 0 ? -d : d); }
        R[rd] = s; return; }
    }
bad:
    undefined(pc, a, b);
}

static void mull(u32 pc, u32 a, u32 b)
{
    u32 rn = R[a & 15], rm = R[b & 15], lo = b >> 12 & 15, hi = b >> 8 & 15, o1 = a >> 4 & 7, o2 = b >> 4 & 15;
    u64 acc = (u64)R[hi] << 32 | R[lo], r;
    if (o1 == 1 && o2 == 15) { now += 5 * cpu_tick; R[hi] = !rm ? 0 : rn == 0x80000000u && rm == 0xffffffffu ? rn : (u32)((s32)rn / (s32)rm); return; }
    if (o1 == 3 && o2 == 15) { now += 5 * cpu_tick; R[hi] = rm ? rn / rm : 0; return; }
    if (o1 == 0 && !o2) r = (u64)((s64)(s32)rn * (s32)rm);
    else if (o1 == 2 && !o2) r = (u64)rn * rm;
    else if (o1 == 4 && !o2) r = acc + (u64)((s64)(s32)rn * (s32)rm);
    else if (o1 == 6 && !o2) r = acc + (u64)rn * rm;
    else if (o1 == 6 && o2 == 6) r = (u64)rn * rm + R[hi] + R[lo];
    else if (o1 == 4 && (o2 & 12) == 8) r = acc + (u64)(s64)((int16_t)(o2 & 2 ? rn >> 16 : rn) * (int16_t)(o2 & 1 ? rm >> 16 : rm));
    else if ((o1 == 4 || o1 == 5) && (o2 & 14) == 12) {
        u32 m = o2 & 1 ? ror(rm, 16) : rm;
        s64 p = (int16_t)rn * (int16_t)m, q = (int16_t)(rn >> 16) * (int16_t)(m >> 16);
        r = acc + (u64)(o1 == 4 ? p + q : p - q);
    } else { undefined(pc, a, b); return; }
    R[lo] = (u32)r; R[hi] = (u32)(r >> 32);
}

static void thumb32(u32 pc, u32 a)
{
    u32 b = fetch16(pc + 2), rn = a & 15, rd = b >> 8 & 15;
    PC = pc + 4;
    if (a == 0xe97f && b == 0xe97f) {                           /* SG: a gateway into the secure side */
        if (!cpu.secure) { bank_out(); cpu.secure = true; bank_in(); LR &= ~1u; }
        return;
    }
    switch (a >> 9 & 15) {
    case 4: case 0:                                             /* 1110 100x: multiple, dual, exclusive */
        if (!(a & 0x40)) {
            u32 list = b, load = a >> 4 & 1, wback = a >> 5 & 1, n = (u32)__builtin_popcount(list), at;
            bool ia = (a >> 7 & 3) == 1;
            if (!ia && (a >> 7 & 3) != 2) break;
            at = ia ? R[rn] : R[rn] - 4 * n;
            u32 end = ia ? R[rn] + 4 * n : at;
            now += n * cpu_tick;
            if (load) {
                u32 v[16];
                for (int i = 0; i < 16; i++) if (list >> i & 1) { v[i] = rd32(at); at += 4; }
                if (wback) R[rn] = end;
                for (int i = 0; i < 15; i++) if (list >> i & 1) R[i] = v[i];
                if (list >> 15) bx(v[15]);
            } else {
                for (int i = 0; i < 16; i++) if (list >> i & 1) { wr32(at, R[i]); at += 4; }
                if (wback) { R[rn] = end; ls_check(rn); }
            }
            return;
        }
        if ((a & 0x120) == 0 && (a & 0xffc0) == 0xe840 && (a & 0x80) == 0) {                                 /* STREX, LDREX, TT */
            if (!(a & 0x10) && (b & 0xf03f) == 0xf000) { R[rd] = tt(R[rn], b & 0x80 ? 0 : cpu.secure); return; }
            u32 at = R[rn] + (b & 255) * 4;
            if (a & 0x10) { R[b >> 12] = rd32(at); cpu.exclusive = true; cpu.exclusive_at = at; }
            else { bool ok = cpu.exclusive; if (ok) wr32(at, R[b >> 12]); R[rd] = !ok; cpu.exclusive = false; }
            now += cpu_tick;
            return;
        }
        if ((a & 0xffe0) == 0xe8c0) {
            u32 o = b >> 4 & 15, at = R[rn], rt = b >> 12;
            if (o < 2) {                                        /* TBB, TBH */
                u32 base = rn == 15 ? pc + 4 : R[rn], i = R[b & 15];
                PC = pc + 4 + 2 * (o ? rd16(base + 2 * i) : rd8(base + i));
                now += 3 * cpu_tick;
                return;
            }
            int sz = o & 3; bool ex = o & 4;                    /* 4 5 6: exclusive; 8 9 a: acquire/release; c d e: both */
            if (sz == 3 || (o & 12) == 0) break;
            now += cpu_tick;
            if (a & 0x10) {
                R[rt] = sz == 0 ? rd8(at) : sz == 1 ? rd16(at) : rd32(at);
                if (ex) { cpu.exclusive = true; cpu.exclusive_at = at; }
            } else {
                bool ok = !ex || cpu.exclusive;
                if (ok) { if (sz == 0) wr8(at, R[rt]); else if (sz == 1) wr16(at, R[rt]); else wr32(at, R[rt]); }
                if (ex) { R[b & 15] = !ok; cpu.exclusive = false; }
            }
            return;
        }
        {                                                       /* LDRD, STRD */
            u32 base = rn == 15 ? (pc + 4) & ~3u : R[rn], off = a & 0x80 ? base + (b & 255) * 4 : base - (b & 255) * 4, at = a & 0x100 ? off : base;
            now += 2 * cpu_tick;
            if (a & 0x10) { u32 v = rd32(at), w = rd32(at + 4); if (a & 0x20) R[rn] = off; R[b >> 12] = v; R[rd] = w; }
            else { u32 v = R[b >> 12], w = R[rd]; if (a & 0x20) { R[rn] = off; ls_check(rn); } wr32(at, v); wr32(at + 4, w); }
            return;
        }
    case 5: {                                                   /* 1110 101x: shifted register */
        u32 op = a >> 5 & 15, c = cpu.c, imm = (b >> 10 & 28) | (b >> 6 & 3), type = b >> 4 & 3;
        if (op == 6) {                                          /* PKHBT, PKHTB */
            u32 dummy = 0, x = shift_imm((int)type, imm, R[b & 15], &dummy);
            R[rd] = type & 2 ? (R[rn] & 0xffff0000) | (x & 0xffff) : (x & 0xffff0000) | (R[rn] & 0xffff);
            return;
        }
        u32 x = shift_imm((int)type, imm, R[b & 15], &c);
        dp(pc, op, rn, rd, x, a >> 4 & 1, c);
        return; }
    case 6: case 7: case 14: case 15: {                         /* coprocessors and the FPU */
        u32 cp = b >> 8 & 15;
        if (cp == 10 || cp == 11) vfp(pc, a, b); else copro(pc, a, b, (int)cp);
        return; }
    case 8: case 9: case 10: case 11:                           /* 1111 0xxx */
        if (b & 0x8000) {
            u32 s = a >> 10 & 1, j1 = b >> 13 & 1, j2 = b >> 11 & 1;
            if ((b & 0x5000) == 0) {
                if ((a & 0x380) != 0x380) {                     /* a conditional branch */
                    u32 off = (a & 63) << 12 | (b & 0x7ff) << 1 | j1 << 18 | j2 << 19 | (s ? 0xfff00000u : 0);
                    if (cond(a >> 6 & 15)) { PC = pc + 4 + off; now += cpu_tick; }
                    return;
                }
                switch (a >> 4 & 127) {
                case 0x38: case 0x39: msr(b & 255, b >> 10 & 3, R[rn]); return;
                case 0x3a:
                    if (b & 0x700) return;
                    switch (b & 255) {
                    case 0: case 1: return;
                    case 2: if (cpu.event_flag) cpu.event_flag = false; else cpu.asleep = true; return;
                    case 3: cpu.asleep = true; return;
                    case 4: cpu.event_flag = true; return;
                    }
                    return;
                case 0x3b: if ((b >> 4 & 15) == 2) cpu.exclusive = false; return;       /* CLREX, DSB, DMB, ISB */
                case 0x3e: case 0x3f: R[rd] = mrs(b & 255); return;
                }
                break;
            }
            u32 i1 = !(j1 ^ s), i2 = !(j2 ^ s), off = (a & 1023) << 12 | (b & 0x7ff) << 1 | i2 << 22 | i1 << 23 | (s ? 0xff000000u : 0);
            if (b & 0x4000) LR = (pc + 4) | 1;
            if (!(b & 0x1000)) break;                           /* BLX to Arm code */
            PC = pc + 4 + off;
            now += cpu_tick;
            return;
        }
        {
            u32 i12 = (a >> 10 & 1) << 11 | (b >> 12 & 7) << 8 | (b & 255);
            if (!(a & 0x200)) { u32 c = cpu.c, x = expand(i12, &c); dp(pc, a >> 5 & 15, rn, rd, x, a >> 4 & 1, c); return; }
            u32 imm5 = (b >> 10 & 28) | (b >> 6 & 3), w = b & 31, dummy = 0;
            switch (a >> 4 & 31) {
            case 0: R[rd] = (rn == 15 ? (pc + 4) & ~3u : R[rn]) + i12; return;
            case 10: R[rd] = (rn == 15 ? (pc + 4) & ~3u : R[rn]) - i12; return;
            case 4: R[rd] = rn << 12 | i12; return;
            case 12: R[rd] = (R[rd] & 0xffff) | (rn << 12 | i12) << 16; return;
            case 16: case 18:
                if ((a & 0x20) && !imm5) { u32 x = (u32)ssat((int16_t)R[rn], (int)(b & 15) + 1) & 0xffff; R[rd] = x | (u32)ssat((int16_t)(R[rn] >> 16), (int)(b & 15) + 1) << 16; return; }
                R[rd] = (u32)ssat((s32)shift_imm(a & 0x20 ? 2 : 0, imm5, R[rn], &dummy), (int)w + 1); return;
            case 24: case 26:
                if ((a & 0x20) && !imm5) { u32 x = usat((int16_t)R[rn], (int)(b & 15)); R[rd] = x | usat((int16_t)(R[rn] >> 16), (int)(b & 15)) << 16; return; }
                R[rd] = usat((s32)shift_imm(a & 0x20 ? 2 : 0, imm5, R[rn], &dummy), (int)w); return;
            case 20: R[rd] = (u32)((s32)(R[rn] << (31 - imm5 - w)) >> (31 - w)); return;
            case 28: R[rd] = R[rn] >> imm5 & (u32)((2ull << w) - 1); return;
            case 22: { u32 n = w - imm5 + 1, m = (u32)((1ull << n) - 1) << imm5; R[rd] = (R[rd] & ~m) | (rn == 15 ? 0 : R[rn] << imm5 & m); return; }
            }
            break;
        }
    case 12:                                                    /* 1111 100x: loads and stores */
        ldst(pc, a, b);
        return;
    case 13: {                                                  /* 1111 101x: registers, multiplication */
        if (a & 0x100) { if (a & 0x80) mull(pc, a, b); else mul32(pc, a, b); now += cpu_tick; return; }
        u32 rm = R[b & 15], n = R[rn], o1 = a >> 4 & 15, o2 = b >> 4 & 15;
        if (o1 < 8 && !o2) {
            u32 c = cpu.c, r = shift((int)(o1 >> 1), n, rm & 255, &c);
            if (o1 & 1) { nz(r); cpu.c = c; }
            R[rd] = r;
            return;
        }
        if (o1 < 8 && o2 >= 8) {
            u32 x = ror(rm, 8 * (o2 & 3)), add = rn == 15 ? 0 : n;
            switch (o1) {
            case 0: R[rd] = add + (u32)(int16_t)x; return;
            case 1: R[rd] = add + (x & 0xffff); return;
            case 2: case 3: {
                u32 l = o1 & 1 ? x & 255 : (u32)(int8_t)x, h = o1 & 1 ? x >> 16 & 255 : (u32)(int8_t)(x >> 16);
                R[rd] = ((add + l) & 0xffff) | ((add >> 16) + h) << 16; return; }
            case 4: R[rd] = add + (u32)(int8_t)x; return;
            case 5: R[rd] = add + (x & 255); return;
            }
            break;
        }
        if (o1 >= 8 && o2 < 8) { u32 op = o1 & 7; if (op == 3 || op == 7 || (o2 & 3) == 3) break; R[rd] = par(op, o2, n, rm); return; }
        if (o1 >= 8 && o2 < 12)
            switch ((o1 & 7) << 2 | (o2 & 3)) {
            case 0: R[rd] = (u32)ssat((s64)(s32)rm + (s32)n, 32); return;
            case 1: R[rd] = (u32)ssat((s64)(s32)rm + ssat(2 * (s64)(s32)n, 32), 32); return;
            case 2: R[rd] = (u32)ssat((s64)(s32)rm - (s32)n, 32); return;
            case 3: R[rd] = (u32)ssat((s64)(s32)rm - ssat(2 * (s64)(s32)n, 32), 32); return;
            case 4: R[rd] = __builtin_bswap32(rm); return;
            case 5: { u32 x = __builtin_bswap32(rm); R[rd] = x >> 16 | x << 16; return; }
            case 6: { u32 x = rm; x = (x >> 1 & 0x55555555) | (x & 0x55555555) << 1; x = (x >> 2 & 0x33333333) | (x & 0x33333333) << 2;
                      x = (x >> 4 & 0x0f0f0f0f) | (x & 0x0f0f0f0f) << 4; R[rd] = __builtin_bswap32(x); return; }
            case 7: R[rd] = (u32)(int16_t)(rm << 8 | (rm >> 8 & 255)); return;
            case 8: { u32 r = 0; for (int i = 0; i < 4; i++) r |= (cpu.ge >> i & 1 ? n : rm) & 255u << 8 * i; R[rd] = r; return; }
            case 12: R[rd] = rm ? (u32)__builtin_clz(rm) : 32; return;
            }
        break; }
    }
    undefined(pc, a, b);
}

/* ---- one instruction */
static inline void step(void)
{
    u32 pc = PC, op = fetch16(pc);
    bool in_it = cpu.it & 15;
#ifdef TRACE                                                    /* -DTRACE: what a stop came from */
    if (now > (u64)(TRACE_FROM * 12000) && now < (u64)(TRACE_TO * 12000)) fprintf(stderr, "%x %x %x %x %x %x %x %x %x\n", pc, R[0], R[1], R[2], R[3], R[4], R[5], R[6], R[7]);
#endif
    now += cpu_tick;
    if (emu_stall && pc >> 28 == 1) now += (u64)emu_stall * cpu_tick;
    cpu.instructions++;
    if (in_it) {
        bool go = cond(cpu.it >> 4);
        u32 it = cpu.it & 7 ? (cpu.it & 0xe0) | (cpu.it << 1 & 0x1f) : 0;
        if (!go && !((op & 0xff00) == 0xbe00)) { PC = pc + (op >= 0xe800 ? 4 : 2); cpu.it = it; return; }
        cpu.it = it;                                            /* nothing below looks at it, but for what sets it */
    }
    bool f = !in_it;
    PC = pc + 2;
    u32 rd = op & 7, rn = op >> 3 & 7, rm = op >> 6 & 7, d8 = op >> 8 & 7, i8 = op & 255, i5 = op >> 6 & 31;
    switch (op >> 11) {
    case 0: case 1: case 2: { u32 c = cpu.c, r = shift_imm((int)(op >> 11), i5, R[rn], &c); R[rd] = r; if (f) { nz(r); cpu.c = c; } return; }
    case 3: { u32 x = op & 0x400 ? rm : R[rm]; R[rd] = op & 0x200 ? addc(R[rn], ~x, 1, f) : addc(R[rn], x, 0, f); return; }
    case 4: R[d8] = i8; if (f) nz(i8); return;
    case 5: addc(R[d8], ~i8, 1, true); return;
    case 6: R[d8] = addc(R[d8], i8, 0, f); return;
    case 7: R[d8] = addc(R[d8], ~i8, 1, f); return;
    case 8:
        if (!(op & 0x400)) {
            u32 x = R[rn], y = R[rd], r, c = cpu.c;
            switch (op >> 6 & 15) {
            case 0: r = y & x; break;
            case 1: r = y ^ x; break;
            case 2: r = shift(0, y, x & 255, &c); if (f) cpu.c = c; break;
            case 3: r = shift(1, y, x & 255, &c); if (f) cpu.c = c; break;
            case 4: r = shift(2, y, x & 255, &c); if (f) cpu.c = c; break;
            case 5: R[rd] = addc(y, x, cpu.c, f); return;
            case 6: R[rd] = addc(y, ~x, cpu.c, f); return;
            case 7: r = shift(3, y, x & 255, &c); if (f) cpu.c = c; break;
            case 8: nz(y & x); return;
            case 9: R[rd] = addc(~x, 0, 1, f); return;
            case 10: addc(y, ~x, 1, true); return;
            case 11: addc(y, x, 0, true); return;
            case 12: r = y | x; break;
            case 13: r = y * x; break;
            case 14: r = y & ~x; break;
            default: r = ~x; break;
            }
            R[rd] = r;
            if (f) nz(r);
            return;
        } else {
            u32 d = (op & 7) | (op >> 4 & 8), m = op >> 3 & 15, x = m == 15 ? pc + 4 : R[m];
            switch (op >> 8 & 3) {
            case 0: x += d == 15 ? pc + 4 : R[d]; if (d == 15) { PC = x & ~1u; now += cpu_tick; } else R[d] = x; return;
            case 1: addc(d == 15 ? pc + 4 : R[d], ~x, 1, true); return;
            case 2: if (d == 15) { PC = x & ~1u; now += cpu_tick; } else R[d] = x; return;
            default:
                now += cpu_tick;
                if (op & 4) { bxns(x, op & 0x80, pc + 2); return; }
                if (op & 0x80) LR = (pc + 2) | 1;
                bx(x);
                return;
            }
        }
    case 9: R[d8] = rd32(((pc + 4) & ~3u) + 4 * i8); now += cpu_tick; return;
    case 10: case 11: {
        u32 at = R[rn] + R[rm];
        now += cpu_tick;
        switch (op >> 9 & 7) {
        case 0: wr32(at, R[rd]); return;
        case 1: wr16(at, R[rd]); return;
        case 2: wr8(at, R[rd]); return;
        case 3: R[rd] = (u32)(int8_t)rd8(at); return;
        case 4: R[rd] = rd32(at); return;
        case 5: R[rd] = rd16(at); return;
        case 6: R[rd] = rd8(at); return;
        default: R[rd] = (u32)(int16_t)rd16(at); return;
        } }
    case 12: wr32(R[rn] + 4 * i5, R[rd]); return;
    case 13: now += cpu_tick; R[rd] = rd32(R[rn] + 4 * i5); return;
    case 14: wr8(R[rn] + i5, R[rd]); return;
    case 15: now += cpu_tick; R[rd] = rd8(R[rn] + i5); return;
    case 16: wr16(R[rn] + 2 * i5, R[rd]); return;
    case 17: now += cpu_tick; R[rd] = rd16(R[rn] + 2 * i5); return;
    case 18: wr32(SP + 4 * i8, R[d8]); return;
    case 19: now += cpu_tick; R[d8] = rd32(SP + 4 * i8); return;
    case 20: R[d8] = ((pc + 4) & ~3u) + 4 * i8; return;
    case 21: R[d8] = SP + 4 * i8; return;
    case 22: case 23:
        switch (op >> 8 & 15) {
        case 0: if (op & 0x80) { SP -= 4 * (op & 127); ls_check(13); } else SP += 4 * (op & 127); return;
        case 1: case 3: case 9: case 11: {
            bool zero = !R[rd];
            if (zero != (op >> 11 & 1)) { PC = pc + 4 + ((op >> 3 & 31) << 1 | (op >> 9 & 1) << 6); now += cpu_tick; }
            return; }
        case 2: { u32 x = R[rn]; R[rd] = (op >> 6 & 3) == 0 ? (u32)(int16_t)x : (op >> 6 & 3) == 1 ? (u32)(int8_t)x : (op >> 6 & 3) == 2 ? x & 0xffff : x & 255; return; }
        case 4: case 5: {
            u32 list = (op & 255) | (op >> 8 & 1) << 14, n = (u32)__builtin_popcount(list), at = SP - 4 * n;
            SP = at;
            ls_check(13);
            for (int i = 0; i < 15; i++) if (list >> i & 1) { wr32(at, R[i]); at += 4; }
            now += n * cpu_tick;
            return; }
        case 6:
            if ((op & 0xffe8) == 0xb660) {
                if (op & 2) cpu.primask[cpu.secure] = op >> 4 & 1;
                if (op & 1) cpu.faultmask[cpu.secure] = op >> 4 & 1;
                irq_dirty = true;
                return;
            }
            break;
        case 10: { u32 x = R[rn]; switch (op >> 6 & 3) { case 0: R[rd] = __builtin_bswap32(x); return; case 1: x = __builtin_bswap32(x); R[rd] = x >> 16 | x << 16; return;
                   case 3: R[rd] = (u32)(int16_t)(x << 8 | (x >> 8 & 255)); return; } break; }
        case 12: case 13: {
            u32 list = op & 255, at = SP, pcv = 0;
            for (int i = 0; i < 8; i++) if (list >> i & 1) { R[i] = rd32(at); at += 4; now += cpu_tick; }
            if (op & 0x100) { pcv = rd32(at); at += 4; now += 2 * cpu_tick; }
            SP = at;
            if (op & 0x100) bx(pcv);
            return; }
        case 14: stop("a breakpoint (bkpt %u) at %08x, lr %08x", i8, pc, LR); PC = pc; return;
        case 15:
            if (op & 15) { cpu.it = op & 255; return; }
            switch (op >> 4 & 15) {
            case 2: if (cpu.event_flag) cpu.event_flag = false; else cpu.asleep = true; return;
            case 3: cpu.asleep = true; return;
            case 4: cpu.event_flag = true; return;
            }
            return;
        }
        break;
    case 24: { u32 at = R[d8]; for (int i = 0; i < 8; i++) if (i8 >> i & 1) { wr32(at, R[i]); at += 4; now += cpu_tick; } R[d8] = at; return; }
    case 25: { u32 at = R[d8], base = d8; for (int i = 0; i < 8; i++) if (i8 >> i & 1) { R[i] = rd32(at); at += 4; now += cpu_tick; } if (!(i8 >> base & 1)) R[base] = at; return; }
    case 26: case 27:
        if ((op >> 8 & 15) == 15) { cpu.pend_svc = true; irq_dirty = true; return; }
        if ((op >> 8 & 15) == 14) break;
        if (cond(op >> 8 & 15)) { PC = pc + 4 + (u32)((s32)(int8_t)i8 * 2); now += 2 * cpu_tick; }
        return;
    case 28: PC = pc + 4 + (u32)((s32)(op << 21) >> 20); now += cpu_tick; return;
    default: thumb32(pc, op); return;
    }
    undefined(pc, op, 0);
}

/* A loop that only waits (the same few instructions, nothing written, time read from a timer) is run as it is: the emulator is quick enough */
void cpu_run(u64 until)
{
    while (now < until && !*stop_why) {
        if (now >= event_next()) { events_run(); continue; }
        if (irq_dirty || cpu.asleep) {
            irq_dirty = false;
            int e = best_pending();
            if (e && raw_pri(e) < run_pri()) { cpu.asleep = false; enter(e, PC); continue; }
            if (e && cpu.asleep && cpu.primask[cpu.secure]) cpu.asleep = false;         /* WFI wakes with interrupts masked */
            if (cpu.asleep && cpu.event_flag) { cpu.event_flag = false; cpu.asleep = false; }
            if (cpu.asleep) {
                u64 t = event_next();
                now = t < until ? (t > now ? t : now) : until;
                continue;
            }
        }
        step();
    }
}

/* For fuzz.py: one instruction, nothing around it */
void emu_step(void) { step(); }

/* ---- the private peripherals: SysTick, NVIC, SCB, SAU */
static int nvic_bank(u32 a) { return (int)(a >> 2 & 15) * 32; }
u32 ppb_read(u32 a)
{
    bool ns = a >= 0xe0020000u;
    int s = ns ? 0 : cpu.secure;
    if (ns) a -= 0x20000;
    u32 v = 0;
    if (mpu_reg(s, a)) return *mpu_reg(s, a);
    switch (a) {
    case 0xe000e010: v = cpu.syst_csr; cpu.syst_csr &= ~(1u << 16); return v;
    case 0xe000e014: return cpu.syst_rvr;
    case 0xe0001004: return (u32)(now / cpu_tick);      /* DWT_CYCCNT */
    case 0xe000e018: return cpu.syst_csr & 1 ? cpu.syst_rvr - (u32)((now - cpu.syst_from) / cpu_tick % (cpu.syst_rvr + 1ull)) : 0;
    case 0xe000ed00: return 0x411fd210;
    case 0xe000ed04: return cpu.ipsr | (u32)cpu.pend_sv << 28 | (u32)cpu.pend_st << 26 | (u32)cpu.pend_nmi << 31;
    case 0xe000ed08: return cpu.vtor[s];
    case 0xe000ed0c: return 0xfa050000 | (cpu.aircr & 0x6700);
    case 0xe000ed14: return cpu.ccr;
    case 0xe000ed24: return cpu.shcsr;
    case 0xe000ed88: return cpu.cpacr;
    case 0xe000ed8c: return cpu.nsacr;
    case 0xe000ef34: return cpu.fpccr;
    case 0xe000ef3c: return cpu.fpdscr;
    case 0xe000edd0: return cpu.sau_ctrl;
    case 0xe000edd4: return 8;
    case 0xe000edd8: return cpu.sau_rnr;
    case 0xe000eddc: return cpu.sau_rbar[cpu.sau_rnr & 7];
    case 0xe000ede0: return cpu.sau_rlar[cpu.sau_rnr & 7];
    case 0xe000ed90: return 8 << 8;
    }
    if (a >= 0xe000ed18 && a < 0xe000ed24) { for (int i = 0; i < 4; i++) v |= (u32)cpu.pri[a - 0xe000ed14 + (u32)i] << 8 * i; return v; }
    if (a >= 0xe000e400 && a < 0xe000e440) { for (int i = 0; i < 4; i++) v |= (u32)cpu.pri[16 + (a & 0x3c) + (u32)i] << 8 * i; return v; }
    if (a >= 0xe000e100 && a < 0xe000e400) {
        int k = nvic_bank(a);
        if (k < 64) for (int i = 0; i < 32; i++) {
            int e = 16 + k + i;
            bool b = a < 0xe000e200 ? cpu.enabled[e] : a < 0xe000e300 ? cpu.pending[e] || (irq_line[k + i] && !cpu.active[e]) : a < 0xe000e380 ? cpu.active[e] : cpu.to_ns[e];
            v |= (u32)b << i;
        }
        return v;
    }
    return 0;
}
static event systick;
static void systick_due(void *x)
{
    (void)x;
    cpu.syst_csr |= 1u << 16;
    if (cpu.syst_csr & 2) { cpu.pend_st = true; irq_dirty = true; }
    event_at(&systick, now + (u64)(cpu.syst_rvr + 1) * cpu_tick, systick_due, NULL);
}
void ppb_write(u32 a, u32 v)
{
    bool ns = a >= 0xe0020000u;
    int s = ns ? 0 : cpu.secure;
    if (ns) a -= 0x20000;
    if (mpu_reg(s, a)) { *mpu_reg(s, a) = a == 0xe000ed98 ? v & 7 : a >= 0xe000ed9c && a < 0xe000edbc && (a & 4) == 0 ? v & ~16u : v; return; }       /* RLAR: its PXN bit is not there on this core */
    switch (a) {
    case 0xe000e010:
        cpu.syst_csr = v & 7;
        cpu.syst_from = now;
        if (v & 1 && cpu.syst_rvr) event_at(&systick, now + (u64)(cpu.syst_rvr + 1) * cpu_tick, systick_due, NULL); else event_off(&systick);
        return;
    case 0xe000e014: cpu.syst_rvr = v & 0xffffff; return;
    case 0xe000e018: cpu.syst_from = now; return;
    case 0xe000ed04:
        if (v >> 28 & 1) cpu.pend_sv = true;
        if (v >> 27 & 1) cpu.pend_sv = false;
        if (v >> 26 & 1) cpu.pend_st = true;
        if (v >> 25 & 1) cpu.pend_st = false;
        irq_dirty = true;
        return;
    case 0xe000ed08: cpu.vtor[s] = v & ~127u; return;
    case 0xe000ed0c: if (v >> 16 == 0x05fa) { cpu.aircr = v; if (v & 4) stop("SYSRESETREQ"); } return;
    case 0xe000ed14: cpu.ccr = v; return;
    case 0xe000ed24: cpu.shcsr = v; return;
    case 0xe000ed88: cpu.cpacr = v; return;
    case 0xe000ed8c: cpu.nsacr = v; return;
    case 0xe000ef34: cpu.fpccr = v; return;
    case 0xe000ef3c: cpu.fpdscr = v; return;
    case 0xe000edd0: cpu.sau_ctrl = v & 3; return;
    case 0xe000edd8: cpu.sau_rnr = v & 7; return;
    case 0xe000eddc: cpu.sau_rbar[cpu.sau_rnr] = v & ~31u; return;
    case 0xe000ede0: cpu.sau_rlar[cpu.sau_rnr] = v & ~28u; return;
    case 0xe000ef00: cpu.pending[16 + (v & 63)] = true; irq_dirty = true; return;
    }
    if (a >= 0xe000ed18 && a < 0xe000ed24) { for (int i = 0; i < 4; i++) cpu.pri[a - 0xe000ed14 + (u32)i] = v >> 8 * i & 0xf0; return; }
    if (a >= 0xe000e400 && a < 0xe000e440) { for (int i = 0; i < 4; i++) cpu.pri[16 + (a & 0x3c) + (u32)i] = v >> 8 * i & 0xf0; irq_dirty = true; return; }
    if (a >= 0xe000e100 && a < 0xe000e400) {
        int k = nvic_bank(a);
        if (k < 64) for (int i = 0; i < 32; i++) if (v >> i & 1) {
            int e = 16 + k + i;
            if (a < 0xe000e180) cpu.enabled[e] = true; else if (a < 0xe000e200) cpu.enabled[e] = false;
            else if (a < 0xe000e280) cpu.pending[e] = true; else if (a < 0xe000e300) cpu.pending[e] = false;
        }
        if (a >= 0xe000e380 && k < 64) for (int i = 0; i < 32; i++) cpu.to_ns[16 + k + i] = v >> i & 1;
        irq_dirty = true;
    }
}
void ppb_byte(u32 a, u32 v)                                     /* the priorities may be written a byte at a time */
{
    if (a >= 0xe000e400 && a < 0xe000e440) { cpu.pri[16 + (a - 0xe000e400)] = v & 0xf0; irq_dirty = true; }
    else if (a >= 0xe000ed18 && a < 0xe000ed24) cpu.pri[a - 0xe000ed14] = v & 0xf0;
}

void cpu_reset(u32 vtor)
{
    memset(&cpu, 0, sizeof cpu);
    memset(irq_line, 0, sizeof irq_line);
    memset(mpu, 0, sizeof mpu);
    cpu.secure = true;
    cpu.vtor[0] = cpu.vtor[1] = vtor;
    cpu.ccr = 0x201;
    cpu.fpccr = 0xc0000000u;
    LR = 0xffffffff;
    SP = rd32(vtor) & ~3u;
    PC = rd32(vtor + 4) & ~1u;
    irq_dirty = true;
    copro_reset();
}
void copro_seed(void) { rcp.salt = 0x123456789abcdef0ull; rcp.valid = true; cpu.cpacr |= 3u << 14; }
