# TC-006 to TC-009: servo_set_angle() hardware validation (automated)

| | |
|---|---|
| Run (UTC) | 20261216T155447Z |
| Overall verdict | **NOT RUN** |
| Device under test | STM32 NUCLEO-F446RE, TIM3_CH1 on PA6 |
| Source revision | `feccbaf` (dirty working tree) |
| ELF used | `build/firmware.elf` SHA-256 `5bcf0d915c2d9e5dbc015d2207fa1dd5b4bdba32cf11d0a1feb17df0a48b28e4` |
| Firmware vs ELF | flash identical to ELF (2 sections compared by gdb compare-sections) |
| Tools | GNU gdb (GDB) 18.1; Open On-Chip Debugger 0.12.0; Python 3.14.3 |
| Analyzer | FX2 / fx2lafw (Saleae Logic clone), D0 = PA6, common GND |

## 1. Summary

| Test ID | Angle | CCR1 exp / read | Freq [Hz] | Pulse [us] | Duty [%] | Verdict |
|---|---:|---:|---:|---:|---:|---|
| TC-006 | 135 | 1750 / 1750 | n/a | n/a | n/a | **NOT RUN** |
| TC-007 | 0 | 1000 / 1000 | 49.832 (exp 50) | 1003.42 (exp 1000) | 5.0002 (exp 5.0000) | **PASS** |
| TC-008 | 180 | 2000 / 2000 | 49.884 (exp 50) | 2004.83 (exp 2000) | 10.0009 (exp 10.0000) | **PASS** |
| TC-009 | 200 | 2000 / 2000 | 49.883 (exp 50) | 2004.82 (exp 2000) | 10.0007 (exp 10.0000) | **PASS** |

PASS means every check below passed. NOT RUN means the test could not be executed; no value is reported for it and it is never counted as a pass.

## 2. Method

1. OpenOCD gdb-server + `gdb-multiarch` attach to the running target (no reflash).
2. Preflight: `compare-sections` proves the flash image equals the ELF whose symbols gdb uses (this guards against the stale-firmware problem seen in TC-004), then TIM3 `PSC`, `ARR`, `CR1`, `CCER` are read.
3. Per test: gdb runs `servo_set_angle(<angle>)` on the target, reads `CCR1` (0x40000434) and detaches, which resumes the CPU.
4. Wait 100 ms (CCR1 is preloaded; it reaches the output at the next update event, at most 20 ms later), then capture PA6 on D0.
5. Capture: 4 MS/s, 150 ms, 600,000 samples per test, backend `fx2lafw`. Raw `.sr` files are stored next to this report.
6. Edges are extracted from the raw samples; only complete rising-to-rising cycles that contain exactly one pulse are used (minimum 4). Frequency = 1 / mean period, pulse = mean high time, duty = mean high / mean period.

## 3. Tolerances and why

Sample period Ts = 0.250 us. Time-scale error budget = 1.510 % (HSI 1.0 % + margin 0.5 % + analyzer 100 ppm).

| Quantity | Tolerance (per test, see section 5) | Formula | Reason |
|---|---|---|---|
| CCR1 register | exact | `== expected` | integer written by firmware; no measurement error involved |
| Frequency | +/- 1.51 % + quantisation | `f_exp*(clock/100 + Ts/T)` | TIM3 runs from the uncalibrated 16 MHz HSI (+/-1 % at 25 degC, F446 datasheet; wider over temperature), so 50 Hz is only as exact as the HSI. A tighter limit would fail healthy boards. |
| Pulse width | clock error scaled to the pulse, plus 2 Ts | `t_exp*clock/100 + 2*Ts` | the pulse is `CCR1` HSI ticks, so it carries the same time-scale error; each of the two edges adds < 1 Ts of sampling error. |
| Duty cycle | 2 Ts / T (in percentage points) | `100*2*Ts/T_exp` | a ratio of two times counted by the same HSI, so the clock error cancels. This is the sharp test of the CCR1 value: one CCR1 count = 1 us = 0.005 pp, i.e. 2x the tolerance at 4 MS/s. |
| Period spread | <= 0.2 % | `(max-min)/mean` | integrity check, not a specification: a lost USB chunk makes a cycle visibly longer or shorter. TC-004 showed ~0.035 % genuine cycle-to-cycle spread. |

