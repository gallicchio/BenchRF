/* meter.h: the power detector behind instrument 1's mode switch. */
#pragma once
#include <stdbool.h>
#include "board_tables.h"
#include "setup.h"

#define METER_LIMIT_DBM (METER_MAX_DBM - 0.5f)      /* the limit at power-up, at the meter's pad: just inside what it can tell */
#define METER_LIMIT_LEAST -30.0f

void meter_reset(void);
/* dBm at the jack of the port the meter is at; range: detector.h's P_ */
bool meter_read(double hz, float *dbm, int *range);
bool meter_visit(int port, double hz, float *dbm, int *range);   /* go there, read, and put everything back */
/* Does RF come in where this setup has the meter? It is made so, listened to, and what was there before is put back; the caller sees to it that
 * the setup connects no one but the meter to anything new. HEARD: yes, with what it reads at its pad (as for the frequency at which that is
 * least). NOT_FREE: the setup needs a switch twice, which is when instrument 1 or its AUX jack has the meter's place: nothing is known. */
enum { RF_QUIET, RF_HEARD, RF_NOT_FREE, RF_FAILED };
#define RF_LIMIT_DBM 0.0f                           /* at the pad: +4 to +6 dBm at the jack; the source's chip stands about +14 there */
int meter_listen(const setup *with, float *dbm);
void meter_guard(void);                             /* disconnects the meter as soon as it reads more than the limit */
extern double meter_hz;                             /* the signal's frequency, 0: not known, and the limit then holds at any */
extern float meter_correction[N_PORT + 1];          /* dB added to a port's reading */
