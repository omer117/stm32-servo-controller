"""UART decoder for a captured digital channel (idle-high, LSB first).

Reusable for the future UART protocol tests: capture the TX line with the logic
analyzer and compare decoded bytes with what the firmware was supposed to send.
Validated on synthetic signals only (see tests/unit/test_hwtest_lib.py); it has not
been exercised against real STM32 USART output yet.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .sr_format import Capture


@dataclass
class UartByte:
    value: int
    start_sample: int
    framing_ok: bool
    parity_ok: bool | None = None


def decode_uart(cap: Capture, channel: int, baud: int, data_bits: int = 8,
                parity: str = "none", stop_bits: int = 1) -> list[UartByte]:
    """Decode by locating each start-bit falling edge and sampling mid-bit.

    Needs samplerate >= ~8x baud for useful mid-bit sampling.
    """
    if cap.samplerate < 4 * baud:
        raise ValueError("samplerate too low for this baud rate")
    bits = cap.channel(channel)
    spb = cap.samplerate / baud
    out: list[UartByte] = []
    i = 1
    n = len(bits)
    frame_bits = 1 + data_bits + (0 if parity == "none" else 1) + stop_bits
    while i < n:
        if bits[i - 1] == 1 and bits[i] == 0:                 # start-bit edge
            if i + int(frame_bits * spb) > n:
                break
            sample = lambda k: int(bits[int(i + (k + 0.5) * spb)])   # noqa: E731
            if sample(0) != 0:                                # glitch, not a start bit
                i += 1
                continue
            value = sum(sample(1 + b) << b for b in range(data_bits))
            k = 1 + data_bits
            par_ok = None
            if parity != "none":
                ones = bin(value).count("1") + sample(k)
                par_ok = (ones % 2 == 0) if parity == "even" else (ones % 2 == 1)
                k += 1
            stop_ok = all(sample(k + s) == 1 for s in range(stop_bits))
            out.append(UartByte(value, i, stop_ok, par_ok))
            i += int((frame_bits - 0.5) * spb)                # resume near the stop bit
        else:
            i += 1
    return out


def synth_uart(data: bytes, baud: int, samplerate: float, channel: int = 1,
               idle_bits: int = 4, parity: str = "none") -> Capture:
    """Build a synthetic capture carrying ``data`` (for self-tests)."""
    spb = samplerate / baud
    levels: list[int] = [1] * int(idle_bits * spb)
    for byte in data:
        frame = [0] + [(byte >> b) & 1 for b in range(8)]
        if parity != "none":
            ones = bin(byte).count("1")
            frame.append(ones % 2 if parity == "even" else 1 - ones % 2)
        frame.append(1)
        for bit in frame:
            levels += [bit] * int(round(spb))
    levels += [1] * int(idle_bits * spb)
    samples = (np.asarray(levels, dtype=np.uint8) << channel).astype(np.uint8)
    return Capture(samples, samplerate)
