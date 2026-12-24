"""Pin audit table for BenchRF rev A. Run it with

    python3 tools/pin_audit/pin_audit.py tools/pin_audit/BenchRF.py -v

NETLIST is hardware/checks/netlist.net. On 2026-12-23 it was compared with a netlist exported afresh from
hardware/BenchRF.kicad_sch: the same nets, pins and values. PIN_AUDIT_NETLIST in the environment names another one.

Every row was transcribed from the data sheet before gen/lib.py and gen/circuit.py were read. A source is
'file:line "quote"', where the file is the text that `pdftotext -layout` makes of datasheets/<same name>.pdf, and p. is the
page of the PDF. The data sheets are not in git. MEMORY marks what no document on disk supports.
"""
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
NETLIST = os.environ.get('PIN_AUDIT_NETLIST') or os.path.join(_HERE, '..', '..', 'hardware', 'checks', 'netlist.net')

RP, SW, AT, DT = 'rp2350-datasheet.txt', 'pe42482ds.txt', 'pe43711.txt', 'ad8317.txt'
MX, SR, LD, AD = 'max2871.txt', '74hc595bq_C730243.txt', 'tps7a20_C2862740.txt', 'ads7828_C701650.txt'
TM, LV, FL, OS = 'tmp117.txt', 'sn74lvc2g17_C10429.txt', 'W25Q128JVSIQ_C97521.txt', 'sit1602.txt'
WS, UE = 'ws2812b-2020-v6_C52917434.txt', 'usblc6.txt'
OA = 'tlv9004_C2058050.txt'

# ---- rails -----------------------------------------------------------------------------------------------------------
# TPS7A2033 in SOT-23-5: +-1.5 % from 1 to 300 mA (LD:268-274, DBV row): 3.2505 to 3.3495 V.
_V33 = (3.2505, 3.3495)
RAILS = {
    'GND': (0.0, 0.0),
    # MEMORY: 4.75 to 5.25 V is USB 2.0's range at a host's connector. USB-C allows a source 5.5 V (MEMORY as well): see
    # docs/PIN_AUDIT.md, the finding on the LEDs' supply.
    'USB_5V': (4.75, 5.25),
    'VBUS': (4.59, 5.25),             # behind R908, 0.47 ohm: 0.16 V at 0.34 A
    '5V_REG': (4.09, 5.1),            # behind D90, a Schottky: 0.5 V at most at 0.34 A (0.6 V at 1 A)
    # behind D100, a silicon diode (added after the audit): 5.5 V less 0.3 V (est., dark LEDs) to 4.5 V less 1.1 V (1 A)
    'VLED': (3.4, 5.2),
    '3V3_D': _V33,                    # U2
    '3V3_RF': _V33,                   # U3
    '3V3_S': _V33,                    # U4 while SYN_PWR_EN is high; 0 V otherwise
    # 33 ohm (R11) from 3V3_D x "only draws around 200 uA" (hardware-design-with-rp2350.txt:301) = 7 mV
    'VREG_AVDD': (3.243, 3.3495),
    # U1's own regulator: 1.1 V by default (RP:27505), "voltage deviation -3 +3 % of selected output voltage" (RP:86759)
    '1V1': (1.067, 1.133),
    'VREG_LX': (0.0, 3.3495),         # the switch node: 0 to VREG_VIN
    # AD8317's output, tied to VSET: "Voltage Swing ... VPOS - 0.1" (DT:183), so never above VPOS
    'METER_OUT': (0.0, 3.2495),
    'REFL_OUT': (0.0, 3.2495),
}

NOT_IC = {'J51'}


def gnd(pins, src, name='GND'):
    return {p: (name, 0, 0, src) for p in pins.split()}


