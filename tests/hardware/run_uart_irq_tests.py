#!/usr/bin/env python
"""TC-020..TC-024: USART2 interrupt-driven reception and error handling (host <-> board).

The host sends bytes over the ST-LINK virtual COM port (pyserial). The firmware counters
(uart_rx_count, uart_last_byte, uart_error_count, uart_last_errors) are read through GDB,
which also injects the Overrun fault by masking IRQ38 in the NVIC.

    TC-020  three bytes "ABC" are received by the ISR
    TC-021  Overrun fault injection: ORE is set in hardware while IRQ38 is masked
    TC-022  the ISR detects and counts the overrun once IRQ38 is enabled again
    TC-023  reception recovers after the overrun (byte "Z" is received)
    TC-024  Framing error via a BREAK condition (INCONCLUSIVE if no error was injected)

Usage (from the project root):
    python tests/hardware/run_uart_irq_tests.py [--serial COM3] [--port 3333]

Exit code: 0 all PASS, 1 any FAIL, 2 something could not run or is INCONCLUSIVE.
"""
from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import serial                                                       # noqa: E402
from run_servo_angle_tests import environment                       # noqa: E402
from tools.hwtest import gdb, report                                # noqa: E402
from tools.hwtest.target import NotRun, build_firmware, flash_commands, flash_verified   # noqa: E402

ELF = ROOT / "build" / "firmware.elf"
OUT_ROOT = ROOT / "docs" / "validation" / "evidence" / "uart" / "TC-020-024-usart2-irq"

# ---- Hardware constants (RM0390, PM0214) ------------------------------------------------------
BAUD_RATE = 115200
DEFAULT_SERIAL_PORT = "COM3"

USART2_SR = 0x40004400
SR_FE = 1 << 1
SR_ORE = 1 << 3

NVIC_ISER1 = 0xE000E104          # IRQ32..63, write 1 = enable (W1S)
NVIC_ICER1 = 0xE000E184          # IRQ32..63, write 1 = disable (W1C)
USART2_IRQ_BIT = 1 << (38 - 32)

# ---- Test data ---------------------------------------------------------------------------------
RX_BYTES = b"ABC"
RECOVERY_BYTE = b"Z"
BYTE_GAP_S = 0.1                 # pause between bytes so the ISR is never overrun in TC-020
SETTLE_S = 0.1
BREAK_DURATION_S = 0.05
BOOT_SETTLE_S = 0.5

# Firmware state variables read through GDB (all defined in firmware/drivers/uart.c).
STATE_VARIABLES = ["uart_rx_count", "uart_last_byte", "uart_error_count", "uart_last_errors"]

TESTS = [
    ("TC-020", "Interrupt-driven reception of 'ABC'"),
    ("TC-021", "Overrun fault injection (IRQ38 masked): ORE set in USART2_SR"),
    ("TC-022", "ISR detects and counts the overrun (error count +1, ORE flag recorded)"),
    ("TC-023", "Reception recovers after the overrun ('Z' received, no new error)"),
    ("TC-024", "Framing error via BREAK is detected and recovered from"),
]


def state_commands() -> list[str]:
    return [f'printf "@@{name}=%u\\n", {name}' for name in STATE_VARIABLES]


def read_state(port: int) -> dict[str, int]:
    values = gdb.run_gdb(ELF, state_commands(), port).values
    if not all(name in values for name in STATE_VARIABLES):
        raise NotRun("firmware state variables could not be read (stale ELF?)")
    return {name: values[name] for name in STATE_VARIABLES}


def write_register(address: int) -> str:
    return f"set variable *(volatile unsigned int *)0x{address:08x}"


def flash_and_start(port: int, log_path: Path) -> None:
    result = gdb.run_gdb(ELF, flash_commands() + ["monitor reset run"], port)
    log_path.write_text(result.stdout + "\n--- stderr ---\n" + result.stderr, encoding="utf-8")
    if not flash_verified(result.stdout):
        raise NotRun("flash content does not match the ELF")
    time.sleep(BOOT_SETTLE_S)


def verdict(passed: bool) -> str:
    return "PASS" if passed else "FAIL"


# ---- Test steps (pure checks on measured values; no I/O) ---------------------------------------
def check_reception(before: dict, after: dict) -> tuple[str, str]:
    received = after["uart_rx_count"] - before["uart_rx_count"]
    ok = (received == len(RX_BYTES) and after["uart_last_byte"] == RX_BYTES[-1]
          and after["uart_error_count"] == before["uart_error_count"])
    return verdict(ok), (f"rx_count +{received} (expected +{len(RX_BYTES)}), "
                         f"last byte 0x{after['uart_last_byte']:02X} (expected 0x{RX_BYTES[-1]:02X}), "
                         f"errors +{after['uart_error_count'] - before['uart_error_count']}")


