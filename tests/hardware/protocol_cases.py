"""Pending Stage 7 hardware test cases: the registry and the check logic.

Each case runs against a bench (run_protocol_tests.py): the board, or the
firmware simulator. A case that needs something the bench lacks raises NotRun.
The test plan table in docs/validation/stage7_hardware_test_plan.md is generated
from this registry:  python tests/hardware/run_protocol_tests.py --list

Angles stay within 45..135 so that a connected servo is not driven to an end stop.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from tools.hostproto import frames
from tools.hostproto.client import ResponseTimeout, RecoveryRequired
from tools.hwtest.target import NotRun

EQUIPMENT = {
    "nucleo": "NUCLEO-F446RE and its ST-LINK USB cable",
    "analyzer": "NUCLEO, plus the FX2 logic analyzer (D0 = PA6, common GND)",
    "servo": "NUCLEO, plus SG90 servo and its external supply (common GND)",
}
RESPONSE_LIMIT_S = 0.2
STACK_ESTIMATE = 356            # bytes, tools/measure_footprint.py
FLOOD_REQUESTS = 60
SOAK_REQUESTS = 1000


class Checks(list):
    """Each entry: (name, expected, actual, passed)."""

    def equal(self, name, expected, actual):
        self.append((name, str(expected), str(actual), expected == actual))

    def true(self, name, expected, actual, passed):
        self.append((name, str(expected), str(actual), bool(passed)))


@dataclass(frozen=True)
class Case:
    id: str
    title: str
    requirements: str
    equipment: str
    stimulus: str
    expected: str
    run: Callable
    manual: bool = False


CASES: list[Case] = []


def case(case_id, title, requirements, equipment, stimulus, expected, manual=False):
    def register(function):
        CASES.append(Case(case_id, title, requirements, equipment, stimulus, expected, function, manual))
        return function
    return register


def select(equipment=None, only=None) -> list[Case]:
    return [c for c in CASES if (not equipment or c.equipment in equipment)
            and (not only or c.id in only)]


def markdown_table() -> str:
    lines = ["| Test ID | Title | Requirements (REQ-PROTO-) | Equipment | Mode | Stimulus | Expected result |",
             "|---|---|---|---|---|---|---|"]
    for c in CASES:
        lines.append(f"| {c.id} | {c.title} | {c.requirements} | {c.equipment} | "
                     f"{'manual' if c.manual else 'auto'} | {c.stimulus} | {c.expected} |")
    return "\n".join(lines) + "\n"


def times_out(bench, command_id, wire) -> bool:
    try:
        bench.client.request_frame(command_id, wire)
    except ResponseTimeout:
        return True
    return False


# ---- NUCLEO only --------------------------------------------------------------------------------
@case("TC-PROTO-016", "Limits are not persistent", "084", "nucleo",
      "SET_LIMITS 45..150, controller reset, GET_STATUS", "Limits 45..150 before, 0..180 after")
def limits_reset(bench, checks):
    checks.equal("SET_LIMITS status", 0, bench.client.set_limits(45, 150))
    s = bench.client.get_status()
    checks.equal("limits before reset", (45, 150), (s.min_angle, s.max_angle))
    bench.reset()
    s = bench.client.get_status()
    checks.equal("limits after reset", (0, 180), (s.min_angle, s.max_angle))


@case("TC-PROTO-018", "Round trip of every command", "001, 003, 030..033", "nucleo",
      "After reset, one of each command at 115200 8N1", "Exact response bytes, each within 200 ms")
def round_trip(bench, checks):
    bench.reset()
    steps = [
        ("PING", frames.CMD_PING, b"", b"\x00"),
        ("GET_ANGLE", frames.CMD_GET_ANGLE, b"", b"\x00\x87"),
        ("SET_ANGLE 90", frames.CMD_SET_ANGLE, b"\x5a", b"\x00"),
        ("GET_ANGLE", frames.CMD_GET_ANGLE, b"", b"\x00\x5a"),
        ("SET_LIMITS 45..135", frames.CMD_SET_LIMITS, b"\x2d\x87", b"\x00"),
        ("SET_ANGLE 150", frames.CMD_SET_ANGLE, b"\x96", b"\x03"),
        ("unknown 0x10", 0x10, b"", b"\x01"),
    ]
    for name, command, payload, reply in steps:
        response = bench.client.request(command, payload)
        checks.equal(f"{name} bytes", frames.encode(command | 0x80, reply).hex(" "), response.raw.hex(" "))
        checks.true(f"{name} latency", "< 200 ms", f"{response.latency_s * 1000:.1f} ms",
                    response.latency_s < RESPONSE_LIMIT_S)
    s = bench.client.get_status()
    checks.equal("GET_STATUS limits", (45, 135), (s.min_angle, s.max_angle))
    checks.equal("GET_STATUS counters", (0, 0), (s.dropped_bytes, s.uart_errors))


@case("TC-PROTO-019", "Corrupted request", "002, 004, 090", "nucleo",
      "SET_ANGLE 90 with one CRC bit flipped", "No response within 200 ms; angle unchanged")
def corrupted_request(bench, checks):
    bench.reset()
    frame = bytearray(frames.encode(frames.CMD_SET_ANGLE, b"\x5a"))
    frame[-1] ^= 0x01
    checks.equal("request times out", True, times_out(bench, frames.CMD_SET_ANGLE, bytes(frame)))
    bench.client.recover()
    checks.equal("angle", 135, bench.client.get_angle())


@case("TC-PROTO-023", "Counters are zero after reset", "071", "nucleo",
      "Provoke a UART error and an overflow, controller reset, GET_STATUS",
      "Both non-zero before the reset, both 0 after it")
def counters_reset(bench, checks):
    provoke_uart_error(bench)
    bench.client.drain()
    flood(bench)
    bench.client.recover()
    s = bench.client.get_status()
    checks.true("counters before reset", "both > 0", (s.dropped_bytes, s.uart_errors),
                s.dropped_bytes > 0 and s.uart_errors > 0)
    bench.reset()
    s = bench.client.get_status()
    checks.equal("counters after reset", (0, 0), (s.dropped_bytes, s.uart_errors))


@case("TC-PROTO-026", "Host recovery after a timeout", "003, 006, 096", "nucleo",
      "Send half a frame and wait for a response", "Timeout; next request refused until recovery, "
      "which drains and gets PING OK")
def host_recovery(bench, checks):
    bench.reset()
    client = bench.client
    half = frames.encode(frames.CMD_SET_ANGLE, b"\x5a")[:3]
    checks.equal("half a frame times out", True, times_out(bench, frames.CMD_SET_ANGLE, half))
    try:
        client.ping()
        refused = False
    except RecoveryRequired:
        refused = True
    checks.equal("request refused before recovery", True, refused)
    client.recover()
    checks.equal("PING after recovery", 0, client.ping())
    checks.equal("angle unchanged", 135, client.get_angle())


def provoke_uart_error(bench):
    """Overrun: three bytes arrive while the USART2 interrupt is masked."""
    bench.mask_uart_irq(True)
    try:
        bench.transport.write(b"ABC")
        bench.transport.sleep(0.05)
    finally:
        bench.mask_uart_irq(False)
    bench.transport.sleep(0.05)


@case("HW-7-02", "UART error counting and recovery", "072, 105", "nucleo",
      "Overrun injected by masking IRQ38 after a half sent request",
      "Error count +1, angle unchanged, next PING answered")
def uart_error_recovery(bench, checks):
    bench.reset()
    before = bench.client.get_status()
    bench.transport.write(frames.encode(frames.CMD_SET_ANGLE, b"\x5a")[:3])
    bench.transport.sleep(0.005)
    provoke_uart_error(bench)
    checks.equal("PING after the error", 0, bench.client.ping())
    after = bench.client.get_status()
    checks.equal("UART error count increase", 1, after.uart_errors - before.uart_errors)
    checks.equal("angle", 135, bench.client.get_angle())


def flood(bench) -> bytes:
    """Break Stop-and-Wait: queue many requests whose responses are longer than they are."""
    bench.transport.reset_input()
    bench.transport.write(frames.encode(frames.CMD_GET_STATUS) * FLOOD_REQUESTS)
    return bench.client.drain()


@case("HW-7-03", "Ring buffer overflow and recovery", "007, 070", "nucleo",
      f"{FLOOD_REQUESTS} GET_STATUS requests written at once",
      "Dropped count > 0, fewer responses than requests, next PING answered")
def overflow_recovery(bench, checks):
    bench.reset()
    received = flood(bench)
    answered = len(frames.Decoder().feed(received))
    checks.true("responses", f"< {FLOOD_REQUESTS}", answered, answered < FLOOD_REQUESTS)
    bench.client.recover()
    s = bench.client.get_status()
    checks.true("dropped bytes", "> 0", s.dropped_bytes, s.dropped_bytes > 0)
    checks.equal("PING", 0, bench.client.ping())


@case("HW-7-04", "Inter-byte timeout", "096, 103", "nucleo",
      "PING split by 5 ms, then split by 100 ms (19/20 ms cannot be resolved from a PC)",
      "First answered, second not; next PING answered")
def inter_byte_timeout(bench, checks):
    bench.reset()
    ping = frames.encode(frames.CMD_PING)
    reply = frames.encode(frames.CMD_PING | 0x80, b"\x00").hex(" ")
    for gap, expected in ((0.005, reply), (0.100, "")):
        bench.transport.reset_input()
        bench.transport.write(ping[:3])
        bench.transport.sleep(gap)
        bench.transport.write(ping[3:])
        received = bench.client.collect(RESPONSE_LIMIT_S)
        checks.equal(f"split by {gap * 1000:.0f} ms", expected, received.hex(" "))
    checks.equal("PING", 0, bench.client.ping())


@case("HW-7-05", "Continuous Stop-and-Wait traffic", "002, 003, 109", "nucleo",
      f"{SOAK_REQUESTS} requests, mixed commands", "No timeout or bad response, counters stay 0, "
      "every response within 200 ms")
def soak(bench, checks):
    bench.reset()
    client, worst, failures = bench.client, 0.0, 0
    mix = [(frames.CMD_PING, b""), (frames.CMD_SET_ANGLE, b"\x2d"), (frames.CMD_GET_ANGLE, b""),
           (frames.CMD_SET_ANGLE, b"\x87"), (frames.CMD_GET_STATUS, b"")]
    for i in range(SOAK_REQUESTS):
        command, payload = mix[i % len(mix)]
        try:
            response = client.request(command, payload)
        except ResponseTimeout:
            failures += 1
            client.recover()
            continue
        failures += response.status != 0
        worst = max(worst, response.latency_s)
    checks.equal("failed requests", 0, failures)
    checks.true("worst latency", "< 200 ms", f"{worst * 1000:.1f} ms", worst < RESPONSE_LIMIT_S)
    s = client.get_status()
    checks.equal("counters", (0, 0), (s.dropped_bytes, s.uart_errors))


@case("HW-7-01", "SysTick period", "111", "nucleo",
      "Read the millisecond counter twice, 10 s apart, without halting the CPU",
      "Rate within 1.5 % of 1000 per second (HSI tolerance plus margin)")
def systick_period(bench, checks):
    bench.reset()
    ticks, seconds = bench.measure_ticks(10.0)
    rate = ticks / seconds
    checks.true("ticks per second", "1000 +/- 15", f"{rate:.1f}", abs(rate - 1000.0) <= 15.0)


@case("HW-7-06", "Stack high-water mark", "-", "nucleo",
      "Fill unused stack with a pattern, run every command and an overflow, read it back",
      f"Deepest use at most the static estimate of {STACK_ESTIMATE} bytes")
def stack_high_water(bench, checks):
    bench.reset()
    bench.fill_stack()
    client = bench.client
    client.ping()
    client.set_angle(90)
    client.get_angle()
    client.set_limits(45, 135)
    client.get_status()
    flood(bench)
    client.recover()
    used = bench.stack_used()
    checks.true("stack bytes used", f"<= {STACK_ESTIMATE}", used, 0 < used <= STACK_ESTIMATE)


@case("HW-7-07", "Button and LED still work", "-", "nucleo",
      "Press the blue button B1", "Green LED LD2 lights", manual=True)
def button_led(bench, checks):
    bench.reset()
    checks.equal("LD2 lit after pressing B1", True,
                 bench.ask("Press the blue button B1. Did LD2 light up?"))


@case("HW-7-09", "Rejected requests and angle limits", "041, 042, 081, 082, 092..095", "nucleo",
      "SET_LIMITS 60..120; angles at and beyond both limits; invalid ranges, lengths and command IDs",
      "Each rejection returns its specified status and leaves angle and limits unchanged")
def rejections_and_limits(bench, checks):
    bench.reset()
    client = bench.client
    out_of_range, bad_length = frames.STATUS_OUT_OF_RANGE, frames.STATUS_INVALID_LENGTH
    checks.equal("SET_ANGLE 90", 0, client.set_angle(90))
    checks.equal("SET_LIMITS 60..120", 0, client.set_limits(60, 120))
    for angle, status in ((60, 0), (120, 0), (59, out_of_range), (121, out_of_range),
                          (181, out_of_range), (255, out_of_range)):
        checks.equal(f"SET_ANGLE {angle} status", status, client.set_angle(angle))
    for low, high, status in ((100, 90, out_of_range), (0, 181, out_of_range),
                              (60, 100, frames.STATUS_INVALID_STATE)):
        checks.equal(f"SET_LIMITS {low}..{high} status", status, client.set_limits(low, high))
    for name, command, payload in (("SET_ANGLE without payload", frames.CMD_SET_ANGLE, b""),
                                   ("SET_ANGLE with 2 bytes", frames.CMD_SET_ANGLE, b"\x5a\x5a"),
                                   ("SET_LIMITS with 1 byte", frames.CMD_SET_LIMITS, b"\x2d"),
                                   ("PING with 1 byte", frames.CMD_PING, b"\x00")):
        checks.equal(f"{name} status", bad_length, client.request(command, payload).status)
    checks.equal("unknown 0x7F status", frames.STATUS_UNKNOWN_CMD, client.request(0x7F).status)
    bench.transport.reset_input()
    bench.transport.write(frames.encode(frames.CMD_SET_ANGLE | 0x80, b"\x46"))
    checks.equal("response ID 0x81 gets no answer", "", client.collect(RESPONSE_LIMIT_S).hex(" "))
    checks.equal("angle after rejections", 120, client.get_angle())
    s = client.get_status()
    checks.equal("limits after rejections", (60, 120), (s.min_angle, s.max_angle))


# ---- Logic analyzer -----------------------------------------------------------------------------
def measure_pulse(bench, checks, name, expected_us):
    pulse, tolerance = bench.capture_pulse_us(expected_us)
    checks.true(name, f"{expected_us} +/- {tolerance:.1f} us", f"{pulse:.1f} us",
                abs(pulse - expected_us) <= tolerance)


@case("TC-PROTO-015", "SET_LIMITS does not move the servo", "083", "analyzer",
      "SET_ANGLE 90, capture, SET_LIMITS 45..135, capture", "1500 us pulse in both captures")
def limits_no_movement(bench, checks):
    bench.require_analyzer()
    bench.reset()
    checks.equal("SET_ANGLE status", 0, bench.client.set_angle(90))
    measure_pulse(bench, checks, "pulse before SET_LIMITS", 1500)
    checks.equal("SET_LIMITS status", 0, bench.client.set_limits(45, 135))
    measure_pulse(bench, checks, "pulse after SET_LIMITS", 1500)


@case("TC-PROTO-017", "SET_ANGLE drives the PWM", "040, 042", "analyzer",
      "SET_ANGLE 45, 90, 135, then the out of range value 200",
      "Pulse 1250, 1500, 1750 us; unchanged after the rejection")
def angle_to_pulse(bench, checks):
    bench.require_analyzer()
    bench.reset()
    for angle, pulse in ((45, 1250), (90, 1500), (135, 1750)):
        checks.equal(f"SET_ANGLE {angle} status", 0, bench.client.set_angle(angle))
        measure_pulse(bench, checks, f"pulse at {angle}", pulse)
    checks.equal("SET_ANGLE 200 status", frames.STATUS_OUT_OF_RANGE, bench.client.set_angle(200))
    measure_pulse(bench, checks, "pulse after rejection", 1750)


@case("TC-PROTO-042", "First PWM pulse after reset", "110", "analyzer",
      "Capture PA6 while the controller is reset", "The first pulse is 1750 us")
def first_pulse(bench, checks):
    bench.require_analyzer()
    pulse, tolerance = bench.capture_first_pulse_us(1750)
    checks.true("first pulse", f"1750 +/- {tolerance:.1f} us", f"{pulse:.1f} us",
                abs(pulse - 1750) <= tolerance)


@case("HW-7-10", "Limits and rejected requests leave the PWM unchanged", "041, 081, 082, 090, 093, 094",
      "analyzer", "SET_LIMITS 60..120, both limits, then angles outside them, invalid limits, a wrong "
      "length and a corrupted SET_ANGLE", "1333 and 1666 us at the limits; the pulse does not change "
      "after any rejected request")
def pwm_under_limits(bench, checks):
    bench.require_analyzer()
    bench.reset()
    client = bench.client
    checks.equal("SET_ANGLE 90", 0, client.set_angle(90))
    checks.equal("SET_LIMITS 60..120", 0, client.set_limits(60, 120))
    for angle, pulse in ((60, 1333), (120, 1666)):
        checks.equal(f"SET_ANGLE {angle} status", 0, client.set_angle(angle))
        measure_pulse(bench, checks, f"pulse at limit {angle}", pulse)
    for angle in (59, 121, 200):
        checks.equal(f"SET_ANGLE {angle} status", frames.STATUS_OUT_OF_RANGE, client.set_angle(angle))
    checks.equal("SET_LIMITS 130..150 status", frames.STATUS_INVALID_STATE, client.set_limits(130, 150))
    checks.equal("SET_ANGLE with 2 bytes status", frames.STATUS_INVALID_LENGTH,
                 client.request(frames.CMD_SET_ANGLE, b"\x5a\x5a").status)
    frame = bytearray(frames.encode(frames.CMD_SET_ANGLE, b"\x5a"))
    frame[-1] ^= 0x01
    checks.equal("corrupted SET_ANGLE times out", True,
                 times_out(bench, frames.CMD_SET_ANGLE, bytes(frame)))
    client.recover()
    measure_pulse(bench, checks, "pulse after all rejections", 1666)


# ---- Servo --------------------------------------------------------------------------------------
@case("HW-7-08", "Servo motion", "040, 110", "servo",
      "Reset, then SET_ANGLE 45, 90, 135", "No jump at reset; the horn moves to each angle",
      manual=True)
def servo_motion(bench, checks):
    bench.require_operator()
    bench.reset()
    checks.equal("no jump at reset", True, bench.ask("Did the servo stay calm through the reset "
                                                     "(at most one move to 135 degrees)?"))
    for angle in (45, 90, 135):
        checks.equal(f"SET_ANGLE {angle} status", 0, bench.client.set_angle(angle))
        checks.equal(f"moved to {angle}", True, bench.ask(f"Did the horn move towards {angle} degrees?"))
