"""Which RP2354A pin does what: the one source of truth. The circuit, the schematic and the firmware's header
(firmware/src/board_pins.h, written by gen/firmware_tables.py) are made from this table.

The groups follow the board: the controller stands in the west, turned half round, so that pins 2 to 15 face east. Order
within a group is free: the router's. Fixed by the chip: SPI0 on 20 to 23, I2C0 on 12 and 13 (RP2350 data sheet, GPIO
function table).
"""
# GPIO -> (net, what it is)
GPIO = {
    # the east side, bottom to top: across the board to the synthesizer (north-east) and the link (south, middle)
    0: ("RF_CLK", "the two step attenuators' clock"),
    1: ("RF_DAT", "the two step attenuators' data, LSB first"),
    2: ("ATT1_LE", "attenuator 1's latch"),
    3: ("ATT2_LE", "attenuator 2's latch"),
    4: ("SR_RD", "the last shift register's output: the chain read back"),
    5: ("SYN_CLK", "synthesizer clock; low whenever its supply is off"),
    6: ("SYN_DAT", "synthesizer data; low whenever its supply is off"),
    7: ("SYN_LE", "synthesizer latch; low whenever its supply is off"),
    8: ("SYN_CE", "synthesizer chip enable; low whenever its supply is off"),
    9: ("SYN_RFEN", "synthesizer output enable; low whenever its supply is off"),
    10: ("SYN_LD", "synthesizer lock detect"),
    11: ("SYN_MUX", "synthesizer register read-back"),
    # the north side: the switch chain, the I2C bus and the LEDs
    12: ("SDA", "I2C0: the two ADCs and the temperature sensor"),
    13: ("SCL", "I2C0"),
    14: ("SR_CLK", "shift clock"),
    15: ("SR_DAT", "shift data"),
    16: ("SR_LATCH", "rising edge: every switch takes its new setting at once"),
    17: ("SR_OE_N", "low lets the shift registers drive; 4.7 k up, so blank = every port terminated"),
    18: ("LED_DAT", "one-wire data to the 23 LEDs"),
    # the west side: flash, trigger, buttons
    19: ("SYN_PWR_EN", "high powers the synthesizer and its oscillator; low at reset"),
    20: ("FL_MISO", "SPI0 RX: the calibration flash"),
    21: ("FL_CS_N", "the flash's select, low = active"),
    22: ("FL_SCK", "SPI0 SCK"),
    23: ("FL_MOSI", "SPI0 TX"),
    24: ("TRIG_IN", "trigger in, after its Schmitt buffer"),
    25: ("TRIG_OUT", "trigger out, to its buffer"),
    26: ("BTN_PORT", "button, low = pressed: steps the port"),
    27: ("BTN_STATE", "button, low = pressed: steps that port's state"),
    # 28 and 29 are spare, and not brought out: their pins stand behind the 1.1 V and 3.3 V capacitors
}
NET = {g: n for g, (n, _) in GPIO.items()}
GPIO_OF = {n: g for g, n in NET.items()}
# GPIO number -> QFN-60 pin (RP2350 data sheet, table of QFN-60 pins; as GPiBridge's, built and working)
QFN = {0: 2, 1: 3, 2: 4, 3: 5, 4: 7, 5: 8, 6: 9, 7: 10, 8: 12, 9: 13, 10: 14, 11: 15, 12: 16, 13: 17, 14: 18, 15: 19,
       16: 27, 17: 28, 18: 29, 19: 31, 20: 32, 21: 33, 22: 34, 23: 35, 24: 36, 25: 37, 26: 40, 27: 41, 28: 42, 29: 43}

# The shift-register chain, from the controller round the board and back. Each drives two switches: Q0..Q3 are V1..V4 of
# the first, Q4..Q7 of the second. The order runs east along the port row and back west along the trunk row.
CHAIN = [("U71", "P1", "E1"), ("U72", "P2", "E2"), ("U73", "P3", "E3"), ("U74", "P4", "E4"), ("U75", "P5", "E5"),
         ("U76", "P6", "E6"), ("U77", "P7", "E7"), ("U78", "P8", "E8"), ("U79", "X4", "X3"), ("U80", "T4", "M4"),
         ("U81", "T3", "T2"), ("U82", "M1", "T1"), ("U83", "X2", "X1")]

# I2C addresses. ADS7828: 1001 0 A1 A0 (data sheet, "Address byte"). TMP117: ADD0 to SDA = 0x4A
I2C = {"U91": 0x48, "U92": 0x49, "U93": 0x4A}

# PE42482 control codes, LS = 0 (DOC-75785-5, truth table): (V4, V3, V2, V1). Every other code with V4 = 1 is undefined
SWITCH_CODE = {"RF1": 0b0000, "RF2": 0b0100, "RF3": 0b0010, "RF4": 0b0110, "RF5": 0b0001, "RF6": 0b0101, "RF7": 0b0011,
               "RF8": 0b0111, "OFF": 0b1000}
