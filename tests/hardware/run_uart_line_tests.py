#!/usr/bin/env python
"""UART line tests with the logic analyzer: HW-7-11 to HW-7-14.

    HW-7-11  every command decoded on both UART lines
    HW-7-12  SET_ANGLE 0, 180 and 135 over UART, pulse measured on PA6
    HW-7-13  framing error, injected by sending 0x00 at half the baud rate
    HW-7-14  60 s of mixed Stop-and-Wait traffic

Analyzer: D0 = PA6, D1 = PA2 (CN3 RX), D2 = PA3 (CN3 TX), common GND. DISCONNECT THE SERVO: the
controller is reset and the output goes to both end positions. Never flashes the board.

Usage (from the project root):  python tests/hardware/run_uart_line_tests.py --serial COM3
"""
from __future__ import annotations

import argparse
import random
import sys
import threading
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "hardware"))

import run_protocol_tests as runner                                  # noqa: E402
from protocol_cases import Case                                      # noqa: E402
from tools.hostproto import frames                                   # noqa: E402
from tools.hostproto.client import ProtocolError                     # noqa: E402
from tools.hwtest import pwm                                         # noqa: E402
from tools.hwtest.target import NotRun                               # noqa: E402
from tools.hwtest.uart import decode_uart                            # noqa: E402

EVIDENCE = ROOT / "docs" / "validation" / "evidence" / "protocol" / "uart-line"
BAUD, SLOW_BAUD = 115200, 57600
D_PWM, D_TX, D_RX = 0, 1, 2            # PA6, PA2, PA3
RATE = 1_000_000
SR_FE = 0x02
SOAK_S = 60.0
F = frames
STEPS = (                              # name, command, payload, expected status
    ("SET_LIMITS 0..180", F.CMD_SET_LIMITS, b"\x00\xb4", F.STATUS_OK),
    ("PING", F.CMD_PING, b"", F.STATUS_OK),
    ("SET_ANGLE 90", F.CMD_SET_ANGLE, b"\x5a", F.STATUS_OK),
    ("GET_ANGLE", F.CMD_GET_ANGLE, b"", F.STATUS_OK),
    ("GET_STATUS", F.CMD_GET_STATUS, b"", F.STATUS_OK),
    ("SET_ANGLE 181", F.CMD_SET_ANGLE, b"\xb5", F.STATUS_OUT_OF_RANGE),
    ("SET_LIMITS 100..120", F.CMD_SET_LIMITS, b"\x64\x78", F.STATUS_INVALID_STATE),
    ("unknown 0x10", 0x10, b"", F.STATUS_UNKNOWN_CMD),
    ("PING with 1 byte", F.CMD_PING, b"\x00", F.STATUS_INVALID_LENGTH),
)


def wire_text(capture, channel: int) -> str:
    """Bytes on one line as hex; a byte with a bad stop bit is shown as '??'."""
    return " ".join(f"{b.value:02x}" if b.framing_ok else "??"
                    for b in decode_uart(capture, channel, BAUD))


def first_low_us(capture, channel: int) -> float | None:
    """Length of the first low level that starts and ends inside the capture."""
    edges = np.diff(capture.channel(channel).astype(np.int8))
    falling, rising = np.flatnonzero(edges == -1), np.flatnonzero(edges == 1)
    if not len(falling) or not len(rising[rising > falling[0]]):
        return None
    return float((rising[rising > falling[0]][0] - falling[0]) / capture.samplerate * 1e6)


def record(bench, duration_s: float, action):
    """Capture while action() runs; returns (capture, result of action)."""
    box: dict = {}
    path = bench._next_capture_path()

    def run():
        try:
            box["capture"] = bench._capture(RATE, duration_s, save_as=path)
        except Exception as exc:                             # noqa: BLE001 - reported below
            box["error"] = exc

    thread = threading.Thread(target=run)
    thread.start()
    time.sleep(0.4)                                          # the capture is running by now
    try:
        result = action()
    finally:
        thread.join()
    if "error" in box:
        raise NotRun(f"capture failed: {box['error']}")
    return box["capture"], result


def all_commands_on_the_wire(bench, checks):
    bench.reset()

    def talk():
        replies = []
        for _, command, payload, _ in STEPS:
            replies.append(bench.client.request(command, payload))
            time.sleep(0.02)
        return replies

    capture, replies = record(bench, 1.5, talk)
    for (name, _, _, status), reply in zip(STEPS, replies):
        checks.equal(f"{name} status", status, reply.status)
    sent = b"".join(F.encode(command, payload) for _, command, payload, _ in STEPS)
    checks.equal("bytes on PA3 (requests)", sent.hex(" "), wire_text(capture, D_RX))
    checks.equal("bytes on PA2 (responses)", b"".join(r.raw for r in replies).hex(" "),
                 wire_text(capture, D_TX))


def end_angles_over_uart(bench, checks):
    bench.reset()
    for angle, pulse_us in ((0, 1000), (180, 2000), (135, 1750)):
        checks.equal(f"SET_ANGLE {angle} status", F.STATUS_OK, bench.client.set_angle(angle))
        checks.equal(f"GET_ANGLE after {angle}", angle, bench.client.get_angle())
        time.sleep(0.1)
        capture, _ = record(bench, 0.5, lambda: None)
        measured = pwm.measure_pwm(capture, channel=D_PWM)
        if measured.n_cycles < 4:
            raise NotRun(f"no usable PWM on D0 ({measured.state})")
        tolerance = pwm.tolerance_budget(50.0, pulse_us, capture.samplerate)["pulse_us"]
        checks.true(f"pulse at {angle}", f"{pulse_us} +/- {tolerance:.1f} us",
                    f"{measured.high_us:.1f} us", abs(measured.high_us - pulse_us) <= tolerance)


