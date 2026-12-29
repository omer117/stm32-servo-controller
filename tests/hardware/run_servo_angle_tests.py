#!/usr/bin/env python
"""TC-006..TC-009: servo_set_angle() end-to-end hardware test (GDB + logic analyzer).

For every case: call ``servo_set_angle(angle)`` on the running target through GDB, read
TIM3->CCR1 (0x40000434) back, capture PA6 on analyzer channel D0 and measure
frequency / pulse width / duty over several complete PWM cycles.

Usage (from the project root, UCRT64 tools on PATH or in C:\\msys64\\ucrt64\\bin):
    python tests/hardware/run_servo_angle_tests.py
    python tests/hardware/run_servo_angle_tests.py --only TC-007,TC-008 --start-openocd
    python tests/hardware/run_servo_angle_tests.py --analyze-only docs/validation/evidence/servo/TC-006-009-servo-angle/<run>

Exit code: 0 all PASS, 1 any FAIL, 2 something could not run (never reported as PASS).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import platform
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.hwtest import gdb, pwm, report                      # noqa: E402
from tools.hwtest.capture import capture_digital               # noqa: E402
from tools.hwtest.fx2lafw import CaptureError                  # noqa: E402
from tools.hwtest.sr_format import read_sr                     # noqa: E402

TIM3 = 0x40000400
REGS = {"CR1": 0x00, "CCER": 0x20, "PSC": 0x28, "ARR": 0x2C, "CCR1": 0x34}
EXPECTED_PSC, EXPECTED_ARR = 15, 19999            # 16 MHz / 16 = 1 MHz tick, 20 ms period
PWM_FREQ_HZ = 50.0
OUT_ROOT = ROOT / "docs" / "validation" / "evidence" / "servo" / "TC-006-009-servo-angle"

# Test ID, angle, expected CCR1 (== expected pulse in us at 1 MHz tick)
CASES = [
    ("TC-006", 135, 1750),
    ("TC-007", 0, 1000),
    ("TC-008", 180, 2000),
    ("TC-009", 200, 2000),      # out of range -> clamped
    ("TC-010", 63, 1350),

]


def sh(cmd: list[str], **kw) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=20, **kw)
        return (r.stdout + r.stderr).strip()
    except Exception as exc:                                    # noqa: BLE001
        return f"unavailable ({exc})"


def environment(elf: Path, analyzer: str) -> dict:
    rev = sh(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT)
    dirty = bool(sh(["git", "status", "--porcelain"], cwd=ROOT))
    try:
        gdbv = sh([gdb.find_tool("gdb-multiarch"), "--version"]).splitlines()[0]
        ocdv = sh([gdb.find_tool("openocd"), "--version"]).splitlines()[0]
    except gdb.GdbError as exc:
        gdbv = ocdv = str(exc)
    return {
        "git_rev": rev, "git_dirty": dirty, "elf": str(elf.relative_to(ROOT)).replace("\\", "/"),
        "elf_sha256": hashlib.sha256(elf.read_bytes()).hexdigest(),
        "tools": f"{gdbv}; {ocdv}; Python {platform.python_version()}",
        "analyzer": analyzer, "host": platform.platform(),
        "image_check": "not run",
    }


def preflight(elf: Path, port: int) -> dict:
    """One gdb session: image == ELF, TIM3 baseline. Never raises; errors go in the dict."""
    out: dict = {}
    cmds = ["compare-sections"] + [gdb.rd32(n, TIM3 + off) for n, off in REGS.items()] + \
           ['printf "@@servo_fn=%u\\n", (unsigned long)&servo_set_angle']
    try:
        r = gdb.run_gdb(elf, cmds, port)
    except gdb.GdbError as exc:
        out["error"] = str(exc)
        return out
    txt = r.stdout
    if "MIS-MATCHED" in txt:
        out["image_check"] = "MISMATCH - flash differs from the ELF (stale firmware); reflash or rebuild"
        out["image_ok"] = False
    elif "matched" in txt:
        n = txt.count(": matched")
        out["image_check"] = f"flash identical to ELF ({n} sections compared by gdb compare-sections)"
        out["image_ok"] = True
    else:
        out["image_check"] = "UNKNOWN - compare-sections gave no verdict"
        out["image_ok"] = False
    out["regs"] = {k: r.values.get(k) for k in REGS}
    out["gdb_output"] = txt
    return out


def run_case(tc_id: str, angle: int, ccr1: int, args, elf: Path, outdir: Path, analysis_dir: Path | None) -> dict:
    exp = {"ccr1": ccr1, "high_us": float(ccr1), "freq_hz": PWM_FREQ_HZ,
           "duty_pct": 100.0 * ccr1 / (EXPECTED_ARR + 1)}
    t: dict = {"id": tc_id, "angle": angle, "expected": exp, "checks": [], "files": [], "verdict": "NOT RUN"}
    checks: list[pwm.Check] = []
    stem = f"{tc_id}_angle{angle}"
    sr_path = outdir / f"{stem}.sr"

    # ---- 1. GDB: call the function, read registers ------------------------------------------
    if analysis_dir is None:
        cmds = [gdb.rd32("CCR1_before", TIM3 + REGS["CCR1"]),
                f"call (void)servo_set_angle({angle})"] + \
               [gdb.rd32(n if n != "CCR1" else "CCR1_after", TIM3 + off) for n, off in REGS.items()]
        try:
            r = gdb.run_gdb(elf, cmds, args.port)
        except gdb.GdbError as exc:
            t["reason"] = f"GDB step failed: {exc.args[0].splitlines()[0]}"
            t["gdb_error"] = str(exc)
            return t
        (outdir / f"{stem}_gdb.log").write_text(r.stdout + "\n--- stderr ---\n" + r.stderr, encoding="utf-8")
        t["files"].append(str(outdir / f"{stem}_gdb.log"))
        v = r.values
        t["gdb"] = {k: v.get(k) for k in ("CCR1_before", "CCR1_after", "PSC", "ARR", "CR1", "CCER")}
        def eq(name, expected, actual, note=""):
            checks.append(pwm.Check(name, float(expected), float(actual if actual is not None else float("nan")),
                                    0.0, "", actual == expected, note))
        eq("CCR1 register after servo_set_angle", ccr1, v.get("CCR1_after"), "TIM3->CCR1 @0x40000434")
        eq("PSC", EXPECTED_PSC, v.get("PSC"))
        eq("ARR", EXPECTED_ARR, v.get("ARR"))
        eq("CR1.CEN (counter enabled)", 1, None if v.get("CR1") is None else v["CR1"] & 1)
        eq("CCER.CC1E (output enabled)", 1, None if v.get("CCER") is None else v["CCER"] & 1)
        time.sleep(args.settle)

    # ---- 2. Logic analyzer: capture (or load) -----------------------------------------------
    try:
        if analysis_dir is None:
            cap = capture_digital(args.rate, args.duration, args.backend, save_as=sr_path)
        else:
            sr_path = analysis_dir / f"{stem}.sr"
            cap = read_sr(sr_path)
    except (CaptureError, OSError, FileNotFoundError) as exc:
        t["reason"] = f"capture failed: {exc}"
        t["checks"] = [c.to_dict() for c in checks]
        return t
    t["files"].append(str(sr_path))
    t["analyzer_meta"] = cap.meta

    # ---- 3. Measure + evaluate ---------------------------------------------------------------
    m = pwm.measure_pwm(cap, channel=0)
    cks, tol = pwm.evaluate_pwm(m, exp["freq_hz"], exp["high_us"], exp["duty_pct"], pwm.ClockModel())
    checks += cks
    t["measurement"] = m.to_dict()
    t["tolerance"] = tol
    t["checks"] = [c.to_dict() for c in checks]
    png = outdir / f"{stem}.png"
    if report.plot_capture(cap, m, 0, f"{tc_id}: servo_set_angle({angle}), PA6 on D0, {cap.samplerate / 1e6:g} MS/s", png):
        t["files"].append(str(png))

    if analysis_dir is not None:
        t["verdict"] = "NOT RUN"
        t["reason"] = "analysis-only replay: the GDB/CCR1 steps were not executed in this run"
        return t
    t["verdict"] = "PASS" if all(c.passed for c in checks) else "FAIL"
    if t["verdict"] == "FAIL":
        t["reason"] = "; ".join(c.name for c in checks if not c.passed) + " out of tolerance"
    return t


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--elf", default=str(ROOT / "build" / "firmware.elf"))
    ap.add_argument("--port", type=int, default=3333, help="OpenOCD gdb port")
    ap.add_argument("--start-openocd", action="store_true", help="start OpenOCD if nothing listens (stopped again afterwards)")
    ap.add_argument("--backend", default="fx2lafw", choices=["fx2lafw", "sigrok-cli", "auto"])
    ap.add_argument("--rate", type=int, default=4_000_000, help="sample rate [Hz]")
    ap.add_argument("--duration", type=float, default=0.15, help="capture length [s]")
    ap.add_argument("--settle", type=float, default=0.10, help="wait after the call, before capturing [s]")
    ap.add_argument("--only", default="", help="comma separated test IDs")
    ap.add_argument("--out", default=str(OUT_ROOT), help="output root")
    ap.add_argument("--analyze-only", default="", help="re-analyse the .sr files of an earlier run directory")
    args = ap.parse_args()

    elf = Path(args.elf)
    if not elf.exists():
        print(f"ELF not found: {elf}")
        return 2
    only = {s.strip() for s in args.only.split(",") if s.strip()}
    cases = [c for c in CASES if not only or c[0] in only]
    analysis_dir = Path(args.analyze_only) if args.analyze_only else None

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    outdir = Path(args.out) / (f"{stamp}_reanalysis" if analysis_dir else stamp)
    outdir.mkdir(parents=True, exist_ok=True)

    run: dict = {
        "title": "TC-006 to TC-009: servo_set_angle() hardware validation (automated)",
        "timestamp_utc": stamp,
        "environment": environment(elf, "FX2 / fx2lafw (Saleae Logic clone), D0 = PA6, common GND"),
        "config": {"samplerate": args.rate, "duration_s": args.duration, "settle_s": args.settle,
                   "n_samples": int(args.rate * args.duration), "backend": args.backend, "analysis_only": bool(analysis_dir)},
        "preflight": {}, "tests": [],
    }
    clock = pwm.ClockModel()
    run["tolerance"] = {"ts_us": 1e6 / args.rate, "clock_pct": clock.total_pct,
                        "model": {"hsi_pct": clock.hsi_pct, "margin_pct": clock.margin_pct, "analyzer_ppm": clock.analyzer_ppm}}

    ocd = None
    try:
        if analysis_dir is None:
            ocd = gdb.OpenOcd(args.port, start_if_missing=args.start_openocd, log_path=outdir / "openocd.log")
            try:
                ocd.__enter__()
            except gdb.GdbError as exc:
                run["preflight"] = {"error": str(exc)}
                ocd = None
            else:
                run["preflight"] = preflight(elf, args.port)
            run["environment"]["image_check"] = run["preflight"].get("image_check", "not run")
        blocked = None
        if analysis_dir is None:
            pf = run["preflight"]
            if pf.get("error"):
                blocked = f"preflight failed: {pf['error'].splitlines()[0]}"
            elif not pf.get("image_ok"):
                blocked = pf.get("image_check", "image check failed")
        for tc_id, angle, ccr1 in cases:
            if blocked:
                t = {"id": tc_id, "angle": angle, "verdict": "NOT RUN", "reason": blocked, "checks": [], "files": [],
                     "expected": {"ccr1": ccr1, "high_us": float(ccr1), "freq_hz": PWM_FREQ_HZ,
                                  "duty_pct": 100.0 * ccr1 / (EXPECTED_ARR + 1)}}
            else:
                t = run_case(tc_id, angle, ccr1, args, elf, outdir, analysis_dir)
            print(f"{t['id']} angle={t['angle']:>3}: {t['verdict']}" + (f"  ({t['reason']})" if t.get("reason") else ""))
            run["tests"].append(t)
    finally:
        if ocd is not None:
            ocd.__exit__(None, None, None)

    verdicts = [t["verdict"] for t in run["tests"]]
    run["verdict"] = ("FAIL" if "FAIL" in verdicts else "NOT RUN" if "NOT RUN" in verdicts else "PASS") if verdicts else "NOT RUN"
    # tolerances differ per test; show the first measured test's budget as the headline
    for t in run["tests"]:
        if t.get("tolerance"):
            run["tolerance"]["ts_us"] = t["tolerance"]["ts_us"]
            break
    report.dump_json(outdir / "results.json", run)
    (outdir / "report.md").write_text(report.markdown_report(run), encoding="utf-8")
    print(f"\nOverall: {run['verdict']}\nReport : {outdir / 'report.md'}")
    return {"PASS": 0, "FAIL": 1}.get(run["verdict"], 2)


if __name__ == "__main__":
    sys.exit(main())
