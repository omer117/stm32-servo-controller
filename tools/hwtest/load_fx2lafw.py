"""Load the fx2lafw firmware into the logic analyzer, as PulseView does when it opens the device.

The FX2 keeps this firmware in RAM, so it is lost whenever the analyzer is unplugged. The file comes
with PulseView. Usage:  python -m tools.hwtest.load_fx2lafw
"""
from __future__ import annotations

import ctypes as C
import sys
from pathlib import Path

from .fx2lafw import CaptureError, _load_libusb

FIRMWARE = Path(r"C:\Program Files\sigrok\PulseView\share\sigrok-firmware\fx2lafw-saleae-logic.fw")
VID, PID = 0x0925, 0x3881
REQUEST_RAM = 0xA0                 # FX2 boot loader: read/write internal RAM
CPUCS = 0xE600                     # bit 0 = 1 holds the 8051 in reset
CHUNK = 4096


def load(path: Path = FIRMWARE) -> None:
    image = path.read_bytes()
    if not 0 < len(image) <= 0x4000:
        raise CaptureError(f"unexpected firmware size: {len(image)} bytes")
    usb = _load_libusb()
    usb.libusb_open_device_with_vid_pid.restype = C.c_void_p
    usb.libusb_open_device_with_vid_pid.argtypes = [C.c_void_p, C.c_uint16, C.c_uint16]
    usb.libusb_control_transfer.argtypes = [C.c_void_p, C.c_uint8, C.c_uint8, C.c_uint16,
                                            C.c_uint16, C.c_char_p, C.c_uint16, C.c_uint]
    usb.libusb_claim_interface.argtypes = [C.c_void_p, C.c_int]
    usb.libusb_close.argtypes = [C.c_void_p]
    usb.libusb_exit.argtypes = [C.c_void_p]
    ctx = C.c_void_p()
    if usb.libusb_init(C.byref(ctx)) != 0:
        raise CaptureError("libusb_init failed")
    handle = usb.libusb_open_device_with_vid_pid(ctx, VID, PID)
    try:
        if not handle:
            raise CaptureError(f"analyzer {VID:04x}:{PID:04x} not found or in use")
        if usb.libusb_claim_interface(handle, 0) != 0:
            raise CaptureError("cannot claim the analyzer; close PulseView")

        def write(address: int, data: bytes) -> None:
            rc = usb.libusb_control_transfer(handle, 0x40, REQUEST_RAM, address, 0, data, len(data), 1000)
            if rc != len(data):
                raise CaptureError(f"RAM write at 0x{address:04x} failed (rc={rc})")

        write(CPUCS, b"\x01")
        for offset in range(0, len(image), CHUNK):
            write(offset, image[offset:offset + CHUNK])
        write(CPUCS, b"\x00")      # start it; the device then re-enumerates
    finally:
        if handle:
            usb.libusb_close(handle)
        usb.libusb_exit(ctx)


if __name__ == "__main__":
    try:
        load()
    except (CaptureError, OSError) as exc:
        sys.exit(f"error: {exc}")
    print("fx2lafw firmware loaded; the analyzer re-enumerates within a few seconds")