# ---- the parts -------------------------------------------------------------------------------------------------------
_io = RP + ':86357 "IOVDD 11, 20, 30, 38, 45, 54" (54 is QSPI_IOVDD, a slip; pin 1 is in the figure, :976, p. 16); :86709 "IOVDD 1.62 3.63 V"'
_dv = RP + ':86356 "DVDD 6, 23, 39"; :86725 "DVDD Digital core 1.05 1.1 1.16 V"'
PARTS = {
    'RP2354A': {
        **{p: ('IOVDD', 1.62, 3.63, _io) for p in ('1', '11', '20', '30', '38', '45')},
        **{p: ('DVDD', 1.05, 1.16, _dv) for p in ('6', '23', '39')},
        '44': ('ADC_AVDD', 1.62, 3.63, RP + ':86360 "ADC_AVDD 44"; :86730 "ADC_AVDD ADC 1.62 3.3 3.63 V"'),
        '46': ('VREG_AVDD', 3.135, 3.63, RP + ':86361 "VREG_AVDD 46"; :86727 "VREG_AVDD 3.135 3.3 3.63 V"'),
        '47': ('VREG_PGND', 0, 0, RP + ':86363 "VREG_PGND 47 Voltage regulator ground"'),
        '48': ('VREG_LX', 0, 5.5, RP + ':86364 "VREG_LX 48 Voltage regulator switching"; it swings to VREG_VIN, 5.5 V at most (:86726)'),
        '49': ('VREG_VIN', 2.7, 5.5, RP + ':86366 "VREG_VIN 49"; :86726 "VREG_VIN 2.7 3.3 5.5 V"'),
        '50': ('VREG_FB', 1.05, 1.16, RP + ':1097 "VREG_FB ... connect to filtered VREG output (e.g. to DVDD"; DVDD\'s range, :86725'),
        '53': ('USB_OTP_VDD', 3.135, 3.63, RP + ':86359 "USB_OTP_VDD 53"; :86728 "USB_OTP_VDD 3.135 3.3 3.63 V"'),
        '54': ('QSPI_IOVDD', 2.97, 3.63, RP + ':86358 "QSPI_IOVDD 54"; :86712 "QSPI_IOVDD 2.97 3.3 3.63 V", the RP2354\'s row (:86742)'),
        '61': ('GND', 0, 0, RP + ':1031 "GND", the pad in the pinout figure, p. 16; pin list p. 1335'),
    },
    'PE42482': {
        '8': ('VDD', 2.3, 5.5, SW + ':804 "8 VDD Supply voltage, nominal 3.3V"; :108 "Supply voltage, VDD 2.3 3.3 5.5 V", p. 3'),
        '1': ('LS', 0, 0, SW + ':791 "1 LS Logic Select"; the truth table\'s LS = 0 half is the firmware\'s, p. 9'),
        **gnd('3 5 7 14 16 18 21 23', SW + ':797 "3, 5, 7, 14, 16, 18, 21, 23 GND Ground", p. 19'),
        **gnd('20', SW + ' Table 9 note, p. 19: pin 20 (NC) "can be connected to GND or left not connected"', 'NC (GND allowed)'),
        **gnd('25', SW + ':829 "Pad GND Exposed pad. Ground for proper operation"', 'EP'),
    },
    'PE43711': {
        '2': ('VDD', 2.3, 5.5, AT + ':779 "2 VDD Supply voltage"; :104 "Supply voltage, VDD 2.3 5.5 V", p. 3'),
        '3': ('P/S', 1.17, 3.6, AT + ':781 "3 Serial/parallel mode select"; high = serial, p. 8; digital high 1.17 to 3.6 V, p. 3'),
        **gnd('4 6 7 8 9 10 11 12 13 15', AT + ':783 "4, 6-13, 15 GND Ground", p. 24'),
        **gnd('1 19 20 21 22 23 24', AT + ' p. 8: the parallel inputs are grounded in serial mode; pins p. 24', 'C0.25..C16'),
        **gnd('25', AT + ':808 "Pad GND Exposed pad. Ground for proper operation"', 'EP'),
    },
    'AD8317': {
        '7': ('VPOS', 3.0, 5.5, DT + ':277 "7 VPOS Positive Supply Voltage: 3.0 V to 5.5 V"'),
        '4': ('VSET', 0, 3.2505, DT + ':228 "VSET Voltage 0 V to VPOS"; tied to VOUT for measurement, :113'),
        '2': ('COMM', 0, 0, DT + ':268 "2 COMM Device Common. Connect to a low impedance ground plane"'),
        '9': ('EPAD', 0, 0, DT + ':279 "EPAD Exposed pad must be connected to ground"'),
    },
    'MAX2871': {
        **{p: (n, 3.0, 3.6, MX + ' pin table p. 11-12, "%s %s"; :210 "VCC_ = +3V to +3.6V"' % (p, n)) for p, n in
           (('6', 'VCC_CP'), ('10', 'VCC_PLL'), ('16', 'VCC_RF'), ('17', 'VCC_VCO'), ('28', 'VCC_DIG'), ('32', 'VCC_SD'))},
        **{p: (n, 3.0, 3.6, MX + ' p. 16: an output that is not used goes to VCC_RF') for p, n in (('14', 'RFOUTB_P'), ('15', 'RFOUTB_N'))},
        **gnd('8 9 11 18 21 27 31', MX + ' pin table p. 11-12: GND_CP 8, GND_PLL 9, GND_RF 11, GND_VCO 18, GND_TUNE 21, GND_DIG 27, GND_SD 31'),
        **gnd('33', MX + ' pin table p. 12: EP to ground', 'EP'),
        '5': ('NC', None, None, MX + ':746 "Fast-Lock Switch ... No connect in" :748 "Normal mode"'),
    },
    '74HC595BQ': {
        '16': ('VCC', 2.0, 6.0, SR + ':258 "VCC 16 supply voltage"; :358 "VCC supply voltage 2.0 5.0 6.0"'),
        '10': ('MR', 2.36, 6.0, SR + ':252 "MR 10 master reset (active LOW)"; VIH 2.36 V at 3.3 V, a straight line between 1.5 V at 2.0 V '
                                     'and 3.15 V at 4.5 V, p. 7'),
        **gnd('8', SR + ':250 "GND 8 ground (0 V)"'),
        **gnd('17', SR + ' p. 4, the BQ package: the pad is marked GND', 'EP'),
    },
    'TPS7A2033': {
        '1': ('IN', 1.6, 6.0, LD + ':163 "IN 4 1" (DBV = 1); :224 "VIN 1.6 6.0 V"'),
        '2': ('GND', 0, 0, LD + ':175 "GND 2 2" (DBV = 2)'),
        '4': ('NC', None, None, LD + ':176 "N/C - 4", no internal connection'),
        '5': ('OUT', 3.2505, 3.3495, LD + ':167 "OUT 1 5" (DBV = 5); :272-274 +-1.5 %, DBV, 1 to 300 mA'),
    },
    'ADS7828': {
        '16': ('+VDD', 2.7, 3.6, AD + ':133 "16 +VDD Power Supply, 3.3V Nominal"; :193 "+VDD Specified Performance 2.7 3.6"'),
        '9': ('GND', 0, 0, AD + ':126 "9 GND Analog Ground"'),
        '11': ('COM', -0.2, 0.2, AD + ':128 "11 COM Common to Analog Input Channel"; negative input -0.2 to +0.2 V, p. 3'),
    },
    'TLV9004': {
        '4': ('V+', 1.8, 5.5, OA + ' pin functions, TLV9004, TSSOP: "V+ 4"; recommended supply 1.8 to 5.5 V'),
        '11': ('V-', 0, 0, OA + ' pin functions, TLV9004, TSSOP: "V- 11"; the negative supply, ground here'),
    },
    'TMP117': {
        '5': ('V+', 1.8, 5.5, TM + ':194 "V+ 5 B1 I Supply voltage"; :232 "V+ 1.8 3.3 5.5 V"'),
        '2': ('GND', 0, 0, TM + ':191 "GND 2 B2 Ground"'),
        '7': ('EP', 0, 0, TM + ':1907 "If the thermal pad is soldered, it must be left floating or grounded"'),
    },
    'SN74LVC2G17': {
        '5': ('VCC', 1.65, 5.5, LV + ':130 "VCC 5 P"; :178 "VCC 1.65 5.5 V"'),
        '2': ('GND', 0, 0, LV + ':129 "GND 2 G"; :100 the pin drawing'),
    },
    'W25Q128JV': {
        '8': ('VCC', 3.0, 3.6, FL + ':245 "8 VCC Power Supply"; :2991 "FR = 133MHz 3.0 3.6 V"'),
        '4': ('GND', 0, 0, FL + ':239 "4 GND Ground"'),
        '3': ('/WP', 2.35, 3.75, FL + ':238 "3 /WP (IO2)"; :3105 "Input High Voltage VIH VCC x 0.7 VCC + 0.4"'),
        '7': ('/HOLD', 2.35, 3.75, FL + ':243 "7 /HOLD or /RESET (IO3)"; as pin 3'),
    },
    '25 MHz': {
        '4': ('VDD', 2.97, 3.63, OS + ':129 "4 VDD Power supply voltage"; option 33, 3.3 V +-10 %, p. 1'),
        '2': ('GND', 0, 0, OS + ':127 "2 GND Electrical ground"'),
        '1': ('OE', 2.35, 3.63, OS + ':87 "Input High Voltage VIH 70% ... Vdd Pin 1, OE or ST"'),
    },
    'WS2812B-2020': {
        '4': ('VDD', 3.3, 5.3, WS + ':71 "4 VDD Power Supply Pin"; :80 "Supply VDD +3.3 to +5.3 V"'),
        '2': ('GND', 0, 0, WS + ':67 "2 GND Signal ground and power ground"'),
    },
    'USBLC6-2SC6': {
        '5': ('VBUS', 0, 5.25, UE + ':23 "GND 2 5 VBUS"; :90 "IRM VRM = 5.25 V"'),
        '2': ('GND', 0, 0, UE + ':23 "GND 2 5 VBUS"'),
    },
}

