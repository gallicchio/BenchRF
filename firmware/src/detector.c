#include "detector.h"
#include <math.h>
#include "board_tables.h"

static detector_point at(double hz)
{
    float g = (float)(hz / 1e9);
    const detector_point *t = detector_table;
    if (g <= t[0].ghz)
        return t[0];
    for (int i = 1; i < N_DETECTOR; i++)
        if (g <= t[i].ghz) {
            float k = (g - t[i - 1].ghz) / (t[i].ghz - t[i - 1].ghz);
#define MIX(f) .f = t[i - 1].f + k * (t[i].f - t[i - 1].f)
            detector_point p = {.ghz = g, MIX(slope_mv), MIX(intercept_dbm), MIX(pad_db), MIX(max_dbm), MIX(min_dbm)};
            return p;
        }
    return t[N_DETECTOR - 1];
}

float detector_dbm(float volts, double hz, int *range)
{
    detector_point p = at(hz);
    float dbm = volts * 1000 / p.slope_mv + p.intercept_dbm + p.pad_db;
    *range = dbm > p.max_dbm ? P_OVER : dbm < p.min_dbm ? P_UNDER : P_OK;
    return dbm;
}

float detector_volts(float dbm, double hz)
{
    detector_point p = at(hz);
    return (dbm - p.pad_db - p.intercept_dbm) * p.slope_mv / 1000;
}

float detector_guard_volts(float dbm, double hz)
{
    if (hz > 0)
        return detector_volts(dbm, hz);
    float v = detector_volts(dbm, BAND_MOST_HZ);     /* the table's figures go on past the board's band, so its end is one more point */
    for (int i = 0; i < N_DETECTOR && detector_table[i].ghz * 1e9 < BAND_MOST_HZ; i++)
        v = fmaxf(v, detector_volts(dbm, detector_table[i].ghz * 1e9));
    return v;
}

float port_loss_db(int port, double hz)
{
    const float *l = port_to_meter_db[port];
    return l[0] + (l[1] - l[0]) * ((float)(hz / 1e9) - LOSS_F1_GHZ) / (LOSS_F2_GHZ - LOSS_F1_GHZ);
}
