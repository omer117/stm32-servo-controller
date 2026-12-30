"""Host protocol tool: framing and Stop-and-Wait client. No hardware, no firmware build."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.hostproto.transport import SerialTransport            # noqa: E402
from tools.hostproto import cli, frames                                     # noqa: E402
from tools.hostproto.client import (BadResponse, HostClient,                # noqa: E402
                                    RecoveryRequired, ResponseTimeout)


def h(text):
    return bytes.fromhex(text)


# The 14 example frames of section 7 of the specification.
SPEC = [
    (0x03, "", "AA 55 00 03 6C 2D"),
    (0x83, "00", "AA 55 01 83 00 67 B5"),
    (0x01, "5A", "AA 55 01 01 5A 22 33"),
    (0x81, "00", "AA 55 01 81 00 05 D3"),
    (0x01, "C8", "AA 55 01 01 C8 D9 90"),
    (0x81, "03", "AA 55 01 81 03 66 E3"),
    (0x02, "", "AA 55 00 02 4D 3D"),
    (0x82, "00 5A", "AA 55 02 82 00 5A 2D C7"),
    (0x04, "", "AA 55 00 04 8B 5D"),
    (0x84, "00 00 B4 05 00 00 00 01 00 00 00", "AA 55 0B 84 00 00 B4 05 00 00 00 01 00 00 00 D3 A2"),
    (0x05, "1E 96", "AA 55 02 05 1E 96 5B 41"),
    (0x85, "00", "AA 55 01 85 00 C1 1F"),
    (0x10, "", "AA 55 00 10 3E 0F"),
    (0x90, "01", "AA 55 01 90 01 66 F3"),
]


@pytest.mark.parametrize("command,payload,wire", SPEC)
def test_specification_frames(command, payload, wire):
    assert frames.encode(command, h(payload)) == h(wire)
    assert frames.Decoder().feed(h(wire)) == [frames.Frame(command, h(payload))]


def test_encode_rejects_long_payload():
    with pytest.raises(ValueError):
        frames.encode(0x01, bytes(33))


def test_decoder_skips_noise_split_input_and_bad_crc():
    decoder = frames.Decoder()
    good = frames.encode(0x83, b"\x00")
    bad = good[:-1] + bytes([good[-1] ^ 1])
    stream = b"\x00\xaa\x12" + bad + b"\xaa" + good
    out = []
    for byte in stream:
        out += decoder.feed(bytes([byte]))
    assert out == [frames.Frame(0x83, b"\x00")]
    assert decoder.bad_crc == 1


class FakeTransport:
    """Scripted device: replies[i] is queued when the i-th write happens."""

    def __init__(self, replies=()):
        self.replies = list(replies)
        self.writes = []
        self.pending = []          # (ready_at, bytes)
        self.clock = 0.0

    def write(self, data):
        self.writes.append(bytes(data))
        if self.replies:
            delay, reply = self.replies.pop(0)
            if reply:
                self.pending.append((self.clock + delay, reply))

    def read(self, timeout_s):
        deadline = self.clock + timeout_s
        due = [p for p in self.pending if p[0] <= deadline]
        if not due:
            self.clock = deadline
            return b""
        first = min(due, key=lambda p: p[0])
        self.pending.remove(first)
        self.clock = max(self.clock, first[0])
        return first[1]

    def reset_input(self):
        self.pending = [p for p in self.pending if p[0] > self.clock]

    def sleep(self, seconds):
        self.clock += seconds

    def now(self):
        return self.clock


def reply(command, payload, delay=0.002):
    return (delay, frames.encode(command | 0x80, payload))


def test_commands_and_decoding():
    t = FakeTransport([
        reply(0x03, b"\x00"),
        reply(0x01, b"\x00"),
        reply(0x02, b"\x00\x5a"),
        reply(0x04, h("00 1E 96 05 01 00 00 02 00 00 00")),
        reply(0x05, b"\x04"),
    ])
    client = HostClient(t)
    assert client.ping() == frames.STATUS_OK
    assert client.set_angle(90) == frames.STATUS_OK
    assert client.get_angle() == 90
    status = client.get_status()
    assert (status.min_angle, status.max_angle) == (30, 150)
    assert (status.dropped_bytes, status.uart_errors) == (0x105, 2)
    assert client.set_limits(0, 10) == frames.STATUS_INVALID_STATE
    assert t.writes[1] == h("AA 55 01 01 5A 22 33")


def test_timeout_is_not_retransmitted_and_blocks_further_requests():
    t = FakeTransport()
    client = HostClient(t)
    with pytest.raises(ResponseTimeout):
        client.ping()
    assert t.clock == pytest.approx(0.2)
    assert len(t.writes) == 1
    with pytest.raises(RecoveryRequired):
        client.ping()
    assert len(t.writes) == 1


def test_recovery_discards_a_late_response_then_requires_a_ping():
    t = FakeTransport([reply(0x02, b"\x00\x5a", delay=0.3),   # arrives after the timeout
                       reply(0x03, b"\x00")])
    client = HostClient(t)
    with pytest.raises(ResponseTimeout):
        client.get_angle()
    client.recover()
    assert t.writes[1] == frames.encode(0x03)
    assert not client.needs_recovery


def test_failed_recovery_keeps_the_client_blocked():
    client = HostClient(FakeTransport())
    with pytest.raises(ResponseTimeout):
        client.ping()
    with pytest.raises(ResponseTimeout):
        client.recover()
    with pytest.raises(RecoveryRequired):
        client.ping()


@pytest.mark.parametrize("bad", [
    frames.encode(0x82, b"\x00"),            # wrong response ID
    frames.encode(0x83, b"\x00\x00"),        # wrong length for success
    frames.encode(0x83, b"\x03\x00"),        # error status with data
])
def test_unexpected_responses_require_recovery(bad):
    client = HostClient(FakeTransport([(0.001, bad)]))
    with pytest.raises(BadResponse):
        client.ping()
    assert client.needs_recovery


def test_response_split_over_several_reads():
    whole = frames.encode(0x83, b"\x00")
    t = FakeTransport([(0.001, whole[:3])])
    t.pending.append((0.05, whole[3:]))
    assert HostClient(t).ping() == frames.STATUS_OK


@pytest.mark.parametrize("argv,replies,code", [
    (["ping"], [reply(0x03, b"\x00")], 0),
    (["set-angle", "200"], [reply(0x01, b"\x03")], 1),
    (["get-angle"], [], 2),
])
def test_cli_exit_codes(argv, replies, code, capsys):
    assert cli.run(argv, transport=FakeTransport(replies)) == code
    assert capsys.readouterr().out


def test_cli_rejects_out_of_byte_range():
    with pytest.raises(SystemExit):
        cli.run(["set-angle", "256"], transport=FakeTransport())


# ---- SerialTransport -----------------------------------------------------------------------------
class VcpLikeSerial:
    """pyserial as seen on the ST-LINK virtual COM port: every assignment to ``timeout`` reconfigures
    the port (SetCommState -> SET_LINE_CODING) and the bytes then in flight are lost."""

    def __init__(self, reply: bytes):
        self._reply, self._pending, self._timeout = reply, b"", 0

    @property
    def timeout(self):
        return self._timeout

    @timeout.setter
    def timeout(self, value):
        self._timeout, self._pending = value, b""

    @property
    def in_waiting(self):
        return len(self._pending)

    def write(self, data):
        self._pending = self._reply

    def flush(self):
        pass

    def read(self, size=1):
        chunk, self._pending = self._pending[:size], self._pending[size:]
        return chunk


def test_serial_transport_does_not_reconfigure_the_port_while_a_reply_is_in_flight():
    reply = bytes.fromhex("aa5501830067b5")
    transport = SerialTransport(serial_object=VcpLikeSerial(reply))
    transport.write(b"request")
    assert transport.read(0.2) == reply


def test_serial_transport_read_returns_empty_after_the_timeout():
    transport = SerialTransport(serial_object=VcpLikeSerial(b""))
    started = transport.now()
    assert transport.read(0.03) == b""
    assert 0.03 <= transport.now() - started < 0.5