# ---- signals ---------------------------------------------------------------------------------------------------------
# USBLC6-2: 1 and 6 are I/O1, 3 and 4 are I/O2 (usblc6.txt, the figure on p. 1)
PASSTHRU = {'USBLC6-2SC6': {'1': '6', '6': '1', '3': '4', '4': '3'}}
SERIES_C = {'C665', 'C666', 'C667'}    # the synthesizer's reference and its two outputs are AC coupled


# Signal pins, by number, from the data sheets' pin tables. KiCad writes a pin's function as <name>_<number>, so each row
# below asks for the name and the number together: a symbol with a name on the wrong pin fails.
PIN = {
    'RP2354A': {'USB_DM': '51', 'USB_DP': '52', 'SWCLK': '24', 'SWDIO': '25', 'GPIO4': '7', 'GPIO24': '36'},   # p. 1333-1335
    'PE42482': {'V1': '9', 'V2': '10', 'V3': '11', 'V4': '12', 'RF8': '19'},                                 # p. 19
    'PE43711': {'LE': '16', 'CLK': '17', 'SI': '18'},                                                       # p. 24
    'MAX2871': {'CLK': '1', 'DATA': '2', 'LE': '3', 'CE': '4', 'LD': '25', 'RFOUT_EN': '26', 'REF_IN': '29', 'MUX': '30'},  # p. 11-12
    '74HC595BQ': {'Q7S': '9', 'MR': '10', 'SHCP': '11', 'STCP': '12', 'OE': '13', 'DS': '14'},                # p. 5
    'TPS7A2033': {'EN': '3'},                                                                                # p. 4, DBV
    'W25Q128JV': {'CS': '1', 'DO': '2', 'DI': '5', 'CLK': '6'},                                              # p. 6
    'SN74LVC2G17': {'1A': '1', '2A': '3'},                                                                   # p. 3-4
    'ADS7828': {'SCL': '14', 'SDA': '15', **{'CH%d' % k: str(k + 1) for k in range(8)}},
    'TLV9004': {'OUT1': '1', 'IN1-': '2', 'IN1+': '3', 'IN2+': '5', 'IN2-': '6', 'OUT2': '7', 'OUT3': '8', 'IN3-': '9', 'IN3+': '10',
                'IN4+': '12', 'IN4-': '13', 'OUT4': '14'},                                                    # pin functions, TSSOP
                                                                     # p. 3
    'TMP117': {'SCL': '1', 'SDA': '6'},                                                                      # p. 4
    'SMA': {'In': '1'},
}
PART_OF = {'U1': 'RP2354A', 'U4': 'TPS7A2033', 'U5': 'SN74LVC2G17', 'U61': 'PE43711', 'U62': 'PE43711', 'U65': 'MAX2871',
           'U91': 'ADS7828', 'U92': 'ADS7828', 'U93': 'TMP117', 'U94': 'W25Q128JV', 'J42': 'SMA'}