Assumptions that are **not** verified here: the +/-1 % HSI figure is quoted from the datasheet as remembered, the 0.5 % margin is a project choice, and the 100 ppm analyzer crystal error is a generic assumption for an uncalibrated clone.

## 4. Preflight

- Image check: flash identical to ELF (2 sections compared by gdb compare-sections)
- TIM3 PSC = 15 (0xF) before the first test
- TIM3 ARR = 19999 (0x4E1F) before the first test
- TIM3 CR1 = 129 (0x81) before the first test
- TIM3 CCER = 1 (0x1) before the first test
- TIM3 CCR1 = 2000 (0x7D0) before the first test

## 5. Per-test results

### TC-006 - angle 135 (expected CCR1 1750, 1750 us, 50 Hz)

Verdict: **NOT RUN** - capture failed: short acquisition: 294912/600000 samples, 8 failed transfers

| Check | Expected | Actual | Error | Tolerance | Result |
|---|---:|---:|---:|---:|---|
| CCR1 register after servo_set_angle | 1750.0000  | 1750.0000  | +0.0000 | +/-0.0000 | PASS |
| PSC | 15.0000  | 15.0000  | +0.0000 | +/-0.0000 | PASS |
| ARR | 19999.0000  | 19999.0000  | +0.0000 | +/-0.0000 | PASS |
| CR1.CEN (counter enabled) | 1.0000  | 1.0000  | +0.0000 | +/-0.0000 | PASS |
| CCER.CC1E (output enabled) | 1.0000  | 1.0000  | +0.0000 | +/-0.0000 | PASS |

Evidence: [TC-006_angle135_gdb.log](TC-006_angle135_gdb.log)

### TC-007 - angle 0 (expected CCR1 1000, 1000 us, 50 Hz)

Verdict: **PASS**

| Check | Expected | Actual | Error | Tolerance | Result |
|---|---:|---:|---:|---:|---|
| CCR1 register after servo_set_angle | 1000.0000  | 1000.0000  | +0.0000 | +/-0.0000 | PASS |
| PSC | 15.0000  | 15.0000  | +0.0000 | +/-0.0000 | PASS |
| ARR | 19999.0000  | 19999.0000  | +0.0000 | +/-0.0000 | PASS |
| CR1.CEN (counter enabled) | 1.0000  | 1.0000  | +0.0000 | +/-0.0000 | PASS |
| CCER.CC1E (output enabled) | 1.0000  | 1.0000  | +0.0000 | +/-0.0000 | PASS |
| complete cycles | 4.0000 cycles | 6.0000 cycles | +2.0000 | +/-0.0000 | PASS |
| period spread (integrity) | 0.0000 % | 0.0311 % | +0.0311 | +/-0.2000 | PASS |
| frequency | 50.0000 Hz | 49.8318 Hz | -0.1682 | +/-0.7556 | PASS |
| pulse width | 1000.0000 us | 1003.4167 us | +3.4167 | +/-15.6000 | PASS |
| duty cycle | 5.0000 % | 5.0002 % | +0.0002 | +/-0.0025 | PASS |

Cycles used: 6; period 20067.50 us (min 20063.25, max 20069.50); high 1003.42 us (min 1003.00, max 1003.75); low 19064.08 us.

Rising edges (sample index): [56891, 137166, 217419, 297697, 377967, 458238, 538511]  
Falling edges (sample index): [60904, 141180, 221433, 301711, 381979, 462253, 542523]

Evidence: [TC-007_angle0_gdb.log](TC-007_angle0_gdb.log), [TC-007_angle0.sr](TC-007_angle0.sr), [TC-007_angle0.png](TC-007_angle0.png)

### TC-008 - angle 180 (expected CCR1 2000, 2000 us, 50 Hz)

Verdict: **PASS**

