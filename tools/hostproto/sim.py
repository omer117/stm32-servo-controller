"""Build and drive the firmware simulator (tests/hardware/sim/device_sim.c).

SimTransport has the transport interface of HostClient on virtual time, so the
same test code runs against it and against a serial port. Results obtained with
it say nothing about the hardware.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

SOURCES = ["tests/hardware/sim/device_sim.c", "firmware/src/app.c", "firmware/drivers/uart.c",
           "firmware/drivers/systick.c", "firmware/drivers/ring_buffer.c",
           "firmware/drivers/crc16.c", "firmware/drivers/parser.c",
           "firmware/drivers/protocol.c", "firmware/drivers/dispatcher.c"]


def find_compiler() -> str:
    for candidate in (os.environ.get("HOST_CC"), shutil.which("gcc"),
                      r"C:\msys64\ucrt64\bin\gcc.exe"):
        if candidate and (shutil.which(candidate) or Path(candidate).exists()):
            return shutil.which(candidate) or candidate
    raise RuntimeError("no host C compiler found (set HOST_CC)")


def build(root: Path, out_dir: Path) -> Path:
    compiler = find_compiler()
    exe = Path(out_dir) / "device_sim.exe"
    env = dict(os.environ)
    env["PATH"] = os.path.dirname(compiler) + os.pathsep + env["PATH"]
    result = subprocess.run([compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-g",
                             "-I", "firmware/include", *SOURCES, "-o", str(exe)],
                            cwd=root, env=env, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise RuntimeError(f"simulator build failed:\n{result.stderr}")
    return exe


class SimTransport:
    """One process per device; restart() is a controller reset."""

    STEP_US = 1000

    def __init__(self, exe: Path):
        self.exe = Path(exe)
        self.process = None
        self.restart()

    def restart(self) -> None:
        self.close()
        env = dict(os.environ)
        try:
            env["PATH"] = os.path.dirname(find_compiler()) + os.pathsep + env["PATH"]
        except RuntimeError:
            pass
        self.process = subprocess.Popen([str(self.exe)], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, text=True, env=env)
        self.received = bytearray()
        self.time_us = 0
        self.servo_angle = None
        self.servo_calls = 0

    def close(self) -> None:
        if self.process is not None:
            self.process.stdin.close()
            self.process.wait(timeout=5)
            self.process.stdout.close()
            self.process = None

    def command(self, line: str) -> None:
        self.process.stdin.write(line + "\n")
        self.process.stdin.flush()
        while True:
            answer = self.process.stdout.readline()
            if not answer:
                raise RuntimeError("the simulator stopped")
            if answer.startswith("T "):
                self.received += bytes.fromhex(answer[2:].strip())
            elif answer.startswith("OK "):
                time_us, angle, calls = answer[3:].split()
                self.time_us, self.servo_angle, self.servo_calls = int(time_us), int(angle), int(calls)
                return

    def mask_uart_irq(self, masked: bool) -> None:
        self.command(f"M {int(masked)}")

    # ---- transport interface --------------------------------------------------------------------
    def write(self, data: bytes) -> None:
        if data:
            self.command(f"S {bytes(data).hex()}")

    def read(self, timeout_s: float) -> bytes:
        end = self.time_us + max(int(timeout_s * 1e6), 1)
        while not self.received and self.time_us < end:
            self.command(f"W {min(self.STEP_US, end - self.time_us)}")
        data = bytes(self.received)
        self.received.clear()
        return data

    def reset_input(self) -> None:
        self.received.clear()

    def sleep(self, seconds: float) -> None:
        self.command(f"W {int(seconds * 1e6)}")

    def now(self) -> float:
        return self.time_us / 1e6
