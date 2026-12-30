"""Wire format: AA 55 | LENGTH | COMMAND | PAYLOAD | CRC lo | CRC hi.

Written from the specification, not from the firmware source, so that the two
implementations check each other.
"""
from __future__ import annotations

import binascii
from dataclasses import dataclass

HEADER = b"\xaa\x55"
MAX_PAYLOAD = 32
RESPONSE_BIT = 0x80

CMD_SET_ANGLE = 0x01
CMD_GET_ANGLE = 0x02
CMD_PING = 0x03
CMD_GET_STATUS = 0x04
CMD_SET_LIMITS = 0x05

STATUS_OK = 0x00
STATUS_UNKNOWN_CMD = 0x01
STATUS_INVALID_LENGTH = 0x02
STATUS_OUT_OF_RANGE = 0x03
STATUS_INVALID_STATE = 0x04
STATUS_NAMES = {0: "OK", 1: "UNKNOWN_CMD", 2: "INVALID_LENGTH", 3: "OUT_OF_RANGE",
                4: "INVALID_STATE"}

# Payload length of a successful response, status byte included (REQ-PROTO-033).
RESPONSE_LENGTH = {CMD_SET_ANGLE: 1, CMD_GET_ANGLE: 2, CMD_PING: 1, CMD_GET_STATUS: 11,
                   CMD_SET_LIMITS: 1}


@dataclass(frozen=True)
class Frame:
    command_id: int
    payload: bytes


def crc16(data: bytes) -> int:
    """CRC-16/CCITT-FALSE."""
    return binascii.crc_hqx(data, 0xFFFF)


def encode(command_id: int, payload: bytes = b"") -> bytes:
    if len(payload) > MAX_PAYLOAD:
        raise ValueError(f"payload of {len(payload)} bytes exceeds {MAX_PAYLOAD}")
    body = bytes([len(payload), command_id]) + bytes(payload)
    return HEADER + body + crc16(body).to_bytes(2, "little")


class Decoder:
    """Extract frames from a byte stream that may arrive in pieces."""

    def __init__(self):
        self.buffer = bytearray()
        self.bad_crc = 0

    def feed(self, data: bytes) -> list[Frame]:
        self.buffer += data
        found = []
        while True:
            start = self.buffer.find(HEADER)
            if start < 0:
                # Keep a trailing 0xAA: it may be the first half of a header.
                del self.buffer[:len(self.buffer) - (1 if self.buffer[-1:] == b"\xaa" else 0)]
                return found
            del self.buffer[:start]
            if len(self.buffer) < 3:
                return found
            length = self.buffer[2]
            if length > MAX_PAYLOAD:
                del self.buffer[:2]
                continue
            size = 6 + length
            if len(self.buffer) < size:
                return found
            body = bytes(self.buffer[2:size - 2])
            if crc16(body) != int.from_bytes(self.buffer[size - 2:size], "little"):
                self.bad_crc += 1
                del self.buffer[:2]
                continue
            found.append(Frame(body[1], body[2:]))
            del self.buffer[:size]