def framing_error(bench, checks):
    """0x00 at 57600 baud holds the line low for 9 bits = 156 us, longer than one whole byte at
    115200 baud (87 us), so the receiver finds a low stop bit. Shorter than a BREAK, which the
    ST-LINK would turn into a reset."""
    bench.reset()
    client, serial = bench.client, bench.transport.serial
    checks.equal("SET_LIMITS 45..150", F.STATUS_OK, client.set_limits(45, 150))
    for i in (1, 2, 3):
        before = client.get_status()

        def inject():
            serial.baudrate = SLOW_BAUD
            time.sleep(0.05)
            serial.write(b"\x00")
            serial.flush()
            time.sleep(0.1)
            serial.baudrate = BAUD
            time.sleep(0.1)
            bench.transport.reset_input()
            return client.ping()

        capture, ping = record(bench, 1.2, inject)
        low, after = first_low_us(capture, D_RX), client.get_status()
        checks.true(f"{i}: low level on PA3", "> 87 us", f"{low} us", low is not None and low > 87)
        checks.equal(f"{i}: next PING", F.STATUS_OK, ping)
        checks.equal(f"{i}: UART error count increase", 1, after.uart_errors - before.uart_errors)
        checks.equal(f"{i}: dropped bytes", before.dropped_bytes, after.dropped_bytes)
        checks.equal(f"{i}: limits kept, so no reset", (45, 150), (after.min_angle, after.max_angle))
        checks.equal(f"{i}: angle", 135, client.get_angle())
    flags = bench.gdb("printf \"@@flags=%u\\n\", 'uart.c'::uart_last_errors").values.get("flags")
    checks.equal("last error flags in the ISR (FE = 0x02)", SR_FE, flags)


def soak(bench, checks, duration_s: float = SOAK_S, seed: int = 1):
    bench.reset()
    client, rng = bench.client, random.Random(seed)
    angle, count, rejected, failures, latencies = client.get_angle(), 0, 0, [], []
    end = time.monotonic() + duration_s
    while time.monotonic() < end:
        count += 1
        kind = rng.choice(("set", "get", "ping", "status", "limits"))
        try:
            if kind == "set":
                value = rng.randrange(256)
                reply = client.request(F.CMD_SET_ANGLE, bytes([value]))
                ok = reply.status == (F.STATUS_OK if value <= 180 else F.STATUS_OUT_OF_RANGE)
                angle = value if value <= 180 else angle
                rejected += value > 180
            elif kind == "get":
                reply = client.request(F.CMD_GET_ANGLE)
                ok = reply.status == F.STATUS_OK and reply.data[0] == angle
            elif kind == "limits":
                reply = client.request(F.CMD_SET_LIMITS, b"\x64\x5a")
                ok = reply.status == F.STATUS_OUT_OF_RANGE
                rejected += 1
            else:
                reply = client.request(F.CMD_PING if kind == "ping" else F.CMD_GET_STATUS)
                ok = reply.status == F.STATUS_OK
            latencies.append(reply.latency_s * 1000)
            if not ok:
                failures.append(f"{count}:{kind}")
        except ProtocolError as exc:
            failures.append(f"{count}:{exc}")
            client.recover()
    status = client.get_status()
    checks.true("requests", "> 1000", f"{count} in {duration_s:.0f} s, {rejected} of them invalid on purpose",
                count > 1000)
    checks.equal("failures", [], failures[:5])
    checks.true("worst latency", "< 200 ms", f"{max(latencies):.1f} ms", max(latencies) < 200)
    checks.equal("counters", (0, 0), (status.dropped_bytes, status.uart_errors))
    checks.equal("SET_ANGLE 135 at the end", F.STATUS_OK, client.set_angle(135))


CASES = [
    Case("HW-7-11", "Every command decoded on both UART lines", "001, 010..013, 020..022, 030..033",
         "analyzer", "", "", all_commands_on_the_wire),
    Case("HW-7-12", "End angles commanded over UART", "040", "analyzer", "", "", end_angles_over_uart),
    Case("HW-7-13", "Framing error counted and recovered from", "072, 105", "analyzer", "", "", framing_error),
    Case("HW-7-14", "60 s of mixed traffic", "002, 003, 041", "nucleo", "", "", soak),
]


def main() -> int:
    from board_bench import BoardBench
    import datetime as dt
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--serial", required=True, help="ST-LINK virtual COM port of the board")
    ap.add_argument("--port", type=int, default=3333, help="OpenOCD gdb port")
    ap.add_argument("--only", default="", help="comma separated test IDs")
    args = ap.parse_args()
    only = {s.strip() for s in args.only.split(",") if s.strip()}
    cases = [c for c in CASES if not only or c.id in only]
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    outdir = EVIDENCE / stamp
    outdir.mkdir(parents=True, exist_ok=True)
    run = {"timestamp_utc": stamp, "simulated": False, "target": f"board, serial {args.serial}", "environment": {}}
    try:
        with BoardBench(runner.ELF, args.serial, args.port, outdir) as bench:
            run["environment"] = {**bench.environment, "analyzer": "FX2 / fx2lafw, D0 = PA6, D1 = PA2, D2 = PA3"}
            run["tests"] = runner.run_cases(bench, cases)
    except (NotRun, OSError, RuntimeError) as exc:
        reason = str(exc).splitlines()[0]
        run["tests"] = [{"id": c.id, "title": c.title, "requirements": c.requirements, "equipment": c.equipment,
                         "verdict": "NOT RUN", "reason": reason, "checks": []} for c in cases]
        print(f"NOT RUN: {reason}")
    runner.write_report(run, outdir)
    return runner.exit_code(run["tests"], False)


if __name__ == "__main__":
    sys.exit(main())
