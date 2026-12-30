#!/usr/bin/env python
"""Recorded demonstration of the servo controller: about 75 seconds, THE SERVO MOVES.

Uses the serial port and the logic analyzer only. No debugger is attached, so the MCU is never
halted, reset or flashed. Every value shown comes from a real response or capture; a PWM value
that could not be measured is shown as NOT MEASURED. The script cannot see the servo: physical
movement is for the operator to confirm.

Usage (from the project root):
    py tests/hardware/servo_demo.py --serial COM3
    py tests/hardware/servo_demo.py --sim            rehearsal on the firmware simulator, no hardware

Any unexpected response, wrong PWM or communication error stops the sequence. A command is never
sent twice. After a communication error the servo is not commanded again: only the limits are
restored, and only if the device answers.

Exit code: 0 PASS, 1 FAIL or stopped, 2 not started or some PWM not measured.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "hardware"))

from run_servo_motion import measure                                 # noqa: E402
from tools.hostproto import frames                                   # noqa: E402
from tools.hostproto.client import HostClient, ProtocolError         # noqa: E402
from tools.hwtest import report                                      # noqa: E402

OUT_ROOT = ROOT / "docs" / "validation" / "evidence" / "demo"
SIM_ROOT = ROOT / "build" / "demo-sim"
PULSE_US = {45: 1250, 90: 1500, 120: 1666, 135: 1750}     # 1000 + 50 * angle / 9, integer division
PWM_HZ = 50.0
SWEEP = (45, 135)                 # range the movement steps need
DEMO_LIMITS = (60, 120)
REJECTED_ANGLE = 150
UNCHANGED_US = 5.0                # one degree changes the pulse by at least 5 us
COUNTDOWN_S = 10
SETTLE_S = 1.0                    # movement time before the capture
MOVE_S, REJECT_S, SHORT_S = 7.0, 9.0, 4.0
WIDTH = 58
COLOURS = {"green": "32", "red": "31", "yellow": "33", "cyan": "36", "bold": "1"}


class DemoStopped(Exception):
    """The device behaved differently from what the step requires."""


class Console:
    """Prints to the terminal, in colour if possible, and keeps a plain copy for the log."""

    def __init__(self, colour: bool, stream=None):
        self.colour, self.stream, self.lines = colour, stream or sys.stdout, []

    def paint(self, text: str, colour: str | None) -> str:
        return f"\x1b[{COLOURS[colour]}m{text}\x1b[0m" if self.colour and colour else text

    def line(self, text: str = "", colour: str | None = None) -> None:
        self.lines.append(text)
        print(self.paint(text, colour), file=self.stream, flush=True)

    def field(self, name: str, value, colour: str | None = None) -> None:
        label = f"     {name + ':':<17}"
        self.lines.append(f"{label}{value}")
        print(label + self.paint(str(value), colour), file=self.stream, flush=True)

    def banner(self, *titles: str) -> None:
        self.line("=" * WIDTH, "cyan")
        for title in titles:
            self.line(title.center(WIDTH).rstrip(), "bold")
        self.line("=" * WIDTH, "cyan")


def utc() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


class Demo:
    def __init__(self, client: HostClient, console: Console, measure_pwm,
                 sleep=time.sleep, clock=time.monotonic):
        self.client, self.out, self.measure_pwm = client, console, measure_pwm
        self.sleep, self.clock = sleep, clock
        self.commands: list[dict] = []
        self.steps: list[dict] = []
        self.stopped: str | None = None
        self.cleanup = "not needed: no setting was changed"
        self.original: dict = {}
        self.changed = False
        self.last_pulse = None

    # ---- device access --------------------------------------------------------------------------
    def send(self, name: str, command: int, payload: bytes = b""):
        """One request, once. The exchange is recorded whether it succeeds or not."""
        entry = {"time_utc": utc(), "command": name, "request": frames.encode(command, payload).hex(" ")}
        self.commands.append(entry)
        try:
            response = self.client.request(command, payload)
        except ProtocolError as exc:
            entry["error"] = str(exc)
            raise
        entry.update(response=response.raw.hex(" "), latency_ms=round(response.latency_s * 1000, 1),
                     status=frames.STATUS_NAMES.get(response.status, f"0x{response.status:02X}"))
        return response

    def query(self, name: str, command: int):
        response = self.send(name, command)
        if response.status != frames.STATUS_OK:
            raise DemoStopped(f"{name} was not accepted")
        return response

    def angle(self) -> int:
        return self.query("GET_ANGLE", frames.CMD_GET_ANGLE).data[0]

    def status(self) -> dict:
        d = self.query("GET_STATUS", frames.CMD_GET_STATUS).data
        return {"limits": (d[0], d[1]), "dropped": int.from_bytes(d[2:6], "little"),
                "uart_errors": int.from_bytes(d[6:10], "little")}

    def read_original(self) -> None:
        """Queries only: nothing changes on the device."""
        self.original = {**self.status(), "angle": self.angle()}

    # ---- presentation ---------------------------------------------------------------------------
    def begin(self, title: str) -> dict:
        step = {"step": len(self.steps) + 1, "title": title, "time_utc": utc(), "result": "NOT RUN",
                "start": self.clock()}
        self.steps.append(step)
        self.out.line()
        self.out.line(f"[{step['step']:02d}] {title}", "cyan")
        return step

    def show_response(self, response, expected: int) -> None:
        name = frames.STATUS_NAMES.get(response.status, f"0x{response.status:02X}")
        if response.status != expected:
            text, colour = f"{name} (expected {frames.STATUS_NAMES[expected]})", "red"
        elif expected == frames.STATUS_OK:
            text, colour = name, "green"
        else:
            text, colour = f"REJECTED ({name})", "yellow"
        self.out.field("Response", text, colour)
        self.out.field("Response time", f"{response.latency_s * 1000:.1f} ms")

    def finish(self, step: dict, passed: bool, hold_s: float, unmeasured: bool = False) -> None:
        step["result"] = "FAIL" if not passed else "PASS (PWM NOT MEASURED)" if unmeasured else "PASS"
        self.out.field("Result", step["result"], "red" if not passed else "yellow" if unmeasured else "green")
        if not passed:
            raise DemoStopped(f"step {step['step']} failed: {step['title']}")
        self.sleep(max(hold_s - (self.clock() - step["start"]), 0))

    def show_pwm(self, step: dict, angle: int) -> tuple[bool, bool]:
        """Returns (acceptable, unmeasured)."""
        expected = PULSE_US[angle]
        m = self.measure_pwm(f"step{step['step']:02d}_angle{angle}", expected)
        step["pwm"] = {"expected_us": expected, **m}
        self.out.field("Expected pulse", f"{expected} us")
        if m["pulse_us"] is None:
            self.out.field("Measured pulse", "NOT MEASURED", "yellow")
            self.out.field("Measured freq.", "NOT MEASURED", "yellow")
            return True, True
        ok = m["pwm"] == "PASS" and abs(m["freq_hz"] - PWM_HZ) <= m["freq_tolerance_hz"]
        self.out.field("Measured pulse", f"{m['pulse_us']:.1f} us", None if ok else "red")
        self.out.field("Measured freq.", f"{m['freq_hz']:.2f} Hz", None if ok else "red")
        return ok, False

    # ---- steps ----------------------------------------------------------------------------------
    def step_ping(self) -> None:
        step = self.begin("PING")
        response = self.send("PING", frames.CMD_PING)
        self.show_response(response, frames.STATUS_OK)
        self.finish(step, response.status == frames.STATUS_OK, SHORT_S)

    def step_angle(self, angle: int, note: str) -> None:
        step = self.begin(f"SET ANGLE: {angle} deg ({note})")
        self.changed = True
        response = self.send(f"SET_ANGLE {angle}", frames.CMD_SET_ANGLE, bytes([angle]))
        self.show_response(response, frames.STATUS_OK)
        if response.status != frames.STATUS_OK:
            self.finish(step, False, 0)
        self.sleep(SETTLE_S)
        reported = self.angle()
        self.out.field("Reported angle", f"{reported} deg (controller state)", None if reported == angle else "red")
        pwm_ok, unmeasured = self.show_pwm(step, angle)
        self.last_pulse = step["pwm"]["pulse_us"]
        self.finish(step, reported == angle and pwm_ok, MOVE_S, unmeasured)

    def step_limits(self, low: int, high: int) -> None:
        step = self.begin(f"SET LIMITS: {low} - {high} deg")
        self.changed = True
        response = self.send(f"SET_LIMITS {low} {high}", frames.CMD_SET_LIMITS, bytes([low, high]))
        self.show_response(response, frames.STATUS_OK)
        self.finish(step, response.status == frames.STATUS_OK, SHORT_S)

    def step_rejected(self, angle: int, stays_at: int) -> None:
        step = self.begin(f"INVALID ANGLE REQUEST: {angle} deg")
        before = self.last_pulse
        self.out.field("Allowed range", f"{DEMO_LIMITS[0]} - {DEMO_LIMITS[1]} deg")
        response = self.send(f"SET_ANGLE {angle}", frames.CMD_SET_ANGLE, bytes([angle]))
        self.show_response(response, frames.STATUS_OUT_OF_RANGE)
        rejected = response.status == frames.STATUS_OUT_OF_RANGE
        self.sleep(SETTLE_S)
        reported = self.angle()
        same = reported == stays_at
        self.out.field("Angle unchanged", f"{'YES' if same else 'NO'} ({reported} deg, controller state)",
                       "green" if same else "red")
        pwm_ok, unmeasured = self.show_pwm(step, stays_at)
        after = step["pwm"]["pulse_us"]
        if before is None or after is None:
            unmeasured = True
            self.out.field("PWM unchanged", "NOT MEASURED", "yellow")
        else:
            steady = pwm_ok and abs(after - before) < UNCHANGED_US
            pwm_ok = steady
            self.out.field("PWM unchanged", f"{'YES' if steady else 'NO'} ({before:.1f} -> {after:.1f} us)",
                           "green" if steady else "red")
        self.finish(step, rejected and same and pwm_ok, REJECT_S, unmeasured)

    def step_status(self) -> None:
        step = self.begin("GET STATUS")
        s = self.status()
        step["status"] = s
        limits_ok = s["limits"] == DEMO_LIMITS       # a reset would bring back 0 - 180
        clean = all(s[k] == self.original[k] for k in ("dropped", "uart_errors"))
        self.out.field("Response", "OK", "green")
        self.out.field("Current limits", f"{s['limits'][0]} - {s['limits'][1]} deg", None if limits_ok else "red")
        self.out.field("Dropped bytes", s["dropped"], None if clean else "red")
        self.out.field("UART errors", s["uart_errors"], None if clean else "red")
        self.finish(step, limits_ok and clean, SHORT_S)

    # ---- clean-up -------------------------------------------------------------------------------
    def final_angle(self) -> int:
        low, high = self.original["limits"]
        return 90 if low <= 90 <= high else self.original["angle"]

    def accept(self, name: str, command: int, payload: bytes) -> None:
        if self.send(name, command, payload).status != frames.STATUS_OK:
            raise DemoStopped(f"{name} was not accepted during clean-up")

    def restore(self) -> None:
        """Park the servo, then put the original limits back. Limits must always contain the angle."""
        low, high = self.original["limits"]
        target = self.final_angle()
        now, current = self.status(), self.angle()
        if not now["limits"][0] <= target <= now["limits"][1]:
            wide = (min(low, current), max(high, current))
            self.accept(f"SET_LIMITS {wide[0]} {wide[1]}", frames.CMD_SET_LIMITS, bytes(wide))
        self.accept(f"SET_ANGLE {target}", frames.CMD_SET_ANGLE, bytes([target]))
        self.accept(f"SET_LIMITS {low} {high}", frames.CMD_SET_LIMITS, bytes([low, high]))
        self.verify_restored(target)

    def verify_restored(self, angle: int) -> None:
        limits, reported = self.status()["limits"], self.angle()
        if limits != self.original["limits"] or reported != angle:
            raise DemoStopped(f"clean-up not confirmed: limits {limits}, angle {reported}")
        self.cleanup = f"limits {limits[0]} - {limits[1]} deg restored, angle {reported} deg"

    def restore_limits_only(self) -> None:
        """After a communication error: one PING to resynchronise, and no movement command."""
        self.client.recover()
        low, high = self.original["limits"]
        now, current = self.status(), self.angle()
        if now["limits"] != (low, high):
            if not low <= current <= high:
                raise DemoStopped(f"limits left at {now['limits'][0]} - {now['limits'][1]} deg: the original "
                                  f"limits exclude the current angle of {current} deg")
            self.accept(f"SET_LIMITS {low} {high}", frames.CMD_SET_LIMITS, bytes([low, high]))
        self.verify_restored(current)
        self.cleanup += " (servo not commanded)"

    def step_restore(self) -> None:
        target = self.final_angle()
        low, high = self.original["limits"]
        step = self.begin(f"RESTORE: angle {target} deg, limits {low} - {high} deg")
        self.restore()
        self.changed = False
        self.out.field("Response", "OK", "green")
        self.out.field("Reported angle", f"{target} deg (controller state)")
        self.out.field("Current limits", f"{low} - {high} deg")
        unmeasured = False
        ok = True
        if target in PULSE_US:
            self.sleep(SETTLE_S)
            ok, unmeasured = self.show_pwm(step, target)
        self.finish(step, ok, SHORT_S, unmeasured)

    # ---- sequence -------------------------------------------------------------------------------
    def sequence(self) -> None:
        self.step_ping()
        low, high = self.original["limits"]
        if low > SWEEP[0] or high < SWEEP[1]:
            self.step_limits(min(low, SWEEP[0]), max(high, SWEEP[1]))
        self.step_angle(90, "neutral")
        self.step_angle(45, "first movement")
        self.step_angle(135, "opposite movement")
        self.step_angle(90, "return to neutral")
        self.step_limits(*DEMO_LIMITS)
        self.step_rejected(REJECTED_ANGLE, stays_at=90)
        self.step_angle(120, "within the new limits")
        self.step_status()
        self.step_restore()

    def run(self) -> str:
        communication_ok = True
        try:
            self.sequence()
        except DemoStopped as exc:
            self.stopped = str(exc)
        except (ProtocolError, OSError) as exc:
            self.stopped, communication_ok = f"communication error: {exc}", False
        except KeyboardInterrupt:
            self.stopped, communication_ok = "interrupted by the operator", False
        if self.stopped:
            if self.steps and self.steps[-1]["result"] == "NOT RUN":
                self.steps[-1]["result"] = "FAIL"
            self.out.line()
            self.out.line(f"DEMONSTRATION STOPPED: {self.stopped}", "red")
            if self.changed:
                try:
                    self.restore() if communication_ok else self.restore_limits_only()
                except (DemoStopped, ProtocolError, OSError, KeyboardInterrupt) as exc:
                    self.cleanup = f"NOT RESTORED ({exc or 'interrupted'}). Switch the servo supply off."
        else:
            self.cleanup = f"limits {self.original['limits'][0]} - {self.original['limits'][1]} deg restored, " \
                           f"angle {self.final_angle()} deg"
        return self.verdict()

    def verdict(self) -> str:
        if self.stopped or any(s["result"] == "FAIL" for s in self.steps):
            return "FAIL"
        return "PASS" if all(s["result"] == "PASS" for s in self.steps) else "INCOMPLETE (PWM NOT MEASURED)"

    def summary(self) -> None:
        verdict = self.verdict()
        latencies = [c["latency_ms"] for c in self.commands if "latency_ms" in c]
        measured = sum(1 for s in self.steps if s.get("pwm", {}).get("pulse_us") is not None)
        expected = sum(1 for s in self.steps if "pwm" in s)
        passed = sum(1 for s in self.steps if s["result"].startswith("PASS"))
        self.out.line()
        self.out.banner("DEMO SUMMARY")
        self.out.field("Steps passed", f"{passed} / {len(self.steps)}")
        self.out.field("PWM captures", f"{measured} / {expected} measured")
        if latencies:
            self.out.field("Slowest reply", f"{max(latencies):.1f} ms")
        self.out.field("Final state", self.cleanup, "red" if "NOT RESTORED" in self.cleanup else None)
        self.out.field("Servo movement", "visual observation, not measured")
        self.out.field("Overall", verdict, {"PASS": "green", "FAIL": "red"}.get(verdict, "yellow"))
        self.out.line("=" * WIDTH, "cyan")


def intro(out: Console, simulated: bool, analyzer: str) -> None:
    out.banner("STM32 BARE-METAL SERVO CONTROLLER",
               "SIMULATION - NO HARDWARE" if simulated else "HARDWARE DEMONSTRATION")
    out.line()
    out.line("Target:       " + ("firmware simulator on the PC" if simulated else "NUCLEO-F446RE / Cortex-M4"))
    out.line("Interface:    UART / 115200 baud")
    out.line("Protocol:     Binary / CRC-16")
    out.line("PWM Output:   TIM3_CH1 / PA6")
    out.line(f"PWM capture:  {analyzer}", None if analyzer == "ready" else "yellow")


def save(outdir: Path, demo: Demo, stamp: str, simulated: bool, preflight: dict) -> None:
    rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip())
    for step in demo.steps:
        step.pop("start", None)
    data = {"timestamp_utc": stamp, "simulated": simulated, "git_rev": rev, "git_dirty": dirty,
            "verdict": demo.verdict(), "stopped": demo.stopped, "cleanup": demo.cleanup,
            "original": demo.original, "preflight": preflight,
            "physical_movement": "not judged by this script; needs the operator's observation",
            "flash_check": "not done: no debugger is attached while the servo is powered",
            "steps": demo.steps, "commands": demo.commands}
    report.dump_json(outdir / "results.json", data)
    (outdir / "demo.log").write_text("\n".join(demo.out.lines) + "\n", encoding="utf-8")
    lines = ["# Servo demonstration" + (" (SIMULATION, not hardware evidence)" if simulated else ""), "",
             f"- Run (UTC): {stamp}", f"- Source revision: `{rev}` ({'dirty' if dirty else 'clean'} working tree)",
             f"- Verdict (protocol and PWM): **{demo.verdict()}**", f"- Stopped: {demo.stopped or 'no'}",
             f"- Final state: {demo.cleanup}",
             "- Physical movement: not judged by this script; needs the operator's observation",
             "- Flash was not compared with the ELF: no debugger is attached while the servo is powered", "",
             "| Step | Action | Result | Expected pulse [us] | Measured pulse [us] | Frequency [Hz] |",
             "|---|---|---|---|---|---|"]
    for s in demo.steps:
        p = s.get("pwm")
        values = ("-", "-", "-") if p is None else (p["expected_us"], p["pulse_us"] or "NOT MEASURED",
                                                    p["freq_hz"] or "NOT MEASURED")
        lines.append(f"| {s['step']} | {s['title']} | {s['result']} | {values[0]} | {values[1]} | {values[2]} |")
    lines += ["", "Every request and response with its time is in `results.json`, the terminal output in `demo.log`."]
    (outdir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def colour_supported() -> bool:
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ:
        return False
    if os.name == "nt":
        os.system("")                # enables ANSI sequences in the Windows console
    return True


def countdown(out: Console) -> None:
    for left in range(COUNTDOWN_S, 0, -1):
        print(f"\rStarting in {left:2d} s ", end="", flush=True)
        time.sleep(1)
    print("\r" + " " * 24 + "\r\a", end="")    # the bell helps to align the two recordings
    out.line("START", "bold")


def perform(transport, simulated: bool, countdown_enabled: bool = True) -> int:
    out = Console(colour_supported())
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        if simulated:
            def take(_name, _expected):
                return {"pulse_us": None, "tolerance_us": None, "freq_hz": None, "freq_tolerance_hz": None,
                        "pwm": "NOT RUN (simulation)"}
            analyzer = "not available in simulation"
            preflight = {}
        else:
            preflight = measure(Path(tmp), "preflight", 1500)     # only to see whether the analyzer answers
            analyzer = "ready" if preflight["pulse_us"] is not None else "NOT AVAILABLE"
            take = None
        demo = Demo(HostClient(transport), out, take, sleep=time.sleep)
        demo.read_original()
        demo.commands.clear()
        intro(out, simulated, analyzer)
        if analyzer == "NOT AVAILABLE":
            print("\nThe analyzer does not answer. Press Ctrl+C and run:  py -m tools.hwtest.load_fx2lafw")
        print()
        input("Press ENTER to start. " + ("" if simulated else "THE SERVO WILL MOVE. "))
        if countdown_enabled:
            countdown(out)

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    outdir = (SIM_ROOT if simulated else OUT_ROOT) / stamp
    outdir.mkdir(parents=True, exist_ok=True)
    if take is None:
        demo.measure_pwm = lambda name, expected: measure(outdir, name, expected)
    try:
        demo.run()
        demo.summary()
    finally:
        save(outdir, demo, stamp, simulated, preflight)
    print(f"Evidence: {outdir.relative_to(ROOT).as_posix()}")
    return {"PASS": 0, "FAIL": 1}.get(demo.verdict(), 2)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    link = ap.add_mutually_exclusive_group()
    link.add_argument("--serial", default="COM3", help="ST-LINK virtual COM port (default COM3)")
    link.add_argument("--sim", action="store_true", help="rehearse on the firmware simulator")
    args = ap.parse_args()
    transport = None
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            try:
                if args.sim:
                    from tools.hostproto import sim
                    transport = sim.SimTransport(sim.build(ROOT, Path(tmp)))
                else:
                    from tools.hostproto.transport import SerialTransport
                    transport = SerialTransport(args.serial)
                return perform(transport, args.sim)
            finally:
                if transport is not None:
                    transport.close()
    except (KeyboardInterrupt, EOFError):
        print("\nNot started: no command that changes the device was sent.")
        return 2
    except (ProtocolError, DemoStopped, OSError, RuntimeError) as exc:
        text = re.sub(r"[A-Za-z]:\\[^'\"]*", "<path>", str(exc)).splitlines()[0]
        print(f"Not completed: {text}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