| Check | Expected | Actual | Error | Tolerance | Result |
|---|---:|---:|---:|---:|---|
| CCR1 register after servo_set_angle | 2000.0000  | 2000.0000  | +0.0000 | +/-0.0000 | PASS |
| PSC | 15.0000  | 15.0000  | +0.0000 | +/-0.0000 | PASS |
| ARR | 19999.0000  | 19999.0000  | +0.0000 | +/-0.0000 | PASS |
| CR1.CEN (counter enabled) | 1.0000  | 1.0000  | +0.0000 | +/-0.0000 | PASS |
| CCER.CC1E (output enabled) | 1.0000  | 1.0000  | +0.0000 | +/-0.0000 | PASS |
| complete cycles | 4.0000 cycles | 6.0000 cycles | +2.0000 | +/-0.0000 | PASS |
| period spread (integrity) | 0.0000 % | 0.0362 % | +0.0362 | +/-0.2000 | PASS |
| frequency | 50.0000 Hz | 49.8838 Hz | -0.1162 | +/-0.7556 | PASS |
| pulse width | 2000.0000 us | 2004.8333 us | +4.8333 | +/-30.7000 | PASS |
| duty cycle | 10.0000 % | 10.0009 % | +0.0009 | +/-0.0025 | PASS |

Cycles used: 6; period 20046.58 us (min 20042.00, max 20049.25); high 2004.83 us (min 2003.75, max 2005.50); low 18041.75 us.

Rising edges (sample index): [56214, 136382, 216558, 296754, 376951, 457146, 537332]  
Falling edges (sample index): [64233, 144397, 224579, 304772, 384973, 465167, 545352]

Evidence: [TC-008_angle180_gdb.log](TC-008_angle180_gdb.log), [TC-008_angle180.sr](TC-008_angle180.sr), [TC-008_angle180.png](TC-008_angle180.png)

### TC-009 - angle 200 (expected CCR1 2000, 2000 us, 50 Hz)

Verdict: **PASS**

| Check | Expected | Actual | Error | Tolerance | Result |
|---|---:|---:|---:|---:|---|
| CCR1 register after servo_set_angle | 2000.0000  | 2000.0000  | +0.0000 | +/-0.0000 | PASS |
| PSC | 15.0000  | 15.0000  | +0.0000 | +/-0.0000 | PASS |
| ARR | 19999.0000  | 19999.0000  | +0.0000 | +/-0.0000 | PASS |
| CR1.CEN (counter enabled) | 1.0000  | 1.0000  | +0.0000 | +/-0.0000 | PASS |
| CCER.CC1E (output enabled) | 1.0000  | 1.0000  | +0.0000 | +/-0.0000 | PASS |
| complete cycles | 4.0000 cycles | 7.0000 cycles | +3.0000 | +/-0.0000 | PASS |
| period spread (integrity) | 0.0000 % | 0.0624 % | +0.0624 | +/-0.2000 | PASS |
| frequency | 50.0000 Hz | 49.8834 Hz | -0.1166 | +/-0.7556 | PASS |
| pulse width | 2000.0000 us | 2004.8214 us | +4.8214 | +/-30.7000 | PASS |
| duty cycle | 10.0000 % | 10.0007 % | +0.0007 | +/-0.0025 | PASS |

Cycles used: 7; period 20046.75 us (min 20041.75, max 20054.25); high 2004.82 us (min 2004.25, max 2005.75); low 18041.93 us.

Rising edges (sample index): [1601, 81818, 162001, 242189, 322356, 402526, 482723, 562910]  
Falling edges (sample index): [9624, 89836, 170020, 250206, 330374, 410548, 490741, 570932]

Evidence: [TC-009_angle200_gdb.log](TC-009_angle200_gdb.log), [TC-009_angle200.sr](TC-009_angle200.sr), [TC-009_angle200.png](TC-009_angle200.png)

## 6. Limitations

- A logic analyzer sees logic levels only: no voltage, rise time or servo motion. The servo and external supply were disconnected for this run.
- Both time bases (HSI and the analyzer crystal) are uncalibrated; absolute frequency and pulse width cannot distinguish their errors.
- One capture of about 7 cycles per angle, one board, one temperature.
- `CCR1` read-back shows the preload register written by the CPU; the active (shadow) value is only observable through the PA6 waveform, which is why both are checked.
- GDB halts the CPU while the function is called; TIM3 keeps counting during the halt, so the waveform is unaffected.

