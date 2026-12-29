#!/usr/bin/env python
"""Stage 7 protocol and system tests on the board, or against the firmware simulator.

    python tests/hardware/run_protocol_tests.py --list
    python tests/hardware/run_protocol_tests.py --sim
    python tests/hardware/run_protocol_tests.py --serial COM3                      (NUCLEO only)
    python tests/hardware/run_protocol_tests.py --serial COM3 --equipment nucleo,analyzer
    python tests/hardware/run_protocol_tests.py --serial COM3 --equipment servo --manual

The board must already run the firmware of build/firmware.elf; this is checked
and nothing is flashed unless --flash is given.

A simulated run gives SIM-PASS / SIM-FAIL, which is not hardware evidence.
Exit code: 0 all PASS (simulation: nothing failed), 1 any FAIL,
2 something could not run or is inconclusive.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import protocol_cases                                              # noqa: E402
from tools.hostproto import sim                                    # noqa: E402
from tools.hostproto.client import HostClient, ProtocolError       # noqa: E402
from tools.hwtest import report                                    # noqa: E402
from tools.hwtest.target import NotRun                             # noqa: E402

ELF = ROOT / "build" / "firmware.elf"
EVIDENCE = ROOT / "docs" / "validation" / "evidence" / "protocol" / "stage7"


class SimBench:
    """The firmware simulator: reset and interrupt masking only."""

    simulated = True

    def __init__(self, exe: Path):
        self.transport = sim.SimTransport(exe)
        self.client = HostClient(self.transport)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.transport.close()

    def reset(self):
        self.transport.restart()
        self.client.needs_recovery = False

    def mask_uart_irq(self, masked: bool):
        self.transport.mask_uart_irq(masked)

    def _board_only(self, *args):
        raise NotRun("needs the board; not simulated")

    measure_ticks = fill_stack = stack_used = ask = _board_only
    require_analyzer = require_operator = capture_pulse_us = capture_first_pulse_us = _board_only


def run_case(bench, case) -> dict:
    checks = protocol_cases.Checks()
    reason = ""
    try:
        case.run(bench, checks)
        passed = bool(checks) and all(c[3] for c in checks)
        verdict = "PASS" if passed else "FAIL"
    except NotRun as exc:
        verdict, reason = "NOT RUN", str(exc)
    except ProtocolError as exc:
        verdict, reason = "FAIL", str(exc)
    except Exception as exc:                                       # noqa: BLE001
        # Infrastructure trouble (GDB, port, analyzer) is not a firmware failure.
        verdict, reason = "NOT RUN", f"{type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else ''}"
    if bench.simulated and verdict in ("PASS", "FAIL"):
        verdict = f"SIM-{verdict}"
    return {"id": case.id, "title": case.title, "requirements": case.requirements,
            "equipment": case.equipment, "verdict": verdict, "reason": reason,
            "checks": [{"name": n, "expected": e, "actual": a, "passed": p} for n, e, a, p in checks]}


def run_cases(bench, cases) -> list[dict]:
    results = []
    for case in cases:
        result = run_case(bench, case)
        print(f"{result['id']:<13} {result['verdict']:<9} {result['title']}"
              + (f"  ({result['reason']})" if result["reason"] else ""), flush=True)
        results.append(result)
    return results


def exit_code(results: list[dict], simulated: bool) -> int:
    verdicts = {r["verdict"] for r in results}
    if verdicts & {"FAIL", "SIM-FAIL"}:
        return 1
    if not results:
        return 2
    if simulated:
        return 0
    return 0 if verdicts == {"PASS"} else 2


def markdown(run: dict) -> str:
    lines = ["# Stage 7 protocol tests", ""]
    if run["simulated"]:
        lines += ["**SIMULATION: the firmware was compiled for the PC and run on a virtual clock. "
                  "This is not hardware evidence.**", ""]
    lines += [f"- Run (UTC): {run['timestamp_utc']}", f"- Target: {run['target']}"]
    for key, value in run["environment"].items():
        lines.append(f"- {key}: {value}")
    lines += ["", "| Test ID | Requirements | Equipment | Verdict | Title | Reason |", "|---|---|---|---|---|---|"]
    for r in run["tests"]:
        lines.append(f"| {r['id']} | {r['requirements']} | {r['equipment']} | **{r['verdict']}** | "
                     f"{r['title']} | {r['reason']} |")
    lines += ["", "## Checks", "", "| Test ID | Check | Expected | Actual | Result |", "|---|---|---|---|---|"]
    for r in run["tests"]:
        for c in r["checks"]:
            lines.append(f"| {r['id']} | {c['name']} | {c['expected']} | {c['actual']} | "
                         f"{'ok' if c['passed'] else 'WRONG'} |")
    return "\n".join(lines) + "\n"


def write_report(run: dict, outdir: Path):
    outdir.mkdir(parents=True, exist_ok=True)
    report.dump_json(outdir / "results.json", run)
    (outdir / "report.md").write_text(markdown(run), encoding="utf-8")
    print(f"\nReport: {outdir / 'report.md'}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    target = ap.add_mutually_exclusive_group()
    target.add_argument("--sim", action="store_true", help="firmware simulator, no hardware")
    target.add_argument("--serial", help="ST-LINK virtual COM port of the board")
    ap.add_argument("--port", type=int, default=3333, help="OpenOCD gdb port")
    ap.add_argument("--equipment", default="", help="comma separated: nucleo,analyzer,servo "
                                                    "(default: nucleo; simulation: all)")
    ap.add_argument("--only", default="", help="comma separated test IDs")
    ap.add_argument("--manual", action="store_true", help="include cases that ask the operator")
    ap.add_argument("--flash", action="store_true", help="BUILD AND FLASH the board first")
    ap.add_argument("--out", default="", help="report directory root")
    ap.add_argument("--list", action="store_true", help="print the test plan table")
    args = ap.parse_args(argv)

    if args.list:
        print(protocol_cases.markdown_table(), end="")
        return 0
    if not args.sim and not args.serial:
        ap.error("choose --sim or --serial PORT")

    equipment = {e.strip() for e in args.equipment.split(",") if e.strip()}
    if not equipment:
        equipment = set(protocol_cases.EQUIPMENT) if args.sim else {"nucleo"}
    unknown = equipment - set(protocol_cases.EQUIPMENT)
    if unknown:
        ap.error(f"unknown equipment: {', '.join(sorted(unknown))}")
    only = {s.strip() for s in args.only.split(",") if s.strip()}
    cases = protocol_cases.select(equipment, only)

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    root = Path(args.out) if args.out else (ROOT / "build" / "protocol-sim" if args.sim else EVIDENCE)
    outdir = root / stamp
    run = {"timestamp_utc": stamp, "simulated": args.sim, "environment": {}}

    if args.sim:
        run["target"] = "firmware simulator"
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            with SimBench(sim.build(ROOT, Path(tmp))) as bench:
                run["tests"] = run_cases(bench, cases)
    else:
        from board_bench import BoardBench              # needs pyserial and the ARM tools
        run["target"] = f"board, serial {args.serial}"
        outdir.mkdir(parents=True, exist_ok=True)
        try:
            with BoardBench(ELF, args.serial, args.port, outdir, flash=args.flash,
                            manual=args.manual) as bench:
                run["environment"] = bench.environment
                run["tests"] = run_cases(bench, cases)
        except (NotRun, OSError, RuntimeError) as exc:
            reason = str(exc).splitlines()[0]
            print(f"NOT RUN: {reason}")
            run["tests"] = [{"id": c.id, "title": c.title, "requirements": c.requirements,
                             "equipment": c.equipment, "verdict": "NOT RUN", "reason": reason,
                             "checks": []} for c in cases]

    write_report(run, outdir)
    return exit_code(run["tests"], args.sim)


if __name__ == "__main__":
    sys.exit(main())
