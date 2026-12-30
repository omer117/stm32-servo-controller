# TC-006 to TC-009: servo_set_angle() hardware validation (automated)

| | |
|---|---|
| Run (UTC) | 20261230T081335Z |
| Overall verdict | **PASS** |
| Device under test | STM32 NUCLEO-F446RE, TIM3_CH1 on PA6 |
| Source revision | `1b5a952` (clean) |
| ELF used | `build/firmware.elf` SHA-256 `53110e0a5675cc647ab68ad4dcdd561751bbe0efd1a3b08d09d11342ed8ba678` |
| Firmware vs ELF | flash identical to ELF (2 sections compared by gdb compare-sections) |
| Tools | GNU gdb (GDB) 18.1; Open On-Chip Debugger 0.12.0; Python 3.14.3 |
| Analyzer | FX2 / fx2lafw (Saleae Logic clone), D0 = PA6, common GND |

## 1. Summary

| Test ID | Angle | CCR1 exp / read | Freq [Hz] | Pulse [us] | Duty [%] | Verdict |
|---|---:|---:|---:|---:|---:|---|
| TC-006 | 135 | 1750 / 1750 | 49.913 (exp 50) | 1752.93 (exp 1750) | 8.7494 (exp 8.7500) | **PASS** |
| TC-007 | 0 | 1000 / 1000 | 49.909 (exp 50) | 1001.79 (exp 1000) | 4.9999 (exp 5.0000) | **PASS** |
| TC-008 | 180 | 2000 / 2000 | 49.913 (exp 50) | 2003.64 (exp 2000) | 10.0007 (exp 10.0000) | **PASS** |
| TC-009 | 200 | 2000 / 2000 | 49.944 (exp 50) | 2002.14 (exp 2000) | 9.9995 (exp 10.0000) | **PASS** |
| TC-010 | 63 | 1350 / 1350 | 49.949 (exp 50) | 1351.29 (exp 1350) | 6.7495 (exp 6.7500) | **PASS** |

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
- TIM3 CCR1 = 1750 (0x6D6) before the first test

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
| complete cycles | 4.0000 cycles | 7.0000 cycles | +3.0000 | +/-0.0000 | PASS |
| period spread (integrity) | 0.0000 % | 0.0362 % | +0.0362 | +/-0.2000 | PASS |
| frequency | 50.0000 Hz | 49.9130 Hz | -0.0870 | +/-0.7556 | PASS |
| pulse width | 1750.0000 us | 1752.9286 us | +2.9286 | +/-26.9250 | PASS |
| duty cycle | 8.7500 % | 8.7494 % | -0.0006 | +/-0.0025 | PASS |

Cycles used: 7; period 20034.86 us (min 20030.75, max 20038.00); high 1752.93 us (min 1752.50, max 1753.25); low 18281.93 us.

Rising edges (sample index): [12793, 92930, 173078, 253212, 333352, 413475, 493617, 573769]  
Falling edges (sample index): [19804, 99943, 180091, 260222, 340363, 420486, 500630, 580781]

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
| period spread (integrity) | 0.0000 % | 0.0200 % | +0.0200 | +/-0.2000 | PASS |
| frequency | 50.0000 Hz | 49.9094 Hz | -0.0906 | +/-0.7556 | PASS |
| pulse width | 1000.0000 us | 1001.7917 us | +1.7917 | +/-15.6000 | PASS |
| duty cycle | 5.0000 % | 4.9999 % | -0.0001 | +/-0.0025 | PASS |

Cycles used: 6; period 20036.29 us (min 20034.50, max 20038.50); high 1001.79 us (min 1001.50, max 1002.00); low 19034.50 us.

Rising edges (sample index): [45723, 125877, 206026, 286164, 366306, 446456, 526594]  
Falling edges (sample index): [49731, 129883, 210032, 290172, 370313, 450464, 530603]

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
| complete cycles | 4.0000 cycles | 7.0000 cycles | +3.0000 | +/-0.0000 | PASS |
| period spread (integrity) | 0.0000 % | 0.0512 % | +0.0512 | +/-0.2000 | PASS |
| frequency | 50.0000 Hz | 49.9127 Hz | -0.0873 | +/-0.7556 | PASS |
| pulse width | 2000.0000 us | 2003.6429 us | +3.6429 | +/-30.7000 | PASS |
| duty cycle | 10.0000 % | 10.0007 % | +0.0007 | +/-0.0025 | PASS |

