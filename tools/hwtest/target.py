"""Build and flash helpers shared by the hardware test runners."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from . import gdb


class NotRun(RuntimeError):
    """An infrastructure problem: the measurement could not be made."""


def build_firmware(root: Path, log_path: Path) -> None:
    """Clean rebuild with the project makefile (make and the ARM compiler live in MSYS2)."""
    msys_usr_bin = gdb.MSYS_BIN.parents[1] / "usr" / "bin"
    os.environ["PATH"] = os.pathsep.join([os.environ["PATH"], str(gdb.MSYS_BIN), str(msys_usr_bin)])
    make = shutil.which("make")
    if make is None:
        raise NotRun("make not found")

    # -B rebuilds everything: the makefile does not track headers, so a plain "make"
    # could leave stale object files after a header change.
    result = subprocess.run([make, "-B", "all"], cwd=root, capture_output=True, text=True, timeout=120)
    log_path.write_text(result.stdout + result.stderr, encoding="utf-8")
    if result.returncode != 0:
        raise NotRun(f"build failed, see {log_path.name}")


def flash_commands() -> list[str]:
    """gdb commands that flash the ELF and prove the flash really holds it."""
    return ["monitor reset halt", "load", "compare-sections"]


def flash_verified(gdb_stdout: str) -> bool:
    return "MIS-MATCHED" not in gdb_stdout and ": matched" in gdb_stdout
