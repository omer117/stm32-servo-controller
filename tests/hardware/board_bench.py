"""The real board for run_protocol_tests.py: serial port, GDB over OpenOCD, logic analyzer.

GDB halts the CPU while attached, so it is only used between exchanges. Nothing is
flashed unless flash=True; otherwise the image on the board must equal the ELF.
Everything that touches hardware can be replaced, which is how
tests/unit/test_board_bench.py runs without a board.
"""
from __future__ import annotations

import re
import socket
import threading
import time
from pathlib import Path

import numpy as np

from tools.hostproto.client import HostClient
from tools.hwtest import gdb, pwm
from tools.hwtest.target import NotRun, build_firmware, flash_commands, flash_verified

ROOT = Path(__file__).resolve().parents[2]

NVIC_ISER1 = 0xE000E104          # IRQ32..63, write 1 to enable
NVIC_ICER1 = 0xE000E184          # IRQ32..63, write 1 to disable
USART2_IRQ_BIT = 1 << (38 - 32)
BOOT_SETTLE_S = 0.5

ESTACK = 0x20020000              # firmware/startup/STM32F446RE.ld
STACK_WINDOW_WORDS = 1024
STACK_WINDOW = ESTACK - 4 * STACK_WINDOW_WORDS
STACK_PATTERN = 0xA5A5A5A5

OPENOCD_TCL_PORT = 6666
RESET_HOLD_MS = 200              # makes the gap that marks the reset in a capture


def read_word_running(address: int, port: int = OPENOCD_TCL_PORT) -> int:
    """One memory word through OpenOCD's TCL server, without halting the CPU."""
    with socket.create_connection(("127.0.0.1", port), timeout=5) as link:
        link.sendall(f"capture {{mdw 0x{address:08x}}}\x1a".encode())
        reply = bytearray()
        while not reply.endswith(b"\x1a"):
            chunk = link.recv(256)
            if not chunk:
                break
            reply += chunk
    match = re.search(rb"0x[0-9a-fA-F]+: ([0-9a-fA-F]{8})", bytes(reply))
    if not match:
        raise NotRun(f"unexpected OpenOCD reply: {bytes(reply)!r}")
    return int(match.group(1), 16)


def first_pulse_after_gap(bits, samplerate: float, min_gap_s: float = 0.1,
                          min_pulse_s: float = 100e-6) -> float | None:
    """Width in us of the first pulse after a quiet stretch of min_gap_s.

    Pulses shorter than min_pulse_s are ignored: PA6 floats during reset.
    """
    edges = np.diff(np.asarray(bits, dtype=np.int8))
    rising = np.flatnonzero(edges == 1) + 1
    falling = np.flatnonzero(edges == -1) + 1
    previous_end = None
    for start in rising:
        later = falling[falling > start]
        if not len(later):
            break
        end = later[0]
        if (end - start) / samplerate < min_pulse_s:
            continue
        if previous_end is not None and (start - previous_end) / samplerate >= min_gap_s:
            return float((end - start) / samplerate * 1e6)
        previous_end = end
    return None


def _default_capture(rate, duration, save_as=None):
    from tools.hwtest.capture import capture_digital
    return capture_digital(rate, duration, save_as=save_as)


def _default_describe(elf):
    from run_servo_angle_tests import environment
    return environment(elf, "FX2 / fx2lafw, D0 = PA6")


