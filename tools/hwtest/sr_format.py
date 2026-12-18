"""Minimal reader/writer for sigrok session files (``.sr``, format version 2).

Only digital ("logic") data with unitsize 1 or 2 is supported, which covers
FX2/fx2lafw analyzers in 8- and 16-channel mode.
"""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field

import numpy as np

_UNITS = {"hz": 1.0, "khz": 1e3, "mhz": 1e6, "ghz": 1e9}


def parse_rate(text: str) -> float:
    """'4 MHz' / '500 kHz' / '1000000' -> Hz."""
    m = re.fullmatch(r"\s*([0-9.]+)\s*([A-Za-z]*)\s*", text)
    if not m:
        raise ValueError(f"bad samplerate: {text!r}")
    unit = m.group(2).lower() or "hz"
    return float(m.group(1)) * _UNITS[unit]


def format_rate(hz: float) -> str:
    for name, scale in (("GHz", 1e9), ("MHz", 1e6), ("kHz", 1e3)):
        if hz >= scale and abs(hz / scale - round(hz / scale)) < 1e-9:
            return f"{int(round(hz / scale))} {name}"
    return f"{int(hz)} Hz"


@dataclass
class Capture:
    """Raw logic capture: one byte (or uint16) per sample, bit n == channel Dn."""

    samples: np.ndarray
    samplerate: float
    channel_names: list[str] = field(default_factory=lambda: [f"D{i}" for i in range(8)])
    meta: dict = field(default_factory=dict)

    @property
    def duration_s(self) -> float:
        return len(self.samples) / self.samplerate

    def channel(self, ch: int) -> np.ndarray:
        """Return channel ``ch`` as an int8 array of 0/1."""
        return ((self.samples >> ch) & 1).astype(np.int8)


def write_sr(path, cap: Capture, generator: str = "stm32-servo-controller hwtest") -> None:
    unit = cap.samples.dtype.itemsize
    if unit not in (1, 2):
        raise ValueError("only uint8/uint16 samples supported")
    probes = "".join(f"probe{i + 1}={n}\n" for i, n in enumerate(cap.channel_names))
    meta = (
        "[global]\n"
        f"sigrok version={generator}\n\n"
        "[device 1]\n"
        "capturefile=logic-1\n"
        f"total probes={len(cap.channel_names)}\n"
        f"samplerate={format_rate(cap.samplerate)}\n"
        "total analog=0\n"
        f"{probes}"
        f"unitsize={unit}\n"
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("version", "2")
        z.writestr("metadata", meta)
        z.writestr("logic-1-1", cap.samples.astype(f"<u{unit}").tobytes())


def read_sr(path) -> Capture:
    with zipfile.ZipFile(path) as z:
        meta_txt = z.read("metadata").decode()
        dev = {}
        section = None
        for line in meta_txt.splitlines():
            line = line.strip()
            if line.startswith("[") and line.endswith("]"):
                section = line[1:-1]
            elif "=" in line and section == "device 1":
                k, v = line.split("=", 1)
                dev[k.strip()] = v.strip()
        unit = int(dev.get("unitsize", 1))
        chunks = sorted(
            (n for n in z.namelist() if re.fullmatch(r"logic-1-\d+", n)),
            key=lambda n: int(n.rsplit("-", 1)[1]),
        )
        raw = b"".join(z.read(n) for n in chunks)
    samples = np.frombuffer(raw, dtype=f"<u{unit}").copy()
    names = [dev[k] for k in sorted((k for k in dev if re.fullmatch(r"probe\d+", k)),
                                    key=lambda k: int(k[5:]))]
    return Capture(samples, parse_rate(dev["samplerate"]), names or [f"D{i}" for i in range(8 * unit)], dev)
