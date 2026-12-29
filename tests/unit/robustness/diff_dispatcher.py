#!/usr/bin/env python3
"""Differential test: dispatcher.c + protocol.c against an independent Python model.

Sends one long random request sequence to both and compares, after every
request, the result code, the response frame, the servo calls and the state.
"""
import argparse
import binascii
import ctypes as C
import os
import random
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--cc", default="gcc")
ap.add_argument("--seed", type=int, default=16)
ap.add_argument("--requests", type=int, default=200000)
args = ap.parse_args()

tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # Windows keeps a loaded DLL open
library = Path(tmp.name) / ("dispatcher.dll" if os.name == "nt" else "dispatcher.so")
subprocess.run([args.cc, "-std=c11", "-O2", "-shared", "-fPIC", "-Ifirmware/include",
                "firmware/drivers/dispatcher.c", "firmware/drivers/protocol.c",
                "firmware/drivers/crc16.c", "-o", str(library)], cwd=ROOT, check=True)
lib = C.CDLL(str(library))


class Pkt(C.Structure):
    _fields_ = [("length", C.c_uint8), ("cmd", C.c_uint8), ("payload", C.c_uint8 * 32)]


class Counters(C.Structure):
    _fields_ = [("dropped", C.c_uint32), ("uart", C.c_uint32)]


SERVO = C.CFUNCTYPE(None, C.c_uint8)
DIAG = C.CFUNCTYPE(None, C.c_void_p, C.POINTER(Counters))


class Deps(C.Structure):
    _fields_ = [("set_angle", SERVO), ("read", DIAG), ("user", C.c_void_p)]


lib.dispatcher_init.restype = C.c_bool
lib.dispatcher_init.argtypes = [C.c_void_p, C.POINTER(Deps)]
lib.dispatcher_handle.argtypes = [C.c_void_p, C.POINTER(Pkt), C.POINTER(Pkt)]
lib.protocol_serialize.restype = C.c_size_t
lib.protocol_serialize.argtypes = [C.POINTER(Pkt), C.c_void_p, C.c_size_t]

servo, counters = [], [0, 0]


def read_diagnostics(_user, out):
    out[0].dropped, out[0].uart = counters


def frame(cmd, payload):
    body = bytes([len(payload), cmd]) + bytes(payload)
    return b"\xAA\x55" + body + binascii.crc_hqx(body, 0xFFFF).to_bytes(2, "little")


class Model:
    """Written from sections 4 and 5 of the protocol specification."""

    def __init__(s):
        s.angle, s.lo, s.hi, s.moves = 135, 0, 180, []

    def handle(s, cmd, p):
        if cmd >= 0x80:
            return None
        lengths = {1: 1, 2: 0, 3: 0, 4: 0, 5: 2}
        data = []
        if cmd not in lengths:
            status = 1
        elif len(p) != lengths[cmd]:
            status = 2
        else:
            status = 0
            if cmd == 1:
                if s.lo <= p[0] <= s.hi:
                    s.angle = p[0]
                    s.moves.append(p[0])
                else:
                    status = 3
            elif cmd == 2:
                data = [s.angle]
            elif cmd == 4:
                data = [s.lo, s.hi, *struct.pack("<II", *counters)]
            elif cmd == 5:
                lo, hi = p
                if lo > hi or lo > 180 or hi > 180:
                    status = 3
                elif not lo <= s.angle <= hi:
                    status = 4
                else:
                    s.lo, s.hi = lo, hi
        return frame(cmd | 0x80, [status, *data])


rng = random.Random(args.seed)
context = C.create_string_buffer(256)  # larger than sizeof(DispatcherContext)
deps = Deps(SERVO(servo.append), DIAG(read_diagnostics), None)
assert lib.dispatcher_init(context, C.byref(deps))
model, wire, statuses = Model(), C.create_string_buffer(38), {}

for n in range(args.requests):
    cmd = rng.choice([1, 1, 2, 3, 4, 5, 5, rng.randrange(256)])
    right = {1: 1, 2: 0, 3: 0, 4: 0, 5: 2}.get(cmd, 0)
    length = right if rng.random() < 0.85 else rng.randrange(33)
    payload = [rng.choice([0, 1, 30, 90, 120, 134, 135, 136, 179, 180, 181, 255,
                           rng.randrange(256)]) for _ in range(length)]
    counters[:] = [rng.randrange(2**32), rng.randrange(2**32)]

    request = Pkt(length, cmd, (C.c_uint8 * 32)(*payload))
    response = Pkt()
    result = lib.dispatcher_handle(context, C.byref(request), C.byref(response))
    want = model.handle(cmd, payload)
    got = None
    if result == 0:
        size = lib.protocol_serialize(C.byref(response), wire, len(wire))
        got = wire.raw[:size]
        statuses[response.payload[0]] = statuses.get(response.payload[0], 0) + 1
    state = tuple(context.raw[:3])  # current_angle, min_angle, max_angle
    if (result != (1 if want is None else 0) or got != want or servo != model.moves
            or state != (model.angle, model.lo, model.hi)):
        sys.exit(f"MISMATCH seed {args.seed}, request {n}: cmd {cmd} {payload}: C {result} {got} "
                 f"{state}, model {want} {(model.angle, model.lo, model.hi)}")

print(f"seed {args.seed}: {args.requests} requests: C and model agree; "
      f"{len(servo)} servo calls; responses by status {dict(sorted(statuses.items()))}")
