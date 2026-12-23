/* board_pins.h: which RP2354A GPIO does what, and who is on the I2C bus.
 * WRITTEN BY gen/firmware_tables.py: change the tables it reads (or it), not this. */
#pragma once

#define PIN_RF_CLK       0   /* the two step attenuators' clock */
#define PIN_RF_DAT       1   /* the two step attenuators' data, LSB first */
#define PIN_ATT1_LE      2   /* attenuator 1's latch */
#define PIN_ATT2_LE      3   /* attenuator 2's latch */
#define PIN_SR_RD        4   /* the last shift register's output: the chain read back */
#define PIN_SYN_CLK      5   /* synthesizer clock; low whenever its supply is off */
#define PIN_SYN_DAT      6   /* synthesizer data; low whenever its supply is off */
#define PIN_SYN_LE       7   /* synthesizer latch; low whenever its supply is off */
#define PIN_SYN_CE       8   /* synthesizer chip enable; low whenever its supply is off */
#define PIN_SYN_RFEN     9   /* synthesizer output enable; low whenever its supply is off */
#define PIN_SYN_LD      10   /* synthesizer lock detect */
#define PIN_SYN_MUX     11   /* synthesizer register read-back */
#define PIN_SDA         12   /* I2C0: the two ADCs and the temperature sensor */
#define PIN_SCL         13   /* I2C0 */
#define PIN_SR_CLK      14   /* shift clock */
#define PIN_SR_DAT      15   /* shift data */
#define PIN_SR_LATCH    16   /* rising edge: every switch takes its new setting at once */
#define PIN_SR_OE_N     17   /* low lets the shift registers drive; 4.7 k up, so blank = every port terminated */
#define PIN_LED_DAT     18   /* one-wire data to the 23 LEDs */
#define PIN_SYN_PWR_EN  19   /* high powers the synthesizer and its oscillator; low at reset */
#define PIN_FL_MISO     20   /* SPI0 RX: the calibration flash */
#define PIN_FL_CS_N     21   /* the flash's select, low = active */
#define PIN_FL_SCK      22   /* SPI0 SCK */
#define PIN_FL_MOSI     23   /* SPI0 TX */
#define PIN_TRIG_IN     24   /* trigger in, after its Schmitt buffer */
#define PIN_TRIG_OUT    25   /* trigger out, to its buffer */
#define PIN_BTN_PORT    26   /* button, low = pressed: steps the port */
#define PIN_BTN_STATE   27   /* button, low = pressed: steps that port's state */

#define I2C_ADC1 0x48   /* U91, ADS7828 */
#define I2C_ADC2 0x49   /* U92, ADS7828 */
#define I2C_TEMP 0x4a   /* U93, TMP117 */
