"""Drive the target through GDB (batch mode) over an OpenOCD gdb-server.

One ``run_gdb`` call = one gdb process: connect, run commands, detach. Values printed
with ``printf "@@name=%u\\n", <expr>`` are parsed back into a dict, so any firmware
function can be called and any register read without reflashing.
"""

from __future__ import annotations

import re
import shutil
import socket
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

MSYS_BIN = Path(r"C:\msys64\ucrt64\bin")


class GdbError(RuntimeError):
    pass


def find_tool(name: str) -> str:
    exe = shutil.which(name)
    if exe:
        return exe
    cand = MSYS_BIN / f"{name}.exe"
    if cand.exists():
        return str(cand)
    raise GdbError(f"{name} not found on PATH or in {MSYS_BIN}")


def port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


class OpenOcd:
    """Use the OpenOCD that is already listening, or start (and later stop) our own.

    Only a process started here is ever terminated; a pre-existing OpenOCD is left alone.
    """

    def __init__(
        self,
        port: int = 3333,
        config: str = "board/st_nucleo_f4.cfg",
        start_if_missing: bool = False,
        log_path: Path | None = None,
    ):
        self.port, self.config, self.start_if_missing = port, config, start_if_missing
        self.log_path = log_path
        self.proc: subprocess.Popen | None = None
        self.started_by_us = False

    # אם השרת הופעל אבל האתחול נכשל, הפונקציה זורקת חריגה לפני הכניסה לבלוק with. במקרה כזה פונקציית הניקוי __exit__() לא תופעל אוטומטית, ולכן עלול להישאר תהליך מיותר ברקע.

    def __enter__(self):
        if port_open(self.port):
            return self
        if not self.start_if_missing:
            raise GdbError(
                f"nothing listening on gdb port {self.port}: start OpenOCD "
                f"(openocd -f {self.config}) or pass --start-openocd"
            )
        log = open(self.log_path, "wb") if self.log_path else subprocess.DEVNULL
        self.proc = subprocess.Popen(
            [find_tool("openocd"), "-f", self.config],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        self.started_by_us = True
        for _ in range(50):
            if port_open(self.port):
                return self
            if self.proc.poll() is not None:
                raise GdbError(
                    f"OpenOCD exited early (code {self.proc.returncode}); see log"
                )
            time.sleep(0.2)
        raise GdbError("OpenOCD did not open its gdb port within 10 s")

    def __exit__(self, *exc):
        if self.started_by_us and self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()


@dataclass
class GdbResult:
    stdout: str
    stderr: str
    values: dict[str, int] = field(default_factory=dict)
    texts: dict[str, str] = field(default_factory=dict)


_ERROR_PATTERNS = [
    (
        r"Remote communication error|Target disconnected|Connection refused|Connection timed out|"
        r"Remote connection closed",
        "cannot talk to the gdb-server. If another gdb is already attached to OpenOCD, close it "
        "(OpenOCD accepts one client); otherwise check that OpenOCD is running",
    ),
    (r"Cannot access memory", "target memory access failed"),
    (
        r"No symbol .* in current context",
        "symbol missing from ELF (stale or wrong elf?)",
    ),
    (r"^Error", "gdb command error"),
]


def run_gdb(
    elf: str | Path, commands: list[str], port: int = 3333, timeout: float = 60.0
) -> GdbResult:
    args = [
        find_tool("gdb-multiarch"),
        "-q",
        "-nx",
        "-batch",
        "-ex",
        "set pagination off",
        "-ex",
        "set confirm off",
        "-ex",
        "set width 0",
        "-ex",
        f"target remote localhost:{port}",
    ]
    for c in commands:
        args += ["-ex", c]
    args += ["-ex", "detach", str(elf)]
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise GdbError(f"gdb timed out after {timeout}s") from exc
    out, err = p.stdout, p.stderr
    blob = out + "\n" + err
    for pat, hint in _ERROR_PATTERNS:
        if re.search(pat, blob, re.M):
            raise GdbError(f"{hint}\n--- gdb output ---\n{blob.strip()}")
    res = GdbResult(out, err)
    for m in re.finditer(r"^@@(\w+)=(.*)$", out, re.M):
        key, val = m.group(1), m.group(2).strip()
        res.texts[key] = val
        try:
            res.values[key] = int(val, 0)
        except ValueError:
            pass
    return res


def rd32(name: str, addr: int) -> str:
    """gdb command that prints one 32-bit word as ``@@name=<unsigned>``."""
    return f'printf "@@{name}=%u\\n", *(volatile unsigned int *)0x{addr:08x}'