class BoardBench:
    simulated = False

    def __init__(self, elf, serial_port, gdb_port, outdir, flash=False, manual=False, *,
                 run_gdb=gdb.run_gdb, transport=None, openocd=None, capture=_default_capture,
                 read_word=read_word_running, build=build_firmware, describe=_default_describe,
                 answer=input, sleep=time.sleep, clock=time.monotonic):
        self.elf, self.serial_port, self.port = Path(elf), serial_port, gdb_port
        self.outdir, self.flash, self.manual = Path(outdir), flash, manual
        self._run_gdb, self._capture, self._read_word = run_gdb, capture, read_word
        self._build, self._describe, self._answer = build, describe, answer
        self._sleep, self._clock = sleep, clock
        self._openocd = openocd
        self.transport = transport
        self.client = HostClient(transport)
        self.environment: dict = {}
        self.captures = 0

    # ---- session ------------------------------------------------------------------------------
    def __enter__(self):
        if self.flash:
            self._build(ROOT, self.outdir / "build.log")
        if not self.elf.exists():
            raise NotRun(f"ELF not found: {self.elf} (run make)")
        if self._openocd is None:
            self._openocd = gdb.OpenOcd(self.port, start_if_missing=True,
                                        log_path=self.outdir / "openocd.log")
        try:
            self._openocd.__enter__()
            self._check_image()
            if self.transport is None:
                from tools.hostproto.transport import SerialTransport
                self.transport = self.client.transport = SerialTransport(self.serial_port)
            self.environment = {**self._describe(self.elf),
                                "image_check": "flash identical to ELF (gdb compare-sections)"}
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *exc):
        if self.transport is not None:
            self.transport.close()
        if self._openocd is not None:
            self._openocd.__exit__(None, None, None)

    def gdb(self, *commands):
        return self._run_gdb(self.elf, list(commands), self.port)

    def _check_image(self):
        if self.flash:
            result = self.gdb(*flash_commands(), "monitor reset run")
        else:
            result = self.gdb("compare-sections")
        if not flash_verified(result.stdout):
            raise NotRun("the image on the board differs from the ELF (flash it, or use --flash)")

    # ---- used by the test cases ---------------------------------------------------------------
    def reset(self):
        self.gdb("monitor reset run")
        self._sleep(BOOT_SETTLE_S)
        self.transport.reset_input()
        self.client.needs_recovery = False

    def mask_uart_irq(self, masked: bool):
        register = NVIC_ICER1 if masked else NVIC_ISER1
        self.gdb(f"set variable *(volatile unsigned int *)0x{register:08x} = {USART2_IRQ_BIT:#x}")

    def measure_ticks(self, duration_s: float) -> tuple[int, float]:
        result = self.gdb("printf \"@@ms_address=%u\\n\", &'systick.c'::milliseconds")
        address = result.values.get("ms_address")
        if address is None:
            raise NotRun("address of the millisecond counter not found")
        first, started = self._read_word(address), self._clock()
        self._sleep(duration_s)
        second, stopped = self._read_word(address), self._clock()
        return (second - first) & 0xFFFFFFFF, stopped - started

    def fill_stack(self):
        # At reset halt the stack is empty, so the whole window is free to overwrite.
        self.gdb("monitor reset halt",
                 f"monitor mww 0x{STACK_WINDOW:08x} 0x{STACK_PATTERN:08x} {STACK_WINDOW_WORDS}",
                 "monitor resume")
        self._sleep(BOOT_SETTLE_S)
        self.transport.reset_input()
        self.client.needs_recovery = False

    def stack_used(self) -> int:
        result = self.gdb(f"monitor mdw 0x{STACK_WINDOW:08x} {STACK_WINDOW_WORDS}")
        words = {}
        for line in (result.stdout + "\n" + result.stderr).splitlines():
            match = re.match(r"(0x[0-9a-fA-F]{8}):((?: [0-9a-fA-F]{8})+)", line.strip())
            if match:
                base = int(match.group(1), 16)
                for i, word in enumerate(match.group(2).split()):
                    words[base + 4 * i] = int(word, 16)
        window = range(STACK_WINDOW, ESTACK, 4)
        if any(address not in words for address in window):
            raise NotRun("the stack window could not be read completely")
        for address in window:
            if words[address] != STACK_PATTERN:
                return ESTACK - address
        return 0

    def require_analyzer(self):
        pass                     # chosen with --equipment; a missing device fails the capture

    def require_operator(self):
        if not self.manual:
            raise NotRun("needs an operator: run with --manual")

    def ask(self, question: str) -> bool:
        self.require_operator()
        reply = self._answer(f"{question} [y/n] ").strip().lower()
        if reply not in ("y", "n"):
            raise NotRun("no y/n answer from the operator")
        return reply == "y"

    def _next_capture_path(self) -> Path:
        self.captures += 1
        return self.outdir / f"capture_{self.captures:02d}.sr"

    def capture_pulse_us(self, expected_us: float) -> tuple[float, float]:
        self._sleep(0.1)         # CCR1 is preloaded: it takes effect at the next 20 ms period
        capture = self._capture(4_000_000, 0.15, save_as=self._next_capture_path())
        measured = pwm.measure_pwm(capture, channel=0)
        if measured.n_cycles < 4:
            raise NotRun(f"no usable PWM on D0 ({measured.state}): check the analyzer wiring")
        tolerance = pwm.tolerance_budget(50.0, expected_us, capture.samplerate)["pulse_us"]
        return measured.high_us, tolerance

    def capture_first_pulse_us(self, expected_us: float) -> tuple[float, float]:
        path = self._next_capture_path()
        outcome: dict = {}

        def capture():
            try:
                outcome["capture"] = self._capture(1_000_000, 5.0, save_as=path)
            except Exception as exc:                      # noqa: BLE001 - reraised below
                outcome["error"] = exc

        thread = threading.Thread(target=capture)
        thread.start()
        self._sleep(0.3)
        try:
            self.gdb("monitor reset halt", f"monitor sleep {RESET_HOLD_MS}", "monitor resume")
        finally:
            thread.join()
        if "error" in outcome:
            raise NotRun(f"capture failed: {outcome['error']}")
        result = outcome["capture"]
        pulse = first_pulse_after_gap(result.channel(0), result.samplerate)
        if pulse is None:
            raise NotRun("the reset was not visible in the capture")
        tolerance = pwm.tolerance_budget(50.0, expected_us, result.samplerate)["pulse_us"]
        return pulse, tolerance