Cycles used: 7; period 20035.00 us (min 20029.00, max 20039.25); high 2003.64 us (min 2003.00, max 2004.50); low 18031.36 us.

Rising edges (sample index): [2515, 82672, 162821, 242967, 323112, 403256, 483379, 563495]  
Falling edges (sample index): [10529, 90687, 170837, 250982, 331130, 411268, 491391, 571506]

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
| period spread (integrity) | 0.0000 % | 0.0350 % | +0.0350 | +/-0.2000 | PASS |
| frequency | 50.0000 Hz | 49.9438 Hz | -0.0562 | +/-0.7556 | PASS |
| pulse width | 2000.0000 us | 2002.1429 us | +2.1429 | +/-30.7000 | PASS |
| duty cycle | 10.0000 % | 9.9995 % | -0.0005 | +/-0.0025 | PASS |

Cycles used: 7; period 20022.50 us (min 20019.00, max 20026.00); high 2002.14 us (min 2001.25, max 2003.00); low 18020.36 us.

Rising edges (sample index): [25097, 105194, 185278, 265382, 345478, 425569, 505651, 585727]  
Falling edges (sample index): [33105, 113199, 193290, 273390, 353487, 433580, 513658, 593733]

Evidence: [TC-009_angle200_gdb.log](TC-009_angle200_gdb.log), [TC-009_angle200.sr](TC-009_angle200.sr), [TC-009_angle200.png](TC-009_angle200.png)

### TC-010 - angle 63 (expected CCR1 1350, 1350 us, 50 Hz)

Verdict: **PASS**

| Check | Expected | Actual | Error | Tolerance | Result |
|---|---:|---:|---:|---:|---|
| CCR1 register after servo_set_angle | 1350.0000  | 1350.0000  | +0.0000 | +/-0.0000 | PASS |
| PSC | 15.0000  | 15.0000  | +0.0000 | +/-0.0000 | PASS |
| ARR | 19999.0000  | 19999.0000  | +0.0000 | +/-0.0000 | PASS |
| CR1.CEN (counter enabled) | 1.0000  | 1.0000  | +0.0000 | +/-0.0000 | PASS |
| CCER.CC1E (output enabled) | 1.0000  | 1.0000  | +0.0000 | +/-0.0000 | PASS |
| complete cycles | 4.0000 cycles | 7.0000 cycles | +3.0000 | +/-0.0000 | PASS |
| period spread (integrity) | 0.0000 % | 0.0499 % | +0.0499 | +/-0.2000 | PASS |
| frequency | 50.0000 Hz | 49.9486 Hz | -0.0514 | +/-0.7556 | PASS |
| pulse width | 1350.0000 us | 1351.2857 us | +1.2857 | +/-20.8850 | PASS |
| duty cycle | 6.7500 % | 6.7495 % | -0.0005 | +/-0.0025 | PASS |

Cycles used: 7; period 20020.57 us (min 20015.25, max 20025.25); high 1351.29 us (min 1350.50, max 1351.75); low 18669.29 us.

Rising edges (sample index): [21308, 101374, 181435, 261523, 341624, 421711, 501794, 581884]  
Falling edges (sample index): [26712, 106776, 186840, 266929, 347031, 427118, 507199, 587288]

Evidence: [TC-010_angle63_gdb.log](TC-010_angle63_gdb.log), [TC-010_angle63.sr](TC-010_angle63.sr), [TC-010_angle63.png](TC-010_angle63.png)

## 6. Limitations

- A logic analyzer sees logic levels only: no voltage, rise time or servo motion. The servo and external supply were disconnected for this run.
- Both time bases (HSI and the analyzer crystal) are uncalibrated; absolute frequency and pulse width cannot distinguish their errors.
- One capture of about 7 cycles per angle, one board, one temperature.
- `CCR1` read-back shows the preload register written by the CPU; the active (shadow) value is only observable through the PA6 waveform, which is why both are checked.
- GDB halts the CPU while the function is called; TIM3 keeps counting during the halt, so the waveform is unaffected.

