/* test_util.c: numbers to text and back, by the PC's own printf and strtod. And the meter's limit, which is arithmetic as well. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "detector.h"
#include "util.h"

#define CHECK(c, ...) do { if (!(c)) { printf("FAILED line %d: %s: ", __LINE__, #c); printf(__VA_ARGS__); puts(""); exit(1); } } while (0)

static double any(void)             /* any size, any sign, many digits or few */
{
    double m = (double)rand() / RAND_MAX + 0.1;
    if (rand() % 3 == 0)
        m = floor(m * 100) / 100;
    return (rand() % 2 ? -1 : 1) * m * pow(10, rand() % 40 - 20);
}

/* The voltage at which the meter is taken off while nobody has said what the frequency is: at every frequency of the band, and to its very end, more
 * than the limit trips it; and somewhere in the band no less than the limit does */
static void guard(void)
{
    for (float limit = -30; limit <= 5.5f; limit += 0.5f) {
        float v = detector_guard_volts(limit, 0), least = 100;
        for (double hz = BAND_LEAST_HZ; hz <= BAND_MOST_HZ; hz += 5e6) {
            int range;
            CHECK(detector_volts(limit + 0.02f, hz) < v, "%g dBm at %g MHz do not trip a limit of %g", (double)limit + 0.02, hz / 1e6, (double)limit);
            CHECK(detector_guard_volts(limit, hz) <= v, "%g MHz", hz / 1e6);
            least = fminf(least, detector_dbm(v, hz, &range) < limit - 0.02f ? 100 : 0);
        }
        CHECK(least == 0, "the limit of %g is tighter than it has to be", (double)limit);
    }
}

int main(void)
{
    guard();
    char a[40], b[40];
    double v;
    srand(1);
    for (int i = 0; i < 300000; i++) {
        double x = any();
        int d = 1 + rand() % 12;
        fmt_sig(a, x, d);
        CHECK(strlen(a) < 32 && fabs(atof(a) - x) <= 0.5001 * pow(10, floor(log10(fabs(x)) + 1e-12) + 1 - d) * (1 + 1e-9), "%.17g to %d digits is %s", x, d, a);
        CHECK(parse_number(a, "", &v) && v == atof(a), "%s", a);
        float f = (float)x;
        if (isfinite(f) && fabsf(f) > 1e-37f)
            CHECK(strtof(fmt_float(a, f), NULL) == f, "%.9g is %s", (double)f, a);
        if (fabs(x) < 1e6) {
            int k = rand() % 7;
            snprintf(b, sizeof b, "%.*f", k, x);
            fmt_fixed(a, x, k);
            CHECK(fabs(atof(a) - atof(b)) < 1.01 * pow(10, -k) && strlen(a) <= strlen(b), "%.17g to %d places is %s, not %s", x, k, a, b);
        }
    }
    static const struct { double v; int d; const char *s; } sig[] = {
        {0, 5, "0"}, {1e9, 12, "1000000000"}, {2.45e9, 12, "2450000000"}, {1e12, 12, "1e+12"}, {0.00012, 6, "0.00012"}, {0.00001, 6, "1e-05"},
        {9.9999996, 6, "10"}, {-0.5, 7, "-0.5"}, {123456, 3, "1.23e+05"}, {1.0 / 3, 6, "0.333333"}};
    for (unsigned i = 0; i < sizeof sig / sizeof *sig; i++)
        CHECK(!strcmp(fmt_sig(a, sig[i].v, sig[i].d), sig[i].s), "%s, not %s", a, sig[i].s);
    static const struct { double v; int d; const char *s; } fix[] = {
        {-0.004, 2, "0.00"}, {1.005, 1, "1.0"}, {-12.345, 2, "-12.35"}, {99.999, 2, "100.00"}, {7, 0, "7"}, {NAN, 2, "nan"}};
    for (unsigned i = 0; i < sizeof fix / sizeof *fix; i++)
        CHECK(!strcmp(fmt_fixed(a, fix[i].v, fix[i].d), fix[i].s), "%s, not %s", a, fix[i].s);
    static const struct { const char *s, *unit; double v; } good[] = {
        {"1GHz", "Hz", 1e9}, {"2.4e9", "Hz", 2.4e9}, {"433.92mhz", "Hz", 433.92e6}, {"10kHz", "Hz", 1e4}, {"5Hz", "Hz", 5}, {"250ms", "s", 0.25}, {"1s", "s", 1},
        {"500mV", "V", 0.5}, {"-3dBm", "dBm", -3}, {"+.5", "", 0.5}, {"20dB", "dB", 20}};
    for (unsigned i = 0; i < sizeof good / sizeof *good; i++)
        CHECK(parse_number(good[i].s, good[i].unit, &v) && fabs(v - good[i].v) < 1e-9 * fabs(good[i].v), "%s", good[i].s);
    static const char *const wrong[][2] = {{"", ""}, {"x", ""}, {"1x", ""}, {"1", NULL}, {"nan", ""}, {"inf", ""}, {"0x10", ""}, {"1 ", ""}, {"1G", "Hz"}, {"1THz", "Hz"},
                                           {"1kV", "V"}, {"1Hz", ""}, {"--1", ""}, {"1e999", ""}, {"-", ""}, {"1dB", "dBm"}};
    for (unsigned i = 0; i < sizeof wrong / sizeof *wrong; i++)
        CHECK(!parse_number(wrong[i][0], wrong[i][1], &v) || !wrong[i][1], "%s taken for a number", wrong[i][0]);
    CHECK(crc32_add(0, "123456789", 9) == 0xcbf43926u, "%08x", crc32_add(0, "123456789", 9));
    puts("util: numbers, the checksum and the meter's limit are right");
    return 0;
}