PART_OF.update({'U%d' % n: '74HC595BQ' for n in range(71, 84)})
PART_OF.update({u: 'TLV9004' for u in ('U96', 'U97', 'U98')})


def fn(ref, name):
    return '^%s_%s$' % (name.replace('+', r'\+'), PIN[PART_OF.get(ref, 'PE42482')][name])


def line(label, start, ref, name, not_name=None):
    return (label, start, (ref, fn(ref, name)), (ref, fn(ref, not_name)) if not_name else None)


PAIRS = [line('USB %s' % p, ('J51', p), 'U1', a, b) for p, a, b in
         (('A6', 'USB_DP', 'USB_DM'), ('B6', 'USB_DP', 'USB_DM'), ('A7', 'USB_DM', 'USB_DP'), ('B7', 'USB_DM', 'USB_DP'))]
# U1's pin -> what it drives. GPIO numbers and QFN-60 pins: rp2350-datasheet.txt p. 16 and p. 1333; SPI0 and I2C0 on the pins
# named: its GPIO function table
PAIRS += [
    line('RF_CLK, GPIO0', ('U1', '2'), 'U61', 'CLK', 'SI'), line('RF_CLK, GPIO0', ('U1', '2'), 'U62', 'CLK', 'SI'),
    line('RF_DAT, GPIO1', ('U1', '3'), 'U61', 'SI', 'CLK'), line('RF_DAT, GPIO1', ('U1', '3'), 'U62', 'SI', 'CLK'),
    line('ATT1_LE, GPIO2', ('U1', '4'), 'U61', 'LE'), line('ATT2_LE, GPIO3', ('U1', '5'), 'U62', 'LE'),
    line('SYN_CLK, GPIO5', ('U1', '8'), 'U65', 'CLK', 'DATA'), line('SYN_DAT, GPIO6', ('U1', '9'), 'U65', 'DATA', 'CLK'),
    line('SYN_LE, GPIO7', ('U1', '10'), 'U65', 'LE', 'CE'), line('SYN_CE, GPIO8', ('U1', '12'), 'U65', 'CE', 'LE'),
    line('SYN_RFEN, GPIO9', ('U1', '13'), 'U65', 'RFOUT_EN'), line('SYN_LD, GPIO10', ('U1', '14'), 'U65', 'LD', 'MUX'),
    line('SYN_MUX, GPIO11', ('U1', '15'), 'U65', 'MUX', 'LD'), line('SYN_PWR_EN, GPIO19', ('U1', '31'), 'U4', 'EN'),
    line('25 MHz reference', ('Y2', '3'), 'U65', 'REF_IN'),
    line('flash DO to SPI0 RX, GPIO20', ('U1', '32'), 'U94', 'DO', 'DI'), line('flash CS, GPIO21', ('U1', '33'), 'U94', 'CS'),
    line('flash CLK, GPIO22', ('U1', '34'), 'U94', 'CLK'), line('flash DI from SPI0 TX, GPIO23', ('U1', '35'), 'U94', 'DI', 'DO'),
    line('trigger in to U5', ('J41', '1'), 'U5', '1A'), line('U5 to GPIO24', ('U5', '6'), 'U1', 'GPIO24'),
    line('GPIO25 to U5', ('U1', '37'), 'U5', '2A'), line('U5 to trigger out', ('U5', '4'), 'J42', 'In'),
    line('synthesizer to M4 throw 8', ('U65', '12'), 'U34', 'RF8'),
    line('SWD clock', ('J52', '1'), 'U1', 'SWCLK', 'SWDIO'), line('SWD data', ('J52', '3'), 'U1', 'SWDIO', 'SWCLK'),
    line('chain data, GPIO15', ('U1', '19'), 'U71', 'DS', 'Q7S'), line('chain read-back, GPIO4', ('U83', '9'), 'U1', 'GPIO4'),
]
for _u, _nm in (('U91', 'ADS7828'), ('U92', 'ADS7828'), ('U93', 'TMP117')):
    PAIRS += [line('SDA, GPIO12, ' + _nm, ('U1', '16'), _u, 'SDA', 'SCL'), line('SCL, GPIO13, ' + _nm, ('U1', '17'), _u, 'SCL', 'SDA')]
