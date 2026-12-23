/* meter.h: the power detector behind instrument 1's mode switch. */
#pragma once
#include <stdbool.h>
#include "board_tables.h"

#define METER_LIMIT_DBM (METER_MAX_DBM - 0.5f)      /* the limit at power-up, at the meter's pad: just inside what it can tell */
#define METER_LIMIT_LEAST -30.0f

void meter_reset(void);
/* dBm at the jack of the port the meter is at; range: detector.h's P_ */
bool meter_read(double hz, float *dbm, int *range);
bool meter_visit(int port, double hz, float *dbm, int *range);   /* go there, read, and put everything back */
void meter_guard(void);                             /* disconnects the meter as soon as it reads more than the limit */
extern double meter_hz;                             /* the signal's frequency, 0: not known, and the limit then holds at any */
extern float meter_correction[N_PORT + 1];          /* dB added to a port's reading */
