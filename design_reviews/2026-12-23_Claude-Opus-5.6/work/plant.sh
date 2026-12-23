#!/bin/bash
# Plants one fault at a time in the clone's firmware tables or circuit, runs the gate that should see it, and puts the file back.
# Run in project/:  bash ../work/plant.sh
KEEP=$(mktemp)
mkdir -p ../work/big/plant
try() { # name, file, sed expression, command
  cp "$2" "$KEEP"; sed -i "$3" "$2"
  if cmp -s "$2" "$KEEP"; then echo "NOT PLANTED  $1"; return; fi
  if eval "$4" > ../work/big/plant/out.txt 2>&1; then echo "MISSED   $1"; else echo "caught   $1: $(grep -v '^\s*$' ../work/big/plant/out.txt | grep -i -m1 'fault\|error\|finding\|assert\|wrong\|differ\|not ' | cut -c1-150)"; fi
  cp "$KEEP" "$2"
}
try "two switch codes swapped in the firmware" firmware/src/board_tables.c 's/{0x8, 0x0, 0x4,/{0x8, 0x4, 0x0,/' "python3 tools/path_walk.py"
try "a DC channel's jack swapped"  firmware/src/board_tables.c 's/{0x48, 0, ADC_DC, J_B1/{0x48, 0, ADC_DC, J_B2/' "python3 tools/path_walk.py"
try "crystal capacitor 15p to 15n" gen/circuit.py 's/"C17", C("15p")/"C17", C("15n")/' "python3 gen/circuit.py"
try "TADJ resistor to the supply" gen/circuit.py 's/c.two("R%s4" % n, R("510R"), "%s_TADJ" % src, "GND")/c.two("R%s4" % n, R("510R"), "%s_TADJ" % src, "3V3_RF")/' "python3 gen/circuit.py"
try "OE pull-up to ground" gen/circuit.py 's/"R701", R("4k7"), "3V3_RF"/"R701", R("4k7"), "GND"/' "python3 gen/circuit.py"
try "LS of the switches to the supply" gen/circuit.py 's/VDD="3V3_RF", LS="GND"/VDD="3V3_RF", LS="3V3_RF"/' "python3 gen/circuit.py"
try "second converter at the first one's address" gen/circuit.py 's/REF="REF_92", A0="3V3_RF"/REF="REF_92", A0="GND"/' "python3 gen/circuit.py"
try "loop filter 6n8 to 68n" gen/circuit.py 's/C("6n8")/C("68n")/' "python3 gen/circuit.py"
