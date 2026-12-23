/* board.h: the nets, and what a part's model may ask of them. */
#pragma once
#include "emu.h"

enum { MAX_NET = 1024, MAX_PIN = 64 };
typedef struct part part;
typedef void (*pin_fn)(part *p, int pin, int level);
struct part {
    int type, index;
    char ref[8];
    int net[MAX_PIN + 1];           /* by pin number; -1: not in the netlist */
    int drv[MAX_PIN + 1];           /* the pin's own driver, made at its first use */
    int lis[MAX_PIN + 1];
    int vcc;                        /* the pin that supplies it */
    double vmin;                    /* below this it does nothing */
    bool on;
    void (*power)(part *p, bool on);
    void *s;
};
enum { T_CHIP = 1, T_HC595, T_SWITCH, T_ADC, T_TEMP, T_FLASH, T_SYNTH, T_ATT, T_DET, T_LED, T_BUFFER, T_LDO, T_USBC, T_BUTTON, T_JACK, T_OPAMP, T_DIODE, T_OSC, T_XTAL, T_ESD, T_TEST };

void pin_drive(part *p, int pin, double v, double r);   /* r <= 0: lets go */
void pin_listen(part *p, int pin, double il, double ih, pin_fn fn);     /* thresholds as fractions of its supply, or volts if above 1 */
int pin_level(part *p, int pin);
double pin_volts(part *p, int pin);
double pin_ohms(part *p, int pin);                      /* what drives the pin from outside, by its conductance */
double vcc_of(part *p);
void stiff_set(int net, double v);
void analog_now(void);

void parts_make(part *p);
void parts_tick(void);
void rf_changed(void);
extern part *parts[];
extern int n_parts;
extern double corner_pull;          /* the RP2350's pull-ups and pull-downs, ohms */
#define PINNAME(p, k) (p)->ref, (k)
bool chip_listens(int pin);             /* the controller's input buffer at this pin is on */
