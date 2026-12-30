"""tests/hardware/servo_demo.py against the firmware simulator, with a fake PWM measurement."""
import io
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "hardware"))

import servo_demo as sd                                              # noqa: E402
from tools.hostproto import frames, sim                              # noqa: E402
from tools.hostproto.client import HostClient                        # noqa: E402


@pytest.fixture(scope="module")
def simulator(tmp_path_factory):
    try:
        sim.find_compiler()
    except RuntimeError as exc:
        pytest.skip(str(exc))
    return sim.build(ROOT, tmp_path_factory.mktemp("sim"))


class Rig:
    def __init__(self, exe, limits=None, angle=None):
        self.device = sim.SimTransport(exe)
        client = HostClient(self.device)
        if angle is not None:
            assert client.set_angle(angle) == 0
        if limits is not None:
            assert client.set_limits(*limits) == 0
        self.sent = []                       # (command id, payload) of every request
        self.lose = None                     # called with a request; True = the response is lost
        real_write, real_read = self.device.write, self.device.read
        self.swallow = False

        def write(data):
            request = (data[3], bytes(data[4:-2]))
            self.sent.append(request)
            self.swallow = bool(self.lose and self.lose(request))
            real_write(data)

        def read(timeout_s):
            data = real_read(timeout_s)
            return b"" if self.swallow else data

        self.device.write, self.device.read = write, read
        self.pwm_error = lambda name: 0.0
        self.now = 0.0
        self.text = io.StringIO()
        self.demo = sd.Demo(client, sd.Console(False, self.text), self.measure, sleep=self.sleep,
                            clock=lambda: self.now)
        self.demo.read_original()
        self.sent.clear()
        self.demo.commands.clear()

    def sleep(self, seconds):
        self.now += seconds

    def measure(self, name, expected):
        """What the analyzer would see: the pulse of the angle the simulated servo really got."""
        angle = self.device.servo_angle
        error = self.pwm_error(name)
        if error is None:
            return dict(pulse_us=None, tolerance_us=None, freq_hz=None, freq_tolerance_hz=None, pwm="NOT RUN")
        pulse = 1000 + 50 * angle // 9 + error
        return dict(pulse_us=float(pulse), tolerance_us=25.0, freq_hz=49.92, freq_tolerance_hz=0.76,
                    pwm="PASS" if abs(pulse - expected) <= 25 else "FAIL")

    def angles(self):
        return [p[0] for c, p in self.sent if c == frames.CMD_SET_ANGLE]

    def state(self):
        client = HostClient(self.device)
        self.swallow, self.lose = False, None
        s = client.get_status()
        return client.get_angle(), (s.min_angle, s.max_angle)


@pytest.fixture
def rig(simulator):
    rigs = []

    def make(**kwargs):
        rigs.append(Rig(simulator, **kwargs))
        return rigs[-1]
    yield make
    for r in rigs:
        r.device.close()


def test_full_sequence_passes_in_the_specified_order(rig):
    r = rig()
    assert r.demo.run() == "PASS"
    assert r.angles() == [90, 45, 135, 90, 150, 120, 90]
    assert [tuple(p) for c, p in r.sent if c == frames.CMD_SET_LIMITS] == [(60, 120), (0, 180)]
    assert r.sent[0][0] == frames.CMD_PING
    assert r.state() == (90, (0, 180))
    assert "REJECTED (OUT_OF_RANGE)" in r.text.getvalue()


def test_duration_and_pauses_suit_a_recording(rig):
    r = rig()
    r.demo.run()
    assert 60 <= r.now + sd.COUNTDOWN_S <= 90
    assert 6 <= sd.MOVE_S <= 8 and sd.REJECT_S > 5


def test_original_limits_come_back_when_they_are_too_narrow_for_the_sequence(rig):
    r = rig(angle=80, limits=(70, 110))
    assert r.demo.run() == "PASS"
    assert r.state() == (90, (70, 110))


def test_original_limits_that_exclude_90_are_restored_with_the_original_angle(rig):
    r = rig(limits=(100, 180))                       # angle 135 after start-up
    assert r.demo.run() == "PASS"
    assert r.state() == (135, (100, 180))


@pytest.mark.parametrize("executed_angle", [45, 135])
def test_a_lost_response_stops_without_retry_or_further_movement(rig, executed_angle):
    r = rig()
    r.lose = lambda request: request == (frames.CMD_SET_ANGLE, bytes([executed_angle]))
    assert r.demo.run() == "FAIL"
    assert r.angles()[-1] == executed_angle and r.angles().count(executed_angle) == 1
    assert "communication error" in r.demo.stopped


