/* detector.h: volts from an AD8317 to dBm at the input of its pad, by the data sheet's table. Not calibrated. */
#pragma once
#define BAND_LEAST_HZ 10e6                          /* the board's */
#define BAND_MOST_HZ 6e9
enum { P_OK, P_UNDER, P_OVER };                     /* within the range the data sheet gives 1 dB for, below it, above it */
float detector_dbm(float volts, double hz, int *range);
float detector_volts(float dbm, double hz);
float detector_guard_volts(float dbm, double hz);   /* the output is lower than this above dbm. hz 0: at any frequency up to 6 GHz */
float port_loss_db(int port, double hz);            /* from a board jack to the meter's pad */
