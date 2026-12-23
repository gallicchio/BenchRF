
/* bootdev.h: what only the boot ROM uses, part of chip.c: OTP, the QMI's direct mode with the 2 MB flash in the package behind it, SHA-256, random
 * numbers, the BOOTSEL pin. From the register descriptions in the Pico SDK. OTP is as a new chip has it: all zero but for the chip's number. */
enum { B_SYSCFG = 0x40008000 >> 15, B_IOQ = 0x40030000 >> 15, B_PADQ = 0x40040000 >> 15, B_ACC = 0x40060000 >> 15, B_BUS = 0x40068000 >> 15, B_XIP = 0x400c8000 >> 15,
       B_QMI = 0x400d0000 >> 15, B_ROSC = 0x400e8000 >> 15, B_TRNG = 0x400f0000 >> 15, B_SHA = 0x400f8000 >> 15, B_POW = 0x40100000 >> 15, B_OTP = 0x40120000 >> 15, B_GLITCH = 0x40158000 >> 15 };
static u32 xip_ram[0x1000];
static bool boot_block(u32 a)
{
    switch (a >> 15) {
    case B_SYSCFG: case B_IOQ: case B_PADQ: case B_ACC: case B_BUS: case B_XIP: case B_QMI: case B_ROSC: case B_TRNG: case B_SHA: case B_POW: case B_OTP: case B_GLITCH: return true;
    }
    return false;
}

/* ---- the flash in the package, a W25Q16JV by its commands */
u64 boot_flash_busy;
long boot_flash_ops;
static struct { bool sel, wel; int n; u8 cmd; u32 at; u8 page[256]; int pn; } fl;
static u8 fl_byte(u8 in)
{
    int n = fl.n++;
    if (n == 0) { fl.cmd = in; fl.at = 0; fl.pn = 0; return 0xff; }
    switch (fl.cmd) {
    case 0x9f: return n == 1 ? 0xef : n == 2 ? 0x40 : n == 3 ? 0x15 : 0;
    case 0x05: return (u8)((now < boot_flash_busy) | fl.wel << 1);
    case 0x35: return 0x02;
    case 0x4b: return n >= 5 ? (u8)(0x31 * n + 7) : 0;
    case 0x03: case 0x0b: if (n <= 3) { fl.at = fl.at << 8 | in; return 0xff; } if (fl.cmd == 0x0b && n == 4) return 0xff; return flash[fl.at++ & (FLASH_SIZE - 1)];
    case 0x02: if (n <= 3) fl.at = fl.at << 8 | in; else fl.page[fl.pn++ & 255] = in; return 0xff;
    case 0x20: case 0x52: case 0xd8: if (n <= 3) fl.at = fl.at << 8 | in; return 0xff;
    }
    return 0xff;
}

static void fl_select(bool on)
{
    if (on == fl.sel) return;
    fl.sel = on;
    if (on) { fl.n = 0; return; }
    u32 size = fl.cmd == 0x20 ? 4096 : fl.cmd == 0x52 ? 32768 : fl.cmd == 0xd8 ? 65536 : 0;
    if (fl.n == 1 && fl.cmd == 6) fl.wel = true;
    else if (fl.cmd == 4) fl.wel = false;
    else if (size && fl.n == 4 && fl.wel) { memset(flash + (fl.at & (FLASH_SIZE - 1) & ~(size - 1)), 0xff, size); boot_flash_busy = now + MS(size == 4096 ? 45 : 150); fl.wel = false; boot_flash_ops++; }
    else if (fl.cmd == 2 && fl.n > 4 && fl.wel) { for (int i = 0; i < fl.pn && i < 256; i++) flash[((fl.at & ~255u) | ((fl.at + (u32)i) & 255)) & (FLASH_SIZE - 1)] &= fl.page[i]; boot_flash_busy = now + US(400); fl.wel = false; boot_flash_ops++; }
}
static struct { u32 csr, tx[8]; u16 rx[8]; int nr, nt; u64 done; } qmi;
static u32 qmi_csr(void) { return (qmi.csr & 0xffc000cdu) | (u32)(now < qmi.done) << 1 | 1u << 11 | (u32)(qmi.nr == 0) << 16 | (u32)(qmi.nr == 8) << 17 | (u32)qmi.nr << 18; }
static void qmi_tx(u32 v)
{
    bool wide = v >> 18 & 1;
    if (qmi.csr >> 6 & 1) fl_select(true);
    u32 in = 0;
    for (int k = 0; k <= wide; k++) in |= (u32)((qmi.csr >> 2 & 1) || (qmi.csr >> 6 & 1) ? fl_byte((u8)(v >> 8 * k)) : 0xff) << 8 * k;    /* 16 bits: the low byte first */
    if (qmi.csr >> 6 & 1) fl_select(false);
    if (!(v >> 20 & 1) && qmi.nr < 8) qmi.rx[qmi.nr++] = (u16)in;
    u32 div = qmi.csr >> 22 & 255;
    qmi.done = (qmi.done > now ? qmi.done : now) + (u64)(wide ? 16 : 8) / ((v >> 16 & 3) == 2 ? 4 : (v >> 16 & 3) == 1 ? 2 : 1) * (div ? div : 256) * t_sys;
}

