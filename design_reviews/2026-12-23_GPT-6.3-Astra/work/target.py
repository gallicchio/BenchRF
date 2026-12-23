"""Decode this clone's target image and the generated self-test and detector tables."""
from collections import Counter
from pathlib import Path
import re
import struct

fw = Path(__file__).resolve().parents[1] / "project/firmware"
data = (fw / "build/benchrf.bin").read_bytes()
uf2 = (fw / "build/benchrf.uf2").read_bytes()
blocks = (len(data) + 255) // 256
assert len(uf2) == blocks * 512
for i in range(blocks):
    block = uf2[i*512:(i+1)*512]
    assert struct.unpack_from("<8I", block) == (
        0x0A324655, 0x9E5D5157, 0x2000, 0x10000000 + 256*i, 256, i, blocks, 0xe48bff59)
    assert struct.unpack_from("<I", block, 508)[0] == 0x0ab16f30
    assert block[32:288] == data[256*i:256*i+256].ljust(256, b"\0")
print("RP2350 Arm-S UF2 headers, order, lengths, padding, binary match:", blocks, "blocks,", len(data), "bytes")
print("SP, PC", *map(hex, struct.unpack_from("<2I", data)))
print("block loop markers at", [hex(i) for i in range(0, len(data), 4)
                                if data[i:i+4] == struct.pack("<I", 0xffffded3)])

source = (fw / "src/board_tables.c").read_text()
steps = source.split("const st_step st_steps")[1].split("};")[0].splitlines()[1:]
types = Counter()
paths = {}
hits = Counter()
for i, row in enumerate(steps):
    kind = row.split(",")[0].strip()[4:]
    types[kind] += 1
    path = re.findall(r"\{SW_(\w+), (\d)\}", row)
    if kind in ("THROUGH", "REFLECT"):
        hits.update(path)
        paths[i] = path
matches = {re.findall(r"\{SW_(\w+), (\d)\}", row)[-1] for row in steps if "ST_MATCH" in row}
print("steps", len(steps), types, "throws in through/reflection", len(hits),
      "including matched ends", len(set(hits) | matches))
print("no unique throws:", [(i, path) for i, path in paths.items() if min(hits[key] for key in path) > 1])

rows = source.split("const detector_point detector_table")[1].split("};")[0].splitlines()[1:]
table = [list(map(float, re.findall(r"(-?\d+\.\d+)f", row))) for row in rows]
lo, hi = table[-2:]
endpoint = [a + (b-a)*(6-lo[0])/(hi[0]-lo[0]) for a, b in zip(lo, hi)]
for limit in (0, 5):
    def volts(p):
        return (limit - p[2] - p[3]) * p[1] / 1000
    guard = max(volts(p) for p in table if p[0] < 6)
    print("limit", limit, "UNKNOWN V", guard, "6 GHz V", volts(endpoint),
          "implied 6 GHz trip dBm", guard*1000/endpoint[1] + endpoint[2] + endpoint[3])
