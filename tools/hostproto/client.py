"""Stop-and-Wait client: one request, one response or a 200 ms timeout.

No retransmission (REQ-PROTO-004). After a timeout or an unexpected response
the client refuses further requests until recover() succeeds (REQ-PROTO-006).

The recovery step is a PROPOSED procedure, open item OQ-08 of the
specification:
  1. read and discard until the line has been quiet for QUIET_S (longer than the
     response timeout, so a late response cannot be taken for the next one, and
     longer than the device's 20 ms inter-byte timeout),
  2. send one PING and require STATUS_OK.
It does not repeat the failed request. Whether that request was executed is
unknown; the caller can ask with GET_ANGLE or GET_STATUS.

A transport has write(bytes), read(timeout_s) -> bytes (returns as soon as any
byte is available), reset_input(), sleep(s) and now() -> seconds.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import frames

RESPONSE_TIMEOUT_S = 0.2
QUIET_S = 0.25
MAX_DRAIN_S = 2.0


class ProtocolError(RuntimeError):
    pass


class ResponseTimeout(ProtocolError):
    pass


class BadResponse(ProtocolError):
    pass


class RecoveryRequired(ProtocolError):
    pass


@dataclass(frozen=True)
class Response:
    status: int
    data: bytes            # payload after the status byte
    raw: bytes             # the frame as received
    latency_s: float       # request written -> response complete, as seen by the host


@dataclass(frozen=True)
class DeviceStatus:
    min_angle: int
    max_angle: int
    dropped_bytes: int
    uart_errors: int


class HostClient:
    def __init__(self, transport, timeout_s: float = RESPONSE_TIMEOUT_S):
        self.transport = transport
        self.timeout_s = timeout_s
        self.needs_recovery = False

    # ---- low level ------------------------------------------------------------------------------
    def collect(self, duration_s: float) -> bytes:
        """Everything that arrives during duration_s."""
        t = self.transport
        end = t.now() + duration_s
        received = bytearray()
        while True:
            left = end - t.now()
            if left <= 0:
                return bytes(received)
            received += t.read(left)

    def drain(self) -> bytes:
        """Discard input until the line is quiet for QUIET_S, at most about MAX_DRAIN_S."""
        t = self.transport
        end = t.now() + MAX_DRAIN_S
        discarded = bytearray()
        while t.now() < end:
            chunk = t.read(QUIET_S)
            if not chunk:
                break
            discarded += chunk
        t.reset_input()
        return bytes(discarded)

    def request(self, command_id: int, payload: bytes = b"") -> Response:
        if self.needs_recovery:
            raise RecoveryRequired("call recover() before the next request")
        return self._exchange(command_id, frames.encode(command_id, payload))

    def request_frame(self, command_id: int, wire: bytes) -> Response:
        """request() with the bytes given, for tests that send a damaged or partial frame."""
        if self.needs_recovery:
            raise RecoveryRequired("call recover() before the next request")
        return self._exchange(command_id, wire)

    def _exchange(self, command_id: int, wire: bytes) -> Response:
        t = self.transport
        t.reset_input()
        sent = t.now()
        t.write(wire)
        decoder = frames.Decoder()
        raw = bytearray()
        while True:
            left = sent + self.timeout_s - t.now()
            chunk = t.read(left) if left > 0 else b""
            if not chunk:
                if left > 0:
                    continue
                self.needs_recovery = True
                raise ResponseTimeout(f"no response to command 0x{command_id:02X} within "
                                      f"{self.timeout_s * 1000:.0f} ms (received {raw.hex(' ') or 'nothing'})")
            raw += chunk
            found = decoder.feed(chunk)
            if found:
                return self._check(command_id, found[0], bytes(raw), t.now() - sent)

    def _check(self, command_id: int, frame: frames.Frame, raw: bytes, latency_s: float) -> Response:
        problem = None
        if frame.command_id != command_id | frames.RESPONSE_BIT:
            problem = f"response ID 0x{frame.command_id:02X}"
        elif not frame.payload:
            problem = "no status byte"
        else:
            expected = (frames.RESPONSE_LENGTH.get(command_id, 1)
                        if frame.payload[0] == frames.STATUS_OK else 1)
            if len(frame.payload) != expected:
                problem = f"payload of {len(frame.payload)} bytes, expected {expected}"
        if problem:
            self.needs_recovery = True
            raise BadResponse(f"command 0x{command_id:02X}: {problem}")
        return Response(frame.payload[0], frame.payload[1:], raw, latency_s)

    def recover(self) -> None:
        self.needs_recovery = True
        self.drain()
        # Raises, and stays blocked, on failure.
        response = self._exchange(frames.CMD_PING, frames.encode(frames.CMD_PING))
        if response.status != frames.STATUS_OK:
            raise BadResponse(f"recovery PING returned status {response.status}")
        self.needs_recovery = False

    # ---- commands -------------------------------------------------------------------------------
    def ping(self) -> int:
        return self.request(frames.CMD_PING).status

    def set_angle(self, angle: int) -> int:
        return self.request(frames.CMD_SET_ANGLE, bytes([angle])).status

    def set_limits(self, low: int, high: int) -> int:
        return self.request(frames.CMD_SET_LIMITS, bytes([low, high])).status

    def get_angle(self) -> int:
        response = self.request(frames.CMD_GET_ANGLE)
        if response.status != frames.STATUS_OK:
            raise BadResponse(f"GET_ANGLE returned status {response.status}")
        return response.data[0]

    def get_status(self) -> DeviceStatus:
        response = self.request(frames.CMD_GET_STATUS)
        if response.status != frames.STATUS_OK:
            raise BadResponse(f"GET_STATUS returned status {response.status}")
        d = response.data
        return DeviceStatus(d[0], d[1], int.from_bytes(d[2:6], "little"),
                            int.from_bytes(d[6:10], "little"))