def check_overrun_in_hardware(status: int) -> tuple[str, str]:
    return verdict(status & SR_ORE != 0), f"USART2_SR = 0x{status:08X}, ORE (bit 3) = {(status >> 3) & 1}"


def check_overrun_handled(before: dict, after: dict) -> tuple[str, str]:
    errors = after["uart_error_count"] - before["uart_error_count"]
    ok = errors == 1 and after["uart_last_errors"] & SR_ORE != 0
    return verdict(ok), f"error count +{errors} (expected +1), error flags 0x{after['uart_last_errors']:02X}"


def check_recovery(before: dict, after: dict) -> tuple[str, str]:
    received = after["uart_rx_count"] - before["uart_rx_count"]
    ok = (received == 1 and after["uart_last_byte"] == RECOVERY_BYTE[0]
          and after["uart_error_count"] == before["uart_error_count"])
    return verdict(ok), (f"rx_count +{received} (expected +1), last byte 0x{after['uart_last_byte']:02X} "
                         f"(expected 0x{RECOVERY_BYTE[0]:02X}), "
                         f"errors +{after['uart_error_count'] - before['uart_error_count']} (expected +0)")


def check_framing(before: dict, after_break: dict, after_recovery: dict) -> tuple[str, str]:
    """INCONCLUSIVE when the fault was never injected: no error counted, or the target reset."""
    if any(after_break[name] < before[name] for name in ("uart_rx_count", "uart_error_count")):
        return "INCONCLUSIVE", ("the firmware counters went backwards: the BREAK reset the target (the "
                                "ST-LINK pulses NRST), so no framing error reached USART2")
    errors = after_break["uart_error_count"] - before["uart_error_count"]
    if errors == 0:
        return "INCONCLUSIVE", ("no error counted after BREAK: the ST-LINK virtual COM port may not "
                                "forward it, so the fault injection itself is not proven")
    detected = after_break["uart_last_errors"] & SR_FE != 0
    recovered = (after_recovery["uart_rx_count"] == after_break["uart_rx_count"] + 1
                 and after_recovery["uart_last_byte"] == RECOVERY_BYTE[0])
    return verdict(detected and recovered), (f"error count +{errors}, error flags 0x{after_break['uart_last_errors']:02X} "
                                             f"(FE detected: {detected}), recovered: {recovered}")


# ---- Test flow (I/O) ---------------------------------------------------------------------------
def run_overrun_sequence(port: int, com: serial.Serial) -> tuple[dict, int, dict]:
    """Mask IRQ38, overflow the receiver, read SR, unmask. Returns (state before, SR, state after)."""
    before = read_state(port)
    # The finally block guarantees the interrupt is unmasked even if a step fails.
    try:
        gdb.run_gdb(ELF, [f"{write_register(NVIC_ICER1)} = {USART2_IRQ_BIT:#x}"], port)
        com.write(RX_BYTES)
        com.flush()
        time.sleep(SETTLE_S)
        status_values = gdb.run_gdb(ELF, [gdb.rd32("sr", USART2_SR)], port).values
        if "sr" not in status_values:
            raise NotRun("USART2_SR could not be read")
    finally:
        gdb.run_gdb(ELF, [f"{write_register(NVIC_ISER1)} = {USART2_IRQ_BIT:#x}"], port)
    time.sleep(SETTLE_S)
    return before, status_values["sr"], read_state(port)


def run_all(port: int, serial_port: str, outdir: Path) -> list[dict]:
    flash_and_start(port, outdir / "flash.log")
    results = {tc: ("NOT RUN", "not reached") for tc, _ in TESTS}

    try:
        com = serial.Serial(serial_port, BAUD_RATE, timeout=2)
    except serial.SerialException as exc:
        raise NotRun(f"cannot open {serial_port}: {exc}") from exc

    with com:
        com.reset_input_buffer()

        # TC-020
        before = read_state(port)
        for byte in RX_BYTES:
            com.write(bytes([byte]))
            com.flush()
            time.sleep(BYTE_GAP_S)
        after = read_state(port)
        results["TC-020"] = check_reception(before, after)

        # TC-021 / TC-022 / TC-023
        injected_before, status, injected_after = run_overrun_sequence(port, com)
        results["TC-021"] = check_overrun_in_hardware(status)
        results["TC-022"] = check_overrun_handled(injected_before, injected_after)
        com.write(RECOVERY_BYTE)
        com.flush()
        time.sleep(SETTLE_S)
        results["TC-023"] = check_recovery(injected_after, read_state(port))

        # TC-024
        before = read_state(port)
        com.send_break(duration=BREAK_DURATION_S)
        time.sleep(SETTLE_S)
        after_break = read_state(port)
        com.write(RECOVERY_BYTE)
        com.flush()
        time.sleep(SETTLE_S)
        results["TC-024"] = check_framing(before, after_break, read_state(port))

    return [{"id": tc, "name": name, "verdict": results[tc][0], "details": results[tc][1]}
            for tc, name in TESTS]


