#!/usr/bin/env python3
"""Differential test: the C parser against an independent Python model.

Builds parser.c as a shared library and compares both after every byte.
"""
import argparse
import binascii
import ctypes as C
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--cc", default="gcc")
ap.add_argument("--seed", type=int, default=55)
ap.add_argument("--frames", type=int, default=20000)
args = ap.parse_args()

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # Windows keeps a loaded DLL open
library = Path(tmp.name) / ("parser.dll" if os.name == "nt" else "parser.so")
subprocess.run([args.cc, "-std=c11", "-O2", "-shared", "-fPIC", "-Ifirmware/include",
                "firmware/drivers/parser.c", "firmware/drivers/crc16.c", "-o", str(library)],
               cwd=ROOT, check=True)
lib = C.CDLL(str(library))
class Pkt(C.Structure): _fields_ = [("length", C.c_uint8), ("cmd", C.c_uint8), ("payload", C.c_uint8 * 32)]
lib.parser_feed_byte.restype = C.c_bool
lib.parser_feed_byte.argtypes = [C.c_void_p, C.c_uint8, C.c_uint32, C.POINTER(Pkt)]
lib.parser_init.argtypes = [C.c_void_p, C.c_uint32]

class Model:
    """Written from the framing rules: keeps the bytes of the frame in a list."""
    def __init__(s): s.buf, s.last = [], 0
    def reject(s, b): s.buf = [0xAA] if b == 0xAA else []
    def feed(s, b, t):
        if s.buf and (t - s.last) % 2**32 >= 20: s.buf = []
        s.last = t; s.buf.append(b); n = len(s.buf)
        if n == 1 and b != 0xAA: s.buf = []
        elif n == 2 and b != 0x55: s.reject(b)
        elif n == 3 and b > 32: s.reject(b)
        elif n > 3 and n == 6 + s.buf[2]:
            f = s.buf
            if binascii.crc_hqx(bytes(f[2:-2]), 0xFFFF) == f[-2] + 256 * f[-1]:
                s.buf = []; return (f[2], f[3], bytes(f[4:-2]).ljust(32, b"\0"))
            s.reject(b)

rng = random.Random(args.seed)
state = C.create_string_buffer(256)  # larger than sizeof(PacketParser)
lib.parser_init(state, 20)
m, t, out, total, good = Model(), 0xFFFFF000, Pkt(), 0, 0
for _ in range(args.frames):
    n = rng.choice([0, 1, 2, rng.randint(0, 32), 32])
    body = bytes([n, rng.choice([1, 0xAA, 0x55, rng.randrange(256)])]) + bytes(rng.choice([0xAA, 0x55, 0, rng.randrange(256)]) for _ in range(n))
    f = bytearray(b"\xAA\x55" + body + binascii.crc_hqx(body, 0xFFFF).to_bytes(2, "little"))
    k = rng.randrange(6)
    if k == 0: f[rng.randrange(len(f))] ^= 1 << rng.randrange(8)
    elif k == 1: del f[rng.randrange(len(f)):]
    elif k == 2: f = bytearray(rng.choice([0xAA, 0x55, 0, 33, rng.randrange(256)]) for _ in range(rng.randrange(20)))
    for b in f:
        t = (t + (rng.choice([19, 20, 21, 500]) if rng.random() < 0.01 else 1)) % 2**32
        want = m.feed(b, t)
        got = (out.length, out.cmd, bytes(out.payload)) if lib.parser_feed_byte(state, b, t, C.byref(out)) else None
        if got != want:
            sys.exit(f"MISMATCH seed {args.seed}, byte {total}: C {got}, model {want}")
        total += 1; good += got is not None
print(f"seed {args.seed}: {total} bytes: C parser and model agree on every byte; {good} packets accepted")