def test_limits_are_restored_after_a_lost_response_but_the_servo_is_left_alone(rig):
    r = rig()
    r.lose = lambda request: request == (frames.CMD_SET_ANGLE, bytes([120]))
    assert r.demo.run() == "FAIL"
    assert r.angles()[-1] == 120
    assert r.state() == (120, (0, 180))
    assert "servo not commanded" in r.demo.cleanup


def test_a_dead_link_is_reported_as_not_restored(rig):
    r = rig()
    dead = []

    def lose(request):
        if request == (frames.CMD_SET_LIMITS, bytes([60, 120])):
            dead.append(True)
        return bool(dead)
    r.lose = lose
    assert r.demo.run() == "FAIL"
    assert "NOT RESTORED" in r.demo.cleanup
    assert r.sent[-1][0] == frames.CMD_PING          # one recovery PING, nothing after it


def test_wrong_pwm_stops_and_parks_the_servo(rig):
    r = rig()
    r.pwm_error = lambda name: 200.0 if "angle45" in name else 0.0
    assert r.demo.run() == "FAIL"
    assert r.angles() == [90, 45, 90]                # 135 was never requested
    assert r.state() == (90, (0, 180))


def test_a_pwm_change_after_the_rejected_request_fails(rig):
    r = rig()
    r.pwm_error = lambda name: 6.0 if name.startswith("step07") else 0.0   # within tolerance, but moved
    assert r.demo.run() == "FAIL"
    assert "PWM unchanged:   NO" in r.text.getvalue()


def test_missing_measurement_is_shown_and_never_replaced(rig):
    r = rig()
    r.pwm_error = lambda name: None
    assert r.demo.run() == "INCOMPLETE (PWM NOT MEASURED)"
    r.demo.summary()
    text = r.text.getvalue()
    assert "Measured pulse:  NOT MEASURED" in text and "PWM unchanged:   NOT MEASURED" in text
    assert "0 / 7 measured" in text


def test_a_device_reset_during_the_demo_is_detected(rig):
    r = rig()
    real = r.measure

    def measure(name, expected):
        result = real(name, expected)
        if "angle120" in name:
            r.device.restart()
        return result
    r.demo.measure_pwm = measure
    assert r.demo.run() == "FAIL"
    assert "GET STATUS" in r.demo.stopped


def test_interrupt_restores_limits_without_moving(rig):
    r = rig()

    def measure(name, expected):
        if "angle120" in name:
            raise KeyboardInterrupt
        return Rig.measure(r, name, expected)
    r.demo.measure_pwm = measure
    assert r.demo.run() == "FAIL"
    assert r.angles()[-1] == 120 and r.state() == (120, (0, 180))


def test_evidence_holds_every_exchange_and_no_personal_path(rig, tmp_path):
    r = rig()
    r.demo.run()
    r.demo.summary()
    sd.save(tmp_path, r.demo, "20260101T000000Z", True, {})
    data = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
    assert len(data["commands"]) == len(r.sent)
    assert all({"time_utc", "request", "response", "latency_ms", "status"} <= set(c) for c in data["commands"])
    for name in ("results.json", "demo.log", "report.md"):
        assert "Users" not in (tmp_path / name).read_text(encoding="utf-8")


def test_plain_log_has_no_colour_codes():
    stream = io.StringIO()
    console = sd.Console(True, stream)
    console.field("Result", "PASS", "green")
    assert "\x1b[32mPASS" in stream.getvalue() and "\x1b" not in "".join(console.lines)


def test_measurement_on_a_capture_recorded_on_the_board(monkeypatch, tmp_path):
    from tools.hwtest.sr_format import read_sr
    recorded = ROOT / "docs/validation/evidence/servo/HW-7-08-servo-motion/20261229T154644Z/step2_angle45.sr"
    monkeypatch.setattr("run_servo_motion.capture_digital", lambda *a, **k: read_sr(recorded))
    m = sd.measure(tmp_path, "x", 1250)
    assert m["pwm"] == "PASS" and m["pulse_us"] == 1252.7
    assert abs(m["freq_hz"] - 50.0) <= m["freq_tolerance_hz"]
    assert sd.measure(tmp_path, "x", 1500)["pwm"] == "FAIL"
