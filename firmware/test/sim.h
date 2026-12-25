/* sim.h: the simulated board: sim_board.c is what sits at the controller's pins, sim_rf.c the way of a signal through the
 * switches, sim_main.c the serial port and the side channel by which a test plants faults and looks at the hardware. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { N_SW = 26, N_JK = 22, N_CHIP = 13 };

/* ---- sim_board.c */
typedef struct {
    double rail_v;                  /* the synthesizer's supply now */
    double hz;                      /* what comes out, 0: nothing */
    double dbm;                     /* at the chip */
} sim_synth;

typedef struct {
    int undefined;                  /* a switch was given a code that its data sheet does not define */
    int direct;                     /* a switch went from one throw to another without "off" between them */
    int held;                       /* one of the synthesizer's five lines was high, or its outputs pulled up, without its supply */
    int timing;                     /* a clock, a latch or a data line quicker than the parts' data sheets allow */
    int synth;                      /* a register with a value its data sheet forbids */
    int reference;                  /* an ADC conversion while its reference was off or had not settled */
    int backfed;                    /* a line of the shift registers or the attenuators was high while their supply, 3V3_RF, was not there */
    int unlocked;                   /* the source's output was on while its loop was not locked */
    int floating;                   /* an input was listened to while nothing drove it. The chip's pull-down does not count: RP2350-E9 */
} sim_breaches;

typedef struct {
    int code[N_SW];                 /* V4 V3 V2 V1 at its pins */
    int at[N_SW];                   /* the throw it really is at, 0: off */
    int stuck[N_SW];                /* planted: -1, or the throw it stays at */
    double std[N_SW][9];            /* planted: ohms in place of what is at this throw; negative: as built */
    int chain_bit, chain_level;     /* planted: this bit of the chain (chip * 8 + Q) is stuck at this level; -1: none */
    int out_bit, out_level;         /* planted: an output pin that is stuck, behind the register */
    double delay_is, loss_is, switch_ns;    /* sim_rf_model() */
    double match_closed, match_off;         /* sim_rf_mismatch() */
    unsigned match_seed;
    double mm[N_SW][9];             /* each line's real length, by the switch and pin at either end: sim_rf_lengths() */
    double tap_off[N_JK];           /* planted: how far a DC tap's two resistors are from equal, a fraction; NAN: as built */
    double dc[N_JK];                /* volts at a jack; NAN: nothing there */
    bool pin_off[N_JK];             /* planted: the jack's pin does not touch its land: what is plugged in is not there */
    double cut_ns[N_JK];            /* planted: the line ends this much before the jack's land: its blocking capacitor is off */
    double rf_dbm[N_JK], rf_hz;     /* a signal into a jack; -INFINITY: none */
    double temp;
    bool dead[128];                 /* I2C addresses that do not answer */
    bool rail_dead, synth_dead;
    bool number_dead;               /* planted: the synthesizer's MUX pin says nothing; all else of it works */
    bool rf_rail_dead;              /* 3V3_RF: both ADCs, the thermometer, the shift registers, the switches, the attenuators */
    double adc_late_us[2];          /* planted: the RF side's supply rises: the ADCs answer that much later than the thermometer */
    bool trig_loop;                 /* planted: TRIG OUT comes back at TRIG IN */
    int trig_at_latch;              /* planted: so many triggers come with the next latch edge that changes a switch */
    bool unlock;                    /* planted: the loop has lost its lock, and the VCO runs on somewhere */
    double flicker_us;              /* planted: LD changes its level this often */
    int pair[4];                    /* planted: two throws (switch, throw, switch, throw) that lose pair_db when closed together: */
    double pair_db;                 /* wrong readings that no one throw explains */
    uint32_t met[N_JK];             /* what each jack has been connected to at any latch since "clear": a bit for each jack, */
                                    /* then METER, SOURCE */
    double poll_gap_us;             /* the longest time without hal_poll(), in the firmware's own time */
    double source_level;        /* dB more or less from the source than it should give, or that its detector reads */
    sim_breaches breach;
    long latches;                   /* latch edges that changed a switch */
    int bad_latches;                /* those that gave any switch an undefined code */
    long trig_out, trig_in, led_frames;
    uint32_t led[64];
    double att[2];                  /* dB */
    double over_us, over_us_max;    /* how long the meter has been above over_dbm, now and at the most */
    double over_dbm;
    bool oe;                        /* the registers drive the switches */
    bool button[2];
} sim_state;

extern sim_state S;
void sim_board_start(void);
uint64_t sim_ns(void);
void sim_dc(int jack, double v);    /* volts at a jack from now on; NAN: the cable is off */
void sim_rf_rise(double us1, double us2);
void sim_skip_us(uint64_t us);      /* let time pass; whatever is due happens */
sim_synth sim_synth_now(void);
extern void (*sim_due)(uint64_t us);    /* called as time passes: the side channel's "later" */

/* ---- sim_rf.c */
double sim_meter_dbm(void);         /* at the meter's pad */
double sim_reflectometer_dbm(void); /* at its own pad */
double sim_way(double hz, double *db, double *ns);  /* from the source's splitter to where it ends: one way; its reflection */
double sim_detector_volts(double dbm, double hz);
void sim_rf_model(double delay, double loss, double switch_ns);     /* factors on what was computed; one switch's delay */
void sim_rf_lengths(double mm, unsigned seed);
void sim_rf_mismatch(double closed, double off, unsigned seed);
void sim_trace(int jack, char *out, size_t size);   /* where a signal that enters at a jack ends, by the way of the throws */
int sim_meets(int jack);            /* the same as a number: another jack's, N_JK the meter, N_JK + 1 the source, -1 anything else */
