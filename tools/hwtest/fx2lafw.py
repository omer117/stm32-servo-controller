"""Native capture from a sigrok-``fx2lafw`` logic analyzer (Cypress FX2 / Saleae-Logic clones).

Why this exists: ``sigrok-cli`` is not installed on the dev PC (PulseView ships without
it). The fx2lafw protocol is tiny, so it is driven directly through ``libusb-1.0`` with
ctypes - no extra Python packages and no downloads.

Protocol (from sigrok libsigrok ``hardware/fx2lafw``):
  * vendor request 0xB0 (IN)  : firmware version, 2 bytes
  * vendor request 0xB1 (OUT) : start, payload = [flags, delay_hi, delay_lo]
        flags bit6 = 1 -> 48 MHz base clock, 0 -> 30 MHz;  bit5 = 1 -> 16-bit samples
        delay = base_clock / samplerate - 1
  * samples stream on bulk IN endpoint 0x82, one byte per sample, bit n == channel Dn.

The analyzer must already run the fx2lafw firmware (it enumerates as "fx2lafw"; opening
it once in PulseView loads it). The WinUSB driver must be bound (Zadig) - already the
case when PulseView works.
"""
from __future__ import annotations

import ctypes as C
import os
import sys
import time

import numpy as np

from .sr_format import Capture

KNOWN_DEVICES = [(0x0925, 0x3881), (0x1D50, 0x608C)]   # Saleae Logic clone, sigrok fx2-8ch
EP_IN = 0x82
CMD_GET_FW_VERSION = 0xB0
CMD_START = 0xB1
SUPPORTED_RATES = [20_000, 25_000, 50_000, 100_000, 200_000, 250_000, 500_000, 1_000_000,
                   2_000_000, 3_000_000, 4_000_000, 6_000_000, 8_000_000, 12_000_000,
                   16_000_000, 24_000_000]

_LIBUSB_CANDIDATES = [
    os.environ.get("LIBUSB_DLL", ""),
    r"C:\msys64\ucrt64\bin\libusb-1.0.dll",
    r"C:\Program Files\sigrok\PulseView\libusb-1.0.dll",
    "libusb-1.0.dll",
]


class CaptureError(RuntimeError):
    pass


class _Transfer(C.Structure):          # mirrors struct libusb_transfer (LP64/LLP64 natural alignment)
    _fields_ = [("dev_handle", C.c_void_p), ("flags", C.c_uint8), ("endpoint", C.c_ubyte),
                ("type", C.c_ubyte), ("timeout", C.c_uint), ("status", C.c_int),
                ("length", C.c_int), ("actual_length", C.c_int), ("callback", C.c_void_p),
                ("user_data", C.c_void_p), ("buffer", C.c_void_p), ("num_iso_packets", C.c_int)]


_CB = C.CFUNCTYPE(None, C.POINTER(_Transfer))


class _Timeval(C.Structure):
    _fields_ = [("tv_sec", C.c_long), ("tv_usec", C.c_long)]


def _load_libusb():
    errors = []
    for cand in _LIBUSB_CANDIDATES:
        if not cand:
            continue
        try:
            if os.path.isabs(cand) and hasattr(os, "add_dll_directory"):
                os.add_dll_directory(os.path.dirname(cand))
            return C.CDLL(cand)
        except OSError as exc:
            errors.append(f"{cand}: {exc}")
    raise CaptureError("libusb-1.0.dll not found (set LIBUSB_DLL). Tried:\n  " + "\n  ".join(errors))


def start_params(samplerate: int) -> tuple[int, int]:
    """(flags, delay) exactly as libsigrok computes them for 8-bit sampling."""
    if samplerate not in SUPPORTED_RATES:
        raise CaptureError(f"unsupported samplerate {samplerate}; use one of {SUPPORTED_RATES}")
    flags, delay = 0, 0
    if 48_000_000 % samplerate == 0:
        flags |= 1 << 6
        delay = 48_000_000 // samplerate - 1
        if delay > 6 * 256:
            delay = 0
    if delay == 0 and 30_000_000 % samplerate == 0:
        flags = 0
        delay = 30_000_000 // samplerate - 1
    return flags, delay


