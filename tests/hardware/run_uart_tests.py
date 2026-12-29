#!/usr/bin/env python
"""TC-011..TC-019: USART2 configuration after uart_init() (GDB register read-back).

Builds the firmware, flashes it, runs until uart_init() returns and compares the
USART2, RCC and GPIOA registers with the expected values.

This checks CONFIGURATION ONLY. Nothing is transmitted or received.

Usage (from the project root):
    python tests/hardware/run_uart_tests.py

Exit code: 0 all PASS, 1 any FAIL, 2 something could not run (never reported as PASS).
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from run_servo_angle_tests import environment                      # noqa: E402
from tools.hwtest import gdb, report                               # noqa: E402
from tools.hwtest.target import NotRun, build_firmware, flash_commands, flash_verified   # noqa: E402

ELF = ROOT / "build" / "firmware.elf"
OUT_ROOT = ROOT / "docs" / "validation" / "evidence" / "uart" / "TC-011-019-usart2-config"

# ---- Register addresses (RM0390) ------------------------------------------------------------
RCC_APB1ENR = 0x40023840
GPIOA_MODER = 0x40020000
GPIOA_AFRL = 0x40020020
USART2_BRR = 0x40004408
USART2_CR1 = 0x4000440C
USART2_CR2 = 0x40004410
USART2_CR3 = 0x40004414

# ---- Masks and expected values --------------------------------------------------------------
# RCC and GPIOA are shared with other peripherals/pins, so only our own bits are compared.
ALL_BITS = 0xFFFFFFFF
USART2EN = 1 << 17

PA2_MODE_MASK, PA2_MODE_ALTERNATE = 0x3 << 4, 0x2 << 4      # MODER has 2 bits per pin
PA3_MODE_MASK, PA3_MODE_ALTERNATE = 0x3 << 6, 0x2 << 6
PA2_AF_MASK, PA2_AF7 = 0xF << 8, 0x7 << 8                   # AFRL has 4 bits per pin
PA3_AF_MASK, PA3_AF7 = 0xF << 12, 0x7 << 12

BRR_115200_AT_16MHZ = 0x8B
CR1_UE_TE_RE_8N1 = 0x200C          # UE, TE, RE set; M=0, parity off, OVER8=0, interrupts off
CR2_ONE_STOP_BIT = 0x0
CR3_NO_DMA_NO_FLOW_CONTROL = 0x0

# ---- Test cases: (ID, name, address, mask, expected) ----------------------------------------
CASES = [
    ("TC-011", "USART2 clock enabled (RCC_APB1ENR bit 17)", RCC_APB1ENR, USART2EN, USART2EN),
    ("TC-012", "PA2 mode = alternate function", GPIOA_MODER, PA2_MODE_MASK, PA2_MODE_ALTERNATE),
    ("TC-013", "PA2 alternate function = AF7", GPIOA_AFRL, PA2_AF_MASK, PA2_AF7),
    ("TC-014", "PA3 mode = alternate function", GPIOA_MODER, PA3_MODE_MASK, PA3_MODE_ALTERNATE),
    ("TC-015", "PA3 alternate function = AF7", GPIOA_AFRL, PA3_AF_MASK, PA3_AF7),
    ("TC-016", "USART2_BRR (115200 baud at 16 MHz)", USART2_BRR, ALL_BITS, BRR_115200_AT_16MHZ),
    ("TC-017", "USART2_CR1 (8 data bits, no parity, TX+RX on)", USART2_CR1, ALL_BITS, CR1_UE_TE_RE_8N1),
    ("TC-018", "USART2_CR2 (1 stop bit)", USART2_CR2, ALL_BITS, CR2_ONE_STOP_BIT),
    ("TC-019", "USART2_CR3 (no DMA, no flow control)", USART2_CR3, ALL_BITS, CR3_NO_DMA_NO_FLOW_CONTROL),
]


def read_registers(port: int, log_path: Path) -> dict[int, int]:
    """Flash, run to the end of uart_init() and return {address: value}."""
    addresses = sorted({address for _, _, address, _, _ in CASES})
    commands = flash_commands() + [
        "monitor reset halt",        # start again from the reset vector
        "tbreak uart_init",
        "continue",
        "finish",                    # run until uart_init returns to main
        "info symbol $pc",           # evidence of where the CPU stopped
    ]
    commands += [gdb.rd32(f"reg_{address:08x}", address) for address in addresses]

    result = gdb.run_gdb(ELF, commands, port)
    log_path.write_text(result.stdout + "\n--- stderr ---\n" + result.stderr, encoding="utf-8")

    # gdb keeps running the next commands after many failures, so check each step explicitly.
    # Without this, registers read at the wrong moment would look like a firmware FAIL.
    if not flash_verified(result.stdout):
        raise NotRun("flash content does not match the ELF")
    stopped_in_uart_init = re.search(r"Temporary breakpoint \d+, uart_init", result.stdout)
    returned_to_main = re.search(r"^main \+ \d+ in section", result.stdout, re.M)
    if not (stopped_in_uart_init and returned_to_main):
        raise NotRun("the target did not stop right after uart_init()")

    values = {a: result.values.get(f"reg_{a:08x}") for a in addresses}
    if None in values.values():
        raise NotRun("not all registers were read")
    return values


def evaluate(values: dict[int, int] | None, reason: str) -> list[dict]:
    """Turn register values into one result per test case. values=None means NOT RUN."""
    results = []
    for tc_id, name, address, mask, expected in CASES:
        result = {"id": tc_id, "name": name, "address": f"0x{address:08X}", "mask": f"0x{mask:08X}",
                  "expected": f"0x{expected:08X}", "raw": "n/a", "actual": "n/a",
                  "verdict": "NOT RUN", "reason": reason}
        if values is not None:
            actual = values[address] & mask
            result.update(raw=f"0x{values[address]:08X}", actual=f"0x{actual:08X}",
                          verdict="PASS" if actual == expected else "FAIL", reason="")
        results.append(result)
    return results


def overall_verdict(results: list[dict]) -> str:
    verdicts = {r["verdict"] for r in results}
    if "FAIL" in verdicts:
        return "FAIL"
    return "NOT RUN" if "NOT RUN" in verdicts else "PASS"


def markdown(run: dict) -> str:
    # report.markdown_report() is specific to the servo waveform, so this test has its own table.
    env = run["environment"]
    lines = [
        "# TC-011 to TC-019: USART2 configuration (automated)",
        "",
        f"- Run (UTC): {run['timestamp_utc']}",
        f"- Overall verdict: **{run['verdict']}**",
        "- Device under test: STM32 NUCLEO-F446RE, USART2 on PA2 (TX) / PA3 (RX)",
        f"- Source revision: `{env['git_rev']}` ({'dirty' if env['git_dirty'] else 'clean'} working tree)",
        f"- ELF: `{env['elf']}` SHA-256 `{env['elf_sha256']}`",
        f"- Tools: {env['tools']}",
        "",
        "| Test ID | Check | Address | Mask | Expected | Actual (masked) | Raw | Verdict |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in run["tests"]:
        lines.append(f"| {r['id']} | {r['name']} | {r['address']} | {r['mask']} | {r['expected']} | "
                     f"{r['actual']} | {r['raw']} | **{r['verdict']}** |")
    if run["notes"]:
        lines += ["", "## Notes", ""] + [f"- {note}" for note in run["notes"]]
    lines += [
        "",
        "## Limitations",
        "",
        "- Configuration only: no byte was transmitted or received.",
        "- The real baud rate was not measured (BRR assumes the clock really is 16 MHz).",
        "- CR2 and CR3 expect their reset value (0), so a PASS does not prove they were written.",
        "- Registers are read once, right after uart_init(); later changes are not detected.",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=3333, help="OpenOCD gdb port")
    args = ap.parse_args()

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    outdir = OUT_ROOT / stamp
    outdir.mkdir(parents=True, exist_ok=True)

    values, reason = None, ""
    openocd = gdb.OpenOcd(args.port, start_if_missing=True, log_path=outdir / "openocd.log")
    try:
        build_firmware(ROOT, outdir / "build.log")
        openocd.__enter__()
        values = read_registers(args.port, outdir / "gdb.log")
    except (NotRun, gdb.GdbError, OSError, subprocess.TimeoutExpired) as exc:
        reason = str(exc).splitlines()[0]
        (outdir / "error.log").write_text(str(exc), encoding="utf-8")
    finally:
        # Called here rather than through "with": it must also run when __enter__ fails
        # half way. It only stops an OpenOCD that this script started.
        openocd.__exit__(None, None, None)

    results = evaluate(values, reason)
    notes = []
    if values is not None and not values[RCC_APB1ENR] & USART2EN:
        notes.append("USART2 has no clock, so its registers ignore writes and read as 0. "
                     "A PASS on a register that expects 0 is meaningless in this run.")

    env = environment(ELF, "not used") if ELF.exists() else {
        "git_rev": "n/a", "git_dirty": True, "elf": "not built", "elf_sha256": "n/a", "tools": "n/a"}
    run = {"timestamp_utc": stamp, "verdict": overall_verdict(results), "environment": env,
           "tests": results, "notes": notes}
    report.dump_json(outdir / "results.json", run)
    (outdir / "report.md").write_text(markdown(run), encoding="utf-8")

    for r in results:
        print(f"{r['id']} {r['verdict']:<7} expected {r['expected']} actual {r['actual']}  {r['name']}")
    if reason:
        print(f"\nNOT RUN reason: {reason}")
    for note in notes:
        print(f"\nNote: {note}")
    print(f"\nOverall: {run['verdict']}\nReport : {outdir / 'report.md'}")
    return {"PASS": 0, "FAIL": 1}.get(run["verdict"], 2)


if __name__ == "__main__":
    sys.exit(main())
