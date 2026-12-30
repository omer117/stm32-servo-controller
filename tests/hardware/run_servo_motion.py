#!/usr/bin/env python
"""Servo motion sequence with PWM capture, for a servo that is powered (part of HW-7-08).

Uses the serial port and the logic analyzer only. No debugger is attached, so the MCU is never
halted, reset or flashed. An operator watches the servo; this script cannot judge movement and
reports it as "operator".

SET_LIMITS 45..135 is sent first. It keeps the servo away from its end stops, and because limits
are lost at a reset, reading them back at the end shows that the MCU did not reset on the way.

Usage (from the project root):  python tests/hardware/run_servo_motion.py [--serial COM3]
Exit code: 0 electrical checks PASS, 1 a check failed, 2 a capture or the device was unavailable.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.hostproto import frames                                   # noqa: E402
from tools.hostproto.client import HostClient, ProtocolError         # noqa: E402
from tools.hostproto.transport import SerialTransport                # noqa: E402
from tools.hwtest import pwm, report                                 # noqa: E402
from tools.hwtest.capture import capture_digital                     # noqa: E402

OUT_ROOT = ROOT / "docs" / "validation" / "evidence" / "servo" / "HW-7-08-servo-motion"
ELF = ROOT / "build" / "firmware.elf"
LIMITS = (45, 135)
# (requested angle, expected status, angle in force afterwards, expected pulse in us)
STEPS = [(90, frames.STATUS_OK, 90, 1500), (45, frames.STATUS_OK, 45, 1250),
         (135, frames.STATUS_OK, 135, 1750), (90, frames.STATUS_OK, 90, 1500),
         (150, frames.STATUS_OUT_OF_RANGE, 90, 1500)]
SETTLE_S = 1.0
CAPTURE_TRIES = 3


def measure(outdir: Path, name: str, expected_us: float) -> dict:
    error = "no capture"
    for _ in range(CAPTURE_TRIES):
        try:
            capture = capture_digital(4_000_000, 0.15, save_as=outdir / f"{name}.sr")
        except Exception as exc:                             # noqa: BLE001 - reported as NOT RUN
            error = str(exc)
            continue
        m = pwm.measure_pwm(capture, channel=0)
        if m.n_cycles < 4:
            error = f"no usable PWM ({m.state})"
            continue
        budget = pwm.tolerance_budget(50.0, expected_us, capture.samplerate)
        tolerance = budget["pulse_us"]
        return {"pulse_us": round(float(m.high_us), 1), "tolerance_us": round(tolerance, 1),
                "freq_hz": round(float(m.freq_hz), 2), "freq_tolerance_hz": round(budget["freq_hz"], 2),
                "pwm": "PASS" if abs(m.high_us - expected_us) <= tolerance else "FAIL"}
    return {"pulse_us": None, "tolerance_us": None, "freq_hz": None, "freq_tolerance_hz": None,
            "pwm": f"NOT RUN ({error})"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--serial", default="COM3")
    ap.add_argument("--pause", type=float, default=6.0, help="seconds between commands")
    args = ap.parse_args()

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    outdir = OUT_ROOT / stamp
    outdir.mkdir(parents=True, exist_ok=True)
    rows, notes = [], {}
    transport = SerialTransport(args.serial)
    client = HostClient(transport)
    try:
        s = client.get_status()
        notes["before"] = f"angle {client.get_angle()}, limits {s.min_angle}..{s.max_angle}"
        print(notes["before"], flush=True)
        limits_status = client.set_limits(*LIMITS)
        if limits_status != frames.STATUS_OK:
            raise ProtocolError(f"SET_LIMITS returned status {limits_status}")
        for i, (angle, status, in_force, pulse) in enumerate(STEPS, 1):
            begin = time.monotonic()
            got = client.set_angle(angle)
            time.sleep(SETTLE_S)
            row = {"step": i, "command": f"SET_ANGLE {angle}", "status": got, "expected_status": status,
                   "get_angle": client.get_angle(), "expected_angle": in_force, "expected_us": pulse,
                   **measure(outdir, f"step{i}_angle{angle}", pulse)}
            rows.append(row)
            print(f"{i}  {row['command']:14} status {got} (expected {status})  GET_ANGLE {row['get_angle']}"
                  f"  pulse {row['pulse_us']} us (expected {pulse})  {row['pwm']}", flush=True)
            time.sleep(max(args.pause - (time.monotonic() - begin), 0))
        s = client.get_status()
        notes["after"] = (f"angle {client.get_angle()}, limits {s.min_angle}..{s.max_angle}, "
                          f"dropped {s.dropped_bytes}, UART errors {s.uart_errors}")
        notes["no_reset"] = (s.min_angle, s.max_angle) == LIMITS
        client.set_limits(0, 180)
    except (ProtocolError, OSError) as exc:
        notes["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        transport.close()

    ok = [r["status"] == r["expected_status"] and r["get_angle"] == r["expected_angle"] for r in rows]
    if not all(ok) or any(r["pwm"] == "FAIL" for r in rows) or notes.get("no_reset") is False:
        verdict = "FAIL"
    elif "error" in notes or len(rows) < len(STEPS) or any(r["pwm"] != "PASS" for r in rows):
        verdict = "NOT RUN"
    else:
        verdict = "PASS"
    rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    sha = hashlib.sha256(ELF.read_bytes()).hexdigest() if ELF.exists() else "n/a"
    report.dump_json(outdir / "results.json", {"timestamp_utc": stamp, "git_rev": rev, "elf_sha256": sha,
                                               "electrical_verdict": verdict, "notes": notes, "steps": rows})
    lines = ["# Servo motion sequence (HW-7-08, without the reset part)", "",
             f"- Run (UTC): {stamp}", f"- Source revision: `{rev}`, local ELF SHA-256 `{sha}`",
             "- Flash was not compared with the ELF in this run: no debugger is attached while the servo is powered",
             f"- Protocol and PWM verdict: **{verdict}**",
             "- Physical movement: judged by the operator, not by this script"]
    lines += [f"- {k}: {v}" for k, v in notes.items()]
    lines += ["", "| Step | Command | Status (expected) | GET_ANGLE (expected) | Pulse us (expected) | PWM |",
              "|---|---|---|---|---|---|"]
    lines += [f"| {r['step']} | {r['command']} | {r['status']} ({r['expected_status']}) | {r['get_angle']} "
              f"({r['expected_angle']}) | {r['pulse_us']} ({r['expected_us']} +/- {r['tolerance_us']}) | {r['pwm']} |"
              for r in rows]
    (outdir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{notes}\nProtocol and PWM: {verdict}\nReport: {outdir / 'report.md'}")
    return {"PASS": 0, "FAIL": 1}.get(verdict, 2)


if __name__ == "__main__":
    sys.exit(main())
