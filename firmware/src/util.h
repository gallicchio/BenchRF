/* util.h: numbers to text and back, and a checksum. The board's printf is not the PC's (the Pico SDK's turns to exponents at
 * 1e9 and its %g differs), so floating point is formatted here, and the tests on the PC test what the board runs. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

uint32_t crc32_add(uint32_t crc, const void *data, size_t n);   /* start with 0 */

char *fmt_fixed(char *out, double v, int decimals);   /* 12.340: |v| below 1e9; "nan" if it is not a number. out: 24 bytes */
char *fmt_sig(char *out, double v, int digits);       /* the shortest text that keeps this many digits. out: 32 bytes */

char *fmt_float(char *out, float v);                  /* the shortest text that reads back as the same float. out: 32 bytes */

/* A number with an optional unit: "1e9", "1GHz", "-10dBm", "250ms". unit: the unit it is in ("Hz", "V", "s", "dBm", "dB"),
 * NULL or "" for a bare number. False if there is anything else in it, or it is not finite. */
bool parse_number(const char *s, const char *unit, double *v);
bool parse_int(const char *s, int lo, int hi, int *v);
bool same_word(const char *a, const char *b);         /* whatever the case */
