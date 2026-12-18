# TC-006 to TC-009: servo_set_angle() hardware validation (automated)

| | |
|---|---|
| Run (UTC) | 20261216T155512Z |
| Overall verdict | **PASS** |
| Device under test | STM32 NUCLEO-F446RE, TIM3_CH1 on PA6 |
| Source revision | `feccbaf` (dirty working tree) |
| ELF used | `build/firmware.elf` SHA-256 `5bcf0d915c2d9e5dbc015d2207fa1dd5b4bdba32cf11d0a1feb17df0a48b28e4` |
| Firmware vs ELF | flash identical to ELF (2 sections compared by gdb compare-sections) |
| Tools | GNU gdb (GDB) 18.1; Open On-Chip Debugger 0.12.0; Python 3.14.3 |
| Analyzer | FX2 / fx2lafw (Saleae Logic clone), D0 = PA6, common GND |

## 1. Summary

| Test ID | Angle | CCR1 exp / read | Freq [Hz] | Pulse [us] | Duty [%] | Verdict |
|---|---:|---:|---:|---:|---:|---|
| TC-006 | 135 | 1750 / 1750 | 49.884 (exp 50) | 1753.96 (exp 1750) | 8.7495 (exp 8.7500) | **PASS** |
| TC-007 | 0 | 1000 / 1000 | 49.862 (exp 50) | 1002.75 (exp 1000) | 5.0000 (exp 5.0000) | **PASS** |
| TC-008 | 180 | 2000 / 2000 | 49.896 (exp 50) | 2004.04 (exp 2000) | 9.9994 (exp 10.0000) | **PASS** |
| TC-009 | 200 | 2000 / 2000 | 49.887 (exp 50) | 2004.64 (exp 2000) | 10.0006 (exp 10.0000) | **PASS** |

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

Verdict: **PASS**

| Check | Expected | Actual | Error | Tolerance | Result |
|---|---:|---:|---:|---:|---|
| CCR1 register after servo_set_angle | 1750.0000  | 1750.0000  | +0.0000 | +/-0.0000 | PASS |
| PSC | 15.0000  | 15.0000  | +0.0000 | +/-0.0000 | PASS |
| ARR | 19999.0000  | 19999.0000  | +0.0000 | +/-0.0000 | PASS |
| CR1.CEN (counter enabled) | 1.0000  | 1.0000  | +0.0000 | +/-0.0000 | PASS |
| CCER.CC1E (output enabled) | 1.0000  | 1.0000  | +0.0000 | +/-0.0000 | PASS |
| complete cycles | 4.0000 cycles | 6.0000 cycles | +2.0000 | +/-0.0000 | PASS |
| period spread (integrity) | 0.0000 % | 0.0399 % | +0.0399 | +/-0.2000 | PASS |
| frequency | 50.0000 Hz | 49.8843 Hz | -0.1157 | +/-0.7556 | PASS |
| pulse width | 1750.0000 us | 1753.9583 us | +3.9583 | +/-26.9250 | PASS |
| duty cycle | 8.7500 % | 8.7495 % | -0.0005 | +/-0.0025 | PASS |

Cycles used: 6; period 20046.38 us (min 20042.25, max 20050.25); high 1753.96 us (min 1753.25, max 1754.25); low 18292.42 us.

Rising edges (sample index): [73884, 154053, 234241, 314442, 394628, 474808, 554997]  
Falling edges (sample index): [742, 80897, 161069, 241256, 321459, 401645, 481825, 562010]

Evidence: [TC-006_angle135_gdb.log](TC-006_angle135_gdb.log), [TC-006_angle135.sr](TC-006_angle135.sr), [TC-006_angle135.png](TC-006_angle135.png)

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
| period spread (integrity) | 0.0000 % | 0.0449 % | +0.0449 | +/-0.2000 | PASS |
| frequency | 50.0000 Hz | 49.8625 Hz | -0.1375 | +/-0.7556 | PASS |
| pulse width | 1000.0000 us | 1002.7500 us | +2.7500 | +/-15.6000 | PASS |
| duty cycle | 5.0000 % | 5.0000 % | -0.0000 | +/-0.0025 | PASS |

Cycles used: 6; period 20055.17 us (min 20050.50, max 20059.50); high 1002.75 us (min 1002.25, max 1003.25); low 19052.42 us.

Rising edges (sample index): [76124, 156326, 236528, 316754, 396976, 477210, 557448]  
Falling edges (sample index): [80135, 160335, 240539, 320765, 400987, 481223, 561459]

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
| period spread (integrity) | 0.0000 % | 0.0412 % | +0.0412 | +/-0.2000 | PASS |
| frequency | 50.0000 Hz | 49.8960 Hz | -0.1040 | +/-0.7556 | PASS |
| pulse width | 2000.0000 us | 2004.0417 us | +4.0417 | +/-30.7000 | PASS |
| duty cycle | 10.0000 % | 9.9994 % | -0.0006 | +/-0.0025 | PASS |

Cycles used: 6; period 20041.67 us (min 20039.00, max 20047.25); high 2004.04 us (min 2003.50, max 2005.00); low 18037.62 us.

Rising edges (sample index): [68990, 149160, 229349, 309509, 389675, 469831, 549990]  
Falling edges (sample index): [77004, 157180, 237365, 317524, 397692, 477846, 558007]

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
| period spread (integrity) | 0.0000 % | 0.0599 % | +0.0599 | +/-0.2000 | PASS |
| frequency | 50.0000 Hz | 49.8871 Hz | -0.1129 | +/-0.7556 | PASS |
| pulse width | 2000.0000 us | 2004.6429 us | +4.6429 | +/-30.7000 | PASS |
| duty cycle | 10.0000 % | 10.0006 % | +0.0006 | +/-0.0025 | PASS |

Cycles used: 7; period 20045.25 us (min 20038.25, max 20050.25); high 2004.64 us (min 2003.75, max 2005.25); low 18040.61 us.

Rising edges (sample index): [4867, 85068, 165261, 245449, 325631, 405812, 485965, 566134]  
Falling edges (sample index): [12887, 93085, 173281, 253470, 333652, 413828, 493980, 574147]

Evidence: [TC-009_angle200_gdb.log](TC-009_angle200_gdb.log), [TC-009_angle200.sr](TC-009_angle200.sr), [TC-009_angle200.png](TC-009_angle200.png)

## 6. Limitations

- A logic analyzer sees logic levels only: no voltage, rise time or servo motion. The servo and external supply were disconnected for this run.
- Both time bases (HSI and the analyzer crystal) are uncalibrated; absolute frequency and pulse width cannot distinguish their errors.
- One capture of about 7 cycles per angle, one board, one temperature.
- `CCR1` read-back shows the preload register written by the CPU; the active (shadow) value is only observable through the PA6 waveform, which is why both are checked.
- GDB halts the CPU while the function is called; TIM3 keeps counting during the halt, so the waveform is unaffected.