PAIRS += [line('address: ADD0 on SDA', ('U93', '4'), 'U93', 'SDA', 'SCL')]
_SR = ['U%d' % n for n in range(71, 84)]
for _a, _b in zip(_SR, _SR[1:]):
    PAIRS.append(line('%s Q7S to %s DS' % (_a, _b), (_a, '9'), _b, 'DS', 'Q7S'))
for _u in _SR:
    PAIRS += [line('shift clock ' + _u, ('U1', '18'), _u, 'SHCP', 'STCP'), line('latch ' + _u, ('U1', '27'), _u, 'STCP', 'SHCP'),
              line('output enable ' + _u, ('U1', '28'), _u, 'OE', 'MR')]
# each jack's DC tap to its buffer, the buffer's own feedback, and its ADC channel
for _u, _adc, _ch, _js in (('U96', 'U91', 0, (1, 2, 3, 4)), ('U97', 'U91', 4, (5, 6, 7, 8)), ('U98', 'U92', 0, (11, 12, 13, 14))):
    for _k, _j in enumerate(_js):
        _o = PIN['TLV9004']['OUT%d' % (_k + 1)]
        PAIRS += [line('DC of J%d to its buffer' % _j, ('J%d' % _j, '1'), _u, 'IN%d+' % (_k + 1), 'IN%d-' % (_k + 1)),
                  line('%s gain of 1' % _u, (_u, _o), _u, 'IN%d-' % (_k + 1), 'IN%d+' % (_k + 1)),
                  line('%s to its ADC channel' % _u, (_u, _o), _adc, 'CH%d' % (_ch + _k))]