def capture(samplerate: int, n_samples: int, *, vid_pid=None, timeout_s: float = 10.0,
            transfer_size: int = 32768, n_transfers: int = 8) -> Capture:
    """Acquire ``n_samples`` 8-bit samples and return them as a :class:`Capture`."""
    flags, delay = start_params(samplerate)
    usb = _load_libusb()
    usb.libusb_alloc_transfer.restype = C.POINTER(_Transfer)
    usb.libusb_open_device_with_vid_pid.restype = C.c_void_p
    usb.libusb_open_device_with_vid_pid.argtypes = [C.c_void_p, C.c_uint16, C.c_uint16]
    usb.libusb_control_transfer.argtypes = [C.c_void_p, C.c_uint8, C.c_uint8, C.c_uint16,
                                            C.c_uint16, C.c_char_p, C.c_uint16, C.c_uint]
    usb.libusb_claim_interface.argtypes = [C.c_void_p, C.c_int]
    usb.libusb_release_interface.argtypes = [C.c_void_p, C.c_int]
    usb.libusb_close.argtypes = [C.c_void_p]
    usb.libusb_submit_transfer.argtypes = [C.POINTER(_Transfer)]
    usb.libusb_cancel_transfer.argtypes = [C.POINTER(_Transfer)]
    usb.libusb_free_transfer.argtypes = [C.POINTER(_Transfer)]
    usb.libusb_handle_events_timeout_completed.argtypes = [C.c_void_p, C.POINTER(_Timeval), C.c_void_p]

    ctx = C.c_void_p()
    if usb.libusb_init(C.byref(ctx)) != 0:
        raise CaptureError("libusb_init failed")
    handle = None
    claimed = False
    transfers: list = []
    try:
        for vid, pid in ([vid_pid] if vid_pid else KNOWN_DEVICES):
            handle = usb.libusb_open_device_with_vid_pid(ctx, vid, pid)
            if handle:
                break
        if not handle:
            raise CaptureError("analyzer not found/openable (VID:PID %s). Check USB, the WinUSB driver "
                               "and that fx2lafw firmware is loaded; close PulseView if it holds the device."
                               % ", ".join(f"{v:04x}:{p:04x}" for v, p in KNOWN_DEVICES))
        rc = usb.libusb_claim_interface(handle, 0)
        if rc != 0:
            raise CaptureError(f"cannot claim USB interface (libusb error {rc}). "
                               "Another program (PulseView?) is probably using the analyzer.")
        claimed = True

        ver = C.create_string_buffer(2)
        rc = usb.libusb_control_transfer(handle, 0xC0, CMD_GET_FW_VERSION, 0, 0, ver, 2, 1000)
        if rc != 2:
            raise CaptureError(f"fx2lafw version query failed (rc={rc}); is the fx2lafw firmware loaded?")
        fw_version = (ver.raw[0], ver.raw[1])

        chunks: list[bytes] = []
        state = {"total": 0, "bad": 0, "pending": 0}

        def on_done(tp):
            t = tp.contents
            state["pending"] -= 1
            if t.status in (0, 2) and t.actual_length > 0:          # completed / timed out with data
                chunks.append(C.string_at(t.buffer, t.actual_length))
                state["total"] += t.actual_length
            elif t.status == 3:                                      # cancelled
                return
            else:
                state["bad"] += 1
            more_needed = state["total"] + state["pending"] * transfer_size < n_samples
            if more_needed and state["bad"] < 8 and not state.get("stop"):
                if usb.libusb_submit_transfer(tp) == 0:
                    state["pending"] += 1

        cb = _CB(on_done)
        buffers = []
        for _ in range(n_transfers):
            t = usb.libusb_alloc_transfer(0)
            buf = C.create_string_buffer(transfer_size)
            buffers.append(buf)
            tr = t.contents
            tr.dev_handle, tr.endpoint, tr.type = handle, EP_IN, 2   # BULK
            tr.timeout, tr.length, tr.buffer = 2000, transfer_size, C.addressof(buf)
            tr.callback = C.cast(cb, C.c_void_p).value
            transfers.append(t)
            if usb.libusb_submit_transfer(t) != 0:
                raise CaptureError("libusb_submit_transfer failed")
            state["pending"] += 1

        cmd = bytes([flags, (delay >> 8) & 0xFF, delay & 0xFF])
        rc = usb.libusb_control_transfer(handle, 0x40, CMD_START, 0, 0, cmd, 3, 1000)
        if rc != 3:
            raise CaptureError(f"start command failed (rc={rc})")

        tv = _Timeval(0, 50_000)
        deadline = time.monotonic() + timeout_s
        while state["total"] < n_samples and state["bad"] < 8:
            if time.monotonic() > deadline:
                raise CaptureError(f"acquisition timeout: got {state['total']}/{n_samples} samples")
            usb.libusb_handle_events_timeout_completed(ctx, C.byref(tv), None)

        # stop: cancel what is still queued and let the callbacks drain
        state["stop"] = True
        for t in transfers:
            usb.libusb_cancel_transfer(t)
        tv = _Timeval(0, 20_000)
        for _ in range(100):
            if state["pending"] <= 0:
                break
            usb.libusb_handle_events_timeout_completed(ctx, C.byref(tv), None)

        if state["total"] < n_samples:
            raise CaptureError(f"short acquisition: {state['total']}/{n_samples} samples, "
                               f"{state['bad']} failed transfers")
        data = np.frombuffer(b"".join(chunks), dtype=np.uint8)[:n_samples].copy()
        meta = {"driver": "fx2lafw-native", "fw_version": f"{fw_version[0]}.{fw_version[1]}",
                "flags": flags, "delay": delay, "failed_transfers": state["bad"]}
        return Capture(data, float(samplerate), meta=meta)
    finally:
        for t in transfers:
            try:
                usb.libusb_free_transfer(t)
            except Exception:
                pass
        if handle:
            if claimed:
                usb.libusb_release_interface(handle, 0)
            usb.libusb_close(handle)
        usb.libusb_exit(ctx)
