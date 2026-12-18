"""Report helpers: waveform plot (PNG), JSON dump and a Markdown report generator."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np


def plot_capture(cap, measurement, channel: int, title: str, path: Path) -> bool:
    """Save a waveform PNG with the edges used for the measurement. False if no matplotlib."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return False
    bits = cap.channel(channel)
    t_ms = np.arange(len(bits)) / cap.samplerate * 1e3
    fig, ax = plt.subplots(2, 1, figsize=(11, 5.5), gridspec_kw={"height_ratios": [1, 1]})
    ax[0].step(t_ms, bits, where="post", lw=0.9)
    ax[0].set_ylim(-0.2, 1.3)
    ax[0].set_ylabel(f"D{channel}")
    ax[0].set_title(title)
    ax[0].set_xlabel("time [ms]")
    r = measurement.rising_edges
    if r:                                         # zoom on the first pulse
        lo = max(r[0] - 200, 0) / cap.samplerate * 1e3
        hi = min(r[0] + 2.4 * (measurement.high_us if measurement.high_us == measurement.high_us else 1500)
                 * 1e-6 * cap.samplerate + 200, len(bits)) / cap.samplerate * 1e3
        sel = (t_ms >= lo) & (t_ms <= hi)
        ax[1].step(t_ms[sel], bits[sel], where="post", lw=1.2)
        ax[1].set_ylim(-0.2, 1.3)
        ax[1].set_xlabel("time [ms] (zoom on first pulse)")
        ax[1].set_ylabel(f"D{channel}")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return True


def dump_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, indent=2, default=lambda o: float(o) if hasattr(o, "__float__") else str(o)),
                    encoding="utf-8")