# The LEDs' chain has no rows: the engine's walk leaves out parts named D. It was read by a script of its own (docs/PIN_AUDIT.md).
# The two switches on each register, V1 first on Q0 and on Q4: the order the firmware sends (firmware/src/board_tables.c)
CHAIN = ['U41', 'U51', 'U42', 'U52', 'U43', 'U53', 'U44', 'U54', 'U45', 'U55', 'U46', 'U56', 'U47', 'U57', 'U48', 'U58',
         'U24', 'U23', 'U14', 'U34', 'U13', 'U12', 'U31', 'U11', 'U22', 'U21']
_Q = ['15', '1', '2', '3', '4', '5', '6', '7']
for _i, _s in enumerate(CHAIN):
    for _v in range(4):
        PAIRS.append(line('%s Q%d to %s V%d' % (_SR[_i // 2], 4 * (_i % 2) + _v, _s, _v + 1), (_SR[_i // 2], _Q[4 * (_i % 2) + _v]),
                          _s, 'V%d' % (_v + 1)))

PAIR_COVERAGE = True
PAIR_IGNORE = {}

# ---- diodes: every one is bidirectional or an array, so none has a direction on the board -----------------------------
DIODES = {
    'ESD103-B1': ([], 'esd103_C535146.txt:66 "Maximum working voltage: VRWM = +-15 V"; bidirectional, p. 3'),
    'PESD5V0R1BSF': ([], 'the maker\'s sheet, p. 2 (fetched, not in datasheets/): bidirectional, both pins cathodes'),
    'USBLC6-2SC6': ([('2', '1'), ('1', '5'), ('2', '3'), ('3', '5')], 'usblc6.txt p. 1, the functional diagram'),
}
