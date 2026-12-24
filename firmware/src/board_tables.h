/* board_tables.h: the board as the firmware sees it.
 * WRITTEN BY gen/firmware_tables.py: change the tables it reads (or it), not this. */
#pragma once
#include <stdint.h>

#define N_SWITCH 26
#define N_CHAIN 13          /* shift registers, two switches each */
#define N_PORT 8
#define N_INST 4

enum { SW_P1, SW_E1, SW_P2, SW_E2, SW_P3, SW_E3, SW_P4, SW_E4, SW_P5, SW_E5, SW_P6, SW_E6, SW_P7, SW_E7, SW_P8, SW_E8, SW_T1, SW_X1, SW_T2, SW_X2, SW_T3, SW_X3, SW_T4, SW_X4, SW_M1, SW_M4, SW_NONE = 255 };

/* what a throw is for */
enum use { U_OFF, U_JACK, U_SHORT, U_OPEN, U_LOAD, U_R100, U_R25, U_THRU, U_LINK, U_METER, U_SOURCE, U_AUX, U_EXPA, U_EXPB, U_X, U_T1, U_T2, U_T3, U_T4, U_P1, U_P2, U_P3, U_P4, U_P5, U_P6, U_P7, U_P8, U_SHORT2, U_OPEN2, N_USE };

/* the jacks, in the order of gen/circuit.py; J_STATUS is no jack but the STATUS LED, west of B1 */
enum { J_B1, J_B2, J_B3, J_B4, J_B5, J_B6, J_B7, J_B8, J_I1, J_I2, J_I3, J_I4, J_E1A, J_E1B, J_E2A, J_E2B, J_E3A, J_E3B, J_E4A, J_E4B, J_AUX1, J_AUX2, J_STATUS, N_JACK };

extern const char *const switch_name[N_SWITCH];
extern const char *const use_name[N_USE];
extern const char *const jack_name[N_JACK];
extern const uint8_t throw_use[N_SWITCH][9];     /* [switch][RF number]: enum use; [0] is U_OFF */
extern const uint8_t switch_code[9];             /* [RF number]: V1 in bit 0 .. V4 in bit 3; [0] terminates all */
extern const uint8_t chain_switch[N_CHAIN][2];   /* [chip from the controller][0: Q0-Q3, 1: Q4-Q7] */

extern const uint8_t sw_P[9], sw_E[9];           /* by port, 1 to 8 */
extern const uint8_t sw_T[5], sw_X[5], sw_M[5];  /* by instrument, 1 to 4; SW_NONE where there is none */
extern const uint8_t partner_of[9];              /* the port at the other end of a port's thru */

/* which jack is behind a port, an instrument (5, 6: AUX1, AUX2) and an X switch's two expansion throws */
extern const uint8_t jack_of_port[9], jack_of_end[7], jack_of_exp[5][2];

/* trunk i to port j: the switches between the trunk's common line and the port's end switch */
typedef struct { uint8_t sw, rf; } throw_set;
typedef struct { uint8_t n; throw_set at[3]; } trunk_path;
extern const trunk_path trunk_to_port[5][9];

extern const uint8_t led_order[];                /* the LEDs along their wire: J_ numbers */
#define N_LED 23

/* an ADC channel: volts at its pin = a * (the ADC's reference) + b * x; x is what is asked for */
enum { ADC_DC, ADC_DET_METER, ADC_DET_SOURCE, ADC_RAIL_SYN, ADC_RAIL_USB };
typedef struct { uint8_t addr, channel, kind, jack; float a, b; } adc_channel;
extern const adc_channel adc_channels[];
#define N_ADC_CHANNEL 16
#define ADC_VREF 2.5f                            /* the ADS7828's own, 1 % */
#define DC_OPEN_V 1.2500f                         /* what a jack with nothing on it floats to, and reads */
#define DC_OPEN_BAND_V 0.14f                      /* .. give or take this: 0.102 V by the resistors, the buffer and the ADC at their worst */
#define DC_LEAST_V -27.50f                       /* the ends of the range: 0 V and the reference at the ADC */
#define DC_MOST_V 30.00f
#define DC_TAP_US 500                            /* the taps' time constant */
#define DC_JACK_US 11500                         /* and that of a jack with nothing on it: 1.1 M and its blocking capacitor */
#define DC_STEP_V 0.0140f                         /* one step of the ADC, at the jack */

/* the detectors behind their pads: AD8317 data sheet Rev. D, table 1, typical; pad_db is CALCULATED,
 * not measured, from the circuit's resistors and the chip's own input impedance. None of it is calibrated */
typedef struct { float ghz, slope_mv, intercept_dbm, pad_db, max_dbm, min_dbm; } detector_point;  /* max, min: at the pad */
extern const detector_point detector_table[];
#define N_DETECTOR 6
#define METER_MAX_DBM 5.5f                       /* above this, at some frequency, the detector no longer tells how much */

/* dB from a board jack to the meter's pad at two frequencies: a straight line between and beyond them */
#define LOSS_F1_GHZ 1.0f
#define LOSS_F2_GHZ 6.0f
extern const float port_to_meter_db[9][2];

/* ---- the self-test's plan: gen/firmware_tables.py says how it is made
 *
 * 180 of the 208 throws are in reach with nothing connected. */
enum { ST_BASE, ST_REFLECT, ST_MATCH, ST_THROUGH };
#define ST_PATH 10
#define ST_NF 8
typedef struct {
    uint8_t kind;             /* ST_BASE: the path with its last switch off; ST_REFLECT: ends in something that
                                 reflects; ST_MATCH: ends in 50 ohm; ST_THROUGH: ends in the meter */
    int8_t gamma;             /* the end's reflection, hundredths */
    uint8_t n;
    int16_t base;             /* the step this one is measured against, -1: none */
    throw_set path[ST_PATH];  /* the first is the source's own switch */
    float ns;                 /* the lines' delay from the source's splitter to the end, one way; the switches' comes on top */
    float db[2];              /* the loss of all of it, one way, at LOSS_F1_GHZ and LOSS_F2_GHZ */
} st_step;
#define ST_SWITCH_NS 0.040f      /* through one switch: an ESTIMATE, from which the self-test starts to fit */
#define ST_STEPS 160
extern const st_step st_steps[ST_STEPS];
extern const float st_freq_mhz[ST_NF];
extern const uint32_t st_plan_id;        /* changes with the steps: stored readings of another plan are not used */
extern const uint8_t st_reach[N_SWITCH][9];   /* 1: some step proves this throw */