def _fmt(v, nd=3):
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def markdown_report(run: dict) -> str:
    L: list[str] = []
    a = L.append
    env, cfg, tol = run["environment"], run["config"], run["tolerance"]
    a(f"# {run['title']}")
    a("")
    a("| | |")
    a("|---|---|")
    a(f"| Run (UTC) | {run['timestamp_utc']} |")
    a(f"| Overall verdict | **{run['verdict']}** |")
    a(f"| Device under test | STM32 NUCLEO-F446RE, TIM3_CH1 on PA6 |")
    a(f"| Source revision | `{env['git_rev']}` ({'dirty working tree' if env['git_dirty'] else 'clean'}) |")
    a(f"| ELF used | `{env['elf']}` SHA-256 `{env['elf_sha256']}` |")
    a(f"| Firmware vs ELF | {env['image_check']} |")
    a(f"| Tools | {env['tools']} |")
    a(f"| Analyzer | {env['analyzer']} |")
    a("")
    a("## 1. Summary")
    a("")
    a("| Test ID | Angle | CCR1 exp / read | Freq [Hz] | Pulse [us] | Duty [%] | Verdict |")
    a("|---|---:|---:|---:|---:|---:|---|")
    for t in run["tests"]:
        m = t.get("measurement") or {}
        g = t.get("gdb") or {}
        ccr = f"{t['expected']['ccr1']} / {g.get('CCR1_after', 'n/a')}"
        if m and m.get("n_cycles"):
            row = (f"{_fmt(m['freq_hz'], 3)} (exp {t['expected']['freq_hz']:g}) | "
                   f"{_fmt(m['high_us'], 2)} (exp {t['expected']['high_us']:g}) | "
                   f"{_fmt(m['duty_pct'], 4)} (exp {t['expected']['duty_pct']:.4f})")
        else:
            row = "n/a | n/a | n/a"
        a(f"| {t['id']} | {t['angle']} | {ccr} | {row} | **{t['verdict']}** |")
    a("")
    a("PASS means every check below passed. NOT RUN means the test could not be executed; "
      "no value is reported for it and it is never counted as a pass.")
    a("")
    a("## 2. Method")
    a("")
    a("1. OpenOCD gdb-server + `gdb-multiarch` attach to the running target (no reflash).")
    a("2. Preflight: `compare-sections` proves the flash image equals the ELF whose symbols gdb uses "
      "(this guards against the stale-firmware problem seen in TC-004), then TIM3 `PSC`, `ARR`, `CR1`, `CCER` are read.")
    a("3. Per test: gdb runs `servo_set_angle(<angle>)` on the target, reads `CCR1` (0x40000434) and detaches, "
      "which resumes the CPU.")
    a(f"4. Wait {cfg['settle_s'] * 1000:.0f} ms (CCR1 is preloaded; it reaches the output at the next update event, "
      "at most 20 ms later), then capture PA6 on D0.")
    a(f"5. Capture: {cfg['samplerate'] / 1e6:g} MS/s, {cfg['duration_s'] * 1000:.0f} ms, "
      f"{cfg['n_samples']:,} samples per test, backend `{cfg['backend']}`. Raw `.sr` files are stored next to this report.")
    a("6. Edges are extracted from the raw samples; only complete rising-to-rising cycles that contain exactly one "
      "pulse are used (minimum 4). Frequency = 1 / mean period, pulse = mean high time, duty = mean high / mean period.")
    a("")
    a("## 3. Tolerances and why")
    a("")
    a(f"Sample period Ts = {tol['ts_us']:.3f} us. Time-scale error budget = {tol['clock_pct']:.3f} % "
      f"(HSI {tol['model']['hsi_pct']} % + margin {tol['model']['margin_pct']} % + analyzer {tol['model']['analyzer_ppm']:g} ppm).")
    a("")
    a("| Quantity | Tolerance (per test, see section 5) | Formula | Reason |")
    a("|---|---|---|---|")
    a("| CCR1 register | exact | `== expected` | integer written by firmware; no measurement error involved |")
    a(f"| Frequency | +/- {tol['clock_pct']:.2f} % + quantisation | `f_exp*(clock/100 + Ts/T)` | TIM3 runs from the uncalibrated 16 MHz HSI (+/-1 % at 25 degC, F446 datasheet; "
      "wider over temperature), so 50 Hz is only as exact as the HSI. A tighter limit would fail healthy boards. |")
    a("| Pulse width | clock error scaled to the pulse, plus 2 Ts | `t_exp*clock/100 + 2*Ts` | the pulse is `CCR1` HSI ticks, so it carries the same time-scale error; "
      "each of the two edges adds < 1 Ts of sampling error. |")
    a("| Duty cycle | 2 Ts / T (in percentage points) | `100*2*Ts/T_exp` | a ratio of two times counted by the same HSI, so the clock error cancels. This is the "
      "sharp test of the CCR1 value: one CCR1 count = 1 us = 0.005 pp, i.e. 2x the tolerance at 4 MS/s. |")
    a("| Period spread | <= 0.2 % | `(max-min)/mean` | integrity check, not a specification: a lost USB chunk makes a cycle visibly longer or shorter. "
      "TC-004 showed ~0.035 % genuine cycle-to-cycle spread. |")
    a("")
    a("Assumptions that are **not** verified here: the +/-1 % HSI figure is quoted from the datasheet as remembered, the 0.5 % margin is a project "
      "choice, and the 100 ppm analyzer crystal error is a generic assumption for an uncalibrated clone.")
    a("")
    a("## 4. Preflight")
    a("")
    pf = run["preflight"]
    a(f"- Image check: {pf.get('image_check', 'not run')}")
    for k in ("PSC", "ARR", "CR1", "CCER", "CCR1"):
        if k in pf.get("regs", {}):
            a(f"- TIM3 {k} = {pf['regs'][k]} (0x{pf['regs'][k]:X}) before the first test")
    if pf.get("error"):
        a(f"- **Error:** {pf['error']}")
    a("")
    a("## 5. Per-test results")
    for t in run["tests"]:
        a("")
        a(f"### {t['id']} - angle {t['angle']} (expected CCR1 {t['expected']['ccr1']}, {t['expected']['high_us']:g} us, 50 Hz)")
        a("")
        a(f"Verdict: **{t['verdict']}**" + (f" - {t['reason']}" if t.get("reason") else ""))
        a("")
        if t.get("checks"):
            a("| Check | Expected | Actual | Error | Tolerance | Result |")
            a("|---|---:|---:|---:|---:|---|")
            for c in t["checks"]:
                a(f"| {c['name']} | {_fmt(c['expected'], 4)} {c['unit']} | {_fmt(c['actual'], 4)} {c['unit']} | "
                  f"{c['error']:+.4f} | +/-{_fmt(c['tolerance'], 4)} | {'PASS' if c['passed'] else '**FAIL**'} |")
            a("")
        m = t.get("measurement")
        if m and m.get("n_cycles"):
            a(f"Cycles used: {m['n_cycles']}; period {m['period_us']:.2f} us (min {m['period_min_us']:.2f}, max {m['period_max_us']:.2f}); "
              f"high {m['high_us']:.2f} us (min {m['high_min_us']:.2f}, max {m['high_max_us']:.2f}); low {m['low_us']:.2f} us.")
            a("")
            a(f"Rising edges (sample index): {m['rising_edges']}  ")
            a(f"Falling edges (sample index): {m['falling_edges']}")
            a("")
        if t.get("files"):
            a("Evidence: " + ", ".join(f"[{Path(f).name}]({Path(f).name})" for f in t["files"]))
    a("")
    a("## 6. Limitations")
    a("")
    a("- A logic analyzer sees logic levels only: no voltage, rise time or servo motion. The servo and external supply were disconnected for this run.")
    a("- Both time bases (HSI and the analyzer crystal) are uncalibrated; absolute frequency and pulse width cannot distinguish their errors.")
    a("- One capture of about 7 cycles per angle, one board, one temperature.")
    a("- `CCR1` read-back shows the preload register written by the CPU; the active (shadow) value is only observable through the PA6 waveform, which is why both are checked.")
    a("- GDB halts the CPU while the function is called; TIM3 keeps counting during the halt, so the waveform is unaffected.")
    a("")
    return "\n".join(L) + "\n"
