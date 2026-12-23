/* rf.h: the RF side as parts.c and emu.py see it. */
#pragma once
#include "board.h"
typedef signed char s8_t;
typedef struct { int undefined, direct, held, timing, synth, reference; } breaches;
extern breaches breach;
double rf_detector(part *p, bool second);
void rf_tick(void);
int sw_at(int k);
int sw_code(int k);
double att_db(int k);
double synth_hz(void);
double synth_dbm(void);
double synth_rail(void);
