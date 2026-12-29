#!/usr/bin/env python3
"""Cross-check crc16.c against binascii.crc_hqx and polynomial long division.

Also checks the example frames of the protocol specification against the C code
and against the frames written in test_crc16.c.
"""
import argparse
import binascii
import ctypes
import os
import random
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--cc", default="gcc")
ap.add_argument("--seed", type=lambda v: int(v, 0), default=0x1021)
args = ap.parse_args()

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
library = Path(tmp.name) / ("crc16.dll" if os.name == "nt" else "crc16.so")
subprocess.run([args.cc, "-std=c11", "-O2", "-shared", "-fPIC", "-Ifirmware/include",
                "firmware/drivers/crc16.c", "-o", str(library)], cwd=ROOT, check=True)
lib = ctypes.CDLL(str(library))
lib.crc16_ccitt.restype = ctypes.c_uint16
lib.crc16_ccitt.argtypes = [ctypes.c_char_p, ctypes.c_size_t]

def longdiv(data):
    """CRC as polynomial long division over a Python big int (no shift register)."""
    n = len(data) * 8
    msg = int.from_bytes(data, "big") << 16
    msg ^= 0xFFFF << n
    for i in range(n + 15, 15, -1):
        if msg >> i & 1:
            msg ^= 0x11021 << (i - 16)
    return msg

def check(d):
    c, a, b = lib.crc16_ccitt(d, len(d)), binascii.crc_hqx(d, 0xFFFF), longdiv(d)
    assert c == a == b, (d.hex(), hex(c), hex(a), hex(b))

rng = random.Random(args.seed)
count = 0
for n in range(0, 301):
    for _ in range(40):
        check(rng.randbytes(n)); count += 1
for v in range(65536):
    check(v.to_bytes(2, "big")); count += 1
spec = (ROOT / "docs/protocol/protocol_specification.md").read_text(encoding="utf-8")
frames = [bytes.fromhex(h) for h in re.findall(r"`(AA 55(?: [0-9A-F]{2})+)`", spec)]
for f in frames:
    check(f[2:-2])
    assert lib.crc16_ccitt(f[2:-2], len(f) - 4) == int.from_bytes(f[-2:], "little"), f.hex()
test = (ROOT / "tests/unit/test_crc16.c").read_text(encoding="utf-8")
in_test = [bytes(int(x, 16) for x in re.findall(r"0x([0-9A-F]{2})", m))
           for m in re.findall(r"FRAME_TEST\(test_\w+,\s*(0xAA[^)]*)\)", test)]
assert in_test == frames, "test frames differ from the specification"
print(f"seed {args.seed:#x}: {count} inputs: C == crc_hqx == long division; {len(frames)} spec frames match and equal the frames in test_crc16.c")
