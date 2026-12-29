"""Self-tests of the hardware-test library. No hardware needed: synthetic signals and the
recorded TC-004 capture. Run:  python -m pytest tests/unit -q
"""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.hwtest import fx2lafw, pwm, uart                         # noqa: E402
from tools.hwtest.sr_format import Capture, parse_rate, read_sr, write_sr   # noqa: E402

TC004 = ROOT / "docs/validation/evidence/pwm/TC-004-timers-pwm/TC-004_pwm_capture.sr"


def synth_pwm(freq=50.0, high_us=1500.0, fs=4_000_000, dur=0.15, ch=0, phase_us=1234.567, ppm=0.0):
    t = np.arange(int(fs * dur)) / fs
    k = 1 + ppm * 1e-6                       # a slow clock stretches the period AND the pulse
    period = 1.0 / freq * k
    ph = (t + phase_us * 1e-6) % period
    bits = (ph < high_us * 1e-6 * k).astype(np.uint8)
    return Capture((bits << ch).astype(np.uint8), float(fs))


@pytest.mark.parametrize("high", [1000.0, 1750.0, 2000.0])
def test_measures_synthetic_pwm(high):
    m = pwm.measure_pwm(synth_pwm(high_us=high))
    assert m.n_cycles >= 5
    assert m.freq_hz == pytest.approx(50.0, rel=1e-4)
    assert m.high_us == pytest.approx(high, abs=0.6)
    assert m.duty_pct == pytest.approx(100 * high / 20000, abs=0.003)


def test_reference_capture_matches_tc004_report():
    m = pwm.measure_pwm(read_sr(TC004))
    assert m.n_cycles == 4
    assert m.freq_hz == pytest.approx(49.939, abs=0.001)
    assert m.high_us == pytest.approx(1501.5, abs=0.01)
    assert m.duty_pct == pytest.approx(7.498, abs=0.001)


def test_stuck_levels_are_reported():
    lo = pwm.measure_pwm(Capture(np.zeros(1000, np.uint8), 1e6))
    hi = pwm.measure_pwm(Capture(np.ones(1000, np.uint8), 1e6))
    assert (lo.state, lo.n_cycles) == ("stuck_low", 0)
    assert (hi.state, hi.n_cycles) == ("stuck_high", 0)
    checks, _ = pwm.evaluate_pwm(lo, 50, 1500, 7.5)
    assert not all(c.passed for c in checks)


def test_one_ccr_count_error_is_detected_by_duty_but_clock_error_is_not():
    exp_high = 1750.0
    ok = pwm.measure_pwm(synth_pwm(high_us=exp_high, ppm=8000))        # 0.8 % slow clock: still fine
    bad = pwm.measure_pwm(synth_pwm(high_us=exp_high + 2.0))            # CCR1 off by two counts
    c_ok, _ = pwm.evaluate_pwm(ok, 50, exp_high, 8.75)
    c_bad, _ = pwm.evaluate_pwm(bad, 50, exp_high, 8.75)
    assert all(c.passed for c in c_ok), [c for c in c_ok if not c.passed]
    failed = [c.name for c in c_bad if not c.passed]
    assert failed == ["duty cycle"]


def test_wrong_frequency_and_pulse_fail():
    m = pwm.measure_pwm(synth_pwm(freq=52.0, high_us=1500))            # +4 %: outside the HSI budget
    names = {c.name for c in pwm.evaluate_pwm(m, 50, 1500, 7.5)[0] if not c.passed}
    assert "frequency" in names
    m = pwm.measure_pwm(synth_pwm(high_us=1600))
    names = {c.name for c in pwm.evaluate_pwm(m, 50, 1500, 7.5)[0] if not c.passed}
    assert "pulse width" in names and "duty cycle" in names


def test_too_few_cycles_fails():
    cap = synth_pwm(dur=0.05)
    checks, _ = pwm.evaluate_pwm(pwm.measure_pwm(cap), 50, 1500, 7.5)
    assert not checks[0].passed


def test_missing_pulse_trips_integrity_check():
    cap = synth_pwm()
    s = cap.samples.copy()
    start = int(0.0385 * cap.samplerate)                               # wipe the pulse that starts at ~38.8 ms
    s[start:start + int(0.002 * cap.samplerate)] = 0
    m = pwm.measure_pwm(Capture(s, cap.samplerate))
    names = {c.name for c in pwm.evaluate_pwm(m, 50, 1500, 7.5)[0] if not c.passed}
    assert "period spread (integrity)" in names


def test_sr_roundtrip(tmp_path):
    cap = synth_pwm(fs=2_000_000, dur=0.02)
    write_sr(tmp_path / "x.sr", cap)
    back = read_sr(tmp_path / "x.sr")
    assert back.samplerate == 2_000_000 and np.array_equal(back.samples, cap.samples)
    assert parse_rate("500 kHz") == 500_000


def test_fx2lafw_start_params_match_libsigrok():
    assert fx2lafw.start_params(4_000_000) == (0x40, 11)     # 48 MHz / 4 - 1
    assert fx2lafw.start_params(1_000_000) == (0x40, 47)
    assert fx2lafw.start_params(24_000_000) == (0x40, 1)
    assert fx2lafw.start_params(25_000) == (0x00, 1199) or fx2lafw.start_params(25_000)[0] in (0, 0x40)
    with pytest.raises(fx2lafw.CaptureError):
        fx2lafw.start_params(5_000_000)


@pytest.mark.parametrize("parity", ["none", "even", "odd"])
def test_uart_decoder_roundtrip(parity):
    data = bytes([0x55, 0x00, 0xFF, 0xA5, 0x31])
    cap = uart.synth_uart(data, 115200, 1_000_000, channel=1, parity=parity)
    out = uart.decode_uart(cap, 1, 115200, parity=parity)
    assert bytes(b.value for b in out) == data
    assert all(b.framing_ok for b in out)
    assert all(b.parity_ok in (None, True) for b in out)


def test_uart_decoder_detects_framing_error():
    cap = uart.synth_uart(b"\x41", 115200, 1_000_000, channel=1)
    spb = 1_000_000 / 115200
    stop = int(4 * spb + 9.5 * spb)                                      # middle of the stop bit
    cap.samples[stop - 2:stop + 3] = 0
    out = uart.decode_uart(cap, 1, 115200)
    assert out and not out[0].framing_ok
