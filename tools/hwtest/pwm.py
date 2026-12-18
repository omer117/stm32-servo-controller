"""PWM measurement from a logic capture, plus a justified tolerance model.

Edge convention
---------------
A rising/falling edge is stored as the index of the *first sample* showing the new
level. The true edge lies in the preceding sample interval, so every edge carries a
one-sample (Ts) quantisation error in [0, Ts). Differences of two edges therefore
carry an error strictly inside (-Ts, +Ts).
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict

import numpy as np

from .sr_format import Capture


# --------------------------------------------------------------------------- #
# Measurement
# --------------------------------------------------------------------------- #
@dataclass
class PwmMeasurement:
    channel: int
    samplerate: float
    n_samples: int
    n_cycles: int                  # complete cycles used (rising -> rising with one pulse)
    state: str                     # "toggling" | "stuck_high" | "stuck_low"
    freq_hz: float = float("nan")
    period_us: float = float("nan")
    period_min_us: float = float("nan")
    period_max_us: float = float("nan")
    high_us: float = float("nan")
    high_min_us: float = float("nan")
    high_max_us: float = float("nan")
    low_us: float = float("nan")
    duty_pct: float = float("nan")
    rising_edges: list = field(default_factory=list)   # sample indices
    falling_edges: list = field(default_factory=list)

    @property
    def ts_us(self) -> float:
        return 1e6 / self.samplerate

    def to_dict(self) -> dict:
        d = asdict(self)
        d["rising_edges"] = [int(x) for x in self.rising_edges]
        d["falling_edges"] = [int(x) for x in self.falling_edges]
        return d


def measure_pwm(cap: Capture, channel: int = 0) -> PwmMeasurement:
    bits = cap.channel(channel)
    fs = cap.samplerate
    d = np.diff(bits)
    rising = np.flatnonzero(d == 1) + 1
    falling = np.flatnonzero(d == -1) + 1
    m = PwmMeasurement(channel, fs, len(bits), 0, "toggling",
                       rising_edges=rising.tolist(), falling_edges=falling.tolist())
    if len(rising) == 0 and len(falling) == 0:
        m.state = "stuck_high" if len(bits) and bits[0] else "stuck_low"
        return m

    periods, highs = [], []
    for k in range(len(rising) - 1):
        r0, r1 = rising[k], rising[k + 1]
        lo = np.searchsorted(falling, r0, side="right")
        hi = np.searchsorted(falling, r1, side="left")
        if hi - lo == 1:                       # exactly one falling edge inside the cycle
            periods.append(r1 - r0)
            highs.append(falling[lo] - r0)
    m.n_cycles = len(periods)
    if not periods:
        return m
    p = np.asarray(periods, dtype=float) / fs * 1e6
    h = np.asarray(highs, dtype=float) / fs * 1e6
    m.period_us, m.period_min_us, m.period_max_us = float(p.mean()), float(p.min()), float(p.max())
    m.high_us, m.high_min_us, m.high_max_us = float(h.mean()), float(h.min()), float(h.max())
    m.low_us = m.period_us - m.high_us
    m.freq_hz = 1e6 / m.period_us
    m.duty_pct = 100.0 * m.high_us / m.period_us
    return m


# --------------------------------------------------------------------------- #
# Tolerance model
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ClockModel:
    """Error sources that scale *time* (not ratios).

    hsi_pct        : HSI 16 MHz RC oscillator accuracy. The firmware never leaves the
                     reset-default HSI, so TIM3 frequency (and every absolute time it
                     produces) inherits this error. STM32F446 factory calibration is
                     +/-1 % at 25 degC (wider over temperature - not re-verified here).
    margin_pct     : engineering margin for ambient / self-heating drift away from 25 degC.
                     This is a project choice, not a datasheet number.
    analyzer_ppm   : crystal error of the FX2 logic-analyzer time base. Assumed 100 ppm
                     for a generic clone; real value unknown (uncalibrated).
    """
    hsi_pct: float = 1.0
    margin_pct: float = 0.5
    analyzer_ppm: float = 100.0

    @property
    def total_pct(self) -> float:
        return self.hsi_pct + self.margin_pct + self.analyzer_ppm / 1e4


@dataclass
class Check:
    name: str
    expected: float
    actual: float
    tolerance: float          # absolute, same unit as expected
    unit: str
    passed: bool
    note: str = ""

    @property
    def error(self) -> float:
        return self.actual - self.expected

    def to_dict(self) -> dict:
        d = asdict(self)
        d["error"] = self.error
        return d


def _check(name, expected, actual, tol, unit, note=""):
    ok = bool(np.isfinite(actual)) and abs(actual - expected) <= tol
    return Check(name, float(expected), float(actual), float(tol), unit, ok, note)


def tolerance_budget(expected_freq_hz: float, expected_high_us: float, samplerate: float,
                     clock: ClockModel = ClockModel()) -> dict:
    """All tolerances, each with the formula that produced it (for the report)."""
    ts = 1e6 / samplerate
    t_us = 1e6 / expected_freq_hz
    clk = clock.total_pct
    return {
        "ts_us": ts,
        "clock_pct": clk,
        "freq_hz": expected_freq_hz * (clk / 100.0 + ts / t_us),
        "pulse_us": expected_high_us * clk / 100.0 + 2.0 * ts,
        "duty_pp": 100.0 * 2.0 * ts / t_us,
        "period_spread_pct": 0.2,
        "formulas": {
            "freq_hz": "f_exp * (clock_pct/100 + Ts/T_exp)",
            "pulse_us": "t_high_exp * clock_pct/100 + 2*Ts",
            "duty_pp": "100 * 2*Ts / T_exp   (clock error cancels in a ratio)",
            "period_spread_pct": "capture-integrity sanity limit (max-min period)/mean",
        },
    }


def evaluate_pwm(m: PwmMeasurement, expected_freq_hz: float, expected_high_us: float,
                 expected_duty_pct: float, clock: ClockModel = ClockModel(),
                 min_cycles: int = 4) -> tuple[list[Check], dict]:
    """Return (checks, tolerance budget). A failed integrity check makes the rest moot."""
    tol = tolerance_budget(expected_freq_hz, expected_high_us, m.samplerate, clock)
    checks: list[Check] = []

    ok_cycles = m.n_cycles >= min_cycles
    note = m.state if m.state != "toggling" else ""
    checks.append(Check("complete cycles", float(min_cycles), float(m.n_cycles), 0.0, "cycles",
                        ok_cycles, (note + " (expected >= value)").strip()))
    if m.n_cycles == 0:
        return checks, tol

    spread = 100.0 * (m.period_max_us - m.period_min_us) / m.period_us
    checks.append(Check("period spread (integrity)", 0.0, spread, tol["period_spread_pct"], "%",
                        spread <= tol["period_spread_pct"],
                        "cycle-to-cycle (max-min)/mean; large values suggest a lost USB chunk"))
    checks.append(_check("frequency", expected_freq_hz, m.freq_hz, tol["freq_hz"], "Hz"))
    checks.append(_check("pulse width", expected_high_us, m.high_us, tol["pulse_us"], "us"))
    checks.append(_check("duty cycle", expected_duty_pct, m.duty_pct, tol["duty_pp"], "%"))
    return checks, tol