/* ---- SHA-256, FIPS 180-4 */
static struct { u32 h[8], w[16], csr; int n; } sha;
static const u32 sha_k[64] = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};
static u32 ror(u32 x, int n) { return x >> n | x << (32 - n); }
static void sha_word(u32 v)
{
    if (sha.csr >> 12 & 1) v = __builtin_bswap32(v);
    sha.w[sha.n++] = v;
    if (sha.n < 16) return;
    u32 w[64], s[8];
    sha.n = 0;
    memcpy(w, sha.w, 64);
    for (int i = 16; i < 64; i++) w[i] = w[i - 16] + (ror(w[i - 15], 7) ^ ror(w[i - 15], 18) ^ w[i - 15] >> 3) + w[i - 7] + (ror(w[i - 2], 17) ^ ror(w[i - 2], 19) ^ w[i - 2] >> 10);
    memcpy(s, sha.h, 32);
    for (int i = 0; i < 64; i++) {
        u32 t1 = s[7] + (ror(s[4], 6) ^ ror(s[4], 11) ^ ror(s[4], 25)) + ((s[4] & s[5]) ^ (~s[4] & s[6])) + sha_k[i] + w[i];
        u32 t2 = (ror(s[0], 2) ^ ror(s[0], 13) ^ ror(s[0], 22)) + ((s[0] & s[1]) ^ (s[0] & s[2]) ^ (s[1] & s[2]));
        memmove(s + 1, s, 28);
        s[4] += t1; s[0] = t1 + t2;
    }
    for (int i = 0; i < 8; i++) sha.h[i] += s[i];
}

static u32 noise32(void) { static u32 x = 0x2545f491; x ^= x << 13; x ^= x >> 17; x ^= x << 5; return x; }
static u32 otp_row(u32 row)         /* rows 0 to 3: the chip's number, 4 to 11 a random one, 0x18: 30 GPIOs */
{
    static const u16 id[12] = {0x5249, 0x4d45, 0x4255, 0x4552, 0x1357, 0x2468, 0x9abc, 0xdef0, 0x1122, 0x3344, 0x5566, 0x7788};
    return row < 12 ? id[row] : row == 0x18 ? 30 : 0;
}
extern int board_bootsel(void);     /* the level at QSPI_SS with the chip's own pull-up on it */

static u32 boot_read(u32 a)
{
    u32 r = a & 0xfff;
    switch (a >> 15) {
    case B_QMI:
        if (r == 0) return qmi_csr();
        if (r == 8) { u32 v = qmi.rx[0]; if (qmi.nr) { memmove(qmi.rx, qmi.rx + 1, sizeof qmi.rx - 2); qmi.nr--; } return v; }
        break;
    case B_XIP: if (r == 8) return 2; break;
    case B_TRNG:
        if (r == 0x104 || r == 0x110) return 1;
        if (r >= 0x114 && r < 0x12c) return noise32();
        if (r == 0x1b8 || r == 0x140) return 0;
        break;
    case B_SHA: if (r == 0) return (sha.csr & 0x1300) | 2 | (u32)(sha.n == 0) << 2; if (r >= 8 && r < 40) return sha.h[(r - 8) / 4]; break;
    case B_ROSC: if (r == 0x18) return 1u << 31 | 1u << 12; if (r == 0x1c) return noise32() & 1; if (r == 0x20) return 0; break;
    case B_POW: if (r == 0x2c) return 1u << 16; break;                          /* CHIP_RESET: the last was a power-on */
    case B_IOQ: if (r == 0x18) return (u32)board_bootsel() << 17 | (u32)board_bootsel() << 26; break;
    }
    return *cell(a);
}
static void boot_write(u32 a, u32 v)
{
    u32 r = a & 0xfff;
    switch (a >> 15) {
    case B_QMI:
        if (r == 0) { qmi.csr = v; if (v & 1) fl_select((v >> 2 & 1) != 0); else fl_select(false); if (v & 1) { for (int i = 0; i < qmi.nt; i++) qmi_tx(qmi.tx[i]); qmi.nt = 0; } return; }
        if (r == 4) { if (qmi.csr & 1) qmi_tx(v); else if (qmi.nt < 8) qmi.tx[qmi.nt++] = v; return; }
        break;
    case B_SHA:
        if (r == 0) {
            static const u32 h0[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
            sha.csr = v;
            if (v & 1) { memcpy(sha.h, h0, 32); sha.n = 0; }
        } else if (r == 4) sha_word(v);
        return;
    case B_POW: if (v >> 16 != 0x5afe && r < 0xb0) return; if (r < 0xb0) v &= 0xffff; break;
    case B_ROSC: if (r == 0x18) return; break;
    }
    *cell(a) = v;
}
static bool boot_window(u32 a) { return a >> 28 == 1 || a >> 16 == 0x4013; }
static u32 boot_window_read(u32 a)
{
    if (a >> 16 == 0x4013) {
        u32 r = a & 0x3fff;
        if (a >> 14 & 1) return otp_row(r >> 2);
        return otp_row(r >> 1) | otp_row((r >> 1) + 1) << 16;
    }
    if (a >> 24 == 0x14 || a >> 24 == 0x1c || a >> 24 == 0x18) { u32 v; memcpy(&v, flash + (a & (FLASH_SIZE - 4)), 4); return a >> 24 == 0x18 ? 0 : v; }
    if (a >= 0x13ffc000 && a < 0x14000000) { return xip_ram[(a & 0x3fff) >> 2]; }
    return 0xffffffff;                                                          /* the second chip select: nothing there */
}
static void boot_window_write(u32 a, u32 v) { if (a >= 0x13ffc000 && a < 0x14000000) xip_ram[(a & 0x3fff) >> 2] = v; }       /* and cache maintenance: nothing to do without a cache */
static void boot_reset(void) { memset(&qmi, 0, sizeof qmi); qmi.csr = 0x01800000; fl.sel = false; memset(&sha, 0, sizeof sha); }
