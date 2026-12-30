"""Serial port transport for HostClient (pyserial)."""
from __future__ import annotations

import time

BAUD_RATE = 115200
POLL_S = 0.001


class SerialTransport:
    def __init__(self, port: str | None = None, serial_object=None):
        if serial_object is None:
            import serial                                    # only needed with real hardware
            serial_object = serial.Serial(port, BAUD_RATE, timeout=0, write_timeout=2)
        self.serial = serial_object

    def write(self, data: bytes) -> None:
        self.serial.write(data)
        self.serial.flush()

    def read(self, timeout_s: float) -> bytes:
        # Poll in_waiting and never touch serial.timeout: pyserial reconfigures the port on each
        # assignment, and the ST-LINK virtual COM port then loses the bytes in flight.
        end = time.monotonic() + timeout_s
        while True:
            waiting = self.serial.in_waiting
            if waiting:
                return self.serial.read(waiting)
            if time.monotonic() >= end:
                return b""
            time.sleep(POLL_S)

    def reset_input(self) -> None:
        self.serial.reset_input_buffer()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)

    def now(self) -> float:
        return time.monotonic()

    def close(self) -> None:
        self.serial.close()
