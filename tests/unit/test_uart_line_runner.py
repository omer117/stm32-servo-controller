"""Decoding and verdict logic of run_uart_line_tests.py, without a board."""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "hardware"))

import run_uart_line_tests as line                                   # noqa: E402
from protocol_cases import Checks                                    # noqa: E402
from tools.hostproto import frames                                   # noqa: E402
from tools.hostproto.client import Response, DeviceStatus            # noqa: E402
from tools.hwtest.sr_format import Capture                           # noqa: E402
from tools.hwtest.target import NotRun                               # noqa: E402
from tools.hwtest.uart import synth_uart                             # noqa: E402


def capture_with_low(low_us, rate=1_000_000):
    bits = np.ones(2000, dtype=np.uint8)
    bits[500:500 + int(low_us * rate / 1e6)] = 0
    return Capture((bits << line.D_RX).astype(np.uint8), rate)


def test_wire_text_returns_the_bytes_sent():
    data = frames.encode(frames.CMD_SET_ANGLE, b"\x5a")
    assert line.wire_text(synth_uart(data, line.BAUD, 4_000_000, line.D_TX), line.D_TX) == data.hex(" ")


def test_a_slow_zero_byte_is_a_framing_error():
    capture = capture_with_low(156)
    assert line.wire_text(capture, line.D_RX).startswith("??")
    assert line.first_low_us(capture, line.D_RX) == 156


def test_no_low_level_gives_none():
    assert line.first_low_us(capture_with_low(0), line.D_RX) is None


def test_capture_failure_is_not_run():
    def fail(*args, **kwargs):
        raise OSError("lost transfers")
    bench = SimpleNamespace(_next_capture_path=lambda: None, _capture=fail)
    with pytest.raises(NotRun, match="lost transfers"):
        line.record(bench, 0.1, lambda: None)


class Device:
    """Answers like the firmware; stale_angle breaks GET_ANGLE."""

    def __init__(self, stale_angle=False):
        self.angle, self.stale = 135, stale_angle

    def request(self, command, payload=b""):
        status, data = 0, b""
        if command == frames.CMD_SET_ANGLE:
            status = 0 if payload[0] <= 180 else 3
            self.angle = payload[0] if status == 0 else self.angle
        elif command == frames.CMD_GET_ANGLE:
            data = bytes([1 if self.stale else self.angle])
        elif command == frames.CMD_SET_LIMITS:
            status = 3
        return Response(status, data, b"", 0.001)

    def get_angle(self):
        return self.angle

    def set_angle(self, angle):
        return self.request(frames.CMD_SET_ANGLE, bytes([angle])).status

    def get_status(self):
        return DeviceStatus(0, 180, 0, 0)


@pytest.mark.parametrize("stale", [False, True])
def test_soak_verdict(stale):
    checks = Checks()
    line.soak(SimpleNamespace(client=Device(stale), reset=lambda: None), checks, duration_s=0.2)
    assert all(c[3] for c in checks) is not stale
