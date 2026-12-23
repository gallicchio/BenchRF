#include "util.h"
#include <ctype.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

uint32_t crc32_add(uint32_t crc, const void *data, size_t n)
{
    static const uint32_t nibble[16] = {
        0x00000000, 0x1db71064, 0x3b6e20c8, 0x26d930ac, 0x76dc4190, 0x6b6b51f4, 0x4db26158, 0x5005713c,
        0xedb88320, 0xf00f9344, 0xd6d6a3e8, 0xcb61b38c, 0x9b64c2b0, 0x86d3d2d4, 0xa00ae278, 0xbdbdf21c};
    const uint8_t *p = data;
    crc = ~crc;
    while (n--) {
        crc ^= *p++;
        crc = crc >> 4 ^ nibble[crc & 15];
        crc = crc >> 4 ^ nibble[crc & 15];
    }
    return ~crc;
}

static char *put_u64(char *p, uint64_t v, int digits)
{
    char t[24];
    int n = 0;
    do {
        t[n++] = (char)('0' + v % 10);
        v /= 10;
    } while (v || n < digits);
    while (n)
        *p++ = t[--n];
    return p;
}

char *fmt_fixed(char *out, double v, int decimals)
{
    char *p = out;
    if (!isfinite(v) || fabs(v) >= 1e9) {
        strcpy(out, "nan");
        return out;
    }
    double scale = 1;
    for (int i = 0; i < decimals; i++)
        scale *= 10;
    uint64_t m = (uint64_t)floor(fabs(v) * scale + 0.5), whole = (uint64_t)scale;
    if (v < 0 && m)
        *p++ = '-';
    p = put_u64(p, m / whole, 1);
    if (decimals) {
        *p++ = '.';
        p = put_u64(p, m % whole, decimals);
    }
    *p = 0;
    return out;
}

static double pow10i(int e)
{
    double p = 1, b = 10;
    for (unsigned n = (unsigned)abs(e); n; n >>= 1, b *= b)
        if (n & 1)
            p *= b;
    return p;
}

/* v * 10^e, in two steps where one power would leave the range of a double */
static double scaled(double v, int e)
{
    return e >= 0 ? v * pow10i(e) : e > -300 ? v / pow10i(-e) : v / 1e300 / pow10i(-e - 300);
}

char *fmt_sig(char *out, double v, int digits)
{
    char *p = out, t[24];
    if (!isfinite(v)) {
        strcpy(out, "nan");
        return out;
    }
    if (v == 0) {
        strcpy(out, "0");
        return out;
    }
    if (v < 0)
        *p++ = '-';
    v = fabs(v);
    int e = (int)floor(log10(v));
    uint64_t m = (uint64_t)floor(scaled(v, digits - 1 - e) + 0.5), top = (uint64_t)pow10i(digits);
    if (m >= top) {                                 /* 9.9996 rounded up, or log10 a hair low */
        m = (m + 5) / 10;
        e++;
    }
    int n = digits;
    while (n > 1 && m % 10 == 0) {
        m /= 10;
        n--;
    }
    *put_u64(t, m, n) = 0;                          /* n digits, the point after the first, times 10^e */
    if (e >= -4 && e < digits) {
        if (e < 0) {
            *p++ = '0';
            *p++ = '.';
            for (int i = -1; i > e; i--)
                *p++ = '0';
            strcpy(p, t);
            return out;
        }
        for (int i = 0; i < n || i <= e; i++) {
            if (i == e + 1)
                *p++ = '.';
            *p++ = i < n ? t[i] : '0';
        }
        *p = 0;
        return out;
    }
    *p++ = t[0];
    if (n > 1) {
        *p++ = '.';
        strcpy(p, t + 1);
        p += n - 1;
    }
    *p++ = 'e';
    *p++ = e < 0 ? '-' : '+';
    *put_u64(p, (uint64_t)abs(e), 2) = 0;
    return out;
}

char *fmt_float(char *out, float v)
{
    for (int digits = 6; digits <= 9; digits++)     /* nine always do */
        if (strtof(fmt_sig(out, v, digits), NULL) == v)
            break;
    return out;
}

bool same_word(const char *a, const char *b)
{
    while (*a && tolower((unsigned char)*a) == tolower((unsigned char)*b))
        a++, b++;
    return !*a && !*b;
}

bool parse_number(const char *s, const char *unit, double *v)
{
    char *end;
    if (!*s || !strchr("+-.0123456789", *s))        /* strtod would take "nan", "inf" and leading spaces */
        return false;
    double x = strtod(s, &end);
    if (end == s || !isfinite(x) || strchr(s, 'x') || strchr(s, 'X'))
        return false;
    if (*end && unit && *unit) {
        double k = 1;
        if (!same_word(end, unit)) {
            /* k, M, G are for hertz and m, u for the rest: "mHz" and "MV" are nothing anybody means here */
            bool hz = same_word(unit, "Hz");
            char c = (char)tolower((unsigned char)*end);
            k = hz && c == 'k' ? 1e3 : hz && c == 'm' ? 1e6 : hz && c == 'g' ? 1e9 : !hz && c == 'm' ? 1e-3 : !hz && c == 'u' ? 1e-6 : 0;
            if (k == 0 || !same_word(end + 1, unit))
                return false;
        }
        x *= k;
    } else if (*end) {
        return false;
    }
    *v = x;
    return true;
}

bool parse_int(const char *s, int lo, int hi, int *v)
{
    char *end;
    if (!isdigit((unsigned char)*s) && *s != '-' && *s != '+')
        return false;
    long x = strtol(s, &end, 10);
    if (*end || end == s || x < lo || x > hi)
        return false;
    *v = (int)x;
    return true;
}
