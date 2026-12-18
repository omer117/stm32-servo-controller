"""Capture front-end: choose a backend and always return a :class:`Capture`.

Backends
--------
``fx2lafw``   native libusb driver (tools/hwtest/fx2lafw.py). Verified on hardware.
``sigrok-cli`` shells out to sigrok-cli if it is on PATH. NOT verified: sigrok-cli is not
              installed on the development PC, so this path has never been run.
``auto``      sigrok-cli if present, else fx2lafw.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from . import fx2lafw
from .sr_format import Capture, read_sr, write_sr


def capture_digital(samplerate: int, duration_s: float, backend: str = "fx2lafw",
                    save_as: Path | None = None) -> Capture:
    n = int(round(samplerate * duration_s))
    if backend == "auto":
        backend = "sigrok-cli" if shutil.which("sigrok-cli") else "fx2lafw"
    if backend == "fx2lafw":
        # The first start after the analyzer was used by another program can stall; retry once.
        for attempt in (1, 2):
            try:
                cap = fx2lafw.capture(samplerate, n)
                cap.meta["attempts"] = attempt
                break
            except fx2lafw.CaptureError:
                if attempt == 2:
                    raise
    elif backend == "sigrok-cli":
        exe = shutil.which("sigrok-cli")
        if not exe:
            raise fx2lafw.CaptureError("sigrok-cli not found on PATH")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "cap.sr"
            cmd = [exe, "-d", "fx2lafw", "--config", f"samplerate={samplerate}",
                   "--samples", str(n), "-o", str(out)]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            if res.returncode != 0:
                raise fx2lafw.CaptureError(f"sigrok-cli failed: {res.stderr.strip()}")
            cap = read_sr(out)
            cap.meta["driver"] = "sigrok-cli"
    else:
        raise ValueError(f"unknown backend {backend!r}")
    if save_as is not None:
        write_sr(save_as, cap)
    return cap