def not_run_results(reason: str) -> list[dict]:
    return [{"id": tc, "name": name, "verdict": "NOT RUN", "details": reason} for tc, name in TESTS]


def overall_verdict(results: list[dict]) -> str:
    verdicts = {r["verdict"] for r in results}
    for worst in ("FAIL", "NOT RUN", "INCONCLUSIVE"):
        if worst in verdicts:
            return worst
    return "PASS"


def markdown(run: dict) -> str:
    env = run["environment"]
    lines = [
        "# TC-020 to TC-024: USART2 interrupt reception and error handling (automated)",
        "",
        f"- Run (UTC): {run['timestamp_utc']}",
        f"- Overall verdict: **{run['verdict']}**",
        "- Device under test: STM32 NUCLEO-F446RE, USART2 on PA2 (TX) / PA3 (RX), 115200 8N1",
        f"- Serial port: {run['serial_port']}",
        f"- Source revision: `{env['git_rev']}` ({'dirty' if env['git_dirty'] else 'clean'} working tree)",
        f"- ELF: `{env['elf']}` SHA-256 `{env['elf_sha256']}`",
        f"- Tools: {env['tools']}",
        "",
        "| Test ID | Check | Verdict | Details |",
        "|---|---|---|---|",
    ]
    for r in run["tests"]:
        lines.append(f"| {r['id']} | {r['name']} | **{r['verdict']}** | {r['details']} |")
    lines += [
        "",
        "## Limitations",
        "",
        "- Only the Overrun fault is injected in a proven way (IRQ38 masked through the debugger).",
        "- PE and NF errors are not tested. FE is not tested either: the NUCLEO ST-LINK turns a serial "
        "BREAK into a target reset, so TC-024 cannot inject it through the virtual COM port.",
        "- Four to five bytes per test: no load or continuous-reception test yet.",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=3333, help="OpenOCD gdb port")
    ap.add_argument("--serial", default=DEFAULT_SERIAL_PORT, help="ST-LINK virtual COM port")
    args = ap.parse_args()

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    outdir = OUT_ROOT / stamp
    outdir.mkdir(parents=True, exist_ok=True)

    reason = ""
    results: list[dict] = []
    openocd = gdb.OpenOcd(args.port, start_if_missing=True, log_path=outdir / "openocd.log")
    try:
        build_firmware(ROOT, outdir / "build.log")
        openocd.__enter__()
        results = run_all(args.port, args.serial, outdir)
    except (NotRun, gdb.GdbError, OSError, subprocess.TimeoutExpired) as exc:
        reason = str(exc).splitlines()[0]
        (outdir / "error.log").write_text(str(exc), encoding="utf-8")
        results = not_run_results(reason)
    finally:
        # Called here rather than through "with": it must also run when __enter__ fails halfway.
        openocd.__exit__(None, None, None)

    env = environment(ELF, "not used") if ELF.exists() else {
        "git_rev": "n/a", "git_dirty": True, "elf": "not built", "elf_sha256": "n/a", "tools": "n/a"}
    run = {"timestamp_utc": stamp, "verdict": overall_verdict(results), "serial_port": args.serial,
           "environment": env, "tests": results}
    report.dump_json(outdir / "results.json", run)
    (outdir / "report.md").write_text(markdown(run), encoding="utf-8")

    for r in results:
        print(f"{r['id']} {r['verdict']:<12} {r['name']}\n         {r['details']}")
    if reason:
        print(f"\nNOT RUN reason: {reason}")
    print(f"\nOverall: {run['verdict']}\nReport : {outdir / 'report.md'}")
    return {"PASS": 0, "FAIL": 1}.get(run["verdict"], 2)


if __name__ == "__main__":
    sys.exit(main())
